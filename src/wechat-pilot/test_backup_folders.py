"""Metadata aggregation without opening data files. No Windows runtime claim."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
import runpy
from types import SimpleNamespace

root = Path(__file__).parent
module = runpy.run_path(str(root / 'tools/check_backup.py'))
summary, relation = module['summary'], module['relation']
assert module['linked'](SimpleNamespace(st_mode=0, st_file_attributes=1024))
assert not module['accessible_folder'](Path.cwd().parent / '..' / 'example')
with TemporaryDirectory() as temp:
    base = Path(temp)
    a, b = base/'xwechat_files', base/'private-folder'
    a.mkdir()
    b.mkdir()
    (a/'nested').mkdir()
    (a/'nested'/'private-name.db').write_bytes(b'example')
    (a/'file').write_bytes(b'12')
    assert '目录相同' in relation(a, a)
    assert '包含关系' in relation(base, a)
    assert '包含关系' in relation(a, base)
    assert '路径分开' in relation(a, b)
    with patch('builtins.open', side_effect=AssertionError), patch('io.open', side_effect=AssertionError):
        output = summary(a)
        assert '文件 2 个' in output and '9 字节' in output and '部分统计' not in output, output
        assert all(x not in output for x in [str(a), 'private-name', 'example'])
        assert '部分统计' in summary(a, limit=1)
        assert '文件 0 个' in summary(b)
        with patch('os.scandir',side_effect=PermissionError('private-folder')):
            result = summary(b)
            assert '部分统计' in result and 'private-folder' not in result
    if os.name != 'nt':
        (b/'cycle').symlink_to(base,target_is_directory=True)
        (b/'link').symlink_to(a/'file')
        out = summary(b)
        assert '部分统计' in out and '文件 0 个' in out
        assert not module['accessible_folder'](b/'cycle'/a.name)
cmd=(root/'Check-Backup.cmd').read_text()
assert ' -I -B -S ' in cmd and 'tools\\check_backup.py' in cmd and 'serve.py' not in cmd
print('PASS metadata, directory overlap, empty, limits, links, redacted failures')
