#!/usr/bin/env python3
"""Places left on every trek in the Karnataka Forest Department booking portal (#172).

  check.py --once <out dir>   one check, then exit
  check.py --loop <out dir>   a check at start-up if the last one is old, then every 3 hours (00:05, 03:05 ... IST)

Writes slots.json (what the page reads) and history.jsonl (one line per check). Standard library only.
A file named PAUSED in <out dir> stops every request to the portal and takes the numbers off the page (takedown requests).
It reads the public availability form: no login, one request at a time. It never books or holds a place.
A number is only replaced by a newer number: if a lookup fails, the old one stays with its own check time.
"""
import datetime as dt, html, http.cookiejar, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

BASE = "https://aranyavihaara.karnataka.gov.in"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
EVERY_H, DAYS, PAUSE = 3, 30, 0.4
GRADES = {"ಸುಲಭ": "Easy", "ಮಧ್ಯಮ": "Moderate", "ಸಾಹಸಮಯ": "Adventurous", "ಕಠಿಣ": "Hard", "ಕಷ್ಟ": "Hard"}


class Odd(Exception):
    """The portal answered with something this script does not recognise."""


def text(h):
    h = re.sub(r"<(script|style)\b[\s\S]*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def parse_slots(page):
    """[{"time", "left", "total"}] for one trek on one day. Raises Odd if the page has no readable slot."""
    out = []
    page = re.sub(r"<(script|style)\b[\s\S]*?</\1>", " ", page)   # the page's own script holds an empty slot template
    for card in re.split(r'<div class="card slot_card', page)[1:]:
        n = re.search(r'class="available_text[^"]*">\s*(?:&nbsp;)*\s*(\d+)\s*/\s*(\d+)', card)
        t = re.search(r'class="slot_text[^"]*">([^<]*)<', card)
        if not n:
            raise Odd("slot without numbers")
        out.append({"time": clock(t[1]) if t else "", "left": int(n[1]), "total": int(n[2])})
    if not out:
        raise Odd("no slots on the page")
    return out


def clock(s):
    """'06:00 A.M TO 11.00A.M' -> '6 to 11 am'"""
    s = html.unescape(s)
    m = re.findall(r"(\d{1,2})[:.](\d\d)\s*([AP])", s, re.I)
    if len(m) != 2:
        return " ".join(s.split())
    f = lambda h, mi: str(int(h)) + ("" if mi == "00" else ":" + mi)
    a, b = [(f(h, mi), p.lower() + "m") for h, mi, p in m]
    return f"{a[0]} to {b[0]} {b[1]}" if a[1] == b[1] else f"{a[0]} {a[1]} to {b[0]} {b[1]}"


def parse_facts(page):
    """Distance, hours and difficulty as the portal states them."""
    t, f = text(page), {}
    if m := re.search(r"ದೂರ (\d+(?:\.\d+)?) ಕಿ", t): f["km"] = float(m[1])
    if m := re.search(r"ಅವಧಿ (\d+(?:\.\d+)?) ಗಂಟೆ", t): f["hours"] = float(m[1])
    if m := re.search(r"ಚಾರಣದ ಕಠಿಣತೆ (\S+)", t): f["grade"] = GRADES.get(m[1])
    return {k: v for k, v in f.items() if v}


def summary(slots):
    return sum(s["left"] for s in slots), sum(s["total"] for s in slots)


class Portal:
    def __init__(self): self.open()

    def open(self):
        self.web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.web.addheaders = [("User-Agent", "Mozilla/5.0 (compatible; trek-slots/1.0)")]
        self.home = self.get("/")[0]
        m = re.search(r'name="_token" value="([^"]+)', self.home)
        if not m: raise Odd("no form on the homepage")
        self.token = m[1]

    def get(self, path, form=None):
        body = urllib.parse.urlencode({"_token": self.token, **form}).encode() if form else None
        time.sleep(PAUSE)
        with self.web.open(BASE + path, body, timeout=40) as r:
            return r.read().decode("utf-8", "replace"), urllib.parse.urlparse(r.geturl()).path

    def ask(self, path, form):
        """Three tries with a growing wait; a fresh session each time, since they expire after 10 minutes."""
        for wait in (3, 10, None):
            try:
                return self.get(path, form)
            except (urllib.error.URLError, OSError) as e:
                if wait is None: raise
                time.sleep(wait)
                try: self.open()
                except (urllib.error.URLError, OSError, Odd): pass

    def districts(self):
        part = self.home.split('id="district"', 1)[-1].split("</select>", 1)[0]
        return re.findall(r'<option value="(\d+)"', part)

    def treks(self, d):
        # the portal has the two name fields swapped: "name" holds the English one
        return [(str(t["id"]), " ".join((t.get("name") or t.get("name_kn") or "").split()))
                for t in json.loads(self.ask("/get-treks", {"district_id": d})[0])]

    def closed(self, d, t):
        r = json.loads(self.ask("/get-blocked-dates", {"district_id": d, "trek_id": t})[0])
        return set(r.get("blockedDates") or [])

    def day(self, d, t, date):
        page, path = self.ask("/availability", {"district": d, "trek": t, "check_in": date.strftime("%d-%m-%Y")})
        if path != "/availability":   # sent back to the homepage: the portal will not sell this date
            return None, page
        return parse_slots(page), page


def check(old, log=print):
    now = dt.datetime.now(IST)
    dates = [now.date() + dt.timedelta(i) for i in range(1, DAYS + 1)]
    before = {t["id"]: t for t in (old or {}).get("treks", [])}
    p, treks, ok, bad = Portal(), [], 0, 0
    districts = p.districts()
    if not districts: raise Odd("no districts listed")
    for d in districts:
        for tid, name in p.treks(d):
            was = before.get(tid, {})
            t = {"id": tid, "name": name, "district": d, "days": {}, **{k: was[k] for k in ("km", "hours", "grade") if k in was}}
            shut = p.closed(d, tid)
            fails = 0
            for day in dates:
                iso, prev = day.isoformat(), was.get("days", {}).get(day.isoformat())
                if day.strftime("%d-%m-%Y") in shut:
                    t["days"][iso] = {"closed": 1, "at": int(time.time())}; continue
                if fails >= 3:   # this trek is not answering; leave the rest of its days for the next check
                    bad += 1
                    if prev: t["days"][iso] = prev
                    continue
                try:
                    slots, page = p.day(d, tid, day)
                    ok += 1; fails = 0
                except (urllib.error.URLError, OSError, Odd, ValueError) as e:
                    log(f"  {name} {iso}: {type(e).__name__} {e}")
                    bad += 1; fails += 1
                    if prev: t["days"][iso] = prev
                    continue
                if slots is None:
                    t["days"][iso] = {"closed": 1, "at": int(time.time())}; continue
                t.update(parse_facts(page))
                left, total = summary(slots)
                e = {"left": left, "total": total, "at": int(time.time())}
                if len(slots) > 1: e["slots"] = slots
                else: t["time"] = slots[0]["time"]
                if prev and "left" in prev: e["was"] = prev["left"]
                t["days"][iso] = e
            log(f"{name}: {sum('left' in x for x in t['days'].values())} bookable days")
            treks.append(t)
    if not treks or bad > ok:
        raise Odd(f"{bad} of {ok + bad} lookups failed; keeping the previous numbers")
    return {"checked": int(time.time()), "started": int(now.timestamp()), "every_hours": EVERY_H,
            "source": BASE, "failed": bad, "lookups": ok + bad, "treks": treks}


def save(path, data):
    with open(path + ".tmp", "w") as f: json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


def load(path):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return None


def run(out, log=print):
    path = os.path.join(out, "slots.json")
    data = check(load(path), log)
    save(path, data)
    line = {"at": data["checked"], "left": {t["id"]: {d[5:]: e["left"] for d, e in t["days"].items() if "left" in e} for t in data["treks"]}}
    with open(os.path.join(out, "history.jsonl"), "a") as f: f.write(json.dumps(line, separators=(",", ":")) + "\n")
    log(f"done: {len(data['treks'])} treks, {data['lookups']} lookups, {data['failed']} failed, {data['checked'] - data['started']} s")


def paused(out, log=print):
    """True if someone put a PAUSED file in the out dir. Also swaps the published numbers for a pause notice."""
    if not os.path.exists(os.path.join(out, "PAUSED")): return False
    path = os.path.join(out, "slots.json")
    if not (load(path) or {}).get("paused"):
        save(path, {"paused": 1, "checked": 0, "treks": []}); log("paused: numbers taken down")
    return True


def next_run(now):
    """The next 00:05, 03:05, 06:05 ... in India."""
    s = now.replace(minute=5, second=0, microsecond=0)
    while s <= now or s.hour % EVERY_H: s += dt.timedelta(hours=1)
    return s


def rest(out, until, log=print):
    """Wait for the next check, looking for the PAUSED file every minute. After a pause ends, check at once."""
    while (s := (until - dt.datetime.now(IST)).total_seconds()) > 0:
        if paused(out, log):
            while paused(out, log): time.sleep(60)
            return
        time.sleep(min(60, s))


def main():
    mode, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    log = lambda m: print(dt.datetime.now(IST).strftime("%d %b %H:%M:%S"), m, flush=True)
    if mode == "--once": return None if paused(out, log) else run(out, log)
    while paused(out, log): time.sleep(60)
    last = (load(os.path.join(out, "slots.json")) or {}).get("checked", 0)
    if time.time() - last < EVERY_H * 3600: time.rest(out, next_run(dt.datetime.now(IST)), log)
    while True:
        try: run(out, log); again = None
        except Exception as e:
            log(f"CHECK FAILED: {type(e).__name__}: {e}"); again = dt.datetime.now(IST) + dt.timedelta(minutes=30)
        at = next_run(dt.datetime.now(IST))
        if again: at = min(at, again)
        rest(out, at, log)


if __name__ == "__main__": main()
