"""
profile_manager.py — Redshift Lens profile persistence.

Folder layout:
  metadata_profiles/
    <profile_name>/
      sources/          ← original JSON exports (copied in on create)
      manifest.json     ← profile metadata (name, created, files, stats)

On Open: re-run ddl_loader.load_all(sources/) to rebuild the in-memory store.
"""

from pathlib import Path
import json, shutil, time, re

HERE = Path(__file__).parent
PROFILES_ROOT = HERE / 'metadata_profiles'


# ── helpers ───────────────────────────────────────────────────────────────────

def _slug(name: str) -> str:
    """Make a filesystem-safe folder name from a profile name."""
    s = re.sub(r'[^\w\s-]', '', name.strip()).strip()
    return re.sub(r'[\s]+', '_', s).lower() or 'profile'


def _profile_dir(name: str) -> Path:
    return PROFILES_ROOT / _slug(name)


def _read_manifest(profile_dir: Path) -> dict:
    mf = profile_dir / 'manifest.json'
    if mf.exists():
        try:
            return json.loads(mf.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {}


# ── public API ────────────────────────────────────────────────────────────────

def list_profiles() -> list:
    """Return all profiles with their manifest data, sorted by last_opened desc."""
    if not PROFILES_ROOT.exists():
        return []
    profiles = []
    for d in sorted(PROFILES_ROOT.iterdir()):
        if d.is_dir():
            mf = _read_manifest(d)
            if mf:
                profiles.append(mf)
    profiles.sort(key=lambda p: p.get('last_opened', 0), reverse=True)
    return profiles


def create_profile(name: str, file_bytes_list: list) -> dict:
    """
    Create a new profile.
    file_bytes_list: list of (filename, bytes) tuples.
    Returns the manifest dict.
    """
    slug = _slug(name)
    pdir = PROFILES_ROOT / slug
    sources_dir = pdir / 'sources'

    # If a profile with this slug already exists, archive it
    if pdir.exists():
        shutil.rmtree(pdir)

    sources_dir.mkdir(parents=True, exist_ok=True)

    saved_files = []
    for fname, fbytes in file_bytes_list:
        safe_name = Path(fname).name
        dest = sources_dir / safe_name
        dest.write_bytes(fbytes)
        saved_files.append({'name': safe_name, 'size': len(fbytes)})

    manifest = {
        'name':         name,
        'slug':         slug,
        'created_at':   int(time.time()),
        'last_opened':  int(time.time()),
        'files':        saved_files,
        'object_count': 0,   # updated after loading
    }
    (pdir / 'manifest.json').write_text(
        json.dumps(manifest, indent=2), encoding='utf-8'
    )
    return manifest


def open_profile(slug: str) -> tuple:
    """
    Load a profile's sources into the DDL store.
    Returns (manifest, load_result) or raises FileNotFoundError.
    """
    import ddl_loader, ddl_store

    pdir = PROFILES_ROOT / slug
    if not pdir.exists():
        raise FileNotFoundError(f'Profile "{slug}" not found.')

    sources_dir = pdir / 'sources'
    if not sources_dir.exists():
        raise FileNotFoundError(f'Profile "{slug}" has no source files.')

    # Clear existing store and reload
    ddl_store.clear()
    result = ddl_loader.load_all(str(sources_dir))

    # Update manifest
    mf = _read_manifest(pdir)
    mf['last_opened']  = int(time.time())
    mf['object_count'] = result['store_stats'].get('ddl_objects', 0)
    (pdir / 'manifest.json').write_text(
        json.dumps(mf, indent=2), encoding='utf-8'
    )
    return mf, result


def delete_profile(slug: str) -> bool:
    pdir = PROFILES_ROOT / slug
    if pdir.exists():
        shutil.rmtree(pdir)
        return True
    return False


def update_object_count(slug: str, count: int):
    pdir = PROFILES_ROOT / slug
    mf = _read_manifest(pdir)
    if mf:
        mf['object_count'] = count
        (pdir / 'manifest.json').write_text(
            json.dumps(mf, indent=2), encoding='utf-8'
        )
