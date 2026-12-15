"""CLI integration checks using only synthetic, explicitly selected CSV folders."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).with_name('check_records.py').resolve()
NODE = shutil.which('node.exe' if os.name == 'nt' else 'node')
NEEDS_NODE = unittest.skipUnless(NODE, 'Existing Node.js required')
MONTHLY = '老C-monthly.csv'
PEOPLE = '老C-relations-v2.csv'
GROUPS = '老C-群分类清单.csv'
EVIDENCE = '老C-evidence.csv'
HEADER = 'conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n'
RECORDS = (
    'C1,P1,2024-02-01,1,private,单号 S1 报价多少？运费多少？,M1\n'
    'C1,P1,2024-02-02,0,private,单号 S1 报价 AUD 20,M2\n'
    'C2,P2,2024-02-03,0,private,单号 S1 运费 AUD 60,M3\n'
    'G1,,2024-02-04,1,group,群样例,M4\n'
    'C2,P2,2024-02-05,1,private,[语音],M5\n'
    'G1,,2024-02-06,1,group,[语音消息],M6\n'
)
RESULT_FIELDS = ('rows', 'queries', 'passed', 'route', 'columnIssues', 'unlinkedRows',
                 'privateUnlinked', 'groupUnlinked', 'unclassified', 'missingDateOrSide',
                 'differentMonths')
PRIVATE_CODES = {'personHeaders', 'badEntry', 'missing', 'conflict', 'repeated'}
GROUP_CODES = {'groupHeaders', 'groupBad', 'groupMissing', 'groupAmbiguous', 'groupConflict'}


class RecordChecks(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name).resolve()
        self.folder = self.base / '合成私有批次 [a] & (one)'
        self.write_batch(self.folder)

    def write_batch(self, folder, extra=''):
        folder.mkdir()
        (folder / MONTHLY).write_text('月份,数量\n2024-02,' + str(6 + extra.count('\n')),
                                      encoding='utf-8-sig')
        (folder / PEOPLE).write_text('conv_id,person_id,称呼\nC1,P1,同名合成甲\nC2,P2,同名合成甲',
                                     encoding='utf-8-sig')
        (folder / GROUPS).write_text('conv_id,群名\nG1,合成青山群', encoding='utf-8')
        (folder / EVIDENCE).write_text(HEADER + RECORDS + extra, encoding='utf-8-sig')

    def snapshot(self):
        return {p.relative_to(self.base): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.base.rglob('*')}

    def assert_redacted(self, text):
        for value in (str(self.base), self.base.name, '合成私有批次', '切换批次', '同名合成甲',
                      '合成青山群', '群样例', '报价', '运费', 'AUD', '2024-02', 'C1', 'P1',
                      'G1', 'M5', 'SyntheticField', 'synthetic-option', 'Traceback',
                      'Fixture', '合成记录', '只在本机查看', '合成重名', '合成分类'):
            self.assertNotIn(value, text)
        self.assertNotRegex(text, r'第\s*\d+\s*行|行号\s*[：:·]?\s*\d+')
        self.assertNotRegex(text, r'(?i)"(?:lines?|lineNumbers?|rowNumbers?|examples?|samples?|sourceLines?)"\s*:')

    def command(self, *args):
        env = {k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'PATH') if k in os.environ}
        env.update(HOME=str(self.base), USERPROFILE=str(self.base), NODE_OPTIONS='--synthetic-option')
        result = subprocess.run([sys.executable, '-IBS', str(SCRIPT), *args], cwd=self.base,
                                env=env, capture_output=True, timeout=45)
        self.assertEqual(result.stderr, b'')
        text = result.stdout.decode('utf-8')
        self.assert_redacted(text)
        return result.returncode, text

    def receipt(self, *args, expected):
        code, text = self.command(*args)
        doc = json.loads(text)
        self.assert_redacted(json.dumps(doc, ensure_ascii=False))
        self.assertEqual((code, doc['exitCode']), (expected, expected), doc)
        self.assertEqual(doc['schema'], 'WX-RECORD-CHECK/1')
        self.assertEqual(doc['version'], '0.381')
        self.assertEqual(doc['state'], {0: 'checked', 3: 'review', 1: 'stopped'}[expected])
        if expected == 1:
            self.assertTrue(set(doc).isdisjoint((*RESULT_FIELDS, 'linkIssues', 'searchableRows', 'coverage')))
            self.assertIn(doc['reason'], ('arguments', 'layout', 'missing', 'empty', 'header',
                                          'encoding', 'rows', 'file', 'access', 'link'))
            for issue in doc['issues']:
                self.assertEqual(set(issue), {'table', 'code'})
                self.assertIn(issue['table'], ('monthly', 'people', 'groups', 'evidence', 'folder'))
                self.assertRegex(issue['code'], r'^[a-zA-Z][a-zA-Z0-9_]*$')
        else:
            self.assertNotIn('reason', doc)
            self.assertEqual(len(doc['queries']), 5)
            self.assertEqual(doc['queries'].count('已核对'), doc['passed'])
            for field in RESULT_FIELDS[4:]:
                self.assertIs(type(doc[field]), int)
                self.assertGreaterEqual(doc[field], 0)
            self.assertEqual(doc['unlinkedRows'],
                             doc['privateUnlinked'] + doc['groupUnlinked'] + doc['unclassified'])
            self.assert_link_issues(doc)
        return doc

    def assert_link_issues(self, doc):
        issues = doc['linkIssues']
        self.assertIs(type(issues), list)
        by_code = {}
        for issue in issues:
            # The local viewer may hold physical lines, titles and actions.
            # A portable receipt must contain none of those details.
            self.assertEqual(set(issue), {'code', 'count'})
            code, count = issue['code'], issue['count']
            self.assertIn(code, PRIVATE_CODES | GROUP_CODES | {'unknown'})
            self.assertNotIn(code, by_code)
            self.assertIs(type(count), int)
            self.assertGreater(count, 0)
            by_code[code] = count
        self.assertEqual(list(by_code.values()), sorted(by_code.values(), reverse=True))
        self.assertEqual(sum(by_code.values()), doc['unlinkedRows'])
        for field, codes in (('privateUnlinked', PRIVATE_CODES), ('groupUnlinked', GROUP_CODES),
                             ('unclassified', {'unknown'})):
            self.assertEqual(sum(by_code.get(code, 0) for code in codes), doc[field])

    @NEEDS_NODE
    def test_original_without_voice_column_checked_read_only_in_either_order(self):
        before = self.snapshot()
        args = ['--folder', str(self.folder)]
        doc = self.receipt(*args, '--receipt', expected=0)
        self.assertEqual(self.receipt('--receipt', *args, expected=0), doc)
        self.assertEqual(doc['rows'], dict(monthly=1, people=2, groups=1, evidence=6))
        self.assertEqual(doc['queries'], ['已核对'] * 5)
        self.assertEqual((doc['passed'], doc['route']), (5, 'linked'))
        self.assertEqual(doc['linkIssues'], [])
        self.assertEqual(doc['coverage'], dict(privateRows=4, privateMatched=4, groupRows=2,
                                               groupMatched=2, unclassified=0, full=4, text=0,
                                               summary=0, media=2, filteredOrBlank=0))
        self.assertTrue(all(doc[k] == 0 for k in RESULT_FIELDS[4:]))
        code, summary = self.command(*args)
        self.assertEqual(code, 0)
        self.assertIn('5/5', summary)
        self.assertIn('未识别到可用的语音转写列', summary)
        self.assertNotIn('可查转写 0 行', summary)
        for stage in ('月报', '跟进', '找人', '来源回查', '群分类'):
            self.assertIn(stage, summary)
        self.assertEqual(self.snapshot(), before)

    @NEEDS_NODE
    def test_voice_column_empty_and_partially_merged_are_distinct_from_absent(self):
        args = ['--folder', str(self.folder)]
        for transcript, count in (('', 0), ('只在本机查看', 1)):
            with self.subTest(count=count):
                rows = [HEADER.strip() + ',voice_transcript']
                for row in RECORDS.splitlines():
                    # A value outside a voice marker, or an unsafe value, does not count.
                    value = ''
                    if transcript:
                        value = {'M5': transcript, 'M6': '=Fixture'}.get(row.rsplit(',', 1)[1], '合成记录')
                    rows.append(row + ',' + value)
                (self.folder / EVIDENCE).write_text('\n'.join(rows), encoding='utf-8-sig')
                before = self.snapshot()
                doc = self.receipt(*args, '--receipt', expected=0)
                self.assertEqual(doc['coverage'], dict(privateRows=4, privateMatched=4, groupRows=2,
                                                       groupMatched=2, unclassified=0, full=4, text=0,
                                                       summary=0, media=2, filteredOrBlank=0,
                                                       voiceMarkers=2, voiceTranscripts=count))
                self.assertEqual(doc['searchableRows'], 4)
                code, text = self.command(*args)
                self.assertEqual(code, 0)
                for value in ('媒体占位 2 行', '含语音占位', '语音占位 2 行', f'可查转写 {count} 行',
                              '不能证明转写准确'):
                    self.assertIn(value, text)
                self.assertNotIn('未识别到可用的语音转写列', text)
                self.assertEqual(self.snapshot(), before)

    @NEEDS_NODE
    def test_corrupt_coverage_stops_without_releasing_any_partial_counts(self):
        import check_records as checker
        raw = checker.read_queries(self.folder, diagnose=True)
        raw['coverage'].update(voiceMarkers=1, voiceTranscripts=2, SyntheticField='只在本机查看')
        for options in (['--receipt'], []):
            with (self.subTest(options=options), patch.object(checker, 'read_queries', return_value=raw),
                  patch('sys.stdout', new_callable=io.StringIO) as log):
                self.assertEqual(checker.main(['--folder', str(self.folder), *options]), 1)
                output = log.getvalue()
                self.assert_redacted(output)
                self.assertNotIn('可查转写', output)
                if options:
                    doc = json.loads(output)
                    self.assertEqual(doc['reason'], 'receipt')
                    self.assertTrue(set(doc).isdisjoint((*RESULT_FIELDS, 'linkIssues', 'coverage', 'searchableRows')))

    @NEEDS_NODE
    def test_folder_switch_five_samples_still_leave_three_kinds_of_gaps(self):
        other = self.base / '切换批次'
        self.write_batch(other,
                         'CX,PX,2024-02-07,1,private,合成记录,MX\n'
                         'CX,PX,2024-02-08,0,private,合成记录,MY\n'
                         'GX,,2024-02-09,1,group,群样例,MZ\n'
                         'UX,,2024-02-10,0,unknown,合成记录,MU\n'
                         'UY,,2024-02-11,1,unknown,合成记录,MV\n'
                         'UZ,,2024-02-12,0,unknown,合成记录,MW\n')
        before = self.snapshot()
        doc = self.receipt('--folder', str(other), '--receipt', expected=3)
        self.assertEqual((doc['passed'], doc['route'], doc['rows']['evidence']), (5, 'linked', 12))
        self.assertEqual((doc['privateUnlinked'], doc['groupUnlinked'], doc['unclassified']),
                         (2, 1, 3))
        self.assertEqual((doc['unlinkedRows'], doc['differentMonths']), (6, 0))
        self.assertEqual(doc['coverage'], dict(privateRows=6, privateMatched=4, groupRows=3,
                                               groupMatched=2, unclassified=3, full=10, text=0,
                                               summary=0, media=2, filteredOrBlank=0))
        self.assertEqual(doc['linkIssues'], [
            {'code': 'unknown', 'count': 3}, {'code': 'missing', 'count': 2},
            {'code': 'groupMissing', 'count': 1}])
        code, summary = self.command('--folder', str(other))
        self.assertEqual(code, 3)
        for label in ('5/5', '私聊 6 行，已关联档案 4 行', '群聊 3 行，已关联分类 2 行', '未关联'):
            self.assertIn(label, summary)
        clean = self.receipt('--folder', str(self.folder), '--receipt', expected=0)
        self.assertEqual(clean['rows']['evidence'], 6)
        self.assertEqual(clean['linkIssues'], [])
        self.assertEqual(self.snapshot(), before)

    @NEEDS_NODE
    def test_unaligned_headers_count_evidence_rows_separately(self):
        (self.folder / PEOPLE).write_text(
            'SyntheticField,person_id,称呼\nC1,P1,合成重名\n', encoding='utf-8')
        (self.folder / GROUPS).write_text(
            'SyntheticField,群名\nG1,合成分类\n', encoding='utf-8')
        doc = self.receipt('--folder', str(self.folder), '--receipt', expected=3)
        self.assertGreater(doc['columnIssues'], 0)
        self.assertEqual(doc['linkIssues'], [
            {'code': 'personHeaders', 'count': 4}, {'code': 'groupHeaders', 'count': 2}])

    @NEEDS_NODE
    def test_each_unlinked_evidence_row_counts_once_without_exporting_local_examples(self):
        # Counts deliberately increase in file order. A duplicate catalogue
        # entry must not double the count of evidence rows that refer to it.
        cases = (
            ('badEntry', '', 'FixtureA', 'private'),
            ('missing', 'FixtureAbsent', 'FixtureB', 'private'),
            ('conflict', 'FixtureRoom', 'FixtureWrong', 'private'),
            ('repeated', 'FixtureRepeat', 'FixtureD', 'private'),
            ('groupBad', '', 'FixtureE', 'group'),
            ('groupMissing', 'FixtureMissing', 'FixtureF', 'group'),
            ('groupAmbiguous', 'FixtureAmbiguous', 'FixtureG', 'group'),
            ('groupConflict', 'FixtureGroup', 'FixtureWrong', 'group'),
            ('unknown', 'FixtureUnknown', 'FixtureI', 'unknown'),
        )
        folder = self.base / 'FixtureIssues'
        extra = ''.join(
            f'{room},{person},2024-02-07,1,{kind},只在本机查看,FixtureMsg{n}_{i}\n'
            for n, (_, room, person, kind) in enumerate(cases, 1) for i in range(n))
        self.write_batch(folder, extra)
        with (folder / PEOPLE).open('a', encoding='utf-8') as people:
            people.write('\nFixtureRoom,FixtureRight,合成重名\n'
                         'FixtureRepeat,FixtureD,合成重名\nFixtureRepeat,FixtureD,合成重名\n')
        (folder / GROUPS).write_text(
            'conv_id,person_id,群名\nG1,FixtureGood,合成青山群\n'
            'FixtureGroup,FixtureRight,合成分类\n'
            'FixtureAmbiguous,FixtureG,合成分类\nFixtureAmbiguous,FixtureG,合成分类\n',
            encoding='utf-8')
        (folder / EVIDENCE).write_text(
            HEADER + RECORDS.replace('G1,,', 'G1,FixtureGood,') + extra, encoding='utf-8-sig')
        before = self.snapshot()
        doc = self.receipt('--receipt', '--folder', str(folder), expected=3)
        self.assertEqual((doc['unlinkedRows'], doc['privateUnlinked'], doc['groupUnlinked'],
                          doc['unclassified']), (45, 10, 26, 9))
        self.assertEqual(doc['linkIssues'], [
            {'code': case[0], 'count': n} for n, case in reversed(list(enumerate(cases, 1)))])
        code, text = self.command('--folder', str(folder))
        self.assertEqual(code, 3)
        for label in ('未关联 45 行', '会话类型不明或冲突 9 行',
                      '群编号对应多份分类 7 行', '私聊对应多份档案 4 行'):
            self.assertIn(label, text)
        self.assertEqual(self.snapshot(), before)

    @NEEDS_NODE
    def test_direction_and_month_discrepancies_each_require_review(self):
        for name, extra, total, gaps, months in (
                ('side', 'C2,P2,2024-02-07,,private,合成记录,MX\n', 7, 1, 0),
                ('date', 'C2,P2,,1,private,合成记录,MY\n', 6, 1, 0),
                ('month', '', 7, 0, 1)):
            with self.subTest(case=name):
                folder = self.base / name
                self.write_batch(folder, extra)
                (folder / MONTHLY).write_text(f'月份,数量\n2024-02,{total}', encoding='utf-8')
                doc = self.receipt('--receipt', '--folder', str(folder), expected=3)
                self.assertEqual((doc['passed'], doc['unlinkedRows']), (5, 0))
                self.assertEqual((doc['missingDateOrSide'], doc['differentMonths']), (gaps, months))

    @NEEDS_NODE
    def test_invalid_header_encoding_and_record_never_return_partial_results(self):
        # A valid but unlinked record before the broken row must not be
        # reported, either as a partial count or as a source-line sample.
        incomplete = (HEADER + RECORDS + 'FixtureX,PX,2024-02-07,0,private,只在本机查看,MX\n'
                      'CX,PX,SyntheticField\n')
        for name, bad in (
                ('header', b'SyntheticField,SyntheticField\nC1,P1\n'),
                ('encoding', HEADER.encode() + b'C1,P1,\xff\xff,SyntheticField\n'),
                ('rows', incomplete.encode())):
            with self.subTest(case=name):
                folder = self.base / name
                self.write_batch(folder)
                (folder / EVIDENCE).write_bytes(bad)
                before = self.snapshot()
                doc = self.receipt('--folder', str(folder), '--receipt', expected=1)
                self.assertEqual(doc['reason'], name)
                self.assertEqual([i['table'] for i in doc['issues']], ['evidence'])
                code, summary = self.command('--folder', str(folder))
                self.assertEqual(code, 1)
                self.assertNotIn('5/5', summary)
                self.assertNotIn('私聊没有对应档案', summary)
                self.assertEqual(self.snapshot(), before)

    def test_missing_empty_or_wrong_file_type_no_search_in_subfolders(self):
        for name in ('missing', 'empty', 'directory'):
            with self.subTest(case=name):
                folder = self.base / name
                folder.mkdir()
                self.write_batch(folder / '合成私有批次')
                for table in (MONTHLY, PEOPLE, GROUPS):
                    (folder / table).write_bytes((self.folder / table).read_bytes())
                if name == 'empty':
                    (folder / EVIDENCE).write_bytes(b'')
                elif name == 'directory':
                    (folder / EVIDENCE).mkdir()
                before = self.snapshot()
                doc = self.receipt('--receipt', '--folder', str(folder), expected=1)
                if name != 'directory':
                    self.assertEqual(doc['reason'], name)
                    self.assertEqual([i['table'] for i in doc['issues']], ['evidence'])
                self.assertEqual(self.snapshot(), before)
        incomplete = self.base / 'incomplete'
        incomplete.mkdir()
        (incomplete / EVIDENCE).write_bytes((self.folder / EVIDENCE).read_bytes())
        doc = self.receipt('--receipt', '--folder', str(incomplete), expected=1)
        self.assertEqual(doc['reason'], 'missing')
        self.assertEqual({issue['table'] for issue in doc['issues']}, {'monthly', 'people', 'groups'})
        self.receipt('--folder', str(self.base / 'absent'), '--receipt', expected=1)
        self.receipt('--folder', str(self.folder / MONTHLY), '--receipt', expected=1)

    def test_refuse_implicit_relative_repeated_or_unknown_options(self):
        folder = ['--folder', str(self.folder)]
        for args in ([], ['--folder'], ['--folder', self.folder.name], [*folder, *folder],
                     [*folder, '--receipt'], ['--fold', str(self.folder)],
                     [*folder, '--synthetic-option'], [*folder, 'synthetic-option']):
            with self.subTest(count=len(args)):
                doc = self.receipt('--receipt', *args, expected=1)
                self.assertEqual(doc['reason'], 'arguments')

    def test_dialog_cancel_and_conflicting_options_do_not_launch_a_query(self):
        import check_records as checker
        for args, expected in ((['--pick'], 2), (['--pick', '--receipt'], 1),
                               (['--folder', str(self.folder), '--pick'], 1)):
            with (self.subTest(code=expected), patch.object(checker, 'pick', return_value=None) as pick,
                  patch('subprocess.run', side_effect=AssertionError) as query,
                  patch('sys.stdout', new_callable=io.StringIO) as log):
                self.assertEqual(checker.main(args), expected)
                self.assert_redacted(log.getvalue())
                query.assert_not_called()
                if expected == 2:
                    pick.assert_called_once()
                    self.assertIn('取消', log.getvalue())
                else:
                    pick.assert_not_called()

    @NEEDS_NODE
    def test_picker_reads_selected_folder_once_without_ledger_or_python_network(self):
        import check_records as checker
        before = self.snapshot()
        with (patch.object(checker, 'pick', return_value=self.folder) as pick,
              patch('sqlite3.connect', side_effect=AssertionError) as ledger,
              patch('socket.socket', side_effect=AssertionError) as network,
              patch('sys.stdout', new_callable=io.StringIO) as log):
            self.assertEqual(checker.main(['--pick']), 0)
            pick.assert_called_once()
            ledger.assert_not_called()
            network.assert_not_called()
        self.assert_redacted(log.getvalue())
        self.assertIn('5/5', log.getvalue())
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
