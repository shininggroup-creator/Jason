"""From the Git checkout, run python -IBS tools/build_quick.py OUTPUT_DIRECTORY.
The two-file quick kit never bundles a folder, user config or sample exports.
"""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import runpy
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def build(folder):
    tools = Path(__file__).resolve().parent
    service = runpy.run_path(str(tools.parent / "serve.py"))
    page = service["checked_app"]()
    name = service["DOWNLOAD"].removesuffix(".html") + "-Quick.zip"
    cmd = (tools / "Quick-Start.cmd").read_text(encoding="ascii").replace("\n", "\r\n").encode("ascii")
    if hashlib.sha256(cmd).hexdigest() != "cd5c9984eaf0fe59304241b8de05120c2b6919f8c22035d018379262cf9be77e":
        raise ValueError("Unexpected quick launcher, check the source version")
    expected = {"Start.cmd": cmd, "Secretary.html": page}
    buf = BytesIO()
    with ZipFile(buf, "w") as kit:
        for key, data in expected.items():
            entry = ZipInfo(key)
            entry.create_system = 0
            entry.external_attr = 0x20
            kit.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(buf) as kit:
        if kit.namelist() != list(expected) or any(kit.read(k) != v for k,v in expected.items()):
            raise ValueError("Could not verify both files")
    raw = buf.getvalue()
    with (folder / name).open("xb") as out:
        out.write(raw)
    print(name, len(raw), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
