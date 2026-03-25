from lens_log import log
"""
ddl_loader.py
=============
Parses JSON -> sql_assembler -> ddl_store. That's it.

load_file(path)         -- from disk (startup preload from ./data/)
load_bytes(raw, fname)  -- from uploaded bytes (/upload-ddl route)
load_all(dir)           -- scan a directory and load every .json found
"""

import json
from pathlib import Path
import sql_assembler
import ddl_store

_WRAPPERS = ('Records', 'records', 'rows', 'data', 'results', 'items')


def load_bytes(raw_bytes: bytes, filename: str) -> dict:
    try:
        rows = _parse(raw_bytes.decode('utf-8', errors='replace'))
    except Exception as e:
        return {'file': filename, 'type': 'ERROR', 'error': str(e)}
    return _process(rows, filename)


def load_file(path: str) -> dict:
    fname = Path(path).name
    try:
        rows = _parse(open(path, encoding='utf-8', errors='replace').read())
    except Exception as e:
        return {'file': fname, 'type': 'ERROR', 'error': str(e)}
    return _process(rows, fname)


def load_all(data_dir: str = '.') -> dict:
    files   = sorted(Path(data_dir).glob('*.json'))
    details = [load_file(str(fp)) for fp in files]
    return {
        'files_found':  len(files),
        'files_loaded': sum(1 for d in details if d['type'] not in ('ERROR','UNKNOWN')),
        'details':      details,
        'store_stats':  ddl_store.stats(),
    }


def _process(rows, filename):
    if not rows:
        return {'file': filename, 'type': 'UNKNOWN', 'error': 'empty or unrecognised'}
    file_type, objects = sql_assembler.assemble(rows)
    if file_type == 'UNKNOWN':
        return {'file': filename, 'type': 'UNKNOWN',
                'error': 'Unrecognised format — not a TABLE/VIEW/SP/GRANT export'}
    counts = ddl_store.load_objects(objects)
    return {
        'file':         filename,
        'type':         file_type,
        'loaded':       counts['ddl_added'],
        'grants_added': counts['grants_added'],
        'store_stats':  ddl_store.stats(),
    }


def _parse(text):
    data = json.loads(text)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in _WRAPPERS:
            if k in data and isinstance(data[k], list):
                return data[k]
        return [data] if data else []
    return []
