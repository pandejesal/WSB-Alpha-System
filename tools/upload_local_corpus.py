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
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import requests
import stream_upload_drive as sud
import stream_upload_more as sumo

LOCAL_ROOT = Path.home() / "My Drive" / "WSB-Alpha-Data"


def find_or_create_folder(session, tok, parent_id: str, name: str) -> str:
    q = (f"name='{name}' and mimeType='application/vnd.google-apps.folder' "
         f"and '{parent_id}' in parents and trashed=false")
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


def upload_tree(session, tok, root_folder_id: str) -> tuple[int, int, int]:
    """Upload LOCAL_ROOT recursively. Returns (uploaded, skipped, failed)."""
    uploaded = skipped = failed = 0
    # map local dir -> api folder id, built top-down
    dir_map: dict[Path, str] = {LOCAL_ROOT: root_folder_id}

    def api_folder_for(local_dir: Path) -> str:
        if local_dir in dir_map:
            return dir_map[local_dir]
        parent = api_folder_for(local_dir.parent)
        fid = find_or_create_folder(session, tok, parent, local_dir.name)
        dir_map[local_dir] = fid
        return fid

    files = sorted(p for p in LOCAL_ROOT.rglob("*") if p.is_file())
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
                                 f"fetcher corpus {p.relative_to(LOCAL_ROOT)}")
            uploaded += 1
            print(f"  [ok] {p.relative_to(LOCAL_ROOT)} {size/1e6:.1f} MB "
                  f"({uploaded} up, {skipped} skip)", flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  [FAIL] {p} : {str(exc)[:160]}", flush=True)
    return uploaded, skipped, failed


def verify_tree(session, tok, root_folder_id: str) -> tuple[int, list[str]]:
    """Check every local file exists server-side with the same size."""
    dir_map: dict[Path, str] = {LOCAL_ROOT: root_folder_id}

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
    files = sorted(p for p in LOCAL_ROOT.rglob("*") if p.is_file())
    for p in files:
        fid = api_folder_for(p.parent)
        if fid is None:
            mismatches.append(f"{p.relative_to(LOCAL_ROOT)}: folder missing")
            continue
        have = sud.existing_file(session, tok, fid, p.name)
        if have != p.stat().st_size:
            mismatches.append(f"{p.relative_to(LOCAL_ROOT)}: local={p.stat().st_size} server={have}")
    return len(files), mismatches


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--delete-local", action="store_true",
                    help="delete local copies after successful verification")
    args = ap.parse_args()

    if not LOCAL_ROOT.exists():
        print(f"local corpus absent: {LOCAL_ROOT}")
        return 1
    tok = sud.load_token()
    session = requests.Session()
    root_id = sumo.find_data_folder(session, tok)
    print(f"target folder: {root_id}", flush=True)

    up, skip, failed = upload_tree(session, tok, root_id)
    print(f"upload done: uploaded={up} skipped={skip} failed={failed}", flush=True)

    total, mismatches = verify_tree(session, tok, root_id)
    print(f"verify: {total} local files, {len(mismatches)} mismatches", flush=True)
    for m in mismatches[:20]:
        print(f"  MISMATCH {m}", flush=True)
    if mismatches or failed:
        print("NOT SAFE TO DELETE LOCAL COPIES", flush=True)
        return 1

    if args.delete_local:
        files = sorted((p for p in LOCAL_ROOT.rglob("*") if p.is_file()),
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
