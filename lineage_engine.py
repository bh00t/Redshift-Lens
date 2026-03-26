"""
lineage_engine.py — Redshift Lens Data Lineage Analyser
========================================================
Builds a correct upstream/downstream lineage graph from DDL.

Key design decisions:
  - UPSTREAM  = objects that INSERT INTO / UPDATE / TRUNCATE this object
  - DOWNSTREAM = objects that SELECT FROM / JOIN this object
  - Excludes infrastructure/logging tables (audit_detail, error_log etc.)
    that appear in almost every SP — these pollute lineage with false edges
  - Correct BFS: upstream and downstream are separate passes from the root
  - Level assignment: simple BFS distance from root (negative=up, positive=down)
  - Schema-qualified names handled: "schema"."table" or schema.table
"""

from __future__ import annotations
import re
from collections import deque

# ── Infrastructure/logging tables excluded from lineage ──────────────────────
# These are audit/logging/control overhead tables that appear in almost every
# SP as side-effect writes — they are NOT business lineage.
import re as _re
_INFRA_PATTERNS = [
    r'^audit_detail', r'^audit_job', r'^audit_incr', r'^error_log',
    r'^info_msg_log', r'^notification_track', r'^notification_config',
    r'^missing_cases_hist',
]

def _is_infra(name: str) -> bool:
    n = name.lower()
    return any(_re.match(p, n) for p in _INFRA_PATTERNS)

# ── DDL helpers ───────────────────────────────────────────────────────────────

def _clean(ddl: str) -> str:
    ddl = ddl.replace('\r\n', '\n').replace('\r', '\n')
    ddl = re.sub(r'--[^\n]*', ' ', ddl)
    ddl = re.sub(r'/\*.*?\*/', ' ', ddl, flags=re.S)
    return re.sub(r'[ \t]+', ' ', ddl)

def _strip_strings(ddl: str) -> tuple[str, list[str]]:
    strings: list[str] = []
    def repl(m):
        strings.append(m.group(1))
        return f' __STR_{len(strings)-1}__ '
    return re.sub(r"'([^']*)'", repl, ddl), strings

# Match optional schema.name or bare name (handles quoted identifiers)
_OBJ = r'(?:"?[\w-]+"?\.)?(?:"?([\w]+)"?)'

def _extract_ctes(ddl: str) -> set[str]:
    return {m.group(1).lower()
            for m in re.finditer(r'\bwith\s+(\w+)\s+as\s*\(', ddl, re.I)}

def _extract_temps(ddl: str) -> set[str]:
    result = set()
    for m in re.finditer(
            r'\bcreate\s+(?:temp|temporary)\s+table\s+(?:if\s+not\s+exists\s+)?' + _OBJ,
            ddl, re.I):
        if m.group(1):
            result.add(m.group(1).lower())
    return result

def _resolve_vars(ddl: str, strings: list[str]) -> dict[str, str]:
    """Map variable name → table name from SELECT 'tbl' INTO var / var := 'tbl'"""
    mapping: dict[str, str] = {}
    def val(ph: str) -> str | None:
        m = re.match(r'__STR_(\d+)__', ph.strip())
        if not m: return None
        v = strings[int(m.group(1))].strip().split('.')[-1]  # take table part
        return v.lower() if re.match(r'^\w+$', v) else None

    for m in re.finditer(r'\bselect\s+(__STR_\d+__)\s+into\s+(\w+)', ddl, re.I):
        v = val(m.group(1))
        if v: mapping[m.group(2).lower()] = v
    for m in re.finditer(r'\b(\w+)\s*:?=\s*(__STR_\d+__)', ddl, re.I):
        v = val(m.group(2))
        if v: mapping[m.group(1).lower()] = v
    return mapping

def _extract_refs(ddl: str, self_name: str, known: dict,
                  temps: set, ctes: set, vars: dict,
                  infra: set) -> dict[str, set[str]]:
    """Extract reads and writes, resolving variables, excluding infra/temp/CTE/self."""
    exclude = temps | ctes | {self_name.lower()} | infra

    def resolve(raw: str) -> str | None:
        n = raw.lower()
        if n in exclude: return None
        if n in known: return n
        r = vars.get(n)
        if r and r in known and r not in exclude: return r
        return None

    reads: set[str] = set()
    writes: set[str] = set()

    for m in re.finditer(r'\b(?:from|join)\s+' + _OBJ, ddl, re.I):
        if m.group(1):
            r = resolve(m.group(1))
            if r: reads.add(r)

    for m in re.finditer(
            r'\b(?:insert\s+into|update|truncate\s+(?:table\s+)?)\s*' + _OBJ,
            ddl, re.I):
        if m.group(1):
            w = resolve(m.group(1))
            if w: writes.add(w)

    reads -= writes
    return {'reads': reads, 'writes': writes}

# ── Public API ────────────────────────────────────────────────────────────────

def _known_name_set(all_rows: list[dict]) -> dict[str, dict]:
    result = {}
    for r in all_rows:
        n = (r.get('object_name') or '').lower()
        if n and len(n) > 1:
            result[n] = r
    return result

def _build_ref_cache(all_rows: list[dict], known: dict) -> tuple[dict, set]:
    """
    Returns (ref_cache, infra_names).
    ref_cache: {schema__name: {reads, writes}}
    infra_names: tables written by many SPs — excluded from lineage
    """
    # First pass: count write-targets to find infrastructure tables
    write_counts: dict[str, int] = {}
    raw_cache: dict[str, dict] = {}

    for row in all_rows:
        ot = (row.get('object_type') or '').upper()
        if ot not in ('VIEW', 'MATERIALIZED VIEW', 'PROCEDURE', 'FUNCTION'):
            continue
        key = f"{row['schema_name']}__{row['object_name']}"
        ddl = _clean(row.get('definition') or '')
        ddl2, strings = _strip_strings(ddl)
        temps = _extract_temps(ddl2)
        ctes = _extract_ctes(ddl2)
        vmap = _resolve_vars(ddl2, strings)
        # Collect raw writes without infra filter first
        raw_writes: set[str] = set()
        for m in re.finditer(
                r'\b(?:insert\s+into|update|truncate\s+(?:table\s+)?)\s*' + _OBJ,
                ddl2, re.I):
            if m.group(1):
                n = m.group(1).lower()
                if n in known and n not in temps and n not in ctes:
                    rn = vmap.get(n, n)
                    if rn in known:
                        raw_writes.add(rn)
                        write_counts[rn] = write_counts.get(rn, 0) + 1
        raw_cache[key] = {'row': row, 'ddl2': ddl2, 'strings': strings,
                          'temps': temps, 'ctes': ctes, 'vmap': vmap}

    # Identify infrastructure tables by name pattern (logging/audit/control overhead)
    infra = {nm for nm in write_counts if _is_infra(nm)}

    # Second pass: build proper ref_cache excluding infra
    cache: dict[str, dict] = {}
    for key, rc in raw_cache.items():
        cache[key] = _extract_refs(
            rc['ddl2'], rc['row']['object_name'], known,
            rc['temps'], rc['ctes'], rc['vmap'], infra)

    return cache, infra


def build_lineage(root_row: dict, all_rows: list[dict],
                  ref_cache: dict | None = None,
                  infra: set | None = None,
                  max_depth: int = 999) -> dict:
    """
    Build upstream/downstream lineage graph.
    Upstream  = who writes INTO root (INSERT/UPDATE/TRUNCATE)
    Downstream = who reads FROM root (SELECT FROM/JOIN)

    Levels: 0 = root, -N = N hops upstream, +N = N hops downstream
    """
    known = _known_name_set(all_rows)
    if ref_cache is None:
        ref_cache, infra = _build_ref_cache(all_rows, known)
    if infra is None:
        infra = set()

    root_nm   = root_row['object_name'].lower()
    root_schema = root_row['schema_name']
    root_key  = f"{root_schema}__{root_row['object_name']}"

    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    edge_keys: set[str] = set()

    def add_node(row: dict, level: int, role: str) -> str:
        nid = f"{row['schema_name']}__{row['object_name']}"
        if nid not in nodes:
            nodes[nid] = {
                'id':     nid,
                'schema': row['schema_name'],
                'name':   row['object_name'],
                'type':   (row.get('object_type') or 'TABLE').upper(),
                'role':   role,
                'level':  level,
            }
        return nid

    def add_edge(fid: str, tid: str, rel: str):
        k = f"{fid}→{tid}"
        if k not in edge_keys:
            edge_keys.add(k)
            edges.append({'from': fid, 'to': tid, 'rel': rel})

    root_nid = add_node(root_row, 0, 'self')

    # ── UPSTREAM BFS: who writes INTO nodes at each level ─────────────────────
    up_queue = deque([(root_row, 0)])
    up_visited = {root_key}

    while up_queue:
        cur_row, depth = up_queue.popleft()
        if depth >= max_depth:
            continue
        cur_nm  = cur_row['object_name'].lower()
        cur_nid = f"{cur_row['schema_name']}__{cur_row['object_name']}"

        for r in all_rows:
            ot = (r.get('object_type') or '').upper()
            if ot not in ('PROCEDURE', 'FUNCTION', 'VIEW', 'MATERIALIZED VIEW'):
                continue
            rkey = f"{r['schema_name']}__{r['object_name']}"
            rc = ref_cache.get(rkey, {})
            if cur_nm in rc.get('writes', set()):
                up_nid = add_node(r, -(depth + 1), 'upstream')
                add_edge(up_nid, cur_nid, 'WRITES_TO')
                if rkey not in up_visited:
                    up_visited.add(rkey)
                    up_queue.append((r, depth + 1))

    # ── DOWNSTREAM BFS: who reads FROM nodes at each level ────────────────────
    # Works for both views/procs (which read) and tables (which are read from).
    # When a SP writes to a table, we continue from that table.
    down_queue = deque([(root_row, 0)])
    down_visited = {root_key}

    while down_queue:
        cur_row, depth = down_queue.popleft()
        if depth >= max_depth:
            continue
        cur_nm  = cur_row['object_name'].lower()
        cur_nid = f"{cur_row['schema_name']}__{cur_row['object_name']}"
        cur_ot  = (cur_row.get('object_type') or '').upper()

        # Step A: find objects that directly READ FROM current node (FROM/JOIN)
        for r in all_rows:
            ot = (r.get('object_type') or '').upper()
            if ot not in ('PROCEDURE', 'FUNCTION', 'VIEW', 'MATERIALIZED VIEW'):
                continue
            rkey = f"{r['schema_name']}__{r['object_name']}"
            rc = ref_cache.get(rkey, {})
            if cur_nm in rc.get('reads', set()):
                dn_nid = add_node(r, depth + 1, 'downstream')
                add_edge(cur_nid, dn_nid, 'READS_FROM')
                if rkey not in down_visited:
                    down_visited.add(rkey)
                    down_queue.append((r, depth + 1))

        # Step B: if current node is a proc/view/func, follow its WRITE targets
        # so we can continue tracing from the tables it writes to
        cur_key = f"{cur_row['schema_name']}__{cur_row['object_name']}"
        cur_rc = ref_cache.get(cur_key, {})
        for tgt_nm in cur_rc.get('writes', set()):
            tgt_row = known.get(tgt_nm)
            if not tgt_row:
                continue
            tgt_nid = add_node(tgt_row, depth + 1, 'downstream')
            add_edge(cur_nid, tgt_nid, 'WRITES_TO')
            tkey = f"{tgt_row['schema_name']}__{tgt_row['object_name']}"
            if tkey not in down_visited:
                down_visited.add(tkey)
                down_queue.append((tgt_row, depth + 1))

    up   = [n for n in nodes.values() if n['role'] == 'upstream']
    down = [n for n in nodes.values() if n['role'] == 'downstream']
    depth_actual = max((abs(n['level']) for n in nodes.values()), default=0)

    return {
        'root':             {'schema': root_schema, 'name': root_row['object_name'],
                             'type': root_row.get('object_type','TABLE').upper()},
        'nodes':            list(nodes.values()),
        'edges':            edges,
        'upstream_count':   len(up),
        'downstream_count': len(down),
        'depth':            depth_actual,
    }


def build_lineage_for_all(all_rows: list[dict]) -> dict[str, dict]:
    """Pre-compute lineage for all objects."""
    known = _known_name_set(all_rows)
    ref_cache, infra = _build_ref_cache(all_rows, known)
    result = {}
    for row in all_rows:
        ot = (row.get('object_type') or '').upper()
        if ot not in ('TABLE', 'VIEW', 'MATERIALIZED VIEW',
                      'PROCEDURE', 'FUNCTION', 'EXTERNAL TABLE'):
            continue
        key = f"{row['schema_name']}__{row['object_name']}"
        result[key] = build_lineage(row, all_rows, ref_cache=ref_cache, infra=infra)
    return result
