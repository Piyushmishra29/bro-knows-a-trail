#!/usr/bin/env python3
"""Outbound traffic by site and content type (#132).

Reads the front proxy's JSON access logs (Caddy format, plain or .gz) and prints aggregate tables in
Markdown: bytes and requests by site, by kind of content, by status, by cache result, by day and by hour
of the day, plus the heaviest paths. Only Bro Knows A Spot hosts are counted.

Nothing personal is kept: no IP addresses, user agents, cookies, referrers or query strings are read
into the output. Run it on the server, next to the logs:

  python3 -I traffic_report.py /srv/_edge/logs/*broknowsaspot.online*

"size" in the logs is the response body as sent (after compression), so the totals are slightly below
what the provider bills, which also counts headers, TLS and traffic that never reaches the proxy.
"""
import gzip, json, re, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

SITE = re.compile(r"(^|\.)broknowsaspot\.online$")


def kind(path, ctype):
    p = path.lower()
    if p.startswith("/tiles/") or p.endswith(".pbf"): return "map tiles"
    if p.endswith(".gpx"): return "GPX"
    if p.startswith("/card/"): return "share cards"
    if p.startswith("/api/"): return "API"
    if p.endswith(".pdf") or "pdf" in ctype: return "PDFs"
    if p.endswith(".zip") or "zip" in ctype: return "ZIP downloads"
    if re.search(r"\.(jpe?g|png|webp|avif|gif|svg|ico)$", p) or ctype.startswith("image/"): return "images"
    if re.search(r"\.(woff2?|ttf|otf)$", p) or "font" in ctype: return "fonts"
    if re.search(r"\.(js|css|json)$", p) or "javascript" in ctype or "css" in ctype: return "scripts, styles, data"
    if p.startswith(("/trail/", "/region/", "/reserve/", "/species/", "/best", "/sitemap")): return "pages built from the database"
    if "html" in ctype or p.endswith("/"): return "pages"
    return "other"


def fmt(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024


def table(title, counter_b, counter_n, total, limit=None, sort_key=None):
    rows = sorted(counter_b, key=sort_key or (lambda k: -counter_b[k]))
    if limit: rows = rows[:limit]
    out = [f"\n### {title}\n", "| | Data sent | Share | Requests |", "|---|---:|---:|---:|"]
    for k in rows:
        out.append(f"| {k} | {fmt(counter_b[k])} | {100 * counter_b[k] / total:.1f}% | {counter_n[k]:,} |")
    return "\n".join(out)


def main(paths):
    B = defaultdict(Counter); N = defaultdict(Counter)
    first = last = None; total = 0; requests = 0; bad = 0
    for path in paths:
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    bad += 1; continue
                r = d.get("request") or {}
                host = (r.get("host") or "").split(":")[0].lower()
                if not SITE.search(host):
                    continue
                size = int(d.get("size") or 0); ts = float(d.get("ts") or 0)
                hdr = d.get("resp_headers") or {}
                ctype = ((hdr.get("Content-Type") or [""])[0]).lower()
                uri = (r.get("uri") or "/").split("?")[0]
                status = int(d.get("status") or 0)
                cache = (hdr.get("X-Cache") or ["not cached by nginx"])[0]
                when = datetime.fromtimestamp(ts, timezone.utc)
                k = kind(uri, ctype)
                for dim, key in (("site", host), ("kind", k), ("status", f"{status // 100}xx"),
                                 ("cache", f"{k}: {cache}" if k in ("API", "map tiles") else None),
                                 ("day", when.strftime("%Y-%m-%d")), ("hour", when.strftime("%H:00")),
                                 ("path", f"{host}{re.sub(r'/[0-9]+(/[0-9]+)*', '/N', uri)}")):
                    if key:
                        B[dim][key] += size; N[dim][key] += 1
                total += size; requests += 1
                first = ts if first is None or ts < first else first
                last = ts if last is None or ts > last else last
    if not requests:
        print("No Bro Knows A Spot requests found in these logs."); return
    span_h = (last - first) / 3600
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print("# Outbound traffic report\n")
    print(f"Period: {iso(first)} to {iso(last)} ({span_h:.1f} hours). {requests:,} requests, {fmt(total)} of response bodies"
          + (f", about {fmt(total / span_h * 24 * 30)} a month at this rate." if span_h >= 1 else "."))
    print("Response bodies as sent, after compression; billed traffic is somewhat higher." + (f" {bad} unreadable log lines skipped." if bad else ""))
    print(table("By site", B["site"], N["site"], total))
    print(table("By kind of content", B["kind"], N["kind"], total))
    print(table("Cache result (API and map tiles)", B["cache"], N["cache"], total))
    print(table("By status", B["status"], N["status"], total, sort_key=lambda k: k))
    print(table("By day (UTC)", B["day"], N["day"], total, sort_key=lambda k: k))
    print(table("By hour of the day (UTC)", B["hour"], N["hour"], total, sort_key=lambda k: k))
    print(table("Heaviest paths (numbers replaced by N)", B["path"], N["path"], total, limit=15))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
