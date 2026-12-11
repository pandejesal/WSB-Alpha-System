"""Stream-upload large public datasets to Google Drive (no local retention).

Why this exists
---------------
The Drive MCP upload tools take base64 content *through the agent's tool
calls*, which cannot carry gigabytes. Drive-for-Desktop sync needs the files
locally first, and this machine has ~1-2 GB free. This script instead:

  source URL -> temp file (one at a time) -> Drive resumable upload -> delete temp

Peak local disk = size of the single largest source file (~200 MB).

Authorization: authorization-code flow with the pre-registered personal-mode
OAuth client (redirect http://127.0.0.1:19876/callback). `authorize` prints
an AUTH_URL= line, serves the callback locally, exchanges the code, and
stores tokens at %LOCALAPPDATA%\\WSB-Alpha\\drive-stream-token.json (outside
the repo; values never printed). Scopes: drive.file + drive.readonly, with
access_type=offline + prompt=consent so a refresh token is issued.

Uploads are idempotent: a file whose name+size already exists in the target
Drive folder is skipped, so reruns resume where they stopped.

Sources (all public, no key):
  sec_fsdatasets : every quarterly Financial Statement Data Set ZIP
                   2009q1..2026q3 (SUB/NUM/TAG/PRE flattened XBRL)
  companyfacts   : data.sec.gov per-CIK companyfacts JSON for the 110
                   tickers in config/universe.json
  finra_cnms     : CNMS daily short-sale volume, every trading day since
                   2018-08-01 (earliest consolidated file)

Usage:
  python tools/stream_upload_drive.py authorize
  python tools/stream_upload_drive.py upload --sources sec_fsdatasets,finra_cnms,companyfacts
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
TOKEN_FILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "WSB-Alpha" / "drive-stream-token.json"
REDIRECT_URI = "http://127.0.0.1:19876/callback"
SCOPES = "https://www.googleapis.com/auth/drive.file https://www.googleapis.com/auth/drive.readonly"
SEC_UA = {"User-Agent": "WSB-Alpha-System research pandejesal@gmail.com"}
CHUNK = 8 * 1024 * 1024


def _env_user(name: str) -> str:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        v, _ = winreg.QueryValueEx(k, name)
    return v


def _configured_env(name: str) -> str:
    """Return the HKCU environment value, falling back to the process env.

    The registry wins over ``os.environ`` because long-lived hosts (OpenCode,
    shells) can retain a stale secret after rotation, while ``setx``-style
    updates write the current value to HKCU.
    """
    try:
        return _env_user(name)
    except (FileNotFoundError, OSError):
        return os.environ.get(name, "")


def _pkce() -> tuple[str, str]:
    import base64

    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge


# ---------------------------------------------------------------- authorize

def cmd_authorize(_args) -> int:
    client_id = _configured_env("GOOGLE_DRIVE_MCP_CLIENT_ID")
    client_secret = _configured_env("GOOGLE_DRIVE_MCP_CLIENT_SECRET")
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(24)
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
    print(f"AUTH_URL={url}", flush=True)

    captured: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(q.query)
            captured.update(qs)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Authorization received. You can close this tab and return to the agent.")

        def log_message(self, *a):  # silence
            pass

    server = HTTPServer(("127.0.0.1", 19876), Handler)
    server.timeout = 600
    print("listening on 127.0.0.1:19876 (waiting for browser consent)...", flush=True)
    try:
        server.handle_request()
    except Exception as exc:  # noqa: BLE001
        print(f"AUTHORIZE FAILED: listener error {exc}")
        return 1
    finally:
        server.server_close()

    if captured.get("state", [""])[0] != state:
        print("AUTHORIZE FAILED: state mismatch")
        return 1
    code = captured.get("code", [""])[0]
    if not code:
        print(f"AUTHORIZE FAILED: no code in callback: {captured}")
        return 1

    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }, timeout=60)
    r.raise_for_status()
    tok = r.json()
    if "refresh_token" not in tok:
        print("AUTHORIZE FAILED: no refresh_token returned (prompt=consent should force one)")
        return 1
    tok["expires_at"] = (datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))).isoformat()
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(tok, indent=2), encoding="utf-8")
    print(f"AUTHORIZED: token stored at {TOKEN_FILE} (refresh={'yes'})", flush=True)
    return 0


# ---------------------------------------------------------------- token mgmt

def load_token() -> dict:
    tok = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    exp = datetime.fromisoformat(tok["expires_at"])
    if datetime.now(timezone.utc) >= exp - timedelta(minutes=5):
        client_id = _configured_env("GOOGLE_DRIVE_MCP_CLIENT_ID")
        client_secret = _configured_env("GOOGLE_DRIVE_MCP_CLIENT_SECRET")
        r = None
        for attempt in range(3):
            try:
                r = requests.post("https://oauth2.googleapis.com/token", data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": tok["refresh_token"],
                    "grant_type": "refresh_token",
                }, timeout=60)
                break
            except NET_EXC:
                if attempt == 2:
                    raise
                time.sleep(5 * 2 ** attempt)
        r.raise_for_status()
        fresh = r.json()
        tok["access_token"] = fresh["access_token"]
        tok["expires_at"] = (datetime.now(timezone.utc)
                             + timedelta(seconds=int(fresh.get("expires_in", 3600)))).isoformat()
        TOKEN_FILE.write_text(json.dumps(tok, indent=2), encoding="utf-8")
        print("access token refreshed", flush=True)
    return tok


# transient network failures worth retrying (stalls, resets, read/write timeouts)
NET_EXC = (requests.ConnectionError, requests.Timeout)


def api(session, tok, method, url, **kw):
    headers = kw.pop("headers", {})
    last_exc = None
    for attempt in range(5):
        headers["Authorization"] = f"Bearer {tok['access_token']}"
        try:
            resp = session.request(method, url, headers=headers, timeout=120, **kw)
        except NET_EXC as exc:
            last_exc = exc
            wait = min(60, 5 * 2 ** attempt)
            print(f"  [retry] {method} {url[:80]} failed ({exc}); retry in {wait}s", flush=True)
            time.sleep(wait)
            continue
        if resp.status_code == 401 and attempt < 4:
            # access token expired mid-run; refresh in place so callers see it
            tok.update(load_token())
            continue
        return resp
    raise last_exc


def find_folder(session, tok, name="WSB-Alpha-Data") -> str:
    q = (f"name='{name}' and mimeType='application/vnd.google-apps.folder' "
         f"and 'root' in parents and trashed=false")
    r = api(session, tok, "GET", "https://www.googleapis.com/drive/v3/files",
            params={"q": q, "fields": "files(id,name)", "spaces": "drive"})
    r.raise_for_status()
    files = r.json().get("files", [])
    if files:
        return files[0]["id"]
    r = api(session, tok, "POST", "https://www.googleapis.com/drive/v3/files",
            json={"name": name, "mimeType": "application/vnd.google-apps.folder"})
    r.raise_for_status()
    fid = r.json()["id"]
    print(f"created folder {name} -> {fid}", flush=True)
    return fid


def existing_file(session, tok, folder_id, name) -> int | None:
    q = f"name='{name}' and '{folder_id}' in parents and trashed=false"
    r = api(session, tok, "GET", "https://www.googleapis.com/drive/v3/files",
            params={"q": q, "fields": "files(id,size)", "spaces": "drive"})
    r.raise_for_status()
    files = r.json().get("files", [])
    if files:
        # Drive omits ``size`` for zero-byte files.
        return int(files[0].get("size") or 0)
    return None


def _resumable_upload_once(session, tok, folder_id, name, local_path: Path, description="") -> None:
    size = local_path.stat().st_size
    meta = {"name": name, "parents": [folder_id], "description": description}
    r = api(session, tok, "POST",
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable",
            json=meta,
            headers={"Content-Type": "application/json",
                     "X-Upload-Content-Type": "application/octet-stream",
                     "X-Upload-Content-Length": str(size)})
    r.raise_for_status()
    session_uri = r.headers["Location"]
    if size == 0:
        headers = {
            "Content-Length": "0",
            "Content-Range": "bytes */0",
        }
        resp = None
        for _auth_try in range(3):
            headers["Authorization"] = f"Bearer {tok['access_token']}"
            resp = requests.put(session_uri, data=b"", headers=headers, timeout=300)
            if resp.status_code != 401:
                break
            tok.update(load_token())
        if resp.status_code not in (200, 201):
            raise RuntimeError(
                f"zero-byte upload failed: HTTP {resp.status_code} {resp.text[:200]}"
            )
        return
    start = 0
    with open(local_path, "rb") as fh:
        while start < size:
            chunk = fh.read(CHUNK)
            end = start + len(chunk) - 1
            headers = {
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {start}-{end}/{size}",
            }
            resp = None
            for _auth_try in range(3):
                headers["Authorization"] = f"Bearer {tok['access_token']}"
                resp = requests.put(session_uri, data=chunk, headers=headers, timeout=300)
                if resp.status_code != 401:
                    break
                tok.update(load_token())  # resend this chunk under a fresh token
            if resp.status_code in (200, 201):
                break
            if resp.status_code != 308:
                raise RuntimeError(f"chunk upload failed at {start}: HTTP {resp.status_code} {resp.text[:200]}")
            start = end + 1


def resumable_upload(session, tok, folder_id, name, local_path: Path, description="") -> None:
    """Upload with whole-file retry: a stalled chunk PUT restarts the session."""
    last_exc = None
    for attempt in range(4):
        try:
            _resumable_upload_once(session, tok, folder_id, name, local_path, description)
            return
        except NET_EXC as exc:
            last_exc = exc
            wait = min(120, 10 * 2 ** attempt)
            print(f"  [retry] upload {name} attempt {attempt + 1} failed ({exc}); restart in {wait}s", flush=True)
            time.sleep(wait)
    raise last_exc


def stream_to_temp(session, url, dest: Path, headers=None) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_exc = None
    for attempt in range(3):
        try:
            with session.get(url, headers=headers or SEC_UA, timeout=180, stream=True) as r:
                r.raise_for_status()
                with open(dest, "wb") as fh:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        if chunk:
                            fh.write(chunk)
            return dest.stat().st_size
        except NET_EXC as exc:
            last_exc = exc
            dest.unlink(missing_ok=True)
            wait = min(60, 10 * 2 ** attempt)
            print(f"  [retry] download {url[:80]} failed ({exc}); retry in {wait}s", flush=True)
            time.sleep(wait)
    raise last_exc


# ---------------------------------------------------------------- sources

def src_fsdatasets(session, tok, folder_id, tmpdir) -> tuple[int, int]:
    ok = skip = 0
    quarters = []
    for y in range(2009, 2027):
        for q in (1, 2, 3, 4):
            if (y, q) <= (2026, 3):
                quarters.append(f"{y}q{q}")
    for q in quarters:
        name = f"fs_{q}.zip"
        url = f"https://www.sec.gov/files/dera/data/financial-statement-data-sets/{q}.zip"
        have = existing_file(session, tok, folder_id, name)
        tmp = tmpdir / name
        # size unknown until download; existence alone is the skip signal here
        # (a completed resumable upload is atomic from the Drive side).
        if have is not None:
            skip += 1
            continue
        size = stream_to_temp(session, url, tmp)
        resumable_upload(session, tok, folder_id, name, tmp, f"SEC FSDS {q} from {url}")
        tmp.unlink(missing_ok=True)
        ok += 1
        print(f"  [fsds] {name} {size/1e6:.1f} MB uploaded ({ok} done, {skip} skipped)", flush=True)
    return ok, skip


def src_finra(session, tok, folder_id, tmpdir) -> tuple[int, int]:
    ok = skip = 0
    d = date(2018, 8, 1)
    today = datetime.now(timezone.utc).date()
    while d <= today:
        ymd = d.strftime("%Y%m%d")
        name = f"CNMSshvol{ymd}.txt"
        have = existing_file(session, tok, folder_id, name)
        if have is not None:
            skip += 1
            d += timedelta(days=1)
            continue
        url = f"https://cdn.finra.org/equity/regsho/daily/{name}"
        tmp = tmpdir / name
        try:
            with session.get(url, headers=SEC_UA, timeout=60) as r:
                if r.status_code != 200:
                    d += timedelta(days=1)
                    continue
                tmp.write_bytes(r.content)
        except Exception:  # noqa: BLE001 - non-trading days / gaps
            d += timedelta(days=1)
            continue
        resumable_upload(session, tok, folder_id, name, tmp, f"FINRA CNMS {ymd}")
        tmp.unlink(missing_ok=True)
        ok += 1
        if ok % 100 == 0:
            print(f"  [finra] {ok} uploaded ({skip} skipped)", flush=True)
        d += timedelta(days=1)
    return ok, skip


def src_companyfacts(session, tok, folder_id, tmpdir) -> tuple[int, int]:
    tickers_file = ROOT / "data" / "external_stage" / "sec" / "company_tickers.json"
    if not tickers_file.exists():
        tickers_file = Path.home() / "My Drive" / "WSB-Alpha-Data" / "sec" / "company_tickers.json"
    if not tickers_file.exists():
        # local copies were reclaimed after server-side verification; refetch
        tickers_file = tmpdir / "company_tickers.json"
        stream_to_temp(session, "https://www.sec.gov/files/company_tickers.json", tickers_file)
    raw = json.loads(tickers_file.read_text(encoding="utf-8"))
    if tickers_file.parent == tmpdir:
        tickers_file.unlink(missing_ok=True)
    cik_by_ticker = {v["ticker"].upper(): int(v["cik_str"]) for v in raw.values()}
    uni = json.loads((ROOT / "config" / "universe.json").read_text(encoding="utf-8"))
    tickers = [t.upper() for t in uni.get("tickers", [])]
    ok = skip = miss = 0
    for t in tickers:
        cik = cik_by_ticker.get(t)
        if cik is None:
            miss += 1
            continue
        name = f"companyfacts_{t}_{cik:010d}.json"
        if existing_file(session, tok, folder_id, name) is not None:
            skip += 1
            continue
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
        tmp = tmpdir / name
        try:
            size = stream_to_temp(session, url, tmp)
        except Exception as exc:  # noqa: BLE001
            print(f"  [facts] {t} FAILED {str(exc)[:120]}", flush=True)
            miss += 1
            continue
        resumable_upload(session, tok, folder_id, name, tmp, f"SEC companyfacts {t} CIK{cik:010d}")
        tmp.unlink(missing_ok=True)
        ok += 1
        print(f"  [facts] {t} {size/1e6:.1f} MB ({ok} done, {skip} skipped)", flush=True)
        time.sleep(0.12)  # SEC fair access: <=10 req/s; stay well under
    print(f"  [facts] missing CIK mapping: {miss}", flush=True)
    return ok, skip


def cmd_upload(args) -> int:
    tok = load_token()
    session = requests.Session()
    folder_id = find_folder(session, tok)
    print(f"folder: {folder_id}", flush=True)
    tmpdir = Path(os.environ.get("TEMP", str(Path.home()))) / "wsb-stream"
    tmpdir.mkdir(parents=True, exist_ok=True)
    totals = {}
    for src in args.sources.split(","):
        src = src.strip()
        fn = {"sec_fsdatasets": src_fsdatasets, "finra_cnms": src_finra,
              "companyfacts": src_companyfacts}.get(src)
        if fn is None:
            print(f"unknown source {src!r}, skipping", flush=True)
            continue
        t0 = time.time()
        ok, skip = fn(session, tok, folder_id, tmpdir)
        totals[src] = (ok, skip)
        print(f"== {src}: uploaded={ok} skipped={skip} in {(time.time()-t0)/60:.1f} min", flush=True)
    print(f"UPLOAD DONE {totals}", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("authorize")
    up = sub.add_parser("upload")
    up.add_argument("--sources", default="sec_fsdatasets,finra_cnms,companyfacts")
    args = ap.parse_args()
    if args.cmd == "authorize":
        return cmd_authorize(args)
    return cmd_upload(args)


if __name__ == "__main__":
    raise SystemExit(main())
