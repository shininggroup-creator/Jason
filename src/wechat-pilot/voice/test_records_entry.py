"""Synthetic guard checks. The mock engine never reads a CSV."""
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import check_records as app
import copy_integrity as guard


class Entry(unittest.TestCase):
    def setUp(self):
        owner = tempfile.TemporaryDirectory()
        self.addCleanup(owner.cleanup)
        self.folder = Path(owner.name).resolve()
        self.files = [self.folder / name for name in guard.TABLES.values()]
        for file in self.files:
            file.write_bytes(b'synthetic')

    def failure(self, query, reason):
        with (patch.object(app, 'read_queries', side_effect=query) as launch,
              patch('sys.stdout', new_callable=io.StringIO) as out):
            self.assertEqual(app.main(['--folder', str(self.folder), '--receipt']), 1)
        result = json.loads(out.getvalue())
        self.assertEqual(result['reason'], reason)
        self.assertNotIn('rows', result)
        self.assertNotIn('synthetic', out.getvalue())
        self.assertNotIn(self.folder.name, out.getvalue())
        return result, launch

    def test_replaced_while_querying(self):
        def race(folder, *, diagnose):
            self.assertTrue(diagnose)
            self.files[2].rename(folder / 'previous')
            self.files[2].write_bytes(b'synthetic')
            return {}
        self.failure(race, 'changed')[1].assert_called_once()

    def test_single_pass_file_errors_before_node(self):
        self.files[0].rename(self.folder / 'moved')
        self.files[1].write_bytes(b'')
        result, launch = self.failure(AssertionError, 'missing')
        launch.assert_not_called()
        self.assertEqual(result['issues'], [{'table':'monthly','code':'missing'},
                                            {'table':'people','code':'empty'}])

    def test_linked_file_stops_before_node(self):
        self.files[3].rename(self.folder / 'former')
        try:
            self.files[3].hardlink_to(self.files[1])
        except OSError:
            self.skipTest('Hard links unavailable')
        self.failure(AssertionError, 'layout')[1].assert_not_called()

    def test_offline_or_recall_flag_on_parent_or_file_stops_before_node(self):
        lstat = Path.lstat
        for target in (self.folder.parent, self.folder, self.files[3]):
            for flag in (0x1000, 0x40000, 0x400000):
                def attributes(path):
                    st = lstat(path)
                    if path != target:
                        return st
                    return SimpleNamespace(st_mode=st.st_mode, st_dev=st.st_dev, st_ino=st.st_ino,
                        st_nlink=st.st_nlink, st_size=st.st_size, st_file_attributes=flag,
                        st_mtime_ns=st.st_mtime_ns, st_ctime_ns=st.st_ctime_ns)
                with patch.object(Path, 'lstat', attributes):
                    self.failure(AssertionError, 'layout')[1].assert_not_called()

    def test_unknown_diagnostic_does_not_echo_input(self):
        for item in ({'table':'synthetic', 'code':'missing'}, {'table':'证据', 'code':'synthetic'}):
            self.failure(lambda *a, **kw: dict(schema='WX-LOCAL-001/1', version='0.374', exitCode=1,
                                               phase='files', diagnostics=[item]), 'receipt')
        self.failure(OSError('synthetic'), 'failure')

    def test_portable_root_launcher(self):
        data = (Path(app.__file__).resolve().parents[1] / 'Check-Records.cmd').read_bytes()
        self.assertNotIn(b'\n', data.replace(b'\r\n', b''))
        cmd = data.decode('ascii')
        self.assertIn(r'-I -B -S "%ROOT%voice\check_records.py" --pick', cmd)
        self.assertIn(r'cd /d "%SystemRoot%\System32"', cmd)
        self.assertIn('DisableDelayedExpansion', cmd)
        self.assertIn('exit /b %RESULT%', cmd)
        self.assertNotIn('%*', cmd)
        self.assertNotIn('pip ', cmd)
        self.assertNotIn('voice_run', cmd)
