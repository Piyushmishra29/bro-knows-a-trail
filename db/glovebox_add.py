#!/usr/bin/env python3
"""Add a PDF to the Glovebox downloads page (#115).

  python3 db/glovebox_add.py guide.pdf --kind trail --title "Kudremukh Trek" \
      --region Karnataka --country India --url https://trails.broknowsaspot.online/trail/136 \
      --blurb "Grassland ridge walk in the Western Ghats" [--paper A4] [--tags "ghats,monsoon"]

Copies the PDF to web/glovebox/pdf/<slug>.pdf, renders page 1 as the cover (web/glovebox/covers/<slug>.webp),
reads the page count, and adds or replaces the entry in web/glovebox/files.json and sitemap.xml.
Kinds: trail, wildlife, surf, offroad (4x4), camp, poster. Needs pdftoppm and pdfinfo (poppler) and Pillow.
"""
import argparse, datetime, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from PIL import Image

KINDS = ['trail', 'wildlife', 'surf', 'offroad', 'camp', 'poster']
GB = Path(os.environ.get('GLOVEBOX_DIR') or Path(__file__).resolve().parent / 'web' / 'glovebox')
SITE = 'https://glovebox.broknowsaspot.online/'

def slug(s):
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', s.lower())).strip('-')[:80]

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('pdf'); a.add_argument('--kind', required=True, choices=KINDS); a.add_argument('--title', required=True)
    a.add_argument('--region', default=''); a.add_argument('--country', default=''); a.add_argument('--url', default='')
    a.add_argument('--blurb', default=''); a.add_argument('--paper', default='A4'); a.add_argument('--tags', default='')
    a.add_argument('--slug', default='')
    o = a.parse_args()
    src = Path(o.pdf)
    s = o.slug or slug(f'{o.kind}-{o.title}')
    (GB / 'pdf').mkdir(parents=True, exist_ok=True); (GB / 'covers').mkdir(parents=True, exist_ok=True)
    dst = GB / 'pdf' / f'{s}.pdf'
    shutil.copyfile(src, dst)
    info = subprocess.run(['pdfinfo', str(dst)], capture_output=True, text=True, check=True).stdout
    pages = int(re.search(r'^Pages:\s+(\d+)', info, re.M).group(1))
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(['pdftoppm', '-f', '1', '-l', '1', '-png', '-scale-to-x', '900', '-scale-to-y', '-1', str(dst), f'{t}/c'], check=True)
        im = Image.open(next(Path(t).glob('c*.png'))).convert('RGB')
        w = 600; im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        im.save(GB / 'covers' / f'{s}.webp', 'WEBP', quality=82, method=6)
    f = GB / 'files.json'
    items = json.loads(f.read_text()) if f.exists() else []
    items = [x for x in items if x.get('id') != s]
    items.append({'id': s, 'title': o.title, 'kind': o.kind, 'region': o.region, 'country': o.country, 'blurb': o.blurb,
                  'url': o.url, 'paper': o.paper, 'pages': pages, 'bytes': dst.stat().st_size,
                  'file': f'pdf/{s}.pdf', 'cover': f'covers/{s}.webp',
                  'tags': [t.strip() for t in o.tags.split(',') if t.strip()], 'added': datetime.date.today().isoformat()})
    f.write_text(json.dumps(items, ensure_ascii=False, indent=1) + '\n')
    urls = [SITE] + [SITE + x['file'] for x in items]
    (GB / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + ''.join(f'<url><loc>{u}</loc></url>\n' for u in urls) + '</urlset>\n')
    print(f'added {s}: {pages} pages, {dst.stat().st_size/1048576:.1f} MB -> {len(items)} downloads in total')

if __name__ == '__main__':
    main()
