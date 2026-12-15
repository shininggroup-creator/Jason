"""Offline, read-only check of one explicitly selected set of four local exports."""
import json
from pathlib import Path
import sys

if __name__ == '__main__' and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_copy import CheckFault, read_queries, REASONS, TABLES
import copy_integrity as safe
import record_report


ROLES = {'月度':'monthly', '人物':'people', '群分类':'groups', '证据':'evidence', '本机':'folder'}
HELP = {
    'arguments':'请双击 Check-Records.cmd，或用 --folder 指定一个本机绝对目录。',
    'cancelled':'已取消，未读取文件。',
    'picker':'无法打开文件夹选择器。可改用 --folder 指定目录。',
    'runtime':REASONS['runtime'], 'engine':REASONS['engine'], 'receipt':REASONS['receipt'],
    'changed':REASONS['changed'],
    'query':'未完成五项抽查，请用 Start.cmd 在本机核对同一批四表。',
    'failure':'未完成核对，请检查完整试用包及文件状态。',
    'missing':'找不到文件，请选择四张整理表直接所在的文件夹。',
    'empty':'文件为空，请等导出完成再选。',
    'layout':'请使用本机固定盘中的普通目录和独立文件，避开链接和云端占位文件。',
    'file':'无法读取，请核实文件状态及是否仍在导出。',
    'header':'请核对表头和分隔符，保留原件。',
    'encoding':'请确认编码和文件是否完整，可重新导出 UTF-8 副本。',
    'rows':'请检查记录的引号、换行和列数，保留原件。'
}
PROBLEMS = {
    **{code:'header' for code in ('headerLength','noHeading','sameHeading','delimiter','noColumns','limit')},
    **{code:'rows' for code in ('noRows','width','quote','unclosed','length')},
    'version':'engine', 'folder':'layout', 'access':'file', 'folderLink':'layout',
    'busy':'file', 'link':'layout', 'read':'file',
    **{code:code for code in ('empty','missing','changed','encoding','runtime')}
}


def pick():
    try:
        from tkinter import Tk, filedialog
        app = Tk()
        try:
            app.withdraw()
            directory = filedialog.askdirectory(parent=app, mustexist=True,
                title='选择直接包含四张老C整理表的文件夹（仅本机只读）')
            return Path(directory) if directory else None
        finally:
            app.destroy()
    except Exception:
        raise CheckFault('picker') from None


def stopped(reason, issues=()):
    return dict(state='stopped', reason=reason if reason in HELP else 'failure',
                exitCode=2 if reason == 'cancelled' else 1, issues=list(issues))


def snapshot(folder):
    """Check only the four fixed names. No recursive search or fallback."""
    try:
        base, identity = safe._folder(folder)
    except (safe.CopyFault, OSError, ValueError):
        raise CheckFault('layout') from None
    stamps, issues = [identity], []
    for table, name in safe.TABLES.items():
        try:
            info = safe._lstat(base / name, table)
            stamps.append(safe._stamp(info, table))
            continue
        except FileNotFoundError:
            reason = 'missing'
        except safe.CopyFault as error:
            reason = 'empty' if error.code == 'file' else 'layout'
        except OSError:
            reason = 'file'
        issues.append(dict(table=table, code=reason))
    return stamps, issues


def decode(raw):
    if not isinstance(raw, dict):
        raise CheckFault('receipt')
    if raw.get('exitCode') != 1:
        try:
            return record_report.build(raw)
        except ValueError:
            raise CheckFault('receipt') from None
    # A failed parse can contain private data in arbitrary fields. Rebuild
    # from known role and code pairs only, with no messages or partial totals.
    if (raw.get('schema') != 'WX-LOCAL-001/1' or raw.get('version') != '0.367'
            or type(raw.get('diagnostics')) is not list or not 1 <= len(raw['diagnostics']) <= 4):
        raise CheckFault('receipt')
    issues = []
    try:
        for item in raw['diagnostics']:
            issues.append(dict(table=ROLES[item['table']], code=PROBLEMS[item['code']]))
    except (KeyError, TypeError):
        raise CheckFault('receipt') from None
    return stopped(issues[0]['code'], issues)


def run(args, quiet):
    if args == ['--pick'] and not quiet:
        print('只读核对一批本机整理表。不会上传、转写或修改文件。', flush=True)
        folder = pick()
        if folder is None:
            return stopped('cancelled')
    elif len(args) == 2 and args[0] == '--folder':
        folder = Path(args[1])
    else:
        return stopped('arguments')
    if not folder.is_absolute():
        return stopped('arguments')
    before, issues = snapshot(folder)
    if issues:
        return stopped(issues[0]['code'], issues)
    if not quiet:
        print('正在核对四表、统计关联情况并抽查五项查询。大表可能需要几分钟。', flush=True)
    raw = read_queries(folder, diagnose=True)
    try:
        if snapshot(folder) != (before, []):
            return stopped('changed')
    except CheckFault:
        return stopped('changed')
    return decode(raw)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    quiet = '--receipt' in args
    if quiet:
        args.remove('--receipt')
    try:
        report = run(args, quiet)
    except CheckFault as error:
        report = stopped(error.code)
    except (Exception, KeyboardInterrupt):
        report = stopped('failure')
    report.update(schema='WX-RECORD-CHECK/1', version='0.367.1',
                  windowsInterface='未验证', iphoneRoundTrip='未验证', completeness='未验证')
    if quiet:
        print(json.dumps(report, ensure_ascii=True))
    elif report['state'] != 'stopped':
        print(record_report.summarize(report))
    else:
        for issue in report['issues']:
            name = safe.TABLES.get(issue['table'], TABLES['folder'])
            print(name, '·', HELP[issue['code']])
        if not report['issues']:
            print(HELP[report['reason']])
    return report['exitCode']


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
