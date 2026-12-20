#!/usr/bin/env python3
"""
Reusable multi-stream parallel HTTP Range downloader for Geofabrik OSM PBFs.
Splits large downloads (>= 20 MB) into N concurrent curl Range streams with
automatic stall detection (--speed-time 20 --speed-limit 100000), exact byte-count
verification, and atomic os.replace() into final_path.
"""
import argparse
import os
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def download_parallel(url, final_path, streams=12, min_ok_bytes=1_000_000):
    os.makedirs(os.path.dirname(os.path.abspath(final_path)), exist_ok=True)
    if os.path.exists(final_path) and os.path.getsize(final_path) >= min_ok_bytes:
        mb = os.path.getsize(final_path) / 1048576
        print(f"[DL] Cached: {final_path} ({mb:.1f} MB)", flush=True)
        return final_path

    t0 = time.time()
    total = 0
    accept_ranges = False
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "BroKnowsATrail/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            total = int(r.headers.get("Content-Length") or 0)
            accept_ranges = (r.headers.get("Accept-Ranges") or "").lower() == "bytes"
    except Exception:
        total = 0

    # Small file or no Range support -> single-stream stall-protected curl with -C -
    if total < 20 * 1024 * 1024 or not accept_ranges:
        tmp_p = final_path + ".tmp"
        for att in range(1, 7):
            r = subprocess.run([
                "curl", "-L", "-f", "-C", "-",
                "--speed-time", "20", "--speed-limit", "100000",
                "-sS", "-o", tmp_p, url,
            ])
            if r.returncode == 0 and os.path.exists(tmp_p) and os.path.getsize(tmp_p) >= min(min_ok_bytes, total or min_ok_bytes):
                os.replace(tmp_p, final_path)
                mb = os.path.getsize(final_path) / 1048576
                print(f"[DL] 1-stream done: {os.path.basename(final_path)} ({mb:.1f} MB in {time.time()-t0:.0f}s)", flush=True)
                return final_path
            if r.returncode == 33 and os.path.exists(tmp_p):
                os.remove(tmp_p)
        raise RuntimeError(f"Failed to download {url}")

    n = min(streams, max(2, total // (15 * 1024 * 1024)))
    chunk = (total + n - 1) // n
    base_dir = os.path.dirname(os.path.abspath(final_path))
    stem = os.path.basename(final_path)
    print(f"[DL] {n}-stream: {stem} ({total/1048576:.1f} MB, chunk={chunk/1048576:.1f} MB)", flush=True)

    def dl_part(i):
        s = i * chunk
        e = min(total - 1, s + chunk - 1)
        want = e - s + 1
        p = os.path.join(base_dir, f".{stem}.part_{i:02d}")
        for att in range(1, 7):
            if os.path.exists(p) and os.path.getsize(p) == want:
                return p
            rc = subprocess.run([
                "curl", "-L", "-f", "-r", f"{s}-{e}",
                "--speed-time", "20", "--speed-limit", "100000",
                "--retry", "2", "-sS", "-o", p, url,
            ]).returncode
            if rc == 0 and os.path.exists(p) and os.path.getsize(p) == want:
                return p
            time.sleep(0.5)
        raise RuntimeError(f"Part {i} failed for {url}")

    with ThreadPoolExecutor(n) as ex:
        parts = list(ex.map(dl_part, range(n)))

    assembled = final_path + ".assembled"
    with open(assembled, "wb") as out_f:
        for p in parts:
            with open(p, "rb") as in_f:
                while True:
                    buf = in_f.read(8 * 1024 * 1024)
                    if not buf:
                        break
                    out_f.write(buf)
    got = os.path.getsize(assembled)
    if got != total:
        os.remove(assembled)
        raise RuntimeError(f"Size mismatch for {stem}: got {got}, expected {total}")
    os.replace(assembled, final_path)
    for p in parts:
        try:
            os.remove(p)
        except OSError:
            pass
    dt = max(0.1, time.time() - t0)
    print(f"[DL] {n}-stream VERIFIED: {stem} ({got/1048576:.1f} MB in {dt:.0f}s, {(got/1048576)/dt:.1f} MB/s)", flush=True)
    return final_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--streams", type=int, default=12)
    args = ap.parse_args()
    download_parallel(args.url, args.out, streams=args.streams)
