"""Fetch a bounded, bot-relevant external data corpus into the Drive-synced folder.

Stage root: %USERPROFILE%\\My Drive\\WSB-Alpha-Data\\  (override: WSB_DATA_STAGE)
Files land there directly; Google Drive for Desktop uploads them async.
A MANIFEST.json with sha256 per file is written to the stage root and copied
to docs/data/external-data-manifest.json in the repo.

Scope is deliberately bounded by local disk (~2.5 GB free when written):
  SEC tickers + Financial Statement Data Sets (latest 4 quarters, ~264 MB)
  FRED ~28 macro series from 2015 (fredgraph CSV, keyless)
  FINRA CNMS daily short-sale volume, last 250 trading days (~133 MB)
  Arctic Shift r/wallstreetbets posts+comments, monthly windows 2024-2026
    via API (sample per month, limit=auto) -- NOT the 3.8 TB torrent archive

Key-gated sources from the user's list are recorded in the manifest as
skipped_needs_key (Intrinio, FinancialDatasets.ai, Nasdaq Data Link, EODHD):
no keys were provided and none are fabricated.

Politeness: SEC fair-access UA + calls capped internally (SEC asks <=10/s;
we use one at a time); FINRA 50ms; Arctic Shift 300ms between windows.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
# Stage LOCALLY first, then copy once into the Drive-synced folder.
# Writing/reading directly inside My Drive during fetch made DriveFS contend
# with its own upload queue (a 30-minute stall with no progress).
STAGE = Path(os.environ.get(
    "WSB_DATA_STAGE", str(ROOT / "data" / "external_stage")))
DRIVE_STAGE = Path(os.environ.get(
    "WSB_DRIVE_STAGE", str(Path.home() / "My Drive" / "WSB-Alpha-Data")))
REPO_MANIFEST = ROOT / "docs" / "data" / "external-data-manifest.json"

SEC_UA = {"User-Agent": "WSB-Alpha-System research pandejesal@gmail.com"}
OUT_UA = {"User-Agent": "WSB-Alpha-System research (python-requests)"}
MIN_FREE_BYTES = 700 * 1024 * 1024

FRED_SERIES = [
    "DGS10", "DGS2", "DGS30", "DGS1", "DFII10", "T10Y2Y",
    "BAMLH0A0HYM2", "BAMLC0A0CM", "VIXCLS", "SP500", "NASDAQCOM", "DJIA",
    "UNRATE", "CPIAUCSL", "CPILFESL", "FEDFUNDS", "M2SL", "WALCL",
    "UMCSENT", "INDPRO", "PAYEMS", "HOUST", "DTB3", "MORTGAGE30US",
    "GOLDAMGBD228NLBM", "DEXUSEU", "DEXJPUS", "RRPONTSYD",
]
FSDS_QUARTERS = ["2025q4", "2026q1", "2026q2", "2026q3"]
FINRA_TRADING_DAYS = 250
ARCTIC_MONTHS = [(2024 + m // 12, m % 12 + 1) for m in range(35)]  # 2024-01..2026-11

manifest: list[dict] = []


def free_bytes() -> int:
    return shutil.disk_usage(str(STAGE.anchor)).free


def record(source, name, url, rel_path, nbytes, sha, status, note=""):
    entry = {
        "source": source, "name": name, "url": url, "path": rel_path,
        "bytes": nbytes, "sha256": sha, "status": status, "note": note,
        "retrieved_at": datetime_now(),
    }
    manifest.append(entry)
    print(f"  [{status}] {rel_path}  {nbytes/1024:.0f} KB" + (f"  {note}" if note else ""), flush=True)
    return entry


def datetime_now() -> str:
    from datetime import datetime
    return datetime.now(timezone.utc).isoformat()


def _hash_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    total = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def _existing_ok(dest: Path) -> bool:
    """Resume guard: an interrupted run may have left partial files.

    Only formats with an integrity check are skipped: zip (testzip), gzip
    (full decompress read), FINRA txt (trailer count line). Everything else
    is re-downloaded -- FRED/SEC JSON files are cheap and a truncated CSV
    would otherwise pass a naive size check.
    """
    import gzip
    import zipfile

    try:
        if dest.suffix == ".zip":
            with zipfile.ZipFile(dest) as zf:
                return zf.testzip() is None
        if dest.suffix == ".gz":
            with gzip.open(dest, "rb") as fh:
                while fh.read(1 << 20):
                    pass
            return True
        if dest.name.startswith("CNMSshvol"):
            data = dest.read_bytes()
            if len(data) < 10_000:
                return False
            last = data.decode("utf-8", errors="ignore").strip().splitlines()[-1].strip()
            return last.isdigit() or "|" not in last
    except Exception:  # noqa: BLE001 - corrupt/partial counts as not-ok
        return False
    return False


def download(session, url, dest: Path, headers=None, retries=3) -> tuple[int, str, int]:
    """Stream-download url -> dest. Returns (status, sha256, bytes).

    Resumes: an intact pre-existing dest (see _existing_ok) is hashed and
    returned without re-downloading, so re-running after an interruption
    only fetches what's missing.
    """
    if dest.exists() and dest.stat().st_size > 0 and _existing_ok(dest):
        sha, n = _hash_file(dest)
        return 200, sha, n
    h = hashlib.sha256()
    total = 0
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            with session.get(url, headers=headers or OUT_UA, timeout=120, stream=True) as r:
                if r.status_code == 403:
                    return 403, "", 0
                r.raise_for_status()
                dest.parent.mkdir(parents=True, exist_ok=True)
                with open(dest, "wb") as fh:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        if chunk:
                            fh.write(chunk)
                            h.update(chunk)
                            total += len(chunk)
                return r.status_code, h.hexdigest(), total
        except Exception as exc:  # noqa: BLE001 - retry then fail loud
            last_exc = exc
            time.sleep(2 * attempt)
    raise RuntimeError(f"download failed {url}: {last_exc}")


def save_bytes(rel_path: str, data: bytes, source: str, url: str, note="") -> None:
    dest = STAGE / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    record(source, dest.name, url, rel_path, len(data),
           hashlib.sha256(data).hexdigest(), "ok", note)


def guard(source: str) -> bool:
    free = free_bytes()
    if free < MIN_FREE_BYTES:
        print(f"  [{source}] ABORTED: only {free/1e9:.2f} GB free (<0.7 GB floor)", flush=True)
        record(source, "(skipped)", "", "", 0, "", "skipped_disk_guard",
               f"free bytes {free} below floor")
        return False
    return True


def fetch_sec(session) -> None:
    print("== SEC (data.sec.gov) ==", flush=True)
    if not guard("sec"):
        return
    for name, url in [
        ("company_tickers.json", "https://www.sec.gov/files/company_tickers.json"),
        ("company_tickers_exchange.json", "https://www.sec.gov/files/company_tickers_exchange.json"),
    ]:
        rel = f"sec/{name}"
        try:
            st, sha, n = download(session, url, STAGE / rel, headers=SEC_UA)
        except Exception as exc:  # noqa: BLE001 - one file must not abort the corpus
            record("sec", name, url, rel, 0, "", "failed", str(exc)[:160])
            continue
        record("sec", name, url, rel, n, sha, "ok" if st == 200 else f"http{st}")
    base = "https://www.sec.gov/files/dera/data/financial-statement-data-sets"
    for q in FSDS_QUARTERS:
        if not guard("sec_fsdatasets"):
            return
        url = f"{base}/{q}.zip"
        rel = f"sec_fsdatasets/{q}.zip"
        try:
            st, sha, n = download(session, url, STAGE / rel, headers=SEC_UA, retries=4)
        except Exception as exc:  # noqa: BLE001
            record("sec_fsdatasets", f"{q}.zip", url, rel, 0, "", "failed", str(exc)[:160])
            continue
        record("sec_fsdatasets", f"{q}.zip", url, rel, n, sha,
               "ok" if st == 200 else f"http{st}",
               "SUB/NUM/TAG/PRE flattened XBRL face financials")


def fetch_fred(session) -> None:
    print("== FRED (fredgraph, 2015+) ==", flush=True)
    if not guard("fred"):
        return
    for s in FRED_SERIES:
        url = (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}"
               f"&cosd=2015-01-01&coed=2026-12-07")
        rel = f"fred/{s}.csv"
        try:
            st, sha, n = download(session, url, STAGE / rel, headers=SEC_UA, retries=3)
        except Exception as exc:  # noqa: BLE001
            record("fred", f"{s}.csv", url, rel, 0, "", "failed", str(exc)[:120])
            continue
        note = "FRED redistribution-capped series (~3y history)" if s.startswith(("BAML", "BAMC")) else ""
        record("fred", f"{s}.csv", url, rel, n, sha, "ok" if st == 200 else f"http{st}", note)
        time.sleep(0.1)


def fetch_finra(session) -> None:
    print("== FINRA CNMS daily short-sale volume (250 trading days) ==", flush=True)
    if not guard("finra_cnms"):
        return
    got, scanned, d = 0, 0, datetime.now(timezone.utc).date()
    outdir = STAGE / "finra_cnms"
    outdir.mkdir(parents=True, exist_ok=True)
    while got < FINRA_TRADING_DAYS and scanned < 420:
        scanned += 1
        ymd = d.strftime("%Y%m%d")
        url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{ymd}.txt"
        dest = outdir / f"CNMSshvol{ymd}.txt"
        try:
            st, _sha, n = download(session, url, dest, retries=1)
        except Exception:  # noqa: BLE001 - weekend/holiday gaps are normal
            st, _sha, n = 0, "", 0
        if st == 200 and n > 0:
            got += 1
            if got % 50 == 0:
                print(f"  FINRA: {got} files ({ymd})", flush=True)
                if not guard("finra_cnms"):
                    for e in manifest:
                        if e["source"] == "finra_cnms" and e["status"] == "skipped_disk_guard":
                            e["note"] = f"stopped after {got} files on disk guard"
                    break
        d -= timedelta(days=1)
        time.sleep(0.05)
    # one manifest row per file would bloat it; summarise as a set entry
    files = sorted(outdir.glob("CNMSshvol*.txt"))
    total = sum(f.stat().st_size for f in files)
    h = hashlib.sha256()
    for f in files:
        h.update(f.name.encode())
        h.update(str(f.stat().st_size).encode())
    record("finra_cnms", f"{len(files)} daily files", "https://cdn.finra.org/equity/regsho/daily/",
           "finra_cnms/", total, h.hexdigest(), "ok",
           f"{len(files)} trading days, oldest {files[0].name if files else '-'} "
           f"newest {files[-1].name if files else '-'} (digest over name+size list)")


def fetch_arctic(session) -> None:
    print("== Arctic Shift API: r/wallstreetbets monthly windows 2024-01..2026-11 ==", flush=True)
    if not guard("arctic_shift"):
        return
    import gzip
    total_posts = total_comments = 0
    for kind in ("posts", "comments"):
        for (y, m) in ARCTIC_MONTHS:
            after = f"{y}-{m:02d}-01"
            ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
            before = f"{ny}-{nm:02d}-01"
            url = (f"https://arctic-shift.photon-reddit.com/api/{kind}/search"
                   f"?subreddit=wallstreetbets&after={after}&before={before}"
                   f"&limit=auto&sort=asc")
            try:
                r = session.get(url, headers=OUT_UA, timeout=90)
                r.raise_for_status()
                payload = r.json()
            except Exception:  # noqa: BLE001 - retry with explicit limit below
                # limit=auto intermittently 422s on very active subreddits;
                # retry once with an explicit limit=100.
                try:
                    r = session.get(url.replace("limit=auto", "limit=100"),
                                    headers=OUT_UA, timeout=90)
                    r.raise_for_status()
                    payload = r.json()
                    url = url.replace("limit=auto", "limit=100")
                except Exception as exc:  # noqa: BLE001
                    record("arctic_shift", f"{kind}_{y}-{m:02d}", url, "", 0, "",
                           "failed", str(exc)[:120])
                    continue
            data = payload.get("data", payload) if isinstance(payload, dict) else payload
            if not isinstance(data, list):
                data = []
            blob = gzip.compress(json.dumps(data).encode("utf-8"), compresslevel=6)
            rel = f"arctic_shift/wallstreetbets/{kind}_{y}-{m:02d}.json.gz"
            save_bytes(rel, blob, "arctic_shift", url,
                       f"{len(data)} records (API-sampled month, limit=auto)")
            if kind == "posts":
                total_posts += len(data)
            else:
                total_comments += len(data)
            time.sleep(0.3)
    print(f"  Arctic Shift totals: posts={total_posts} comments={total_comments}", flush=True)


def probe_dolthub(session) -> None:
    print("== DoltHub post-no-preference (probe) ==", flush=True)
    url = "https://www.dolthub.com/api/v1alpha1/databases?owner=post-no-preference"
    try:
        r = session.get(url, headers=OUT_UA, timeout=30)
        body = r.text[:2000]
        record("dolthub", "post-no-preference probe", url, "", len(body), "", f"http{r.status_code}",
               body[:300].replace("\n", " "))
    except Exception as exc:  # noqa: BLE001
        record("dolthub", "post-no-preference probe", url, "", 0, "", "failed", str(exc)[:160])


def main() -> int:
    print(f"stage: {STAGE}", flush=True)
    print(f"free disk: {free_bytes()/1e9:.2f} GB", flush=True)
    STAGE.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    fetch_sec(session)
    fetch_fred(session)
    fetch_finra(session)
    fetch_arctic(session)
    probe_dolthub(session)

    skipped_key_gated = [
        {"source": "intrinio_mcp", "url": "https://intrinio.com/mcp",
         "status": "skipped_needs_key", "note": "Intrinio MCP needs an API key (env INTRINIO_API_KEY); none provided"},
        {"source": "financialdatasets.ai", "url": "https://www.financialdatasets.ai/",
         "status": "skipped_needs_key", "note": "REST API key required; none provided"},
        {"source": "nasdaq_data_link", "url": "https://www.nasdaq.com/products/data/data-link/api",
         "status": "skipped_needs_key", "note": "Nasdaq Data Link (Quandl) API key required; none provided"},
        {"source": "eodhd", "url": "https://eodhd.com",
         "status": "skipped_needs_key", "note": "EODHD demo tier is symbol/time-limited; full history needs a key"},
        {"source": "pullpush", "url": "https://pullpush.io/",
         "status": "not_fetched_duplicate", "note": "Reddit archive alternative to Arctic Shift; Arctic sample fetched instead to bound scope"},
        {"source": "arctic_shift_full_archive", "url": "https://github.com/ArthurHeitmann/arctic_shift/blob/master/download_links.md",
         "status": "not_fetched_by_design", "note": "Full Reddit archive is a 3.8 TB torrent; monthly API sample fetched instead"},
        {"source": "quantframe_hedge_fund_datasets", "url": "https://www.quantframe.io/article/free-hedge-fund-datasets",
         "status": "mapped_not_downloaded", "note": "Article's four: CFTC futures (COT), FINRA named shorts (fetched CNMS daily here), activist 13D (SEC EDGAR full-text, not bulk-fetched), prime-broker/FINRA broker data (catalog links in manifest URLs)"},
        {"source": "stlouisfed_fred", "url": "https://www.stlouisfed.org/",
         "status": "ok_via_fredgraph", "note": "FRED series fetched via fredgraph CSV above"},
        {"source": "sec_edgar", "url": "https://data.sec.gov/",
         "status": "ok_partial", "note": "Tickers + FSDS quarters fetched; full EDGAR/companyfacts-per-CIK not bulk-fetched (size) — per-CIK API available on demand"},
    ]
    for s in skipped_key_gated:
        manifest.append({**s, "name": s["source"], "path": "", "bytes": 0, "sha256": "",
                         "retrieved_at": datetime_now()})

    doc = {
        "generated_at": datetime_now(),
        "stage_root": str(STAGE),
        "total_bytes": sum(e["bytes"] for e in manifest),
        "entries": manifest,
        "notes": [
            "Files are staged in the Drive-for-Desktop folder and upload async; verify in Drive UI / MCP search before deleting local copies (plain delete in a mirrored folder deletes the cloud copy too).",
            "SEC fair-access: descriptive User-Agent used; rate <= 1 req at a time from this script.",
            "FINRA CNMS files are pipe-delimited daily short-sale volume by symbol (off-exchange only); weekends/holidays 403 and are skipped.",
            "Arctic Shift months are API samples (limit=auto), not complete subreddit archives.",
        ],
    }
    (STAGE / "MANIFEST.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    REPO_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    REPO_MANIFEST.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    # One-shot copy into the Drive-synced folder (avoids per-file DriveFS
    # contention during fetch; DriveFS uploads sequentially from here).
    try:
        if DRIVE_STAGE.resolve() != STAGE.resolve():
            DRIVE_STAGE.mkdir(parents=True, exist_ok=True)
            shutil.copytree(STAGE, DRIVE_STAGE, dirs_exist_ok=True)
            print(f"synced -> {DRIVE_STAGE}", flush=True)
    except Exception as exc:  # noqa: BLE001 - local stage remains valid on failure
        print(f"drive sync copy failed: {exc}", flush=True)
    total_mb = doc["total_bytes"] / 1e6
    print(f"\nDONE manifest entries={len(manifest)} total={total_mb:.1f} MB", flush=True)
    print(f"  stage manifest: {STAGE / 'MANIFEST.json'}", flush=True)
    print(f"  repo manifest:  {REPO_MANIFEST}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
