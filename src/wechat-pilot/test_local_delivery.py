"""Offline install validation on synthetic packages."""
from pathlib import Path
import hashlib
import io
import tempfile
import zipfile
from tools.local_delivery import unpack

def package(extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('Start.cmd', 'echo ok')
        z.writestr('serve.py', 'pass')
        z.writestr('Secretary.html', "const deviceVersion='V0.123';")
        z.writestr('tools/check.py', 'pass')
        if extra:
            z.writestr(extra, 'invalid')
    return buf.getvalue()

def rejected(*args, **kwargs):
    try:
        unpack(*args, **kwargs)
    except (ValueError, OSError):
        return
    raise AssertionError('unsafe delivery')

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    blob = package()
    h = hashlib.sha256(blob).hexdigest()
    args = (root, ['试用'], 'V0.123')
    rejected(blob, 'bad', *args)
    rejected(blob, h, root, ['OneDrive'], 'V0.123')
    rejected(blob, h, root, ['试用'], 'V0.124')
    for name in ['../x', 'C:/x', '/x', 'foo\\x', 'aux.txt', 'START.cmd', 'x:stream']:
        bad = package(name)
        rejected(bad, hashlib.sha256(bad).hexdigest(), *args)
    rejected(blob, h, *args, verify_only=True)
    assert not list(root.iterdir())
    start = unpack(blob, h, *args)
    assert (start.parent / 'tools/check.py').read_text() == 'pass'
    stamp = start.stat().st_mtime_ns
    assert unpack(blob, h, *args, verify_only=True) == start
    assert unpack(blob, h, *args) == start
    assert start.stat().st_mtime_ns == stamp
    start.write_text('echo no')
    rejected(blob, h, *args, verify_only=True)
    rejected(blob, h, *args)
    assert start.read_text() == 'echo no'
    start.write_text('keep')
    rejected(blob, h, *args)
    assert start.read_text() == 'keep'
    try:
        (root / 'link').symlink_to(start.parent, target_is_directory=True)
    except OSError:
        pass
    else:
        rejected(blob, h, root, ['link'], 'V0.123')
        assert not (start.parent / 'V0.123').exists()
    for issue in ('missing', 'extra', 'link', 'hardlink'):
        location = (root, [issue+'-dir'], 'V0.123')
        folder = unpack(blob, h, *location).parent
        check = folder / 'tools/check.py'
        if issue == 'extra':
            (folder / 'foreign').write_text('other')
        else:
            moved = check.rename(root / issue)
            if issue != 'missing':
                try:
                    if issue == 'link':
                        check.symlink_to(moved)
                    else:
                        import os
                        os.link(moved, check)
                except OSError:
                    continue
        rejected(blob, h, *location, verify_only=True)
        rejected(blob, h, *location)
        if issue == 'missing':
            assert not check.exists()
print('PASS offline delivery')
