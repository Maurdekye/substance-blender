"""Original two-tone fabric badge with a knockout and seam."""
BADGE = b"""<svg xmlns="http://www.w3.org/2000/svg" width="180" height="120" viewBox="0 0 180 120">
<defs>
  <linearGradient id="sky"><stop stop-color="#8754ff"/><stop offset="1" stop-color="#4feaca"/></linearGradient>
  <clipPath id="patch"><rect x="6" y="6" width="168" height="108" rx="16"/></clipPath>
  <path id="spark" d="M0,-10 L2,-2 10,0 2,2 0,10 -2,2 -10,0 -2,-2 Z"/>
</defs>
<style>.shine{fill:#fcfaff}</style>
<g clip-path="url(#patch)">
  <rect id="Fabric" width="180" height="120" fill="#161531"/>
  <path id="Wave" d="M0,62 C35,13 48,93 95,46 S169,18 180,31 V120 H0 Z" fill="url(#sky)"/>
  <path id="Peak" fill="#34235f" fill-rule="evenodd" d="M25 95l54 -65l56 65z M60 80 H98 L79 55Z"/>
  <path id="Moon" class="shine" d="M132 16 a18 18 0 1 0 20 26 A21 21 0 0 1 132 16Z"/>
  <g class="shine" transform="translate(38 33)"><use href="#spark"/><use href="#spark" transform="translate(88 42) scale(.6)"/></g>
  <rect id="Stitching" x="12" y="12" width="156" height="96" rx="11" fill="none" stroke="white" stroke-width="2"/>
</g></svg>"""


def illustrator():
    """Two original PDF-path artboards with different page and file order."""
    import zlib
    def stream(instructions):
        data = zlib.compress(instructions)
        return (b"<</Length "+str(len(data)).encode()+b"/Filter/FlateDecode>>stream\r\n"
                +data+b"\r\nendstream")

    objects = [b"<</Type/Catalog/Pages 2 0 R>>",
               b"<</Type/Pages/Count 2/Kids[4 0 R 3 0 R]/MediaBox[0 0 200 100]>>",
               b"<</Type/Page/Parent 2 0 R/Resources<<>>/Contents[6 0 R]>>",
               b"<</Type/Page/Parent 2 0 R/Resources<</ExtGState<</GS 7 0 R>>>>/Contents 5 0 R>>",
               stream(b"q 0 0 200 100 re W n 0 1 0 rg /GS gs 0 0 100 100 re f "
                      b"0 0 1 RG 4 w 120 50 m 140 90 160 10 180 50 c S Q"),
               stream(b"q 1 0 0 1 10 0 cm 1 0 0 rg 90 0 100 100 re f Q"),
               b"<</Type/ExtGState/ca 0.6/CA 1.0/BM/Normal/SMask/None>>"]
    result = bytearray(b"%PDF-1.6\r\n")
    offsets = []
    for i,body in enumerate(objects,1):
        offsets.append(len(result))
        result.extend(str(i).encode()+b" 0 obj\r"+body+b"\rendobj\r")
    start = len(result)
    result.extend(b"xref\n0 8\n0000000000 65535 f \n")
    for offset in offsets:
        result.extend(f"{offset:010} 00000 n \n".encode())
    return bytes(result)+b"trailer\n<</Size 8/Root 1 0 R>>\nstartxref\n"+str(start).encode()+b"\n%%EOF\n"
