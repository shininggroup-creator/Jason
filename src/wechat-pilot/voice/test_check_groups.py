"""Synthetic selection checks, including the Windows entry point's CLI."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import check_groups as checker
import voice_plan

HEADER = 'conv_id,msg_id,chat_type,audio_file,approved\n'


class CheckGroups(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve() / 'synthetic-private [copy] & source'
        self.base.mkdir()
        self.picklist = self.base/'selection.csv'
        self.jobs = self.base/'group-jobs.csv'
        self.picklist.write_text('conv_id\nTango\nOrbit\nAlpha\nBravo\n',encoding='utf-8-sig')
        self.jobs.write_text(HEADER+
            'Alpha,M1,group,one.wav,yes\nAlpha,M2,group,absent.wav,yes\n'
            'Orbit,M3,group,private-name.wav,no\nOrbit,M4,group,invalid.wav,yes\n'
            'Bravo,M5,group,copy.wav,yes\nHidden,M6,group,ignore.wav,yes\n',encoding='utf-8')
        with wave.open(str(self.base/'one.wav'),'wb') as f:
            f.setparams((1,2,8000,0,'NONE',''))
            f.writeframes(b'\0\0'*1600)
        (self.base/'copy.wav').write_bytes((self.base/'one.wav').read_bytes())
        (self.base/'invalid.wav').write_bytes(b'invalid')
        self.args=['--groups',str(self.picklist),'--manifest',str(self.jobs),'--root',str(self.base)]

    def call(self,*args):
        result=subprocess.run([sys.executable,'-IBS',str(Path(checker.__file__).resolve()),*args],
                              cwd=self.base,capture_output=True,timeout=15,
                              env={k:os.environ[k] for k in ('SystemRoot','WINDIR') if k in os.environ})
        self.assertFalse(result.stderr)
        body=result.stdout.decode('utf-8')
        for marker in ('Tango','Alpha','Orbit','Bravo','Hidden','M1','synthetic-private',
                       'ignore.wav','invalid.wav','absent.wav','private-name','Traceback'):
            self.assertNotIn(marker,body)
        return result.returncode,body

    def test_counts_and_redacted_report(self):
        def scan():
            return {p.name:(p.stat().st_size,p.stat().st_mtime_ns) for p in self.base.iterdir()}
        before=scan()
        code,output=self.call(*self.args)
        self.assertEqual(code,3)
        for msg in ['名单第 1 项 · 未找到','名单第 2 项 · 暂无可用','名单第 3 项 · 部分可用',
                    '名单第 4 项 · 全部可用','未获授权 1','找不到文件 1','音频格式待核 1']:
            self.assertIn(msg,output)
        rc,body=self.call('--receipt',*self.args)
        result=json.loads(body)
        self.assertEqual((rc,result['state']),(3,'review'))
        self.assertEqual(result['counts'],dict(groups=4,allReady=1,partial=1,unavailable=1,missing=1,
             rows=5,ready=2,skipped=3,uniqueAudio=1))
        self.assertEqual(set(result),{'schema','version','state','exitCode','counts'})
        self.assertEqual(scan(),before)

    def test_success_and_no_ledger_or_network(self):
        self.picklist.write_text('conv_id\nBravo\n',encoding='utf-8')
        with patch('socket.socket',side_effect=AssertionError),patch('sqlite3.connect',side_effect=AssertionError), \
             patch.object(voice_plan,'_read_audio',wraps=voice_plan._read_audio) as read, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(checker.main([*self.args,'--receipt']),0)
        self.assertEqual([x.args[0].name for x in read.call_args_list],['copy.wav'])
        self.assertEqual(json.loads(out.getvalue())['counts']['allReady'],1)

    def test_changed_group_or_manifest_disallows_partial_output(self):
        for path in (self.picklist,self.jobs):
            def mutate(*args,**kwargs):
                report=original(*args,**kwargs)
                path.write_bytes(path.read_bytes().replace(b'Alpha',b'Omega'))
                return report
            original=voice_plan.group_report
            with self.subTest(path=path.name),patch.object(voice_plan,'group_report',side_effect=mutate), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(checker.main([*self.args,'--receipt']),1)
            report=json.loads(output.getvalue())
            self.assertEqual(report['reason'],'changed')
            self.assertNotIn('counts',report)

    def test_swapped_list_at_scan_start_opens_no_audio(self):
        original=voice_plan.group_report
        def swap(*args,**kwargs):
            self.picklist.write_text('conv_id\nHidden\n',encoding='utf-8')
            return original(*args,**kwargs)
        with patch.object(voice_plan,'group_report',side_effect=swap), \
             patch.object(voice_plan,'_read_audio',wraps=voice_plan._read_audio) as read, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(checker.main([*self.args,'--receipt']),1)
            read.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())['reason'],'changed')

    def test_revoke_while_scanning_stops_before_next_file(self):
        original=voice_plan._read_audio
        for target in (self.picklist,self.jobs):
            self.picklist.write_text('conv_id\nAlpha\nBravo\n',encoding='utf-8')
            self.jobs.write_text(HEADER+'Alpha,M1,group,one.wav,yes\nBravo,M5,group,copy.wav,yes\n',encoding='utf-8')
            def first(path):
                target.write_text('conv_id\nAlpha\n' if target==self.picklist else HEADER,encoding='utf-8')
                return original(path)
            with self.subTest(target=target.name),patch.object(voice_plan,'_read_audio',side_effect=first) as read, \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(checker.main([*self.args,'--receipt']),1)
                self.assertEqual([x.args[0].name for x in read.call_args_list],['one.wav'])
                self.assertEqual(json.loads(output.getvalue())['reason'],'changed')

    def test_bad_inputs_never_activate_paid_modes(self):
        for args in (self.args+['--groups',str(self.picklist)],self.args+['--send-approved-audio'],
                     self.args+['--mode','trial'],['--pick','--receipt'],self.args[:-1]+['.'],
                     self.args+['--receipt','--receipt']):
            code,output=self.call(*args)
            self.assertEqual(code,1)
        self.jobs.write_text(HEADER+'Bravo,M5,private,copy.wav,yes',encoding='utf-8')
        code,body=self.call(*self.args,'--receipt')
        self.assertEqual((code,json.loads(body)['reason']),(1,'mixed'))
        for content in ('conv_id\n','conv_id\nOrbit\nOrbit\n'):
            self.picklist.write_text(content,encoding='utf-8')
            self.assertEqual(self.call(*self.args)[0],1)

    def test_windows_launcher_only_runs_picker(self):
        raw=Path(checker.__file__).with_name('Check-Groups.cmd').read_bytes()
        text=raw.decode('ascii').lower()
        self.assertIn('setlocal disabledelayedexpansion',text)
        self.assertIn('cd /d "%systemroot%\\system32"',text)
        self.assertIn('if not exist "%root%voice_plan.py"',text)
        self.assertIn('"%pyexe%" -i -b -s "%root%check_groups.py" --pick',text)
        for token in ['voice_run','--mode','%*','pip install','curl','powershell','http:','https:']:
            self.assertNotIn(token,text)

    def test_bad_selections_rejected_before_any_read(self):
        for file in (self.jobs,self.base/'private.wav'):
            with patch.object(checker,'snapshot') as read,contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(checker.main(['--groups',str(file),*self.args[2:],'--receipt']),1)
                self.assertEqual(json.loads(output.getvalue())['reason'],'arguments')
                read.assert_not_called()

    def test_folder_and_links_are_checked(self):
        self.assertEqual(self.call(*self.args[:-1],str(self.picklist))[0],1)
        self.assertEqual(self.call(*self.args[:-1],str(self.base/'unavailable'))[0],1)
        try:
            (self.base/'redirect.csv').symlink_to(self.picklist)
        except (OSError,NotImplementedError):
            return
        self.assertEqual(self.call('--groups',str(self.base/'redirect.csv'),*self.args[2:])[0],1)

    def test_cancel_and_backend_exception_are_generic(self):
        with patch.object(checker,'pick',return_value=None),patch.object(voice_plan,'group_report') as fn, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(checker.main(['--pick']),2)
            fn.assert_not_called()
        with patch.object(voice_plan,'group_report',side_effect=ValueError('private-name')), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(checker.main(self.args),1)
        self.assertNotIn('private-name',out.getvalue())

    def test_chooser_order_and_cancel(self):
        from unittest.mock import Mock
        gui=Mock()
        gui.filedialog.askopenfilename.side_effect=[str(self.picklist),str(self.jobs)]
        gui.filedialog.askdirectory.return_value=str(self.base)
        with patch.dict(sys.modules,{'tkinter':gui}):
            self.assertEqual(checker.pick(),(self.base,self.jobs,self.picklist))
        gui.Tk.return_value.destroy.assert_called_once()
        gui.reset_mock()
        gui.filedialog.askopenfilename.side_effect=[str(self.picklist),'']
        with patch.dict(sys.modules,{'tkinter':gui}):
            self.assertIsNone(checker.pick())
        gui.filedialog.askdirectory.assert_not_called()
        gui.Tk.return_value.destroy.assert_called_once()

if __name__=='__main__':
    unittest.main()
