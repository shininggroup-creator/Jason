"""Inspect structure or explicit aggregate counts of a closed local memory.sqlite snapshot."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

WX = 'msg_id chat_id chat_type sender_id direction time tz seq kind text source_id line'.split()
KNOWN = set(WX + 'id schema conv_id conv_type cid mid sid ts timestamp type is_group is_self sender msg_type body content source line_no seq_no start_line end_line created_at sent_at'.split())

def affinity(decl):
    value = (decl or '').upper()
    if 'INT' in value:
        return 'INTEGER'
    if any(t in value for t in ('CHAR','CLOB','TEXT')):
        return 'TEXT'
    if not value or 'BLOB' in value:
        return 'BLOB'
    if any(t in value for t in ('REAL','FLOA','DOUB')):
        return 'REAL'
    return 'NUMERIC'

def describe(db, table):
    entry = db.execute("SELECT type FROM pragma_table_list WHERE schema='main' AND name=? COLLATE NOCASE", (table,)).fetchone()
    if not entry or entry[0] != 'table':
        raise ValueError
    fields = {}
    sql = 'SELECT cid,name,type,"notnull",pk,hidden FROM pragma_table_xinfo(?,?) ORDER BY cid'
    for cid, name, decl, required, pk, hidden in db.execute(sql,(table,'main')):
        key = name.lower()
        fields[cid] = dict(field=key if key in KNOWN else 'column_'+str(cid),
                           affinity=affinity(decl), declared_not_null=bool(required),
                           primary_order=pk, generated=bool(hidden))
    if not fields:
        raise ValueError
    indexes = []
    for name, unique, partial in db.execute('SELECT name,"unique",partial FROM pragma_index_list(?,?)',(table,'main')):
        keys = [fields[cid]['field'] if cid in fields else 'expression'
                for (cid,) in db.execute('SELECT cid FROM pragma_index_info(?,?) ORDER BY seqno',(name,'main'))]
        indexes.append(dict(fields=keys,unique=bool(unique),partial=bool(partial)))
    return dict(columns=list(fields.values()), indexes=indexes)

def audit_counts(db):
    """First parser schema only. No identifiers leave SQLite."""
    allowed = {'conv': {'conv_id','declared','parsed','is_group'},
               'msg': {'conv_id','seq'}}
    for table, required in allowed.items():
        names = {name.lower() for name, hidden in db.execute(
            'SELECT name,hidden FROM pragma_table_xinfo(?,?)',(table,'main')) if not hidden}
        if not required <= names or (table=='msg' and 'source_id' in names):
            raise ValueError
    def guard(action, table, column, schema, src):
        if action==sqlite3.SQLITE_READ:
            if table not in allowed or (column and column.lower() not in allowed[table]):
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    db.execute('PRAGMA temp_store=MEMORY')
    db.set_authorizer(guard)
    invalid = db.execute("""
        SELECT count(*) FROM conv WHERE typeof(conv_id)<>'text' OR trim(conv_id)=''
        OR typeof(declared)<>'integer' OR declared<0
        OR typeof(parsed)<>'integer' OR parsed<0
        OR typeof(is_group)<>'integer' OR is_group NOT IN (0,1)
    """).fetchone()[0]
    if invalid:
        return {'invalid_conversations':invalid,'counts_match':False}
    if db.execute('SELECT count(*)-count(DISTINCT conv_id COLLATE BINARY) FROM conv').fetchone()[0]:
        return {'duplicate_conversations':True,'counts_match':False}
    result = {}
    for group, key in enumerate(('direct','group')):
        row = db.execute("""
          WITH actual AS (
            SELECT conv_id COLLATE BINARY AS id, count(*) AS n FROM msg GROUP BY 1
          )
          SELECT count(*), count(n), coalesce(sum(declared),0), coalesce(sum(parsed),0),
            coalesce(sum(coalesce(n,0)),0),
            count(CASE WHEN declared<>coalesce(n,0) THEN 1 END),
            count(CASE WHEN parsed<>coalesce(n,0) THEN 1 END),
            coalesce(sum(max(0,declared-coalesce(n,0))),0),
            coalesce(sum(max(0,coalesce(n,0)-declared)),0)
          FROM conv LEFT JOIN actual ON conv.conv_id COLLATE BINARY=actual.id
          WHERE is_group=?
        """,(group,)).fetchone()
        result[key] = dict(zip(('conversations','nonempty','declared','parsed','stored',
                                'declared_mismatch','parsed_mismatch','shortfall','excess'),row))
    result['orphan_rows'] = db.execute("""
      SELECT count(*) FROM msg WHERE NOT EXISTS
      (SELECT 1 FROM conv WHERE conv.conv_id COLLATE BINARY=msg.conv_id)
    """).fetchone()[0]
    result['invalid_seq'] = db.execute("""
      SELECT count(*) FROM msg WHERE typeof(seq)<>'integer' OR seq<1
    """).fetchone()[0]
    result['duplicate_seq_rows'] = db.execute("""
      SELECT coalesce(sum(n-1),0) FROM (
        SELECT count(*) AS n FROM msg GROUP BY conv_id COLLATE BINARY,seq HAVING count(*)>1
      )
    """).fetchone()[0]
    result['sequence_gaps'] = db.execute("""
      SELECT count(*) FROM (
        SELECT conv_id,seq,lag(seq,1,0) OVER (
            PARTITION BY conv_id COLLATE BINARY ORDER BY seq) AS prev
        FROM msg WHERE typeof(seq)='integer' AND seq>0
      ) WHERE seq-prev>1
    """).fetchone()[0]
    result['counts_match'] = (
        bool(result['group']['conversations']+result['direct']['conversations'])
        and not any(result[k] for k in ('orphan_rows','invalid_seq','duplicate_seq_rows','sequence_gaps'))
        and not any(result[k]['declared_mismatch'] or result[k]['parsed_mismatch']
                    for k in ('direct','group')))
    return result

def inspect_snapshot(path, counts=False):
    if sqlite3.sqlite_version_info < (3,37,0):
        raise RuntimeError
    path = Path(path).absolute()
    if path.name.lower() != 'memory.sqlite' or path.as_uri().startswith('file://') and not path.as_uri().startswith('file:///'):
        raise ValueError
    if not path.is_file() or path.is_symlink() or path.resolve()!=path:
        raise ValueError
    if any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
        raise BlockingIOError
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        report = {t:describe(db,t) for t in ('conv','msg')}
        if counts:
            return audit_counts(db)
    names = {col['field'] for col in report['msg']['columns']}
    report['msg_names_to_map'] = [field for field in WX if field not in names]
    return report

if __name__=='__main__':
    counts = len(sys.argv)==3 and sys.argv[1]=='--counts'
    if len(sys.argv)!=2 and not counts:
        sys.exit('用法 python -I -B tools/memory_schema.py memory.sqlite')
    try:
        result = inspect_snapshot(sys.argv[-1],counts)
        print(json.dumps(result,indent=2))
        if counts and not result['counts_match']:
            sys.exit(2)
    except BlockingIOError:
        sys.exit('检测到事务辅助文件。请使用已关闭、完整的本机独立快照，保留所有原件。')
    except RuntimeError:
        sys.exit('请检查 SQLite 版本是否达到 3.37 及路径是否有效。')
    except (ValueError,OSError,sqlite3.Error,OverflowError):
        sys.exit('无法核对。请选择本机 memory.sqlite 独立快照，确认存在 conv 与 msg 两张普通表。')
