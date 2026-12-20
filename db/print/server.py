"""Print service (#114): renders PDFs on first request, then serves them from a disk cache.

  GET /print/state/<slug>.pdf        state trail guide (India states for now)
  GET /print/trail/<id>.pdf          trail guide, A4
  GET /print/poster/<id>-a3.pdf      map poster, A3 (or -a2)
  GET /print/health

Renders run in a small process pool (WeasyPrint is CPU and memory heavy); identical requests share one render,
and a full queue answers 503 with Retry-After instead of piling up work. Only reachable through nginx.
"""
import os, re, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # run with python -I
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import render

CACHE = os.path.join(render.CACHE, "pdf", "v" + render.VERSION)
WORKERS = int(os.environ.get("RENDER_WORKERS", "2"))
QUEUE_MAX = int(os.environ.get("RENDER_QUEUE", "8"))
CACHE_MB = int(os.environ.get("PDF_CACHE_MB", "6000"))
ROUTES = [
    (re.compile(r"^/print/state/([a-z0-9-]{2,60})\.pdf$"), "state", lambda m: (m.group(1),), lambda m: f"{m.group(1)}-trail-guide.pdf"),
    (re.compile(r"^/print/trail/(\d{1,8})\.pdf$"), "trail", lambda m: (int(m.group(1)),), lambda m: f"trail-{m.group(1)}-guide.pdf"),
    (re.compile(r"^/print/poster/(\d{1,8})-(a3|a2)\.pdf$"), "poster", lambda m: (int(m.group(1)), m.group(2)), lambda m: f"trail-{m.group(1)}-poster-{m.group(2)}.pdf"),
]


def job(kind, args, path):
    """Runs in a worker process: render, then publish atomically."""
    try:
        pdf = {"state": render.state_guide, "trail": render.trail_guide, "poster": render.poster}[kind](*args)
    except render.NotFound:
        return "404"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "wb") as f:
        f.write(pdf)
    os.replace(tmp, path)
    return "ok"


pool = ProcessPoolExecutor(WORKERS)
inflight, lock = {}, threading.RLock()  # re-entrant: a render that is already done runs its callback inline
missing = {}  # path -> time of a 404, so unknown ids don't re-run the render


def prune():
    while True:
        try:
            files = []
            for root, _, names in os.walk(os.path.join(render.CACHE, "pdf")):
                for n in names:
                    p = os.path.join(root, n)
                    st = os.stat(p); files.append((st.st_atime, st.st_size, p))
            cur = "/v" + render.VERSION + "/"
            for _, s, p in files:
                if cur not in p:
                    os.remove(p)  # anything from an older layout version
            files = [f for f in files if cur in f[2]]
            total = sum(s for _, s, _ in files)
            for _, s, p in sorted(files):  # then least recently served first
                if total <= CACHE_MB * 1_000_000:
                    break
                os.remove(p); total -= s
        except Exception as e:
            print("prune:", e, flush=True)
        time.sleep(3600)


class H(BaseHTTPRequestHandler):
    server_version = "print"
    sys_version = ""

    def log_message(self, fmt, *a):
        print("%s %s" % (self.address_string(), fmt % a), flush=True)

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/print/health":
            return self.send(200, b"ok\n", headers=[("Cache-Control", "no-store")])
        for rx, kind, args, fname in ROUTES:
            m = rx.match(path)
            if m:
                break
        else:
            return self.send(404, b"not found\n")
        a = args(m)
        out = os.path.join(CACHE, kind, "-".join(map(str, a)) + ".pdf")
        if not os.path.exists(out):
            if time.time() - missing.get(out, 0) < 3600:
                return self.send(404, b"not found\n", headers=[("Cache-Control", "public, max-age=3600")])
            with lock:
                fut = inflight.get(out)
                if fut is None:
                    if len(inflight) >= QUEUE_MAX:
                        return self.send(503, b"busy, try again in a minute\n", headers=[("Retry-After", "30"), ("Cache-Control", "no-store")])
                    fut = inflight[out] = pool.submit(job, kind, a, out)
                    fut.add_done_callback(lambda f, o=out: (lock.acquire(), inflight.pop(o, None), lock.release()))
            try:
                res = fut.result(timeout=240)
            except Exception as e:
                print("render failed", kind, a, repr(e), flush=True)
                return self.send(503, b"could not make this PDF right now, try again soon\n", headers=[("Retry-After", "60"), ("Cache-Control", "no-store")])
            if res == "404":
                missing[out] = time.time()
                return self.send(404, b"not found\n", headers=[("Cache-Control", "public, max-age=3600")])
        with open(out, "rb") as f:
            body = f.read()
        os.utime(out)  # keeps popular files at the young end of the prune order
        self.send(200, body, "application/pdf", [("Content-Disposition", f'inline; filename="{fname(m)}"'),
                                                  ("Cache-Control", "public, max-age=604800"), ("X-Content-Type-Options", "nosniff")])


if __name__ == "__main__":
    threading.Thread(target=prune, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", 8000), H)
    srv.daemon_threads = True
    print(f"print service on :8000, {WORKERS} workers, cache {CACHE}", flush=True)
    srv.serve_forever()
