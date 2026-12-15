"""End-to-end copy checks with synthetic four-table batches. No service calls."""
from pathlib import Path
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import check_copy as checker
from voice_merge import merge


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old = self.root / '原表 [unchanged]'
        self.new = self.root / '新表 & (copy)'
        self.old.mkdir()
        self.new.mkdir()
        for name, body in (
            ('monthly', '月份,数量\n2024-02,6'),
            ('relations-v2', 'conv_id,person_id,称呼\nC1,P1,同名甲\nC2,P2,同名甲'),
            ('群分类清单', 'conv_id,群名\nG1,合成群')
        ):
            f = self.old / f'老C-{name}.csv'
            f.write_text(body, encoding='utf-8-sig')
            shutil.copyfile(f, self.new / f.name)
        evidence = self.old / '老C-evidence.csv'
        evidence.write_text(
            'conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n'
            'C1,P1,2024-02-01,1,private,单号 S1 报价多少？运费多少？,M1\n'
            'C1,P1,2024-02-02,0,private,单号 S1 报价 AUD 20,M2\n'
            'C2,P2,2024-02-03,0,private,单号 S1 运费 AUD 60,M3\n'
            'G1,,2024-02-04,1,group,群样例,M4\n'
            'C2,P2,2024-02-05,1,private,[语音],M5\n'
            'G1,,2024-02-06,1,group,[语音消息],M6\n', encoding='utf-8-sig')
        table = self.root / 'recordings.csv'
        table.write_text('conv_id,msg_id,transcript\nC2,M5,蓝盒样件\n', encoding='utf-8')
        self.copy = self.new / evidence.name
        merge(evidence, table, self.copy)
        self.options = ['--original', str(self.old), '--copy', str(self.new)]

    def run_command(self, *args):
        p = subprocess.run([sys.executable, '-IBS', str(Path(checker.__file__).resolve()), *args],
                           cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=45, env={**os.environ, 'NODE_OPTIONS':'--synthetic-invalid-option'})
        self.assertEqual(p.stderr, b'')
        output = p.stdout.decode('utf-8')
        for secret in ['同名甲','合成群','报价','2024','蓝盒','AUD','P1','G1','原表 [unchanged]',
                       'synthetic-invalid-option',str(self.root),'Traceback','C1','M5']:
            self.assertNotIn(secret, output)
        return p.returncode, output

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_verified_voice_copy_full_flow_and_no_writes(self):
        def manifest():
            return {p:(p.stat().st_mtime_ns, p.stat().st_size) for p in self.root.rglob('*')}
        before = manifest()
        code, out = self.run_command(*self.options, '--receipt')
        doc = json.loads(out)
        self.assertEqual(code, 0, doc)
        self.assertEqual(doc['counts'], {'rows':6, 'voice_rows':2, 'matched_rows':1})
        self.assertEqual(doc['queries'], ['已核对']*5)
        self.assertEqual(doc['route'], 'linked')
        self.assertEqual(doc['passed'], 5)
        self.assertEqual(doc['windowsInterface'], '未验证')
        self.assertEqual(doc['iphoneRoundTrip'], '未验证')
        code, summary = self.run_command(*self.options)
        self.assertEqual(code, 0)
        for label in ['5/5','1 / 2','可查转写','核对原录音','同一私聊']:
            self.assertIn(label, summary)
        self.assertEqual(manifest(), before)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_no_filled_voice_is_review_only(self):
        self.copy.write_bytes(self.copy.read_bytes().replace('蓝盒样件'.encode(), b''))
        code, out = self.run_command(*self.options,'--receipt')
        doc=json.loads(out)
        self.assertEqual((code,doc['passed'],doc['state']),(3,5,'review'))
        self.assertEqual(doc['counts']['matched_rows'],0)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_same_person_later_voice_requires_review_even_with_five_samples(self):
        # A later voice marker in the sampled thread can contain a reply.
        for path in (self.old/self.copy.name, self.copy):
            path.write_bytes(path.read_bytes().replace(b'C2,P2,2024-02-05', b'C1,P1,2024-02-05'))
        code, out = self.run_command(*self.options,'--receipt')
        doc=json.loads(out)
        self.assertEqual((code,doc['passed'],doc['route']), (3,5,'manual'))

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_coverage_gap_is_reported_even_when_other_samples_link(self):
        for path in (self.old/self.copy.name, self.copy):
            path.write_bytes(path.read_bytes().replace(b'C2,P2,2024-02-05', b'CX,PX,2024-02-05'))
        code, out = self.run_command(*self.options, '--receipt')
        doc=json.loads(out)
        self.assertEqual((doc['passed'],doc['route']), (5,'linked'))
        self.assertEqual((code,doc['state']), (3,'review'))
        self.assertEqual(doc['unlinkedRows'],1)
        text = checker.summarize(doc)
        self.assertIn('未关联 1 行',text)
        self.assertIn('授权',text)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_different_months_stay_pending(self):
        for folder in (self.old,self.new):
            path=folder/'老C-monthly.csv'
            path.write_bytes(path.read_bytes().replace(b'02,6',b'02,7'))
        code, out = self.run_command(*self.options,'--receipt')
        doc=json.loads(out)
        self.assertEqual((code,doc['differentMonths'],doc['passed']),(3,1,5))

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_late_change_discards_query_result(self):
        original=checker.read_queries
        def change(path):
            report=original(path)
            with self.copy.open('ab') as f:
                f.write(b' ')
            return report
        with patch.object(checker,'read_queries',side_effect=change), patch('sys.stdout',new_callable=io.StringIO) as out:
            self.assertEqual(checker.main(self.options+['--receipt']),1)
            doc=json.loads(out.getvalue())
            self.assertEqual(doc['reason'],'changed')
            self.assertNotIn('counts',doc)
            self.assertNotIn('passed',doc)

    def test_mismatch_never_returns_partial_results(self):
        self.copy.write_bytes(self.copy.read_bytes().replace(b'AUD 20', b'AUD 72'))
        code, out = self.run_command(*self.options, '--receipt')
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['reason'],'original')
        self.assertNotIn('counts',out)
        self.assertNotIn('passed',out)

    def test_reject_implicit_or_repeated_paths(self):
        for args in ([], ['--original',str(self.old)], [*self.options,'--copy',str(self.old)],
                     [*self.options,'--copy='+str(self.old)], [*self.options,'--pick'],
                     ['--original','.', '--copy',str(self.new)], ['--unknown-secret-argument']):
            code, out = self.run_command(*args,'--receipt')
            self.assertEqual(code,1)
            self.assertNotIn('secret-argument',out)
            self.assertEqual(json.loads(out)['reason'],'arguments')

    def test_non_chinese_output_environment(self):
        p=subprocess.run([sys.executable,'-X','utf8=0','-IBS',str(Path(checker.__file__).resolve()),'--invalid'],
                         stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={**os.environ,'LC_ALL':'C'})
        self.assertEqual(p.returncode,1)
        self.assertFalse(p.stderr)
        self.assertIn('请双击', p.stdout.decode('utf-8'))

    def test_picker_prompt_order_and_second_cancel(self):
        for paths in [(str(self.old),str(self.new)),(str(self.old),'')]:
            app=Mock()
            choose=Mock(side_effect=paths)
            tk=SimpleNamespace(Tk=lambda:app, filedialog=SimpleNamespace(askdirectory=choose))
            with patch.dict(sys.modules,{'tkinter':tk}):
                self.assertEqual(checker.pick(), (self.old,self.new) if paths[1] else None)
                calls=[c.kwargs for c in choose.call_args_list]
                self.assertTrue(all(c['mustexist'] for c in calls))
                self.assertIn('可信电脑',calls[0]['title'])
                self.assertIn('原始',calls[0]['title'])
                self.assertIn('副本',calls[1]['title'])
                app.destroy.assert_called_once()

    def test_picker_cancel_never_calls_reader(self):
        with patch.object(checker,'pick',return_value=None), patch.object(checker,'checked_copy') as read, \
             patch('sys.stdout',new_callable=io.StringIO) as log:
            self.assertEqual(checker.main(['--pick']),2)
            self.assertIn('取消',log.getvalue())
            read.assert_not_called()

    def test_machine_receipt_never_shows_the_folder_dialog(self):
        with patch.object(checker,'pick',return_value=None) as picker, \
             patch('sys.stdout',new_callable=io.StringIO) as log:
            self.assertEqual(checker.main(['--pick','--receipt']),1)
            picker.assert_not_called()
            self.assertEqual(json.loads(log.getvalue())['reason'],'arguments')

    def test_missing_engine_cannot_be_mistaken_for_a_pass(self):
        with patch.object(checker.shutil,'which',return_value=None), \
             patch('sys.stdout',new_callable=io.StringIO) as log:
            self.assertEqual(checker.main(self.options+['--receipt']),1)
            doc=json.loads(log.getvalue())
            self.assertEqual(doc['reason'],'runtime')
            self.assertNotIn('counts',doc)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_invalid_counts_and_labels_held_manual_review_separate(self):
        result=checker.read_queries(self.new)
        counts={'rows':6, 'voice_rows':2, 'matched_rows':1}
        for section,key,value in [('coverage','voiceMarkers',1),('coverage','voiceTranscripts',True),
                                  ('coverage','voiceTranscripts',2),('rows','evidence',5),
                                  ('source','route','untrusted text'),('source','sameProfile',False),
                                  ('months','different',-1)]:
            changed=copy.deepcopy(result)
            changed[section][key]=value
            with self.assertRaises(checker.CheckFault):
                checker.combine(counts,changed)
        for key,value in [('passed',4),('passed',5.0),('version','0.362'),('phase','failed')]:
            with self.assertRaises(checker.CheckFault):
                checker.combine(counts,dict(result,**{key:value}))
        result['queries'][0]['state']='untrusted text'
        with self.assertRaises(checker.CheckFault):
            checker.combine(counts,result)
        result['queries'][0]['state']='已核对'
        result['source'].update(route='manual',manual=True)
        doc=checker.combine(counts,result)
        self.assertEqual((doc['passed'],doc['state'],doc['exitCode']), (5,'review',3))

    def test_windows_launcher_does_not_forward_arguments(self):
        body=Path(checker.__file__).with_name('Check-Copy.cmd').read_text(encoding='ascii')
        self.assertIn('-I -B -S',body)
        self.assertIn('--pick',body)
        for text in ('%*','%1','--send','powershell','-ExecutionPolicy','python -m pip'):
            self.assertNotIn(text,body)


if __name__=='__main__':
    unittest.main()
