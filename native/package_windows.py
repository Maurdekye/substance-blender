"""Build the optional Windows archive from the portable add-on and local C source.

Run in a Visual Studio x64 native tools shell. No package downloads.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DLL = "io_scene_spp/native/spp_lz4.dll"
LOADER = "io_scene_spp/fast_cache.py"
BLANK = b'DIGEST = ""  # Filled only in the optional Windows x64 archive.'


def stamp(source,binary):
    if source.count(BLANK)!=1:
        raise ValueError("Expected the portable loader")
    marker = b'DIGEST = "'+sha256(binary).hexdigest().encode("ascii")+b'"'
    return source.replace(BLANK,marker)


def inspect_binary(binary):
    if len(binary)<256 or len(binary)>2*1024*1024 or binary[:2]!=b"MZ":
        raise ValueError("Invalid DLL image")
    pe = struct.unpack_from("<I",binary,60)[0]
    if binary[pe:pe+6]!=b"PE\0\0\x64\x86":
        raise ValueError("Use the x64 Native Tools shell")
    if b"spp_lz4_block_v1\0" not in binary:
        raise ValueError("Missing decompression entry point")
    if b"spp_dabs_v1\0" not in binary:
        raise ValueError("Missing stroke sampler entry point")
    if b".pdb" in binary.lower():
        raise ValueError("Debug information in DLL")


def verify(portable,fast):
    with ZipFile(portable) as plain,ZipFile(fast) as win:
        if plain.testzip() or win.testzip():
            raise ValueError("Invalid archive")
        before,after = plain.namelist(),win.namelist()
        if (len(set(before))!=len(before) or DLL in before or
                len(after)!=len(before)+1 or set(after)!=set(before)|{DLL}):
            raise ValueError("Unexpected member list")
        binary = win.read(DLL)
        inspect_binary(binary)
        for name in before:
            value = plain.read(name)
            if name==LOADER:
                value = stamp(value,binary)
            if win.read(name)!=value:
                raise ValueError("Changed member "+name)
    print("PASS",len(before),"portable members, one loader digest and one DLL")
    print("DLL",sha256(binary).hexdigest())
    print("ZIP",sha256(fast.read_bytes()).hexdigest())


def compile_reader(folder):
    if os.name!="nt":
        raise OSError("Use the x64 Native Tools shell on Windows")
    env = os.environ.copy()
    env["TEMP"] = env["TMP"] = str(folder)
    # Avoid inheriting a developer's custom release or debug flags.
    for key in ("CL","_CL_","LINK","_LINK_"):
        env.pop(key,None)
    cmd = ["cl.exe","/nologo","/O2","/W4","/WX","/GS","/guard:cf","/MT",
           "/Brepro","/LD","/fp:precise","/TC",str(Path(__file__).with_name("spp_lz4.c").resolve()),
           str(Path(__file__).with_name("spp_strokes.c").resolve()),
           "/link","/Brepro","/DYNAMICBASE","/HIGHENTROPYVA","/NXCOMPAT","/CETCOMPAT",
           "/OUT:spp_lz4.dll"]
    subprocess.run(cmd,check=True,cwd=folder,env=env)
    binary = (folder/"spp_lz4.dll").read_bytes()
    inspect_binary(binary)
    return binary


def build(portable,fast):
    work = ROOT/"work"
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="native-",dir=work) as temp:
        folder = Path(temp)
        binary = compile_reader(folder)
        path = folder/"windows.zip"
        with ZipFile(portable) as src,ZipFile(path,"w") as dest:
            if LOADER not in src.namelist() or DLL in src.namelist():
                raise ValueError("Use the portable ZIP from package.py")
            for name in src.namelist()+[DLL]:
                if not name.startswith("io_scene_spp/") or ".." in name or "\\" in name:
                    raise ValueError("Invalid package member")
                data = binary if name==DLL else src.read(name)
                if name==LOADER:
                    data = stamp(data,binary)
                entry = ZipInfo(name)
                entry.external_attr = 0o100644<<16
                dest.writestr(entry,data,compress_type=ZIP_DEFLATED)
        verify(portable,path)
        path.replace(fast)
        print(fast.name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("portable",type=Path)
    parser.add_argument("--verify",action="store_true",help="Compare an existing Windows ZIP with the portable ZIP")
    args = parser.parse_args()
    source = args.portable.resolve(strict=True)
    if source.suffix!=".zip" or source.stem.endswith("-windows-x64"):
        parser.error("Supply the portable add-on ZIP")
    target = source.with_name(source.stem+"-windows-x64.zip")
    (verify if args.verify else build)(source,target)


if __name__=="__main__":
    main()
