"""Compile short shelf queries against displayed names, tags and logical locations."""
from functools import lru_cache
import re


LIMIT = 192
FIELDS = {"n":"name","u":"usage","s":"library","p":"path"}
SUFFIXES = "!=^&#"


def _tokens(query):
    # Keep escaped separators and suffixes literal, including within quotes.
    token,quote,escaped = [],"",False
    for c in query:
        if escaped:
            token.append((c,True))
            escaped = False
        elif c=="\\":
            escaped = True
        elif quote:
            if c==quote:
                quote = ""
            else:
                token.append((c,True))
        elif c in {'"',"“"}:
            quote = "”" if c=="“" else c
        elif c.isspace():
            if token:
                yield token
                token = []
        else:
            token.append((c,False))
    if escaped:
        token.append(("\\",True))
    if token:
        yield token


def _literal(text):
    return "".join(c for c,_ in text)


def _regex(pattern):
    """A bounded regular subset. No backtracking over asset names or tags."""
    if not pattern or len(pattern)>64:
        raise ValueError("Use a pattern of 1–64 characters before #")
    rows = []
    i = 0
    while i<len(pattern):
        c = pattern[i]
        if c=="|" and rows:
            raise ValueError("Use a comma for alternatives")
        if c in "{}()*+?|":
            raise ValueError("Use individual characters, ranges, . * + ? ^ and $")
        if c=="^" and not i or c=="$" and i==len(pattern)-1:
            rows.append((c,None))
            i += 1
            continue
        start = i
        i += 1
        if c=="\\":
            if i==len(pattern) or pattern[i] not in r"dsw\.*+?[]^$()-{}|":
                raise ValueError("Unsupported pattern escape")
            i += 1
        if c=="[":
            if pattern[i:i+1]=="^":
                i += 1
            while i<len(pattern) and pattern[i]!="]":
                if pattern[i]=="[":
                    raise ValueError("Use a single character range")
                i += 2 if pattern[i]=="\\" else 1
            if i>=len(pattern):
                raise ValueError("Finish the character range with ]")
            i += 1
        try:
            # Only a single-character predicate reaches the regex engine.
            test = re.compile(pattern[start:i]).fullmatch
        except re.error as exc:
            raise ValueError("Invalid character or range") from exc
        count = pattern[i] if i<len(pattern) and pattern[i] in "*+?" else ""
        i += bool(count)
        rows.append((test,count))
    anchored = bool(rows and rows[0][0]=="^")
    tail = bool(rows and rows[-1][0]=="$")
    if anchored:
        rows.pop(0)
    if tail:
        rows.pop()

    def find(value):
        if not rows:
            return not (anchored and tail and value)
        # Each position is visited at most once per atom.
        last = len(value)
        possible = {0} if anchored else range(last+1)
        for test,count in rows:
            after = {j+1 for j in possible if j<last and test(value[j])}
            if count in {"*","+"} and after:
                for j in range(min(after),last):
                    if j in after and test(value[j]):
                        after.add(j+1)
            if count in {"*","?"}:
                after.update(possible)
            if not after:
                return False
            possible = after
        return last in possible if tail else True
    return find


def _pattern(chars):
    suffix = ""
    if len(chars)>1 and not chars[-1][1] and chars[-1][0] in SUFFIXES:
        suffix = chars[-1][0]
        chars = chars[:-1]
    word = _literal(chars)
    if suffix=="#":
        check = _regex(word)
        return lambda text: 2 if check(text) else 0
    if suffix=="=":
        return lambda text: 6 if word==text else 0
    if suffix=="^":
        return lambda text: 5 if text.startswith(word) else 0
    if suffix=="&":
        return lambda text: 4 if text.endswith(word) else 0

    def score(text):
        if word==text:
            return 6
        if text.startswith(word):
            return 5
        if word in text:
            return 3
        if suffix=="!" or len(word)<2:
            return 0
        letters = iter(text)
        return int(all(c in letters for c in word))
    return score


def compile_query(query):
    return _compile(query[:LIMIT].casefold())


@lru_cache(maxsize=24)
def _compile(query):
    groups = []
    default = None
    for chars in _tokens(query):
        field = default
        default = None
        invert = chars[:1]==[("-",False)]
        chars = chars[1:] if invert else chars
        if len(chars)>1 and not chars[0][1] and chars[0][0] in FIELDS and chars[1]==(":",False):
            field = FIELDS[chars[0][0]]
            chars = chars[2:]
            if not chars:
                default = field
                continue
        pieces = [[]]
        for c in chars:
            if c==(",",False):
                pieces.append([])
            else:
                pieces[-1].append(c)
        include,exclude = [],[]
        for part in pieces:
            if not part:
                continue
            negative = part[:1]==[("-",False)]
            part = part[1:] if negative else part
            if part:
                (exclude if negative!=invert else include).append(_pattern(part))
        if include or exclude:
            groups.append((field,include,exclude))

    @lru_cache(maxsize=960)
    def rank(name,usage,library,path,tags):
        if not groups:
            return 1
        info = {k:s[:384].casefold() for k,s in (
            ("name",name),("usage",usage),("library",library),("path",path))}
        details = tags[:420].casefold()
        best = 1
        for field,include,exclude in groups:
            values = (info[field],) if field else (info["name"],info["usage"],details,info["path"])
            # Do not build fuzzy matches across entire tooltip sentences or
            # unrelated keywords. Only the displayed name (or a field that was
            # explicitly requested) is eligible for skipped-letter matches.
            def relevance(test,index,text):
                value = test(text)
                if index==0:
                    return value*2
                return value if value>1 else 0
            if any(relevance(test,i,text) for test in exclude for i,text in enumerate(values)):
                return 0
            if not include:
                continue
            score = max((relevance(test,idx,text)
                         for test in include for idx,text in enumerate(values)),default=0)
            if not score:
                return 0
            best += score
        return best
    return rank
