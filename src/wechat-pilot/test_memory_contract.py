"""WX1 structural validation on artificial records."""
import io
import json
import runpy
from pathlib import Path
root = Path(__file__).resolve().parent
check = runpy.run_path(str(root/'tools/check_memory.py'))['check']
row = json.loads(next(line for line in (root/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if line.startswith('    {')))
def batch(*changes):
    return check(io.BytesIO(b''.join((json.dumps(dict(row,**x))+'\n').encode() for x in changes)))
c=batch({},dict(seq=2,msg_id='m2',kind='image',text=''),dict(seq=3,msg_id='m3',chat_type='group',chat_id='g1',sender_id='unknown',direction='unknown',text='a\nb'))
assert c['direct']==2 and c['group']==1 and c['unknown_sender']==1 and c['image']==1
assert batch({}, {})['duplicate']==1
assert batch({},dict(msg_id='m2',seq=2,sender_id='p2'))['conflict']==1
for x in [dict(kind='voice'),dict(tz='+16:00'),dict(time='2019-02-29T11:22:33'),dict(seq=True),dict(extra=''),dict(direction='self')]:
    assert batch(x)['invalid']==1
assert check(io.BytesIO(b'\xff\n'))['invalid']==1
assert check(io.BytesIO(b'x'*1048577))['oversize']==1
print('wx1 passed')
