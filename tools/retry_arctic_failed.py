"""Retry failed Arctic Shift month windows from the batch-2 manifest.

The batch-2 run recorded 54 HTTP-422 failures (whole-month queries the API
rejected). This script re-queries each failed month as four weekly windows
(limit=100 each), dedupes records by id, and uploads the merged sample under
the original name. Sources already present in Drive are skipped.

Usage: python tools/retry_arctic_failed.py
"""

from __future__ import annotations

import gzip
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests
import stream_upload_drive as sud
import stream_upload_more as sumo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
MANIFEST = ROOT / "docs" / "data" / "external-data-manifest-batch2.json"
OUT = ROOT / "docs" / "data" / "external-data-manifest-batch2-arctic-retry.json"
TMPDIR = Path(os.environ.get("TEMP", str(Path.home()))) / "wsb-stream"
NAME_RE = re.compile(r"^arctic_(stocks|options|investing)_(posts|comments)_(\d{4})-(\d{2})\.json\.gz$")


def weekly_windows(year: int, month: int):
    start = date(year, month, 1)
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    edges = [start + timedelta(days=d) for d in (0, 7, 14, 21)] + [nxt]
    return [(edges[i].isoformat(), edges[i + 1].isoformat()) for i in range(4)]


def fetch_window(session, kind, sub, after, before):
    url = (f"https://arctic-shift.photon-reddit.com/api/{kind}/search"
           f"?subreddit={sub}&after={after}&before={before}&limit=100&sort=asc")
    r = session.get(url, headers=sud.SEC_UA, timeout=90)
    r.raise_for_status()
    payload = r.json()
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    return data if isinstance(data, list) else []


def main() -> int:
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    failed = [e for e in doc["entries"] if e["status"] == "failed"]
    print(f"failed windows to retry: {len(failed)}", flush=True)
    tok = sud.load_token()
    session = requests.Session()
    folder_id = sumo.find_data_folder(session, tok)
    TMPDIR.mkdir(parents=True, exist_ok=True)
    results = []
    ok = still_failed = 0
    for e in failed:
        m = NAME_RE.match(e["name"])
        if not m:
            print(f"  [skip-parse] {e['name']}", flush=True)
            continue
        sub, kind, year, month = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
        if sud.existing_file(session, tok, folder_id, e["name"]) is not None:
            results.append({"name": e["name"], "status": "skipped_exists"})
            continue
        records, seen, window_failures = [], set(), 0
        for after, before in weekly_windows(year, month):
            try:
                batch = fetch_window(session, kind, sub, after, before)
            except Exception as exc:  # noqa: BLE001
                window_failures += 1
                print(f"  [window-fail] {e['name']} {after}: {str(exc)[:100]}", flush=True)
            else:
                for rec in batch:
                    key = rec.get("id") if isinstance(rec, dict) else None
                    if key is not None:
                        if key in seen:
                            continue
                        seen.add(key)
                    records.append(rec)
            time.sleep(0.2)
        if not records and window_failures:
            still_failed += 1
            results.append({"name": e["name"], "status": "failed",
                            "note": f"all windows failed ({window_failures}/4)"})
            print(f"  [failed] {e['name']}", flush=True)
            continue
        blob = gzip.compress(json.dumps(records).encode("utf-8"), compresslevel=6)
        tmp = TMPDIR / e["name"]
        tmp.write_bytes(blob)
        sud.resumable_upload(session, tok, folder_id, e["name"], tmp,
                             f"Arctic Shift r/{sub} {kind} {year}-{month:02d} weekly-retry sample")
        tmp.unlink(missing_ok=True)
        ok += 1
        results.append({"name": e["name"], "status": "ok", "records": len(records),
                        "window_failures": window_failures})
        print(f"  [ok] {e['name']} {len(records)} records ({window_failures} window failures)", flush=True)
    OUT.write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")
    print(f"DONE retry ok={ok} still_failed={still_failed} manifest={OUT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
