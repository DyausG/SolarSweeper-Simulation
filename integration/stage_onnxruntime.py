"""Stage the official, checksum-pinned Linux ONNX Runtime C++ SDK."""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

VERSION = "1.18.0"
SHA256 = "441222724d068248dd8c20925b33ed9ac3cc68570a7bb56e3e57b6871f7aa1c9"
PACKAGE = "microsoft.ml.onnxruntime"
URL = f"https://api.nuget.org/v3-flatcontainer/{PACKAGE}/{VERSION}/{PACKAGE}.{VERSION}.nupkg"


def stage(architecture: str, destination: Path) -> None:
    native = {"amd64": "linux-x64", "arm64": "linux-arm64"}[architecture]
    destination.joinpath("include").mkdir(parents=True, exist_ok=True)
    destination.joinpath("lib").mkdir(exist_ok=True)
    with tempfile.TemporaryFile() as package:
        digest = hashlib.sha256()
        with urlopen(URL, timeout=60) as source:
            while block := source.read(1 << 20):
                digest.update(block)
                package.write(block)
        if digest.hexdigest() != SHA256:
            raise ValueError("ONNX Runtime package SHA-256 mismatch")
        package.seek(0)
        with ZipFile(package) as archive:
            for entry in archive.namelist():
                if entry.startswith("build/native/include/") and entry.endswith(".h"):
                    with archive.open(entry) as source, (destination / "include" / Path(entry).name).open("wb") as target:
                        shutil.copyfileobj(source, target)
            library = destination / "lib/libonnxruntime.so"
            with archive.open(f"runtimes/{native}/native/libonnxruntime.so") as source, library.open("wb") as target:
                shutil.copyfileobj(source, target)
    dynamic = subprocess.check_output(["readelf", "-d", library], text=True)
    soname = re.search(r"\(SONAME\).*\[(libonnxruntime\.so(?:\.[0-9]+)*)\]", dynamic)
    if not soname:
        raise ValueError("ONNX Runtime shared library lacks the expected SONAME")
    if soname[1] != library.name:
        library.with_name(soname[1]).symlink_to(library.name)


if __name__ == "__main__":
    stage(sys.argv[1], Path(sys.argv[2]))
