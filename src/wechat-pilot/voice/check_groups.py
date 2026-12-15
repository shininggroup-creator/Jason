"""Read-only preflight of manually selected group voice clips. No service or ledger."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

if __name__ == '__main__' and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import voice_plan

ERRORS = {
    'arguments': '请双击 Check-Groups.cmd，或按说明指定名单、群聊任务表和录音根目录的绝对路径。',
    'picker': '本机文件选择器不可用。请用说明中的命令行方式。',
    'cancelled': '已取消盘点。',
    'mixed': '任务表含私聊记录。请选择独立的群聊任务表，未打开录音。',
    'changed': '盘点期间输入文件或录音根目录有变化。请重新核实名单后再试。',
    'folder': '请核对录音根目录。请选择本人可信电脑上的独立本机目录。',
    'list': '无法读取手选名单。请核对原下载文件，名单应为 1 至 5000 个不同的有效群编号。',
    'manifest': '无法读取群聊任务表。请检查表头、编码及本机文件权限。',
    'invalid': '盘点中断。请核对手选名单、群聊任务表及录音目录，未返回部分结果。'
}
REASONS = {
    'invalid_id': '编号待核', 'duplicate_key': '消息编号重复', 'uncertain_chat': '类型待核',
    'unapproved': '未获授权', 'blocked_path': '文件路径与受限记录重合', 'unsafe_path': '路径受限',
    'too_large': '文件过大', 'empty': '文件为空', 'invalid_wav': '音频格式待核',
    'duration': '时长超限', 'missing': '找不到文件', 'unreadable': '无法读取'
}


class CheckFault(ValueError):
    pass


def pick():
    try:
        from tkinter import Tk, filedialog
        app = Tk()
        try:
            app.withdraw()
            files = []
            for title in ('1/3  仅在本人可信电脑选择手选名单 groups.csv',
                          '2/3  选择独立的群聊语音任务表（不是群分类清单）'):
                file = filedialog.askopenfilename(parent=app, title=title, filetypes=[('CSV','*.csv')])
                if not file:
                    return None
                files.append(Path(file))
            folder = filedialog.askdirectory(parent=app, mustexist=True,
                                             title='3/3  选择任务表中相对路径所指的录音根目录')
            return (Path(folder),files[1],files[0]) if folder else None
        finally:
            app.destroy()
    except Exception:
        raise CheckFault('picker') from None


def options(args):
    if args == ['--pick']:
        return pick()
    names = ['--root','--manifest','--groups']
    if len(args)!=6 or set(args[::2])!=set(names):
        raise CheckFault('arguments')
    paths = dict(zip(args[::2],args[1::2]))
    return tuple(Path(paths[key]) for key in names)


def snapshot(root, manifest, groups, *, full=True):
    try:
        root = voice_plan._absolute(root)
        for path in (*reversed(root.parents),root):
            info = path.lstat()
            if not stat.S_ISDIR(info.st_mode) or getattr(info,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError
    except (OSError,ValueError):
        raise CheckFault('folder') from None
    result = [(info.st_dev,info.st_ino)]
    for file,reason in ((groups,'list'),(manifest,'manifest')):
        try:
            path = voice_plan._absolute(file)
            def stamp(s):
                return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns
            before = stamp(voice_plan._regular(path))
            if not full:
                result.append(before)
                continue
            with voice_plan._read_only(path) as stream:
                if before!=stamp(os.fstat(stream.fileno())):
                    raise CheckFault('changed')
                digest = hashlib.sha256()
                while block := stream.read(262144):
                    digest.update(block)
                if before!=stamp(os.fstat(stream.fileno())) or before!=stamp(voice_plan._regular(path)):
                    raise CheckFault('changed')
            result.append((before,digest.digest()))
        except CheckFault:
            raise
        except (OSError,ValueError):
            raise CheckFault(reason) from None
    return result


def summarize(counts, entries, detail):
    # Never interpolate source values, paths, raw exception text or identifiers.
    number = lambda n: type(n) is int and n>=0
    totals = dict(groups=len(entries),allReady=0,partial=0,unavailable=0,missing=0,
                  rows=0,ready=0,skipped=0,uniqueAudio=counts['jobs'])
    if not 1<=len(entries)<=5000 or not number(counts['jobs']):
        raise CheckFault('invalid')
    problems, passed = [], []
    for pos,item in enumerate(entries,1):
        rows,ready,reasons = item['rows'],item['ready'],item['reasons']
        if (item['ordinal']!=pos or not number(rows) or not number(ready) or
            any(k not in REASONS or not number(n) or not n for k,n in reasons.items()) or
            ready+sum(reasons.values())!=rows):
            raise CheckFault('invalid')
        if not rows:
            key,label = 'missing','未找到'
        elif not ready:
            key,label = 'unavailable','暂无可用'
        elif ready<rows:
            key,label = 'partial','部分可用'
        else:
            key,label = 'allReady','全部可用'
        totals[key]+=1
        totals['rows']+=rows
        totals['ready']+=ready
        totals['skipped']+=rows-ready
        if detail:
            line = f'名单第 {pos} 项 · {label}'
            if rows:
                line += f' · 可用 {ready}/{rows} 条'
                for code,text in REASONS.items():
                    if code in reasons:
                        line += f' · {text} {reasons[code]}'
            else:
                line += ' · 请核对任务表是否包含同一群编号'
            (passed if key=='allReady' else problems).append(line)
    if (totals['groups']!=counts['requested_groups'] or totals['ready']!=counts['group_rows'] or
        totals['ready']!=counts['selected_rows'] or totals['uniqueAudio']>totals['ready'] or
        totals['allReady']+totals['partial']!=counts['ready_groups'] or
        totals['missing']!=counts['missing_groups'] or totals['unavailable']!=counts['unavailable_groups']):
        raise CheckFault('invalid')
    pending = totals['allReady']!=totals['groups']
    report = dict(state='review' if pending else 'checked',exitCode=3 if pending else 0,counts=totals)
    if detail:
        lines = ['微信语音 · 手选群盘点',
            f"已选 {totals['groups']} 个群。全部可用 {totals['allReady']}，部分可用 {totals['partial']}，"
            f"暂无可用 {totals['unavailable']}，未找到 {totals['missing']}。",
            f"已选群任务共 {totals['rows']} 条，可用 {totals['ready']} 条，跳过 {totals['skipped']} 条。"
            f"去重后有 {totals['uniqueAudio']} 段音频。",
            '按这份 groups.csv 的顺序从 1 数起，不计表头。请仅对照同一次下载时的「只看已选」。',
            '只统计清单中的任务行。未核实历史完整性、授权来源和转写质量。没有联网、转写或收费。']
        if problems:
            lines.extend(['','需要核对',*problems])
        if passed:
            lines.extend(['','全部可用',*passed])
        report['local'] = '\n'.join(lines)
    return report


def run(args, quiet):
    paths = options(args)
    if not paths:
        raise CheckFault('cancelled')
    root,manifest,groups = paths
    if (not all(p.is_absolute() for p in paths) or groups==manifest or
            any(p.suffix.lower()!='.csv' for p in (groups,manifest))):
        raise CheckFault('arguments')
    if not quiet:
        print('本机只读盘点中。仅检查手选范围内清单允许的录音，请稍候。',flush=True)
    before = snapshot(*paths)
    # Hash both CSVs at each phase boundary. Between individual recordings
    # check identity and file stamps without rescanning a large jobs table.
    stamps = [before[0],before[1][0],before[2][0]]
    def guard(*, full):
        try:
            changed = snapshot(*paths,full=full)!=(before if full else stamps)
        except (OSError,ValueError):
            changed = True
        if changed:
            raise CheckFault('changed')
    try:
        counts,entries = voice_plan.group_report(*paths,guard=guard)
    except voice_plan.MixedManifest:
        raise CheckFault('mixed') from None
    guard(full=True)
    return summarize(counts,entries,not quiet)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    quiet = '--receipt' in args
    try:
        if quiet:
            args.remove('--receipt')
            if '--pick' in args or '--receipt' in args:
                raise CheckFault('arguments')
        report = run(args,quiet)
    except (Exception,KeyboardInterrupt) as exc:
        reason = exc.args[0] if isinstance(exc,CheckFault) and exc.args[0] in ERRORS else 'invalid'
        report = dict(state='stopped',reason=reason,exitCode=2 if reason=='cancelled' else 1)
    if quiet:
        report.update(schema='WX-GROUP-CHECK/1',version='0.366.2')
        print(json.dumps(report,ensure_ascii=True))
    elif 'reason' in report:
        print(ERRORS[report['reason']])
    else:
        print(report['local'])
    return report['exitCode']


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
