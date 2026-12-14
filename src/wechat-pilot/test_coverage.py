"""Read-only package cross-check. Does not run referenced tests or access local samples."""
import ast
from collections import Counter
import hashlib
from pathlib import Path
import re

root = Path(__file__).resolve().parent
source = (root / 'serve.py').read_text(encoding='utf-8')
values = {stmt.targets[0].id: ast.literal_eval(stmt.value)
          for stmt in ast.parse(source).body if isinstance(stmt, ast.Assign)
          and isinstance(stmt.targets[0], ast.Name)
          and stmt.targets[0].id in {'FILES', 'PACKAGE', 'DOWNLOAD'}}
bundle = values['FILES']
if len(set(bundle)) != len(bundle):
    raise ValueError('清单内有重复文件')
for entry in bundle:
    file = root / entry
    if not file.is_file() or file.is_symlink() or root not in file.resolve().parents:
        raise ValueError('试用包缺少文件或路径无效，请重新完整解压')
app = (root / 'Secretary.html').read_bytes()
version = re.search(r"const deviceVersion='(V0[.]\d+)'", app.decode('utf-8')).group(1)
stem = 'Secretary-' + version.lower()
if values['PACKAGE'] != stem + '.zip' or values['DOWNLOAD'] != stem + '.html':
    raise ValueError('网页与启动程序版本不一致')
stamp = (root / 'tools/Inspect-Local.ps1').read_text(encoding='utf-8')
if hashlib.sha256(app).hexdigest() not in stamp or version+' exact file match' not in stamp:
    raise ValueError('当前网页与随包校验值不符')
coverage = (root / 'docs/Coverage.md').read_text(encoding='utf-8')
rows = [line.split('|')[1:-1] for line in coverage.splitlines() if re.match(r'^\|\d', line)]
if [row[0] for row in rows] != [f'{n:03}' for n in range(1, 121)]:
    raise ValueError('核对表编号缺失、重复或顺序异常')
pattern = r'test_[a-z0-9_]+[.]py'
states = Counter()
for number, label, state, detail in rows:
    if not label or state not in ('可用', '部分', '未接入') or not re.search(pattern, detail):
        raise ValueError('请核对功能说明与测试引用 ' + number)
    states[state] += 1
checks = {name for name in bundle if re.fullmatch(pattern, name)}
if set(re.findall(pattern, coverage)) != checks:
    raise ValueError('说明中的检查文件与试用包清单不一致')
print(version, '清单及网页校验通过，关联检查文件', len(checks))
print('功能范围', '、'.join(f'{key} {n} 项' for key, n in states.items()))
print('仅核对随包清单与网页校验值，未经签名，未运行关联测试或验证设备。')
