"""Read-only integrity and query checks on an explicitly selected four-CSV copy."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if __name__ == '__main__' and sys.flags.isolated:
    sys.path.insert(0, str(HERE))
from copy_integrity import CopyFault, checked_copy

ENGINE = '89d238f575ecf64bbf192b2ea4747347c38464b9d3f5ff1738069582dcd07459'
STAGES = ('月报', '跟进', '找人', '来源回查', '群分类')
STATES = ('已核对', '无样本', '缺条件', '超出范围')
TABLES = {'monthly':'月度表', 'people':'人物表', 'groups':'群分类表', 'evidence':'证据表', 'folder':'四表'}
ROUTES = {
    'linked':'同一私聊的跟进已查回原行。',
    'manual':'匹配同一私聊，仍须人工核对跟进原行。',
    'profile':'只查回了人物档案对应的记录。',
    'month':'只查回了月度样本。',
    'none':'未查回来源。'
}
REASONS = {
    'arguments':'请双击 Check-Copy.cmd 或各指定一次 --original 和 --copy 的本机绝对目录。',
    'cancelled':'已取消。没有执行四表核对。',
    'picker':'本机文件夹选择器不可用。可按说明改用命令行指定两个目录。',
    'runtime':'未能使用本机 Node.js 18 或更高版本。请核实已有运行环境。',
    'engine':'请解压同一版完整语音试用包，保留原有文件，不要混用脚本。',
    'file':'请核实文件存在、可读，均为独立的 UTF-8 文件。',
    'layout':'请选择不同的本机原目录和副本目录。请核对文件名、链接及末尾转写列。',
    'changed':'核对期间文件有变化。请先等待整理或合并结束，再重新选择。',
    'header':'原表列名不完整或有歧义。请核对会话编号、消息编号和文字列。',
    'original':'原有内容、顺序或配套表与原件不符。请核实同一来源，保留原件。',
    'row':'文件行数、列数或 CSV 格式有差异。请检查合并是否完整。',
    'voice':'发现无法安全关联的转写。请核对语音占位、双键和转写内容。',
    'duplicate':'已填转写的会话及消息编号重复，不能确定来源。',
    'query':'主程序未能完成副本查询。请用 Start.cmd 选择副本，在四表核对中查看详情。',
    'counts':'独立核对与主程序读出的数量不同。暂缓使用，请核对转写列和语音占位。',
    'receipt':'查询程序返回的检查结果无法验证。请核对版本。',
    'failure':'未完成核对，未生成部分结果。请检查完整试用包和两份目录。'
}

# The only inputs are the checked directory and output mode. Nothing from a file or
# a directory name is interpolated into the command. No server or shell.
QUERY = r"""
const fs = require('node:fs');
const path = require('node:path');
async function run(){
  if (+process.versions.node.split('.')[0] < 18) {process.exitCode = 18; return;}
  const js = path.resolve('..','tools','verify-tables.cjs');
  const body = fs.readFileSync(js,'utf8').replace(/\r\n/g,'\n');
  if (require('node:crypto').createHash('sha256').update(body).digest('hex') !== 'ENGINE_HASH'){
    process.exitCode = 19; return;
  }
  const [folder, diagnose] = JSON.parse(fs.readFileSync(0,'utf8'));
  if (diagnose) {
    await require(js).reportFolder(folder,'--receipt',line=>process.stdout.write(line));
    return;
  }
  const report = await require(js).inspectFolder(folder,()=>{},true);
  process.stdout.write(JSON.stringify(report.receipt));
}
run().catch(()=>{process.exitCode=1;});
""".replace('ENGINE_HASH', ENGINE)


class CheckFault(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def read_queries(folder, *, diagnose=False):
    if os.name == 'nt':
        # Never look for an executable in the selected folder or the caller's cwd.
        paths = (Path(p.strip('"')) for p in os.get_exec_path())
        candidates = (p / 'node.exe' for p in paths if p.is_absolute()
                      and not p.drive.startswith('\\') and 'windowsapps' not in str(p).lower())
        node = next((shutil.which(str(p)) for p in candidates if p.is_file()), None)
    else:
        node = shutil.which('node')
    if not node or not Path(node).is_absolute():
        raise CheckFault('runtime')
    if not (HERE.parent / 'tools' / 'verify-tables.cjs').is_file():
        raise CheckFault('engine')
    env = {key:os.environ[key] for key in ('SystemRoot','WINDIR') if key in os.environ}
    try:
        cmd = subprocess.run([node,'-e',QUERY],cwd=HERE,env=env,
                             input=json.dumps([str(folder),diagnose]).encode('ascii'),
                             stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    except OSError:
        raise CheckFault('runtime') from None
    if cmd.returncode:
        raise CheckFault({18:'runtime',19:'engine'}.get(cmd.returncode,'query'))
    if len(cmd.stdout)>65536:
        raise CheckFault('receipt')
    try:
        return json.loads(cmd.stdout.decode('utf-8'))
    except (ValueError, RecursionError):
        raise CheckFault('receipt') from None


def require(condition):
    if not condition:
        raise CheckFault('receipt')


def number(value):
    require(type(value) is int and 0<=value<=2**53-1)
    return value


def combine(counts, receipt):
    """Rebuild from an allowlist. Do not forward a path, sample, header or free text."""
    require(receipt['schema']=='WX-LOCAL-001/1' and receipt['version']=='0.381'
            and receipt['phase']=='checked' and receipt['channel']=='命令行')
    raw = {k:number(counts[k]) for k in ('rows','voice_rows','matched_rows')}
    require(raw['rows']>0 and raw['rows']>=raw['voice_rows']>=raw['matched_rows'])
    coverage = receipt['coverage']
    if ('voiceMarkers' not in coverage or 'voiceTranscripts' not in coverage
            or number(receipt['rows']['evidence'])!=raw['rows']
            or number(coverage['voiceMarkers'])!=raw['voice_rows']
            or number(coverage['voiceTranscripts'])!=raw['matched_rows']):
        raise CheckFault('counts')
    steps = receipt['queries']
    require(type(steps) is list and len(steps)==5)
    states = []
    for expected, result in zip(STAGES, steps):
        require(result['name']==expected and result['state'] in STATES)
        states.append(result['state'])
    passed = number(receipt['passed'])
    require(states.count('已核对')==passed)
    source = receipt['source']
    route = source['route']
    require(route in ROUTES and source['sameProfile'] is (route in ('linked','manual'))
            and source['manual'] is (route=='manual')
            and (states[3]=='已核对')==(route!='none'))
    require(type(receipt['diagnostics']) is list)
    issues = len(receipt['diagnostics'])
    unlinked = number(coverage['notLinked'])
    require(unlinked + number(coverage['privateMatched']) + number(coverage['groupMatched']) == raw['rows'])
    months = receipt['months']
    different = number(months['different'])
    other = any([number(months[k]) for k in (
        'onlyMonthly','onlyEvidence','uncomparable','invalidMonths','undatedEvidence','badMonthRows')])
    ok = passed==5 and route=='linked' and raw['matched_rows']>0 and not (issues or different or other or unlinked)
    return dict(state='checked' if ok else 'review', exitCode=0 if ok else 3, counts=raw,
                passed=passed, queries=states, route=route, columnIssues=issues, unlinkedRows=unlinked,
                differentMonths=different, otherMonthIssues=other)


def summarize(report):
    if 'reason' in report:
        return TABLES[report['table']]+' · '+REASONS[report['reason']]
    n = report['counts']
    lines = [
        '语音副本 · 原有证据字段和顺序一致，另外三表与原件一致。',
        f"证据共 {n['rows']} 行，可查转写 / 语音占位 {n['matched_rows']} / {n['voice_rows']} 行。",
        f"全部证据中，未关联 {report['unlinkedRows']} 行。此数包含各种消息。",
        f"副本查询抽查 {report['passed']}/5",
        *[f"  {name}  {state}" for name,state in zip(STAGES,report['queries'])],
        ROUTES[report['route']]
    ]
    if not n['matched_rows']:
        lines.append('没有可查转写。请核对合并结果和授权范围，不要重复提交录音。')
    if report['unlinkedRows']:
        lines.append('样本查询不能说明每条转写都有关联档案。请在简报核对未关联原因。')
    if report['columnIssues']:
        lines.append(f"列名提示 {report['columnIssues']} 项，请在本机核对原列名。")
    if report['differentMonths'] or report['otherMonthIssues']:
        lines.append('月度与证据有差异或待核项，请在简报中按月核对。')
    lines.append('仍有待核项目，请先在本机查看。' if report['exitCode'] else '结构与五项样本检查通过。')
    lines.append('请核对原录音和说话人。未验证语音授权、语义、历史完整性、Windows 界面或 iPhone 往返。')
    return '\n'.join(lines)


def pick():
    try:
        from tkinter import Tk, filedialog
        app = Tk()
        try:
            app.withdraw()
            chosen = []
            for title in ('第 1 步　仅在本人可信电脑选择原始四表文件夹', '第 2 步　选择已合并转写的四表副本文件夹'):
                folder = filedialog.askdirectory(parent=app, title=title, mustexist=True)
                if not folder:
                    return None
                chosen.append(Path(folder))
            return tuple(chosen)
        finally:
            app.destroy()
    except Exception:
        raise CheckFault('picker') from None


def options(args):
    if args == ['--pick']:
        print('仅在本人可信电脑操作。以下只读核对不会上传文件或启动转写。',flush=True)
        return pick()
    if len(args)!=4 or {args[0],args[2]}!={'--original','--copy'}:
        raise CheckFault('arguments')
    directories = {args[i]:Path(args[i+1]) for i in (0,2)}
    if any(not p.is_absolute() for p in directories.values()):
        raise CheckFault('arguments')
    return directories['--original'], directories['--copy']


def stopped(reason, table='folder'):
    return dict(state='stopped', reason=reason if reason in REASONS else 'failure',
                table=table if table in TABLES else 'folder', exitCode=2 if reason=='cancelled' else 1)


def run(args, quiet):
    try:
        dirs = options(args)
        if dirs is None:
            return stopped('cancelled')
        if not quiet:
            print('第 1 步　只读核对原件和副本。大表可能需要几分钟。',flush=True)
        with checked_copy(*dirs) as counts:
            if not quiet:
                print('第 2 步　从所选副本核对五项查询。',flush=True)
            report = combine(counts,read_queries(dirs[1]))
        # Exit the snapshot guard before releasing even a single result.
        return report
    except CopyFault as error:
        return stopped(error.code,error.table)
    except CheckFault as error:
        return stopped(error.code)
    except (OSError, ValueError, KeyError, AttributeError, TypeError, RuntimeError, KeyboardInterrupt):
        return stopped('failure')


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    quiet = '--receipt' in args
    if quiet:
        args.remove('--receipt')
    report = stopped('arguments') if quiet and '--pick' in args else run(args,quiet)
    report.update(schema='WX-VOICE-COPY/1', version='0.381',
                  windowsInterface='未验证', iphoneRoundTrip='未验证')
    print(json.dumps(report,ensure_ascii=True) if quiet else summarize(report))
    return report['exitCode']


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
