from lens_log import log
"""
app.py — Redshift Lens Flask server.
Routes only. No business logic.
"""

from flask import Flask, request, jsonify
from pathlib import Path
import sys, traceback

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import ddl_loader
import ddl_store

app = Flask(__name__)

_HTML_PATH = HERE / 'ui.html'
if not _HTML_PATH.exists():
    sys.exit(f'ERROR: ui.html not found at {_HTML_PATH}')

_DATA_DIR = HERE / 'data'
if _DATA_DIR.is_dir():
    _r = ddl_loader.load_all(str(_DATA_DIR))
    _s = _r['store_stats']
    print(f'  Auto-loaded from data/ — {_s["ddl_objects"]} objects, {_s["total_grants"]} grants')
    print(f'  Files: {", ".join(_r.get("files_loaded_names", []))}')
else:
    print(f'  Tip: create a data/ folder next to app.py with your 4 JSON exports')
    print(f'       they will auto-load on every server start — no manual upload needed')


@app.route('/')
def index():
    html = _HTML_PATH.read_text(encoding='utf-8')
    return html, 200, {
        'Content-Type':  'text/html; charset=utf-8',
        'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
        'Pragma':        'no-cache',
        'Expires':       '0',
    }


@app.route('/upload', methods=['POST'])
def upload():
    f         = request.files.get('file')
    filename  = (f.filename or 'unknown') if f else 'unknown'
    raw_bytes = f.read() if f else b''

    if not f:      return jsonify({'error': 'No file received.', 'code': 'NO_FILE'})
    if not raw_bytes: return jsonify({'error': f'"{filename}" is empty.', 'code': 'EMPTY_FILE'})
    if len(raw_bytes) > 150*1024*1024: return jsonify({'error': f'"{filename}" exceeds 150 MB.', 'code': 'TOO_LARGE'})

    try:
        log.info('Upload received', file=filename, size_kb=round(len(raw_bytes)/1024,1))
        result = ddl_loader.load_bytes(raw_bytes, filename)

        if result['type'] in ('UNKNOWN', 'ERROR'):
            return jsonify({
                'error': result.get('error', 'Unrecognised file format.'),
                'hint':  'Expected: table DDL (table_id/seq), view DDL (viewname/ddl_header/def1), '
                         'SP DDL (schema_name/object_name/ddl_header/def1), or grant export.',
                'code':  'UNKNOWN_FORMAT',
            })

        file_type = result['type']
        rows      = _build_ui_rows()
        warnings  = []

        # GRANT-only upload: no new DDL objects added to tree.
        # Return existing rows (now enriched with grants + owners) and
        # a info message so the UI shows the grant count loaded.
        if file_type == 'GRANT':
            warnings.append({
                'level':   'info',
                'code':    'GRANTS_LOADED',
                'message': f'Loaded {result["grants_added"]} grant statements.',
                'hint':    'Grants and owner info are now shown on each object\'s detail panel.',
            })

        return jsonify({
            'rows':         rows,
            'count':        len(rows),
            'filename':     filename,
            'type':         file_type,
            'force_update': file_type == 'GRANT',   # tells UI to replace existing rows
            'warnings':     warnings,
        })

    except Exception as exc:
        traceback.print_exc()
        log.error(f'Unexpected error: {exc}', exc=exc, file=filename)
        return jsonify({'error': str(exc), 'hint': 'Check server console.', 'code': 'UNEXPECTED_ERROR'})


@app.route('/api/ddl')
def api_ddl():
    schema = (request.args.get('schema') or '').strip()
    name   = (request.args.get('name')   or '').strip()
    if not schema or not name:
        return jsonify({'error': 'schema and name required.', 'code': 'BAD_REQUEST'})
    ddl  = ddl_store.get_ddl(schema, name)
    meta = ddl_store.get_meta(schema, name)
    if ddl is None:
        return jsonify({'error': f'DDL not loaded for "{schema}.{name}".', 'code': 'NOT_FOUND'})
    return jsonify({'schema': schema, 'name': name, 'ddl': ddl, 'meta': meta})


@app.route('/api/grants')
def api_grants():
    schema = (request.args.get('schema') or '').strip()
    name   = (request.args.get('name')   or '').strip()
    if not schema or not name:
        return jsonify({'error': 'schema and name required.', 'code': 'BAD_REQUEST'})
    grants = ddl_store.get_grants(schema, name)
    return jsonify({'schema': schema, 'name': name, 'grants': grants, 'count': len(grants)})


@app.route('/api/startup')
def api_startup():
    """Returns preloaded rows if data/ folder was present at startup."""
    rows = _build_ui_rows()
    stats = ddl_store.stats()
    return jsonify({
        'rows':    rows,
        'count':   len(rows),
        'stats':   stats,
        'preloaded': len(rows) > 0,
    })


@app.route('/api/ddl-stats')
def api_ddl_stats():
    return jsonify(ddl_store.stats())


_TYPE_MAP = {
    'TABLE': 'TABLE', 'VIEW': 'VIEW', 'MATERIALIZED VIEW': 'MATERIALIZED VIEW',
    'PROCEDURE': 'PROCEDURE', 'FUNCTION': 'FUNCTION', 'EXTERNAL TABLE': 'EXTERNAL TABLE',
}

def _build_ui_rows() -> list:
    rows = []
    for obj in ddl_store.all_objects():
        schema   = obj['schema_name']
        name     = obj['object_name']
        meta     = obj.get('meta', {})
        obj_type = _TYPE_MAP.get(meta.get('object_type', '').upper(), '')
        if not obj_type:
            continue

        # Owner: from meta directly, or from ddl_store owner registry
        # (which is populated from grant objowner for views/MVs)
        owner  = obj.get('owner') or ddl_store.get_owner(schema, name) or ''
        ddl    = ddl_store.get_ddl(schema, name) or ''
        grants = ddl_store.get_grants(schema, name)

        # Append ALTER ... OWNER TO only when:
        #  1. Owner is known from the source JSON data (obj meta, not schema-level fallback)
        #  2. The DDL doesn't already contain an ALTER ... owner statement
        import re as _re
        has_alter_owner = bool(_re.search(r'ALTER\s+\S+.*owner\s+to\s+', ddl, _re.I))
        obj_owner = obj.get('owner', '')   # owner directly from JSON meta (not fallback)
        if obj_owner and not has_alter_owner and ddl:
            quoted = f'"{schema}".{name}'
            if obj_type == 'VIEW':
                ddl = ddl.rstrip() + f'\n\nALTER VIEW {quoted} owner to {obj_owner};'
            elif obj_type == 'MATERIALIZED VIEW':
                ddl = ddl.rstrip() + f'\n\nALTER MATERIALIZED VIEW {quoted} owner to {obj_owner};'
            elif obj_type in ('PROCEDURE', 'FUNCTION'):
                ddl = ddl.rstrip() + f'\n\nALTER PROCEDURE {quoted}() owner to {obj_owner};'

        # Append grant statements, stripping SET/RESET SESSION AUTHORIZATION noise
        if grants:
            clean_grants = []
            for g in grants:
                # [^\s;]+ stops at semicolon — avoids eating "etl_user;GRANT" as one token
                g2 = _re.sub(r'SET\s+SESSION\s+AUTHORIZATION\s+[^\s;]+\s*;\s*', '', g, flags=_re.I)
                g2 = _re.sub(r'RESET\s+SESSION\s+AUTHORIZATION\s*;?\s*', '', g2, flags=_re.I)
                g2 = g2.strip()
                if g2 and not g2.upper().startswith('GRANT'):
                    g2 = 'GRANT ' + g2
                if g2:
                    clean_grants.append(g2)
            grant_block = '\n\n-- Grants\n' + '\n'.join(clean_grants) if clean_grants else ''
            full_ddl = ddl + grant_block
        else:
            full_ddl = ddl

        rows.append({
            'schema_name':      schema,
            'object_name':      name,
            'object_type':      obj_type,
            'owner':            owner,
            'dist_style':       '',
            'dist_key':         '',
            'sort_keys':        '',
            'approx_row_count': '',
            'size_mb':          '',
            'definition':       full_ddl,  # DDL + grants appended
            'refs':             [],
            'writes':           [],
            'full_ddl':         True,
            'grants':           grants,
        })
    return rows


if __name__ == '__main__':
    print()
    print('  Redshift Lens — Object Explorer')
    print('  --------------------------------')
    print('  POST /upload        TABLE / VIEW / SP / GRANT json')
    print('  GET  /api/ddl       ?schema=&name=')
    print('  GET  /api/grants    ?schema=&name=')
    print('  GET  /api/ddl-stats store summary')
    print()
    print('  http://localhost:5000')
    print()
    app.run(debug=False, port=5000, host='0.0.0.0')
