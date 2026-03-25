"""
sql_assembler.py
================
Detects and reassembles full DDL from the 4 Redshift JSON exports.

detect_type(row)  -> 'TABLE' | 'VIEW' | 'SP' | 'GRANT' | 'UNKNOWN'
assemble(rows)    -> (type_str, list_of_objects)

Each object:
  { schema, name, object_type, ddl, meta }
"""

import re
from collections import defaultdict

_FINGERPRINTS = [
    ('TABLE', {'table_id', 'seq', 'schemaname', 'tablename', 'ddl'}),
    ('VIEW',  {'viewname', 'ddl_header', 'def1', 'schemaname'}),
    ('SP',    {'schema_name', 'object_name', 'ddl_header', 'def1'}),
    ('GRANT', {'grantee', 'objtype', 'ddl', 'schemaname'}),
]


def detect_type(row: dict) -> str:
    keys = set(row.keys())
    for label, required in _FINGERPRINTS:
        if required.issubset(keys):
            return label
    return 'UNKNOWN'


def assemble(rows: list) -> tuple:
    if not rows:
        return 'UNKNOWN', []
    t = detect_type(rows[0])
    if t == 'TABLE': return t, _tables(rows)
    if t == 'VIEW':  return t, _views(rows)
    if t == 'SP':    return t, _sps(rows)
    if t == 'GRANT': return t, _grants(rows)
    return 'UNKNOWN', []


# ── TABLE ─────────────────────────────────────────────────────────────────────
def _tables(rows):
    groups = defaultdict(list)
    for r in rows:
        if r.get('table_id') is not None:
            groups[r['table_id']].append(r)
    out = []
    for tid, grp in groups.items():
        grp.sort(key=lambda r: int(r.get('seq') or 0))
        schema = (grp[0].get('schemaname') or '').strip()
        name   = (grp[0].get('tablename')  or '').strip()
        if not schema or not name:
            continue
        ddl = '\n'.join(r.get('ddl') or '' for r in grp).rstrip()
        # Extract owner from ALTER TABLE ... owner to <user>
        owner = ''
        m = re.search(r'ALTER\s+TABLE\s+\S+\s+owner\s+to\s+(\S+)', ddl, re.I)
        if m:
            owner = m.group(1).rstrip(';').strip()
        out.append({'schema': schema, 'name': name, 'object_type': 'TABLE',
                    'ddl': ddl, 'meta': {'table_id': tid, 'ddl_lines': len(grp), 'owner': owner}})
    return out


# ── VIEW / MV ─────────────────────────────────────────────────────────────────
def _views(rows):
    # Build owner lookup from grant objowner field if available
    # (Views have no owner column in the view DDL export)
    out = []
    for r in rows:
        schema = (r.get('schemaname') or '').strip()
        name   = (r.get('viewname')   or '').strip()
        if not schema or not name:
            continue

        header = (r.get('ddl_header') or '').strip()
        chunks = []
        for i in range(1, 21):
            c = r.get(f'def{i}') or ''
            if not c: break
            chunks.append(c)
        body = ''.join(chunks)

        is_mv = 'CREATE MATERIALIZED VIEW' in body
        obj_type = 'MATERIALIZED VIEW' if is_mv else 'VIEW'

        if is_mv:
            # Drop the CREATE OR REPLACE VIEW wrapper — body has the real DDL.
            # Strip leading RQEV2 comment.
            ddl = re.sub(r'^/\*\s*RQEV2[^*]*\*/\s*', '', body.strip(), flags=re.DOTALL)
        else:
            ddl = (header + '\n' + body).rstrip() if header else body.rstrip()

        out.append({'schema': schema, 'name': name, 'object_type': obj_type,
                    'ddl': ddl.strip(), 'meta': {
                        'body_length':     int(r.get('body_length') or 0),
                        'truncation_flag': (r.get('truncation_flag') or '').strip(),
                        'chunks_used':     len(chunks),
                        'owner': '',   # populated later by _enrich_owner_from_grants
                    }})
    return out


# ── SP / FUNCTION ─────────────────────────────────────────────────────────────
def _sps(rows):
    out = []
    for r in rows:
        schema = (r.get('schema_name')  or '').strip()
        name   = (r.get('object_name')  or '').strip()
        if not schema or not name:
            continue
        obj_type = (r.get('object_type') or 'PROCEDURE').strip().upper()
        header   = (r.get('ddl_header')  or '').strip()
        chunks   = []
        for i in range(1, 31):
            c = r.get(f'def{i}') or ''
            if not c: break
            chunks.append(c)
        body = ''.join(chunks)
        ddl  = (header + '\n' + body + '\n$$;').rstrip()
        out.append({'schema': schema, 'name': name, 'object_type': obj_type,
                    'ddl': ddl, 'meta': {
                        'owner':           (r.get('owner')           or '').strip(),
                        'language':        (r.get('language')        or '').strip(),
                        'security_type':   (r.get('security_type')   or '').strip(),
                        'body_length':     int(r.get('body_length')     or 0),
                        'full_ddl_length': int(r.get('full_ddl_length') or 0),
                        'truncation_flag': (r.get('truncation_flag') or '').strip(),
                        'chunks_used':     len(chunks),
                    }})
    return out


# ── GRANT ─────────────────────────────────────────────────────────────────────
def _grants(rows):
    out = []
    for r in rows:
        ddl = (r.get('ddl') or '').strip()
        if not ddl:
            continue
        schema   = (r.get('schemaname') or '').strip()
        objname  = (r.get('objname')    or '').strip()
        objtype  = (r.get('objtype')    or '').strip().lower()
        objowner = (r.get('objowner')   or '').strip()

        if not objname:
            objname = '__schema__'

        out.append({'schema': schema, 'name': objname, 'object_type': 'GRANT',
                    'ddl': ddl, 'meta': {
                        'grantee':  (r.get('grantee') or '').strip(),
                        'grantor':  (r.get('grantor') or '').strip(),
                        'objtype':  objtype,
                        'objowner': objowner,   # ← owner of the object
                    }})
    return out
