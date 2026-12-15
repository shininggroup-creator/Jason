"""Synthetic Windows volume layouts and read-only metadata request contract."""
from pathlib import Path, PureWindowsPath
import ctypes
import runpy
import struct
from types import SimpleNamespace
from unittest.mock import Mock, patch

mod = runpy.run_path(str(Path(__file__).parent/'tools/check_backup.py'))
parse, note, lookup = (mod[name] for name in ('parse_extents', 'storage_note', 'disk_numbers'))


def volume(*numbers):
    return struct.pack('<I4x', len(numbers)) + b''.join(
        struct.pack('<I4xqq', n, i * 4096, 4096) for i, n in enumerate(numbers))


assert parse(volume(0, 2, 0)) == {0, 2}
for bad in [b'', volume(), volume(0)[:-1], volume(1)+b'x', volume(0xffffffff), volume(*range(257))]:
    assert parse(bad) is None
a, b = PureWindowsPath('C:/private'), PureWindowsPath('E:/copy')
assert '同一盘符' in note(a, PureWindowsPath('c:/copy'), lambda _: 1/0)
assert '共用 Windows 磁盘编号 0' in note(a, b, lambda x: {0, 4} if x == 'C:' else {0, 2})
assert '未重合' in note(a, b, lambda x: {0} if x == 'C:' else {1})
for failed in (lambda x: None, Mock(side_effect=PermissionError('private'))):
    assert '未知' in note(a, b, failed)
kernel = SimpleNamespace(CreateFileW=Mock(return_value=123), DeviceIoControl=Mock(), CloseHandle=Mock())


def query(handle, code, src, size, out, length, used, extra):
    assert handle == 123 and code == 0x560000 and src is None and size == 0
    payload = volume(1, 3)
    ctypes.memmove(out, payload, len(payload))
    used._obj.value = len(payload)
    return True


kernel.DeviceIoControl.side_effect = query
with patch('sys.platform', 'win32'), patch.object(ctypes, 'WinDLL', return_value=kernel, create=True):
    for wrong in ['C:/', '1:', '', '::', 'Z:/private', 'Ｅ:']:
        assert lookup(wrong) is None
    kernel.CreateFileW.assert_not_called()
    assert lookup('E:') == {1, 3}
    kernel.CreateFileW.assert_called_once_with(r'\\.\E:', 0, 3, None, 3, 0, None)
    kernel.CloseHandle.assert_called_once_with(123)
    kernel.DeviceIoControl.side_effect = OSError()
    assert '未知' in note(a, b, lookup)
    assert kernel.CloseHandle.call_count == 2
    kernel.CreateFileW.return_value = ctypes.c_void_p(-1).value
    assert lookup('C:') is None and kernel.CloseHandle.call_count == 2
print('PASS volume metadata contract, repeated disk, shared extents, denied or malformed results')
