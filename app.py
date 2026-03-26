from lens_log import log
"""
app.py — Redshift Lens Flask server.
"""
from flask import Flask, request, jsonify
from pathlib import Path
import sys, traceback, io

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import ddl_loader, ddl_store, profile_manager

app   = Flask(__name__)
_HTML = HERE / 'ui.html'
if not _HTML.exists():
    sys.exit(f'ERROR: ui.html not found at {_HTML}')

# ── Active profile tracking (in-memory) ──────────────────────────────────────
_active_profile = {'name': None, 'slug': None}   # currently loaded profile

# ── Auto-load default data/ folder if present ────────────────────────────────
_DATA_DIR = HERE / 'data'
if _DATA_DIR.is_dir():
    _r = ddl_loader.load_all(str(_DATA_DIR))
    _s = _r['store_stats']
    log.ok(f'Auto-loaded from data/ — {_s["ddl_objects"]} objects, {_s["total_grants"]} grants')
else:
    log.info('No data/ folder — use the UI to create or open a profile')


# ── HTML serve ────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    html = _HTML.read_text(encoding='utf-8')
    return html, 200, {
        'Content-Type':  'text/html; charset=utf-8',
        'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
        'Pragma':        'no-cache', 'Expires': '0',
    }


# ── Upload (single file, part of create-profile flow) ────────────────────────
@app.route('/upload', methods=['POST'])
def upload():
    f        = request.files.get('file')
    filename = (f.filename or 'unknown') if f else 'unknown'
    raw      = f.read() if f else b''

    if not f:   return jsonify({'error': 'No file received.', 'code': 'NO_FILE'})
    if not raw: return jsonify({'error': f'"{filename}" is empty.', 'code': 'EMPTY_FILE'})
    if len(raw) > 150*1024*1024:
        return jsonify({'error': f'"{filename}" exceeds 150 MB.', 'code': 'TOO_LARGE'})
    try:
        log.info('Upload received', file=filename, size_kb=round(len(raw)/1024,1))
        result = ddl_loader.load_bytes(raw, filename)
        if result['type'] in ('UNKNOWN', 'ERROR'):
            return jsonify({'error': result.get('error', 'Unrecognised format.'),
                            'code': 'UNKNOWN_FORMAT'})
        rows     = _build_ui_rows()
        warnings = []
        if result['type'] == 'GRANT':
            warnings.append({'level':'info','code':'GRANTS_LOADED',
                'message': f'Loaded {result["grants_added"]} grant statements.'})
        # Update active profile object count if one is open
        if _active_profile['slug']:
            profile_manager.update_object_count(_active_profile['slug'], len(rows))
        _invalidate_lineage_cache()   # force rebuild on next lineage request
        return jsonify({'rows': rows, 'count': len(rows), 'filename': filename,
                        'type': result['type'],
                        'force_update': result['type'] == 'GRANT',
                        'warnings': warnings})
    except Exception as exc:
        traceback.print_exc()
        log.error(str(exc), exc=exc, file=filename)
        return jsonify({'error': str(exc), 'code': 'UNEXPECTED_ERROR'})


# ── Profile API ───────────────────────────────────────────────────────────────

@app.route('/api/profiles', methods=['GET'])
def api_profiles_list():
    """List all saved profiles."""
    return jsonify({'profiles': profile_manager.list_profiles()})


@app.route('/api/profiles/create', methods=['POST'])
def api_profiles_create():
    """
    Create a new profile from uploaded files.
    multipart/form-data:  name=<str>  +  files[]=<file> (one or more)
    """
    name = (request.form.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Profile name is required.', 'code': 'NO_NAME'})

    files = request.files.getlist('files[]')
    if not files or all(not f.filename for f in files):
        return jsonify({'error': 'At least one file is required.', 'code': 'NO_FILES'})

    file_bytes_list = []
    for f in files:
        if not f.filename: continue
        raw = f.read()
        if raw:
            file_bytes_list.append((f.filename, raw))

    if not file_bytes_list:
        return jsonify({'error': 'All files were empty.', 'code': 'EMPTY_FILES'})

    try:
        # Save files and create manifest
        manifest = profile_manager.create_profile(name, file_bytes_list)

        # Now load into the DDL store
        mf, load_result = profile_manager.open_profile(manifest['slug'])
        _active_profile['name'] = mf['name']
        _active_profile['slug'] = mf['slug']

        rows = _build_ui_rows()
        # Update object count in manifest
        profile_manager.update_object_count(mf['slug'], len(rows))

        log.ok(f'Profile created: {name}', slug=mf['slug'], objects=len(rows))
        return jsonify({
            'profile':  mf,
            'rows':     rows,
            'count':    len(rows),
            'active':   _active_profile,
        })
    except Exception as exc:
        traceback.print_exc()
        log.error(str(exc), exc=exc)
        return jsonify({'error': str(exc), 'code': 'CREATE_FAILED'})


@app.route('/api/profiles/open', methods=['POST'])
def api_profiles_open():
    """Open (load) a saved profile by slug."""
    slug = (request.json or {}).get('slug', '').strip()
    if not slug:
        return jsonify({'error': 'slug required.', 'code': 'NO_SLUG'})
    try:
        mf, _ = profile_manager.open_profile(slug)
        _active_profile['name'] = mf['name']
        _active_profile['slug'] = mf['slug']
        rows = _build_ui_rows()
        profile_manager.update_object_count(slug, len(rows))
        log.ok(f'Profile opened: {mf["name"]}', objects=len(rows))
        return jsonify({'profile': mf, 'rows': rows, 'count': len(rows), 'active': _active_profile})
    except FileNotFoundError as e:
        return jsonify({'error': str(e), 'code': 'NOT_FOUND'})
    except Exception as exc:
        traceback.print_exc()
        return jsonify({'error': str(exc), 'code': 'OPEN_FAILED'})


@app.route('/api/profiles/close', methods=['POST'])
def api_profiles_close():
    """Close the active profile — clears the in-memory store."""
    ddl_store.clear()
    prev = _active_profile.copy()
    _active_profile['name'] = None
    _active_profile['slug'] = None
    log.info('Profile closed', was=prev.get('name'))
    return jsonify({'ok': True, 'was': prev})


@app.route('/api/profiles/active', methods=['GET'])
def api_profiles_active():
    return jsonify({'active': _active_profile})


# ── Other existing routes ────────────────────────────────────────────────────

@app.route('/api/startup')
def api_startup():
    rows = _build_ui_rows()
    return jsonify({
        'rows':      rows,
        'count':     len(rows),
        'stats':     ddl_store.stats(),
        'preloaded': len(rows) > 0,
        'active':    _active_profile,
    })


@app.route('/api/ddl-stats')
def api_ddl_stats():
    return jsonify(ddl_store.stats())


import lineage_engine as _le

# Pre-built ref_cache — rebuilt whenever the store is loaded
_lineage_ref_cache: dict = {}
_lineage_infra: set = set()

def _get_ref_cache():
    global _lineage_ref_cache, _lineage_infra
    if not _lineage_ref_cache:
        rows = _build_ui_rows()
        known = _le._known_name_set(rows)
        _lineage_ref_cache, _lineage_infra = _le._build_ref_cache(rows, known)
    return _lineage_ref_cache, _lineage_infra

def _invalidate_lineage_cache():
    global _lineage_ref_cache, _lineage_infra
    _lineage_ref_cache = {}
    _lineage_infra = set()


@app.route('/api/lineage')
def api_lineage():
    """
    GET /api/lineage?schema=<schema>&name=<name>
    Returns full upstream/downstream lineage graph for the object.
    Python engine handles all analysis — UI only renders.
    """
    schema = (request.args.get('schema') or '').strip()
    name   = (request.args.get('name')   or '').strip()
    if not schema or not name:
        return jsonify({'error': 'schema and name required', 'code': 'BAD_REQUEST'})

    rows = _build_ui_rows()
    root = next((r for r in rows
                 if r['schema_name'] == schema and r['object_name'] == name), None)
    if not root:
        return jsonify({'error': f'Object not found: {schema}.{name}', 'code': 'NOT_FOUND'})

    try:
        ref_cache, infra = _get_ref_cache()
        result = _le.build_lineage(root, rows, ref_cache=ref_cache, infra=infra)
        return jsonify(result)
    except Exception as exc:
        traceback.print_exc()
        return jsonify({'error': str(exc), 'code': 'LINEAGE_ERROR'})


    schema = (request.args.get('schema') or '').strip()
    name   = (request.args.get('name')   or '').strip()
    if not schema or not name:
        return jsonify({'error': 'schema and name required.'})
    ddl  = ddl_store.get_ddl(schema, name)
    if ddl is None:
        return jsonify({'error': f'DDL not found for {schema}.{name}.'})
    return jsonify({'schema': schema, 'name': name, 'ddl': ddl,
                    'meta': ddl_store.get_meta(schema, name)})


@app.route('/api/grants')
def api_grants():
    schema = (request.args.get('schema') or '').strip()
    name   = (request.args.get('name')   or '').strip()
    if not schema or not name:
        return jsonify({'error': 'schema and name required.'})
    grants = ddl_store.get_grants(schema, name)
    return jsonify({'schema': schema, 'name': name, 'grants': grants, 'count': len(grants)})


# ── Row builder ───────────────────────────────────────────────────────────────
_TYPE_MAP = {
    'TABLE': 'TABLE', 'VIEW': 'VIEW', 'MATERIALIZED VIEW': 'MATERIALIZED VIEW',
    'PROCEDURE': 'PROCEDURE', 'FUNCTION': 'FUNCTION', 'EXTERNAL TABLE': 'EXTERNAL TABLE',
}

def _build_ui_rows():
    import re as _re
    rows = []
    for obj in ddl_store.all_objects():
        schema   = obj['schema_name']
        name     = obj['object_name']
        meta     = obj.get('meta', {})
        obj_type = _TYPE_MAP.get(meta.get('object_type', '').upper(), '')
        if not obj_type:
            continue
        owner    = obj.get('owner') or ddl_store.get_owner(schema, name) or ''
        ddl      = ddl_store.get_ddl(schema, name) or ''
        grants   = ddl_store.get_grants(schema, name)

        # Append ALTER OWNER where missing
        has_alter = bool(_re.search(r'ALTER\s+\S+.*owner\s+to\s+', ddl, _re.I))
        obj_owner = obj.get('owner', '')
        if obj_owner and not has_alter and ddl:
            q = f'"{schema}".{name}'
            if obj_type == 'VIEW':
                ddl = ddl.rstrip() + f'\n\nALTER VIEW {q} owner to {obj_owner};'
            elif obj_type == 'MATERIALIZED VIEW':
                ddl = ddl.rstrip() + f'\n\nALTER MATERIALIZED VIEW {q} owner to {obj_owner};'
            elif obj_type in ('PROCEDURE', 'FUNCTION'):
                ddl = ddl.rstrip() + f'\n\nALTER PROCEDURE {q}() owner to {obj_owner};'

        # Clean and append grants
        if grants:
            clean = []
            for g in grants:
                g2 = _re.sub(r'SET\s+SESSION\s+AUTHORIZATION\s+[^\s;]+\s*;\s*', '', g, flags=_re.I)
                g2 = _re.sub(r'RESET\s+SESSION\s+AUTHORIZATION\s*;?\s*', '', g2, flags=_re.I)
                g2 = g2.strip()
                if g2 and not g2.upper().startswith('GRANT'):
                    g2 = 'GRANT ' + g2
                if g2:
                    clean.append(g2)
            full_ddl = ddl + ('\n\n-- Grants\n' + '\n'.join(clean) if clean else '')
        else:
            full_ddl = ddl

        rows.append({
            'schema_name': schema, 'object_name': name, 'object_type': obj_type,
            'owner': owner, 'dist_style': '', 'dist_key': '', 'sort_keys': '',
            'approx_row_count': '', 'size_mb': '', 'definition': full_ddl,
            'refs': [], 'writes': [], 'full_ddl': True, 'grants': grants,
        })
    return rows


if __name__ == '__main__':
    print('\n  Redshift Lens\n  http://localhost:5000\n')
    app.run(debug=False, port=5000, host='0.0.0.0')
