"""Hyperliquid public info API client (read-only, no key, stdlib only)."""
import gzip
import http.client
import json
import shutil
import subprocess
import time
import urllib.error
import urllib.request

API_URL = "https://api.hyperliquid.xyz/info"
UA = "fundingscout/0.1 (+paper-only research)"


def post_info(payload, timeout=20, url=API_URL, retries=3):
    """POST with small retry on truncated/transient reads (not on HTTP 4xx)."""
    last = None
    for attempt in range(retries):
        try:
            return _post_once(payload, timeout, url)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code < 500:
                raise  # respect rate limits / client errors: no retry
            last = e
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, ValueError) as e:
            last = e
        time.sleep(1.5 * (attempt + 1))
    # Fallback: some HTTPS proxies truncate Python reads but not curl.
    if shutil.which("curl"):
        try:
            return _post_curl(payload, timeout, url)
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def _post_curl(payload, timeout, url):
    out = subprocess.run(
        ["curl", "-sS", "--fail", "-m", str(timeout), "-X", "POST", url,
         "-H", "Content-Type: application/json", "-A", UA, "-d", json.dumps(payload)],
        capture_output=True, check=True, timeout=timeout + 5)
    return json.loads(out.stdout.decode())


def _post_once(payload, timeout, url):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": UA,
                 "Accept-Encoding": "gzip"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        # Read in chunks: a single read() of the full body is flaky behind
        # some HTTPS proxies (IncompleteRead); chunked read1() is not.
        parts = []
        while True:
            chunk = r.read1(65536)
            if not chunk:
                break
            parts.append(chunk)
        body = b"".join(parts)
        expected = r.headers.get("Content-Length")
        if expected and r.headers.get("Content-Encoding") != "gzip" and len(body) != int(expected):
            raise http.client.IncompleteRead(body, int(expected) - len(body))
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return json.loads(body.decode())


def fetch_snapshot():
    """Return (meta_and_ctxs, predicted_fundings) raw JSON from Hyperliquid."""
    return post_info({"type": "metaAndAssetCtxs"}), post_info({"type": "predictedFundings"})
