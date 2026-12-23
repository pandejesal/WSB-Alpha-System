"""API-upload the local fetcher corpus in My Drive\\WSB-Alpha-Data to Drive.

The bounded corpus (405 MB, 353 files) was copied into My Drive for DriveFS
sync, but DriveFS never uploaded it server-side. This script uploads the
tree into the same WSB-Alpha-Data folder the streaming scripts use,
mirroring subdirectories, streaming each local file in 8 MB chunks (no temp
copies), and skipping files already present with the same size.

Deletion of local copies happens ONLY with --delete-local AND only after a
post-upload verification pass confirms every local file exists server-side
with identical size. DriveFS propagation is not involved: these local files
have no server counterparts until this script creates them.

Usage:
  python tools/upload_local_corpus.py                # upload + verify
  python tools/upload_local_corpus.py --delete-local # upload, verify, delete local
"""

from __future__ import annotations

import argparse
import fnmatch
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import requests
import stream_upload_drive as sud
import stream_upload_more as sumo

LOCAL_ROOT = Path.home() / "My Drive" / "WSB-Alpha-Data"

# Directory names excluded anywhere in the tree (caches, venvs, agent state,
# live-state dirs). "cache" is deliberate: data/cache (duckdb/parquet) and
# database/cache regenerate from scripts and must never be uploaded.
DEFAULT_EXCLUDE_DIRS = {
    ".git", ".venv", "__pycache__", ".swarm", ".harness", ".opencode",
    ".kilo", ".pytest_cache", ".ruff_cache", "node_modules", ".obsidian",
    "scrape_cache", "_orphan", "cache",
}


def is_excluded(p: Path, root: Path, exclude_dirs: set[str],
                exclude_rels: tuple[str, ...]) -> bool:
    rel = p.relative_to(root)
    if any(part in exclude_dirs for part in rel.parts):
        return True
    rp = rel.as_posix()
    if any(rp == x or rp.startswith(x + "/") for x in exclude_rels):
        return True
    if p.name.startswith(".env"):
        return True
    if p.suffix == ".pyc":
        return True
    if fnmatch.fnmatch(p.name, "*.bak-*") or p.name.endswith(".bak"):
        return True
    if p.name.endswith(".lock"):
        return True
    return "SUPERSEDED-" in p.name


def iter_files(root: Path, exclude_dirs: set[str],
               exclude_rels: tuple[str, ...]) -> list[Path]:
    return sorted(p for p in root.rglob("*")
                  if p.is_file() and not is_excluded(p, root, exclude_dirs, exclude_rels))


def _drive_query_literal(value: str) -> str:
    """Escape a value embedded in a Drive v3 query string literal."""
    return value.replace("\\", "\\\\").replace("'", "\\'")


def find_or_create_folder(session, tok, parent_id: str, name: str) -> str:
    q = (f"name='{_drive_query_literal(name)}' and mimeType='application/vnd.google-apps.folder' "
         f"and '{_drive_query_literal(parent_id)}' in parents and trashed=false")
    r = sud.api(session, tok, "GET", "https://www.googleapis.com/drive/v3/files",
                params={"q": q, "fields": "files(id,name)", "spaces": "drive"})
    r.raise_for_status()
    files = r.json().get("files", [])
    if files:
        return files[0]["id"]
    r = sud.api(session, tok, "POST", "https://www.googleapis.com/drive/v3/files",
                json={"name": name,
                      "mimeType": "application/vnd.google-apps.folder",
                      "parents": [parent_id]})
    r.raise_for_status()
    return r.json()["id"]


def upload_tree(session, tok, root: Path, root_folder_id: str,
                exclude_dirs: set[str], exclude_rels: tuple[str, ...]) -> tuple[int, int, int]:
    """Upload root recursively. Returns (uploaded, skipped, failed)."""
    uploaded = skipped = failed = 0
    # map local dir -> api folder id, built top-down
    dir_map: dict[Path, str] = {root: root_folder_id}

    def api_folder_for(local_dir: Path) -> str:
        if local_dir in dir_map:
            return dir_map[local_dir]
        parent = api_folder_for(local_dir.parent)
        fid = find_or_create_folder(session, tok, parent, local_dir.name)
        dir_map[local_dir] = fid
        return fid

    files = iter_files(root, exclude_dirs, exclude_rels)
    print(f"local files to upload: {len(files)}", flush=True)
    for p in files:
        folder_id = api_folder_for(p.parent)
        size = p.stat().st_size
        have = sud.existing_file(session, tok, folder_id, p.name)
        if have is not None and have == size:
            skipped += 1
            continue
        try:
            sud.resumable_upload(session, tok, folder_id, p.name, p,
                                 f"corpus {p.relative_to(root)}")
            uploaded += 1
            print(f"  [ok] {p.relative_to(root)} {size/1e6:.1f} MB "
                  f"({uploaded} up, {skipped} skip)", flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  [FAIL] {p} : {str(exc)[:160]}", flush=True)
    return uploaded, skipped, failed


def verify_tree(session, tok, root: Path, root_folder_id: str,
                exclude_dirs: set[str], exclude_rels: tuple[str, ...]) -> tuple[int, list[str]]:
    """Check every local file exists server-side with the same size."""
    dir_map: dict[Path, str] = {root: root_folder_id}

    def api_folder_for(local_dir: Path) -> str | None:
        if local_dir in dir_map:
            return dir_map[local_dir]
        parent = api_folder_for(local_dir.parent)
        if parent is None:
            return None
        q = (f"name='{local_dir.name}' and mimeType='application/vnd.google-apps.folder' "
             f"and '{parent}' in parents and trashed=false")
        r = sud.api(session, tok, "GET", "https://www.googleapis.com/drive/v3/files",
                    params={"q": q, "fields": "files(id)", "spaces": "drive"})
        r.raise_for_status()
        files = r.json().get("files", [])
        if not files:
            return None
        dir_map[local_dir] = files[0]["id"]
        return files[0]["id"]

    mismatches: list[str] = []
    files = iter_files(root, exclude_dirs, exclude_rels)
    for p in files:
        fid = api_folder_for(p.parent)
        if fid is None:
            mismatches.append(f"{p.relative_to(root)}: folder missing")
            continue
        have = sud.existing_file(session, tok, fid, p.name)
        if have != p.stat().st_size:
            mismatches.append(f"{p.relative_to(root)}: local={p.stat().st_size} server={have}")
    return len(files), mismatches


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=LOCAL_ROOT,
                    help="local tree to upload (default: legacy My Drive corpus)")
    ap.add_argument("--dest", default="",
                    help="subfolder path under WSB-Alpha-Data to mirror root into, "
                         "e.g. WSB-Alpha-System/01-Code/src (default: corpus root)")
    ap.add_argument("--exclude-dir", action="append", default=[],
                    help="additional directory name to exclude (repeatable)")
    ap.add_argument("--exclude-relpath", action="append", default=[],
                    help="additional root-relative path prefix to exclude (repeatable)")
    ap.add_argument("--dry-run", action="store_true",
                    help="list files/sizes that would upload; touch nothing")
    ap.add_argument("--delete-local", action="store_true",
                    help="delete local copies after verification (legacy corpus root only)")
    args = ap.parse_args()

    root: Path = args.root
    if not root.exists():
        print(f"root absent: {root}")
        return 1
    if args.delete_local and root.resolve() != LOCAL_ROOT.resolve():
        print("REFUSING --delete-local: only allowed for the legacy corpus root")
        return 2
    exclude_dirs = DEFAULT_EXCLUDE_DIRS | set(args.exclude_dir)
    exclude_rels = tuple(args.exclude_relpath)

    if args.dry_run:
        files = iter_files(root, exclude_dirs, exclude_rels)
        total_mb = sum(p.stat().st_size for p in files) / 1e6
        print(f"DRY RUN root={root} dest=WSB-Alpha-Data/{args.dest or '.'} "
              f"files={len(files)} total={total_mb:.1f} MB")
        for p in files[:50]:
            print(f"  {p.relative_to(root)} ({p.stat().st_size} B)")
        if len(files) > 50:
            print(f"  ... and {len(files) - 50} more")
        return 0

    tok = sud.load_token()
    session = requests.Session()
    root_id = sumo.find_data_folder(session, tok)
    dest_id = root_id
    for seg in [s for s in args.dest.replace("\\", "/").split("/") if s]:
        dest_id = find_or_create_folder(session, tok, dest_id, seg)
    print(f"target folder: {dest_id} (root={root}, dest={args.dest or '.'})", flush=True)

    up, skip, failed = upload_tree(session, tok, root, dest_id, exclude_dirs, exclude_rels)
    print(f"upload done: uploaded={up} skipped={skip} failed={failed}", flush=True)

    total, mismatches = verify_tree(session, tok, root, dest_id, exclude_dirs, exclude_rels)
    print(f"verify: {total} local files, {len(mismatches)} mismatches", flush=True)
    for m in mismatches[:20]:
        print(f"  MISMATCH {m}", flush=True)
    if mismatches or failed:
        print("NOT SAFE TO DELETE LOCAL COPIES", flush=True)
        return 1

    if args.delete_local:
        files = sorted(iter_files(LOCAL_ROOT, exclude_dirs, exclude_rels),
                       key=lambda p: len(str(p)), reverse=True)
        freed = 0
        for p in files:
            freed += p.stat().st_size
            p.unlink()
        for d in sorted((p for p in LOCAL_ROOT.rglob("*") if p.is_dir()),
                        key=lambda p: len(str(p)), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass
        print(f"deleted {len(files)} local files, freed {freed/1e6:.1f} MB", flush=True)
    else:
        print("local copies retained (rerun with --delete-local to reclaim disk)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
