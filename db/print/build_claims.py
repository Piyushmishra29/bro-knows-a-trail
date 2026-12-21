"""Who owns each photo (names compared without - _ and spaces: pdftotext drops a hyphen at a line break): no photo is printed in two books.

Reads the credits page of every rendered book (each photo is listed with its Wikimedia file name), in library order
(state issues first, then the series books), and writes data/photo_claims.json: {file name: first book that printed it}.
render.py then keeps every other book off that photo. Run after a render; re-render the books it lists; repeat until
it reports no repeats.

    python3 -I build_claims.py <dir with the PDFs and all.txt>
"""
import collections, json, os, re, subprocess, sys, urllib.parse

lib = sys.argv[1]
books = open(os.path.join(lib, "all.txt")).read().split()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "photo_claims.json")
old = {}  # rebuilt from the PDFs each time, in library order
owners, users = dict(old), collections.defaultdict(list)
for b in books:
    t = subprocess.run(["pdftotext", os.path.join(lib, b + ".pdf"), "-"], capture_output=True, text=True).stdout.replace("\n", " ")
    for fn in sorted(set(re.sub(r"[-_\s]", "", urllib.parse.unquote(f).lower()) for f in re.findall(r"File:([^\s“”]+?\.(?:jpe?g|png|tiff?|webp))", t, re.I))):
        users[fn].append(b)
        owners.setdefault(fn, b)
repeats = {fn: bs for fn, bs in users.items() if len(bs) > 1}
redo = sorted({b for fn, bs in repeats.items() for b in bs if b != owners[fn]})
json.dump({"note": "First book to print each photo; other books may not use it. Built by build_claims.py.", "owners": owners},
          open(out, "w"), indent=0, ensure_ascii=False)
print(f"{len(users)} photos, {len(repeats)} printed in more than one book")
print("re-render:", " ".join(redo) if redo else "none")
