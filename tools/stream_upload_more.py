"""Batch-2 streaming uploads to Drive: CFTC COT, SEC 13F, Treasury, symbol
masters, NSE shareholding history, and more Reddit subreddits via Arctic Shift.

Reuses tools/stream_upload_drive.py for token/folder/resumable-upload
machinery. Every source streams source -> temp file -> Drive -> delete temp,
so local disk stays flat regardless of corpus size. Idempotent: files already
in the Drive folder (same name) are skipped.

Run AFTER the batch-1 upload finishes, to avoid bandwidth/API contention:
  python tools/stream_upload_drive.py upload   (batch 1)
  python tools/stream_upload_more.py            (batch 2)
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
import stream_upload_drive as sud

ROOT = Path(__file__).resolve().parent.parent

UA = sud.SEC_UA
TMPDIR = Path(os.environ.get("TEMP", str(Path.home()))) / "wsb-stream"
MANIFEST_OUT = ROOT / "docs" / "data" / "external-data-manifest-batch2.json"
entries: list[dict] = []


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record(source, name, url, nbytes, sha, status, note=""):
    e = {"source": source, "name": name, "url": url, "bytes": nbytes,
         "sha256": sha, "status": status, "note": note, "retrieved_at": now()}
    entries.append(e)
    print(f"  [{status}] {name} {nbytes/1024:.0f} KB {note}", flush=True)
    return e


def find_data_folder(session, tok) -> str:
    """Pick the WSB-Alpha-Data folder that already holds our corpus.

    Two same-named folders can exist (DriveFS-synced vs API-created); prefer
    the one containing MANIFEST.json (fetcher corpus) or a known FSDS file.
    """
    q = "name='WSB-Alpha-Data' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    r = sud.api(session, tok, "GET", "https://www.googleapis.com/drive/v3/files",
                params={"q": q, "fields": "files(id,name)", "spaces": "drive"})
    r.raise_for_status()
    folders = r.json().get("files", [])
    if not folders:
        return sud.find_folder(session, tok)
    if len(folders) == 1:
        return folders[0]["id"]
    for f in folders:
        for probe in ("MANIFEST.json", "fs_2026q3.zip"):
            if sud.existing_file(session, tok, f["id"], probe) is not None:
                print(f"  folder resolution: using {f['id']} (contains {probe})", flush=True)
                return f["id"]
    print(f"  folder resolution: {len(folders)} candidates, none probed positive; using first", flush=True)
    return folders[0]["id"]


def upload_stream(session, tok, folder_id, name, url, headers=None, note="") -> str:
    """Download url to temp, resumable-upload, delete temp. Returns status."""
    if sud.existing_file(session, tok, folder_id, name) is not None:
        record("batch2", name, url, 0, "", "skipped_exists", note)
        return "skipped"
    tmp = TMPDIR / name
    try:
        size = sud.stream_to_temp(session, url, tmp, headers=headers)
    except Exception as exc:  # noqa: BLE001
        record("batch2", name, url, 0, "", "failed", str(exc)[:160])
        return "failed"
    h = hashlib.sha256(tmp.read_bytes()).hexdigest() if size < 50_000_000 else ""
    sud.resumable_upload(session, tok, folder_id, name, tmp, note or url)
    tmp.unlink(missing_ok=True)
    record("batch2", name, url, size, h, "ok", note)
    return "ok"


def src_cftc(session, tok, folder_id) -> None:
    print("== CFTC COT (disaggregated + TFF + legacy, futures-only) ==", flush=True)
    base = "https://www.cftc.gov/files/dea/history"
    year_specs = [
        ("fut_disagg_txt_", range(2015, 2027)),
        ("fut_fin_txt_", range(2015, 2027)),
        ("deacot", range(2015, 2027)),
    ]
    bundles = ["fut_disagg_txt_hist_2006_2016.zip", "fin_fut_txt_2006_2016.zip",
               "deacot1986_2016.zip"]
    for prefix, years in year_specs:
        for y in years:
            name = f"cftc_{prefix}{y}.zip"
            upload_stream(session, tok, folder_id, name, f"{base}/{prefix}{y}.zip",
                          note="CFTC COT futures-only report zip")
    for b in bundles:
        upload_stream(session, tok, folder_id, b, f"{base}/{b}",
                      note="CFTC COT historical bundle zip")


def src_13f(session, tok, folder_id) -> None:
    print("== SEC Form 13F data sets (scrape page hrefs) ==", flush=True)
    page = session.get("https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets",
                       headers=UA, timeout=60)
    page.raise_for_status()
    hrefs = sorted(set(re.findall(r'href="([^"]+_form13f\.zip)"', page.text)))
    print(f"  found {len(hrefs)} 13F zips on page", flush=True)
    for h in hrefs:
        url = normalize_sec_url(h)
        name = "13f_" + h.rsplit("/", 1)[-1]
        upload_stream(session, tok, folder_id, name, url, headers=UA,
                      note="SEC Form 13F quarterly data set")


def normalize_sec_url(href: str) -> str:
    # Page hrefs may be absolute, root-relative (/files/...), or bare-domain
    # (sec.gov/files/...). Normalise all to an absolute https URL.
    href = href.strip()
    if href.startswith(("http://", "https://")):
        return href
    if href.startswith(("www.sec.gov/", "sec.gov/")):
        return f"https://{href}"
    return f"https://www.sec.gov/{href.lstrip('/')}"


def src_treasury(session, tok, folder_id) -> None:
    print("== US Treasury daily par yield curve (monthly, 2010-2026) ==", flush=True)
    y, m = 2010, 1
    while (y, m) <= (2026, 12):
        name = f"treasury_yield_{y:04d}{m:02d}.html"
        url = ("https://home.treasury.gov/resource-center/data-chart-center/"
               f"interest-rates/TextView?type=daily_treasury_yield_curve"
               f"&field_tdr_date_value_month={y:04d}{m:02d}")
        upload_stream(session, tok, folder_id, name, url,
                      note="Treasury daily par yield curve rates (HTML page)")
        m += 1
        if m == 13:
            y, m = y + 1, 1
        time.sleep(0.05)


SYMBOL_FILES = [
    ("nasdaqlisted.txt", "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"),
    ("otherlisted.txt", "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"),
    ("nse_EQUITY_L.csv", "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"),
]


def src_symbol_masters(session, tok, folder_id) -> None:
    print("== Symbol masters (Nasdaq Trader + NSE equity list) ==", flush=True)
    browser_ua = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                                  "Chrome/131.0.0.0 Safari/537.36")}
    for name, url in SYMBOL_FILES:
        upload_stream(session, tok, folder_id, name, url, headers=browser_ua,
                      note="exchange symbol directory")


SHAREHOLDING_FILES = [
    "shareholding_history/data/parsed/_flat.csv",
    "shareholding_history/data/parsed/_signals.csv",
    "shareholding_history/data/_universe.csv",
]


def src_shareholding(session, tok, folder_id) -> None:
    print("== NSE PIT shareholding (parsed CSVs via GitHub) ==", flush=True)
    for rel in SHAREHOLDING_FILES:
        name = "nse_shareholding_" + rel.rsplit("/", 1)[-1]
        done = False
        for branch in ("main", "master"):
            url = (f"https://raw.githubusercontent.com/aditya-jha/"
                   f"nse-historical-membership/{branch}/{rel}")
            if sud.existing_file(session, tok, folder_id, name) is not None:
                record("nse_shareholding", name, url, 0, "", "skipped_exists")
                done = True
                break
            try:
                tmp = TMPDIR / name
                size = sud.stream_to_temp(session, url, tmp, headers=UA)
            except Exception as exc:  # noqa: BLE001 - try next branch
                print(f"  [shareholding] {branch} failed for {rel}: {exc}", flush=True)
                continue
            sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
            sud.resumable_upload(session, tok, folder_id, name, tmp,
                                 "PIT quarterly shareholding parsed from NSE SHP XBRL (aditya-jha/nse-historical-membership)")
            tmp.unlink(missing_ok=True)
            record("nse_shareholding", name, url, size, sha, "ok",
                   "promoter/FII/DII/public/pledge % PIT quarterly")
            done = True
            break
        if not done:
            record("nse_shareholding", name, rel, 0, "", "failed",
                   "both main/master raw URLs failed")


def src_arctic_more(session, tok, folder_id) -> None:
    print("== Arctic Shift: r/stocks, r/options, r/investing monthly samples ==", flush=True)
    subs = ["stocks", "options", "investing"]
    months = [(2024 + k // 12, k % 12 + 1) for k in range(35)]  # 2024-01..2026-11
    for sub in subs:
        for kind in ("posts", "comments"):
            for (y, m) in months:
                name = f"arctic_{sub}_{kind}_{y}-{m:02d}.json.gz"
                if sud.existing_file(session, tok, folder_id, name) is not None:
                    continue
                after = f"{y}-{m:02d}-01"
                ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
                before = f"{ny}-{nm:02d}-01"
                url = (f"https://arctic-shift.photon-reddit.com/api/{kind}/search"
                       f"?subreddit={sub}&after={after}&before={before}&limit=100&sort=asc")
                try:
                    r = session.get(url, headers=UA, timeout=90)
                    r.raise_for_status()
                    payload = r.json()
                except Exception as exc:  # noqa: BLE001
                    record("arctic_more", name, url, 0, "", "failed", str(exc)[:140])
                    continue
                data = payload.get("data", payload) if isinstance(payload, dict) else payload
                if not isinstance(data, list):
                    data = []
                blob = gzip.compress(json.dumps(data).encode("utf-8"), compresslevel=6)
                tmp = TMPDIR / name
                tmp.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_bytes(blob)
                sha = hashlib.sha256(blob).hexdigest()
                sud.resumable_upload(session, tok, folder_id, name, tmp,
                                     f"Arctic Shift r/{sub} {kind} {y}-{m:02d} API sample")
                tmp.unlink(missing_ok=True)
                record("arctic_more", name, url, len(blob), sha, "ok",
                       f"{len(data)} records (monthly API sample)")
                time.sleep(0.3)


def main() -> int:
    tok = sud.load_token()
    session = requests.Session()
    folder_id = find_data_folder(session, tok)
    print(f"folder: {folder_id}", flush=True)
    TMPDIR.mkdir(parents=True, exist_ok=True)
    src_cftc(session, tok, folder_id)
    src_13f(session, tok, folder_id)
    src_treasury(session, tok, folder_id)
    src_symbol_masters(session, tok, folder_id)
    src_shareholding(session, tok, folder_id)
    src_arctic_more(session, tok, folder_id)
    doc = {"generated_at": now(), "entries": entries,
           "total_bytes": sum(e["bytes"] for e in entries)}
    MANIFEST_OUT.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_OUT.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(f"DONE batch2 entries={len(entries)} bytes={doc['total_bytes']/1e6:.1f} MB", flush=True)
    print(f"manifest: {MANIFEST_OUT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
