"""
ddl_store.py — In-memory DDL + grant registry.
"""

_ddl    = {}
_grants = {}
_meta   = {}
_owner  = {}        # object-level owner: schema.name -> owner
_schema_owner = {}  # schema-level owner fallback: schema -> owner


def _key(schema, name):
    return f"{schema.strip().lower()}.{name.strip().lower()}"


def load_objects(objects: list) -> dict:
    ddl_added = grants_added = 0
    for obj in objects:
        schema = obj.get('schema', '')
        name   = obj.get('name',   '')
        if not schema or not name:
            continue
        k = _key(schema, name)
        if obj.get('object_type') == 'GRANT':
            _grants.setdefault(k, []).append(obj['ddl'])
            grants_added += 1
            # Store objowner — object-level and schema-level
            objowner = obj.get('meta', {}).get('objowner', '').strip()
            if objowner:
                if k not in _owner:
                    _owner[k] = objowner
                # Schema-level: only set if schema is unambiguous (one owner)
                sl = schema.strip().lower()
                if sl not in _schema_owner:
                    _schema_owner[sl] = objowner
                elif _schema_owner[sl] != objowner:
                    _schema_owner[sl] = '__mixed__'
        else:
            _ddl[k]  = obj['ddl']
            _meta[k] = obj.get('meta', {})
            _meta[k]['object_type'] = obj.get('object_type', '')
            owner = obj.get('meta', {}).get('owner', '').strip()
            if owner:
                _owner[k] = owner
            ddl_added += 1
    return {'ddl_added': ddl_added, 'grants_added': grants_added}


def get_ddl(schema, name):
    return _ddl.get(_key(schema, name))


def get_grants(schema, name):
    return _grants.get(_key(schema, name), [])


def get_meta(schema, name):
    return _meta.get(_key(schema, name), {})


def get_owner(schema, name):
    """
    Return owner for any object.
    Priority: object-level (from meta or grant objowner)
              → schema-level fallback (when schema has one consistent owner)
    """
    k = _key(schema, name)
    # 1. Object-level
    if k in _owner:
        return _owner[k]
    # 2. Schema-level fallback (only when unambiguous)
    sl = schema.strip().lower()
    so = _schema_owner.get(sl, '')
    if so and so != '__mixed__':
        return so
    return ''


def all_objects():
    result = []
    for k, ddl in _ddl.items():
        schema, name = k.split('.', 1)
        meta  = _meta.get(k, {})
        owner = get_owner(schema, name)
        result.append({
            'schema_name': schema,
            'object_name': name,
            'object_type': meta.get('object_type', ''),
            'owner':       owner,
            'meta':        meta,
        })
    return result


def stats():
    return {
        'ddl_objects':   len(_ddl),
        'grant_objects': len(_grants),
        'total_grants':  sum(len(v) for v in _grants.values()),
    }


def clear():
    _ddl.clear()
    _grants.clear()
    _meta.clear()
    _owner.clear()
    _schema_owner.clear()
