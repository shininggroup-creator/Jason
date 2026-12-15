"""Generate the standalone trial page with Python's standard library, offline."""
import hashlib
import os
from pathlib import Path
import sys

VERSION = "0.381"
TARGET = "97209f6a61b2532c4007fba22dc5a0f563a64c4a548ed64a401b224ba7c9efba"


def require(ok):
    if not ok:
        raise ValueError("trial validation failed")


def linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def verified(path, digest, normalize=True):
    require(not linked(path) and path.is_file() and path.stat().st_size <= 8 * 1024 * 1024)
    data = path.read_bytes()
    if normalize:
        data = data.replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == digest)
    return data.decode("utf-8")


def build(root, check_only):
    require(not linked(root) and not linked(root / "tools"))
    page = verified(root / "Secretary.html", TARGET).encode("utf-8")
    if check_only:
        return
    folder = root / ("Trial-" + VERSION.split(".")[1])
    folder.mkdir(exist_ok=True)
    require(not linked(folder) and folder.is_dir())
    output = folder / ("Secretary-v" + VERSION + ".html")
    if not os.path.lexists(output):
        with output.open("xb") as stream:
            stream.write(page)
    verified(output, TARGET, normalize=False)


if __name__ == "__main__":
    try:
        require(sys.argv[1:] in ([], ["--check"]))
        build(Path(__file__).absolute().parent.parent, bool(sys.argv[1:]))
        print("Verified offline trial V" + VERSION)
    except (ValueError, OSError, TypeError, IndexError):
        print("No existing file overwritten. Check the source folder or use Try-Latest.html.")
        sys.exit(1)
