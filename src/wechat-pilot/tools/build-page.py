"""Generate the standalone trial page with Python's standard library, offline."""
import hashlib
import json
import os
from pathlib import Path
import sys

VERSION = "0.322"
BASE = "f547b103a169abd4622d048f61e4a07350cd81eabf7b563af202881935a5371e"
TARGET = "f249005c486a1233c5c3ea2dda436cdecfb6c25d665b46e0685309530e62fd6b"
LOADER = "df7566efbc5f23daf0b0cdac7a3007cb9150a2d4626e7df1d3ef94c8848b81df"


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
    base = verified(root / "Secretary.html", BASE).split("\n")
    loader = verified(root / "Try-Latest.html", LOADER)
    rows = [line[len("const updates = "):-1] for line in loader.split("\n")
            if line.startswith("const updates = ") and line.endswith(";")]
    require(len(rows) == 1)
    updates = json.loads(rows[0])
    end = len(base)
    for index, count, replacement in reversed(updates):
        require(0 <= index <= index + count <= end)
        require(isinstance(replacement, list) and all(isinstance(s, str) for s in replacement))
        base[index:index+count] = replacement
        end = index
    page = "\n".join(base).encode("utf-8")
    require(hashlib.sha256(page).hexdigest() == TARGET)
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
