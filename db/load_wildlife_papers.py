#!/usr/bin/env python3
"""
Unified deduplicator, 1.14M-species & 46K-park linker, and bulk Postgres loader
for BKAS Wildlife research papers.

Reads all *.jsonl.gz files from:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/

Deduplicates by normalized DOI (fallback: sha1(lower(title)|year)), merges richest
abstract / highest cited_by / OA URL / topics / direct taxon & park IDs, links
against all species_catalog binomials and distinctive parks + protected_designations,
and bulk loads into:
  - public.research_papers
  - public.species_papers
  - public.park_papers

Checks pg_stat_activity for pg_dump / COPY ... TO STDOUT before writing.
"""

import csv
import glob
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict

import psycopg2

ROOT = "/home/piyushmishra/bro-knows-a-trail"
ENV_PATH = os.path.join(ROOT, "db", ".env")
PAPERS_DIR = os.path.join(ROOT, "db", "data", "wildlife_global", "papers")

GENERIC_PARK_NAMES = {
    "forest reserve", "national park", "state park", "game reserve",
    "nature reserve", "wildlife sanctuary", "protected area", "marine park",
    "bird sanctuary", "national forest", "provincial park", "regional park",
    "conservation area", "biosphere reserve", "ecological reserve",
    "national monument", "state forest", "wildlife reserve", "nature park",
    "wetland reserve", "marine reserve", "game park", "safari park",
    "county park", "city park", "botanical garden", "state reserve",
    "natural park", "natural reserve", "national reserve", "forest park",
    "recreation area", "wilderness area", "hunting reserve", "community forest",
    "scenic reserve", "heritage park", "island reserve", "coastal reserve",
    "national wildlife refuge", "state wildlife area", "wildlife management area",
}

GROUP_KEYWORDS = [
    ("Birds", re.compile(r"\b(bird|birds|avian|ornitholog\w*|passerine|raptor|waterfowl|seabird|songbird|aves|ibis|owl|eagle|hawk|parrot|penguin|albatross)\b", re.I)),
    ("Bats", re.compile(r"\b(bat|bats|chiroptera|echolocation|flying fox|microbat|megabat)\b", re.I)),
    ("Animals", re.compile(r"\b(mammal\w*|carnivor\w*|primate\w*|cetacean\w*|whale|dolphin|tiger|lion|leopard|jaguar|elephant|rhino\w*|giraffe|bear|wolf|deer|rodent|marsupial|ungulate)\b", re.I)),
    ("Reptiles", re.compile(r"\b(reptil\w*|snake|serpent|viper|cobra|lizard|gecko|chameleon|turtle|tortoise|crocodile|alligator|squamat\w*|herpetolog\w*)\b", re.I)),
    ("Amphibians", re.compile(r"\b(amphibi\w*|frog|toad|salamander|newt|caecilian|anura|tadpole|chytrid)\b", re.I)),
    ("Fish", re.compile(r"\b(fish|fishes|ichthyolog\w*|teleost|shark|elasmobranch|ray|coral reef|salmon|tuna|cichlid|reef fish|freshwater fish|marine fish)\b", re.I)),
    ("Insects", re.compile(r"\b(insect\w*|entomolog\w*|beetle|butterfly|moth|lepidoptera|coleoptera|hymenoptera|ant|bee|wasp|diptera|mosquito|dragonfly|orthoptera|hemiptera|pollinator)\b", re.I)),
    ("Arachnids", re.compile(r"\b(arachnid\w*|spider|scorpion|mite|tick|harvestman|araneae|acari)\b", re.I)),
    ("Mollusks", re.compile(r"\b(mollus[ck]\w*|gastropod|bivalve|cephalopod|snail|clam|oyster|mussel|squid|octopus|nudibranch)\b", re.I)),
    ("Crustaceans", re.compile(r"\b(crustace\w*|crab|lobster|shrimp|krill|copepod|barnacle|isopod|amphipod|decapod)\b", re.I)),
    ("Invertebrates", re.compile(r"\b(invertebrate\w*|coral|cnidaria|jellyfish|echinoderm|starfish|sea urchin|sponge|porifera|annelid|polychaete|flatworm|nematode|bryozoan)\b", re.I)),
    ("Fungi", re.compile(r"\b(fung[iu]s?\w*|mycolog\w*|mushroom|lichen|ascomycet\w*|basidiomycet\w*|mycorrhiz\w*|yeast|mold|mould)\b", re.I)),
    ("Flora", re.compile(r"\b(plant\w*|botan\w*|flora|vascular plant|angiosperm|gymnosperm|fern|orchid|tree|forest|grassland|vegetation|seed|pollen|bryophyte|moss|savanna|wetland plant)\b", re.I)),
    ("Microbes & Algae", re.compile(r"\b(alga[el]?|phytoplankton|diatom|cyanobacteri\w*|microb\w*|protist|dinoflagellate|seaweed|kelp|plankton)\b", re.I)),
]

# Binomial candidate regex: matches "Panthera tigris" (capitalized genus + lowercase epithet)
BINOMIAL_RE = re.compile(r"\b([A-Z][a-z]{2,24}\s+[a-z]{3,28})\b")
DOI_PREFIX_RE = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.I)
WS_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Words that commonly trigger false binomial matches in English prose
STOP_FIRST = {
    "the", "and", "for", "with", "from", "that", "this", "these", "those",
    "have", "were", "been", "into", "over", "under", "between", "among",
    "across", "during", "after", "before", "their", "there", "where", "which",
    "while", "when", "what", "most", "more", "some", "many", "such", "both",
    "each", "high", "low", "new", "old", "large", "small", "great", "north",
    "south", "east", "west", "central", "upper", "lower", "inner", "outer",
    "first", "second", "third", "major", "minor", "global", "local", "total",
    "mean", "data", "here", "thus", "also", "only", "both", "even", "than",
    "then", "just", "very", "well", "much", "does", "will", "would", "could",
    "should", "may", "might", "can", "are", "was", "has", "had", "our", "its",
    "his", "her", "all", "any", "but", "not", "yet", "nor", "for", "per", "via",
    "fig", "table", "abstract", "methods", "results", "conclusion", "species",
    "study", "studies", "analysis", "results", "paper", "review", "report",
    "using", "based", "found", "shown", "known", "given", "taken", "made",
    "india", "china", "brazil", "africa", "europe", "asia", "america",
    "australia", "canada", "mexico", "japan", "russia", "spain", "france",
    "italy", "germany", "united", "national", "international", "american",
    "european", "african", "asian", "tropical", "marine", "aquatic",
    "terrestrial", "forest", "desert", "island", "mountain", "river", "lake",
}


def load_pg_password():
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("POSTGRES_PASSWORD="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("POSTGRES_PASSWORD not found in db/.env")


def connect_pg():
    return psycopg2.connect(
        host="127.0.0.1", port=5435, dbname="trails", user="trails",
        password=load_pg_password()
    )


def wait_for_pg_dump(conn):
    while True:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT pid, left(query, 80)
                FROM pg_stat_activity
                WHERE state = 'active'
                  AND pid <> pg_backend_pid()
                  AND (query ILIKE '%pg_dump%' OR query ILIKE 'COPY % TO STDOUT%')
            """)
            rows = cur.fetchall()
        if not rows:
            return
        print(f"Waiting for active pg_dump/COPY ({rows})...", flush=True)
        time.sleep(5)


def norm_doi(doi):
    if not doi or not isinstance(doi, str):
        return None
    d = DOI_PREFIX_RE.sub("", doi.strip()).strip().lower()
    if d.startswith("doi:"):
        d = d[4:].strip()
    if not d or "/" not in d or len(d) > 255 or " " in d:
        return None
    return d


def make_dedup_key(doi, title, year):
    if doi:
        return "doi:" + doi
    t = NON_ALNUM_RE.sub(" ", (title or "").lower()).strip()
    h = hashlib.sha1(f"{t}|{year or ''}".encode("utf-8")).hexdigest()
    return "ty:" + h


def clean_text(s, max_len=None):
    if not s or not isinstance(s, str):
        return None
    s = s.replace("\x00", " ").strip()
    s = WS_RE.sub(" ", s)
    if not s:
        return None
    if max_len and len(s) > max_len:
        s = s[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return s


def load_reference_dicts(conn):
    t0 = time.perf_counter()
    species_map = {}  # lower(sci_name) -> (taxon_id, taxon_group)
    taxon_group_by_id = {}
    with conn.cursor() as cur:
        cur.execute("SELECT taxon_id, sci_name, taxon_group, total_obs FROM public.species_catalog ORDER BY total_obs DESC NULLS LAST")
        for tid, sci, grp, _ in cur:
            taxon_group_by_id[tid] = grp
            if not sci:
                continue
            parts = sci.strip().split()
            if len(parts) == 2:
                k = f"{parts[0]} {parts[1]}".lower()
                if parts[0].lower() not in STOP_FIRST and len(parts[0]) >= 3 and len(parts[1]) >= 3:
                    if k not in species_map:
                        species_map[k] = (tid, grp)

    # Load distinctive parks + linked protected_designations
    # Keep names that are unambiguous across parks (map to highest-species/area park if slight dup)
    park_name_map = {}  # lower(name) -> park_id
    park_counts = Counter()
    parks_raw = []
    with conn.cursor() as cur:
        cur.execute("""
            SELECT id, name, kind, coalesce(species_count,0), coalesce(area_km2,0)
            FROM public.parks
            WHERE name IS NOT NULL AND length(name) >= 8
            ORDER BY coalesce(species_count,0) DESC, coalesce(area_km2,0) DESC
        """)
        for pid, name, kind, spc, area in cur:
            n = WS_RE.sub(" ", name.strip()).lower()
            if len(n) < 8 or n in GENERIC_PARK_NAMES:
                continue
            # Require either >= 2 words or a very distinctive single word >= 10 chars
            words = n.split()
            if len(words) == 1 and len(n) < 10:
                continue
            if n in {"east", "west", "north", "south", "central"}:
                continue
            parks_raw.append((pid, n, kind, spc, area))
            park_counts[n] += 1

    valid_park_ids = set()
    for pid, n, kind, spc, area in parks_raw:
        valid_park_ids.add(pid)
        # Only index names shared by <= 2 parks (ordered by highest species_count first)
        if park_counts[n] <= 2 and n not in park_name_map:
            park_name_map[n] = pid

    # Add linked UNESCO / Ramsar designation names
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name, park_id
            FROM public.protected_designations
            WHERE park_id IS NOT NULL AND name IS NOT NULL AND length(name) >= 8
        """)
        for name, pid in cur:
            n = WS_RE.sub(" ", name.strip()).lower()
            if len(n) >= 10 and n not in GENERIC_PARK_NAMES and n not in park_name_map:
                park_name_map[n] = pid

    # Also build token-inverted index for super-fast park matching (no scanning 40K names per paper!)
    # Use rarest/longest non-stopword token >= 5 chars per park name
    park_stopwords = {
        "national", "park", "parks", "reserve", "reserves", "nature", "forest",
        "wildlife", "sanctuary", "protected", "area", "areas", "state", "marine",
        "conservation", "biosphere", "region", "regional", "mountain", "mountains",
        "island", "islands", "river", "valley", "county", "district", "natural",
        "heritage", "world", "ramsar", "wetland", "wetlands", "site", "zone",
        "lake", "lakes", "bay", "coast", "coastal", "north", "south", "east", "west",
        "central", "upper", "lower", "great", "little", "monte", "serra", "parque",
        "nacional", "reserva", "parc", "naturpark", "landschaftsschutzgebiet",
        "naturschutzgebiet", "nationalpark", "bird", "game", "provincial", "wilderness",
        "ecological", "refuge", "monument", "management", "tiger", "botanical", "garden",
    }
    park_by_anchor = defaultdict(list)
    for pname, pid in park_name_map.items():
        toks = [t for t in NON_ALNUM_RE.split(pname) if len(t) >= 5 and t not in park_stopwords]
        if not toks:
            continue
        # Require at least one distinctive anchor word (avoid matching pure "national park")
        # For 2-word names with generic suffix (e.g. "serengeti national park"), anchor is "serengeti"
        anchor = max(toks, key=len)
        # Only index anchor-based substring matching for names with explicit reserve/park/sanctuary/etc.
        # OR length >= 14 chars to avoid false positives in prose!
        is_explicit = any(w in pname for w in (
            "national park", "tiger reserve", "wildlife sanctuary", "biosphere reserve",
            "nature reserve", "marine park", "national reserve", "forest reserve",
            "conservation area", "provincial park", "game reserve", "natural park",
            "parque nacional", "parc national", "nationalpark", "wetland", "ramsar",
            "world heritage", "national wildlife refuge", "state park", "wilderness",
        ))
        if is_explicit or len(pname) >= 16:
            park_by_anchor[anchor].append((pname, pid))

    print(
        f"Loaded references in {time.perf_counter()-t0:.1f}s: "
        f"{len(species_map):,} species binomials, {len(taxon_group_by_id):,} total taxon_ids, "
        f"{len(park_name_map):,} distinctive parks, {len(park_by_anchor):,} park anchors",
        flush=True,
    )
    return species_map, taxon_group_by_id, valid_park_ids, park_by_anchor


def read_and_dedup(files, valid_taxons, valid_parks):
    t0 = time.perf_counter()
    papers = {}  # dedup_key -> dict
    raw_count = 0
    per_source = Counter()
    for path in sorted(files):
        src_count = 0
        try:
            with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    title = clean_text(rec.get("title"), 600)
                    url = clean_text(rec.get("url"), 1000)
                    if not title or not url or not (url.startswith("http://") or url.startswith("https://")):
                        continue
                    raw_count += 1
                    src_count += 1
                    doi = norm_doi(rec.get("doi"))
                    year = rec.get("year")
                    try:
                        year = int(year) if year is not None else None
                        if year is not None and (year < 1700 or year > 2030):
                            year = None
                    except Exception:
                        year = None
                    source = clean_text(rec.get("source"), 32) or "unknown"
                    per_source[source] += 1

                    key = make_dedup_key(doi, title, year)
                    cited_by = 0
                    try:
                        cited_by = max(0, int(rec.get("cited_by") or 0))
                    except Exception:
                        cited_by = 0
                    is_oa = bool(rec.get("is_oa"))
                    oa_url = clean_text(rec.get("oa_url"), 1000)
                    if oa_url and not (oa_url.startswith("http://") or oa_url.startswith("https://")):
                        oa_url = None
                    abstract = clean_text(rec.get("abstract"), 1200)
                    authors = clean_text(rec.get("authors"), 400)
                    journal = clean_text(rec.get("journal"), 300)
                    source_id = clean_text(str(rec.get("source_id") or ""), 120)
                    topics = []
                    for tp in (rec.get("topics") or [])[:8]:
                        tclean = clean_text(str(tp), 80)
                        if tclean:
                            topics.append(tclean)
                    dtids = [int(x) for x in (rec.get("direct_taxon_ids") or []) if isinstance(x, (int, str)) and str(x).isdigit() and int(x) in valid_taxons]
                    dpids = [int(x) for x in (rec.get("direct_park_ids") or []) if isinstance(x, (int, str)) and str(x).isdigit() and int(x) in valid_parks]

                    if key not in papers:
                        papers[key] = {
                            "doi": doi,
                            "source": source,
                            "source_id": source_id,
                            "title": title,
                            "authors": authors,
                            "year": year,
                            "journal": journal,
                            "cited_by": cited_by,
                            "is_oa": is_oa,
                            "oa_url": oa_url,
                            "url": f"https://doi.org/{doi}" if doi else url,
                            "abstract": abstract,
                            "topics": set(topics),
                            "direct_tids": set(dtids),
                            "direct_pids": set(dpids),
                        }
                    else:
                        ex = papers[key]
                        if cited_by > ex["cited_by"]:
                            ex["cited_by"] = cited_by
                        if is_oa and not ex["is_oa"]:
                            ex["is_oa"] = True
                        if oa_url and not ex["oa_url"]:
                            ex["oa_url"] = oa_url
                        if abstract and (not ex["abstract"] or len(abstract) > len(ex["abstract"])):
                            ex["abstract"] = abstract
                        if authors and not ex["authors"]:
                            ex["authors"] = authors
                        if journal and not ex["journal"]:
                            ex["journal"] = journal
                        if year and not ex["year"]:
                            ex["year"] = year
                        if len(topics) and len(ex["topics"]) < 8:
                            ex["topics"].update(topics)
                        if dtids:
                            ex["direct_tids"].update(dtids)
                        if dpids:
                            ex["direct_pids"].update(dpids)
        except Exception as e:
            print(f"WARN reading {path}: {e}", flush=True)
        print(f"  Read {os.path.basename(path)}: {src_count:,} raw records (total unique so far: {len(papers):,})", flush=True)

    print(
        f"Dedup complete in {time.perf_counter()-t0:.1f}s: {raw_count:,} raw -> {len(papers):,} unique papers | by_source={dict(per_source)}",
        flush=True,
    )
    return papers


def match_and_load(conn, papers, species_map, taxon_group_by_id, park_by_anchor):
    wait_for_pg_dump(conn)
    t0 = time.perf_counter()
    CHUNK = 100000

    paper_keys = list(papers.keys())
    sp_pairs = []  # (dedup_key, taxon_id, match_type)
    pk_pairs = []  # (dedup_key, park_id, match_type)

    matched_species_set = set()
    matched_parks_set = set()

    print(f"Matching & chunk-loading {len(paper_keys):,} unique papers (chunk={CHUNK:,})...", flush=True)
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TEMP TABLE tmp_papers (
              doi text, dedup_key text, source text, source_id text, title text,
              authors text, year smallint, journal text, cited_by integer,
              is_oa boolean, oa_url text, url text, abstract text,
              topics text[], taxon_groups text[]
            )
        """)
        conn.commit()

    def flush_papers(buf):
        wait_for_pg_dump(conn)
        buf.seek(0)
        with conn.cursor() as cur:
            cur.execute("TRUNCATE tmp_papers")
            cur.copy_expert("""
                COPY tmp_papers (
                  doi, dedup_key, source, source_id, title, authors, year, journal,
                  cited_by, is_oa, oa_url, url, abstract, topics, taxon_groups
                ) FROM STDIN WITH (FORMAT csv, NULL '')
            """, buf)
            cur.execute("""
                INSERT INTO public.research_papers (
                  doi, dedup_key, source, source_id, title, authors, year, journal,
                  cited_by, is_oa, oa_url, url, abstract, topics, taxon_groups
                )
                SELECT
                  doi, dedup_key, source, source_id, title, authors, year, journal,
                  cited_by, is_oa, oa_url, url, abstract, topics, taxon_groups
                FROM tmp_papers
                ON CONFLICT (dedup_key) DO UPDATE SET
                  cited_by = GREATEST(public.research_papers.cited_by, EXCLUDED.cited_by),
                  is_oa = public.research_papers.is_oa OR EXCLUDED.is_oa,
                  oa_url = COALESCE(public.research_papers.oa_url, EXCLUDED.oa_url),
                  abstract = CASE
                    WHEN length(COALESCE(EXCLUDED.abstract,'')) > length(COALESCE(public.research_papers.abstract,''))
                    THEN EXCLUDED.abstract ELSE public.research_papers.abstract END,
                  taxon_groups = (
                    SELECT ARRAY(SELECT DISTINCT unnest(public.research_papers.taxon_groups || EXCLUDED.taxon_groups))
                  )
            """)
            conn.commit()

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    buf_rows = 0

    for idx, key in enumerate(paper_keys):
        p = papers[key]
        title = p["title"]
        abstract = p["abstract"] or ""
        tgroups = set()

        # Direct taxon IDs
        local_t = {}
        for tid in p["direct_tids"]:
            local_t[tid] = "direct"
            tgroups.add(taxon_group_by_id[tid])

        # Binomial scan on title (priority)
        for m in BINOMIAL_RE.finditer(title):
            cand = m.group(1).lower()
            hit = species_map.get(cand)
            if hit:
                tid, grp = hit
                if tid not in local_t:
                    local_t[tid] = "title"
                tgroups.add(grp)

        # Binomial scan on abstract
        if abstract:
            for m in BINOMIAL_RE.finditer(abstract):
                cand = m.group(1).lower()
                hit = species_map.get(cand)
                if hit:
                    tid, grp = hit
                    if tid not in local_t:
                        local_t[tid] = "abstract"
                    tgroups.add(grp)

        for tid, mt in local_t.items():
            sp_pairs.append((key, tid, mt))
            matched_species_set.add(tid)

        # Park matching via anchor tokens
        local_p = {}
        for pid in p["direct_pids"]:
            local_p[pid] = "direct"

        title_l = title.lower()
        abs_l = abstract.lower() if abstract else ""
        checked_anchors = set()
        for tok in NON_ALNUM_RE.split(title_l):
            if len(tok) >= 5 and tok in park_by_anchor and tok not in checked_anchors:
                checked_anchors.add(tok)
                for pname, pid in park_by_anchor[tok]:
                    if pname in title_l:
                        if pid not in local_p:
                            local_p[pid] = "title"
        if abs_l:
            for tok in NON_ALNUM_RE.split(abs_l):
                if len(tok) >= 5 and tok in park_by_anchor and tok not in checked_anchors:
                    checked_anchors.add(tok)
                    for pname, pid in park_by_anchor[tok]:
                        if pname in abs_l:
                            if pid not in local_p:
                                local_p[pid] = "abstract"

        for pid, mt in local_p.items():
            pk_pairs.append((key, pid, mt))
            matched_parks_set.add(pid)

        if not tgroups:
            blob = title if not abstract else f"{title} {abstract[:500]}"
            for grp, rx in GROUP_KEYWORDS:
                if rx.search(blob):
                    tgroups.add(grp)

        topics_arr = "{" + ",".join('"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"' for t in sorted(p["topics"])[:8]) + "}"
        groups_arr = "{" + ",".join('"' + g.replace('"', '\\"') + '"' for g in sorted(tgroups)) + "}"

        writer.writerow([
            p["doi"] or "",
            key,
            p["source"],
            p["source_id"] or "",
            p["title"],
            p["authors"] or "",
            p["year"] if p["year"] is not None else "",
            p["journal"] or "",
            p["cited_by"],
            "t" if p["is_oa"] else "f",
            p["oa_url"] or "",
            p["url"],
            p["abstract"] or "",
            topics_arr,
            groups_arr,
        ])
        buf_rows += 1
        if buf_rows >= CHUNK:
            flush_papers(buf)
            buf = io.StringIO()
            writer = csv.writer(buf, lineterminator="\n")
            buf_rows = 0
            print(f"  Linked & flushed {idx+1:,}/{len(paper_keys):,} papers | sp_links={len(sp_pairs):,} pk_links={len(pk_pairs):,}", flush=True)

    if buf_rows > 0:
        flush_papers(buf)
        del buf

    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS tmp_papers")
        conn.commit()

    # Release large dict before loading link tables
    papers.clear()
    print(
        f"Matching + research_papers load done in {time.perf_counter()-t0:.1f}s: "
        f"{len(paper_keys):,} papers | {len(sp_pairs):,} species links ({len(matched_species_set):,} distinct species) | "
        f"{len(pk_pairs):,} park links ({len(matched_parks_set):,} distinct parks)",
        flush=True,
    )

    # Fetch dedup_key -> paper_id map
    key_to_id = {}
    with conn.cursor() as cur:
        cur.execute("SELECT id, dedup_key FROM public.research_papers")
        for pid, dkey in cur:
            key_to_id[dkey] = pid

    # Load species_papers in chunks
    t2 = time.perf_counter()
    if sp_pairs:
        wait_for_pg_dump(conn)
        with conn.cursor() as cur:
            cur.execute("CREATE TEMP TABLE tmp_sp (taxon_id integer, paper_id integer, match_type text)")
            conn.commit()
        for start in range(0, len(sp_pairs), CHUNK):
            sp_buf = io.StringIO()
            sp_w = csv.writer(sp_buf, lineterminator="\n")
            for dkey, tid, mt in sp_pairs[start : start + CHUNK]:
                pid = key_to_id.get(dkey)
                if pid is not None:
                    sp_w.writerow([tid, pid, mt])
            sp_buf.seek(0)
            with conn.cursor() as cur:
                cur.execute("TRUNCATE tmp_sp")
                cur.copy_expert("COPY tmp_sp (taxon_id, paper_id, match_type) FROM STDIN WITH (FORMAT csv)", sp_buf)
                cur.execute("""
                    INSERT INTO public.species_papers (taxon_id, paper_id, match_type)
                    SELECT taxon_id, paper_id, match_type FROM tmp_sp
                    ON CONFLICT (taxon_id, paper_id) DO UPDATE SET
                      match_type = CASE
                        WHEN EXCLUDED.match_type = 'direct' OR public.species_papers.match_type = 'direct' THEN 'direct'
                        WHEN EXCLUDED.match_type = 'title' OR public.species_papers.match_type = 'title' THEN 'title'
                        ELSE public.species_papers.match_type
                      END
                """)
                conn.commit()
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS tmp_sp")
            conn.commit()
    print(f"Loaded public.species_papers ({len(sp_pairs):,} rows) in {time.perf_counter()-t2:.1f}s", flush=True)

    # Load park_papers in chunks
    t3 = time.perf_counter()
    if pk_pairs:
        wait_for_pg_dump(conn)
        with conn.cursor() as cur:
            cur.execute("CREATE TEMP TABLE tmp_pk (park_id integer, paper_id integer, match_type text)")
            conn.commit()
        for start in range(0, len(pk_pairs), CHUNK):
            pk_buf = io.StringIO()
            pk_w = csv.writer(pk_buf, lineterminator="\n")
            for dkey, park_id, mt in pk_pairs[start : start + CHUNK]:
                pid = key_to_id.get(dkey)
                if pid is not None:
                    pk_w.writerow([park_id, pid, mt])
            pk_buf.seek(0)
            with conn.cursor() as cur:
                cur.execute("TRUNCATE tmp_pk")
                cur.copy_expert("COPY tmp_pk (park_id, paper_id, match_type) FROM STDIN WITH (FORMAT csv)", pk_buf)
                cur.execute("""
                    INSERT INTO public.park_papers (park_id, paper_id, match_type)
                    SELECT park_id, paper_id, match_type FROM tmp_pk
                    ON CONFLICT (park_id, paper_id) DO UPDATE SET
                      match_type = CASE
                        WHEN EXCLUDED.match_type = 'direct' OR public.park_papers.match_type = 'direct' THEN 'direct'
                        WHEN EXCLUDED.match_type = 'title' OR public.park_papers.match_type = 'title' THEN 'title'
                        ELSE public.park_papers.match_type
                      END
                """)
                conn.commit()
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS tmp_pk")
            conn.commit()
    print(f"Loaded public.park_papers ({len(pk_pairs):,} rows) in {time.perf_counter()-t3:.1f}s", flush=True)

    # Create indexes & ANALYZE
    t4 = time.perf_counter()
    print("Creating indexes & running ANALYZE...", flush=True)
    stmts = [
        "CREATE INDEX IF NOT EXISTS research_papers_cited_idx ON public.research_papers (cited_by DESC, year DESC)",
        "CREATE INDEX IF NOT EXISTS research_papers_year_idx ON public.research_papers (year DESC NULLS LAST, cited_by DESC)",
        "CREATE INDEX IF NOT EXISTS research_papers_oa_idx ON public.research_papers (cited_by DESC) WHERE is_oa",
        "CREATE INDEX IF NOT EXISTS research_papers_title_trgm_idx ON public.research_papers USING gin (title gin_trgm_ops)",
        "CREATE INDEX IF NOT EXISTS research_papers_fts_idx ON public.research_papers USING gin (to_tsvector('english', coalesce(title,'') || ' ' || coalesce(abstract,'')))",
        "CREATE INDEX IF NOT EXISTS research_papers_groups_idx ON public.research_papers USING gin (taxon_groups)",
        "CREATE INDEX IF NOT EXISTS species_papers_taxon_idx ON public.species_papers (taxon_id, match_type)",
        "CREATE INDEX IF NOT EXISTS species_papers_paper_idx ON public.species_papers (paper_id)",
        "CREATE INDEX IF NOT EXISTS park_papers_park_idx ON public.park_papers (park_id, match_type)",
        "CREATE INDEX IF NOT EXISTS park_papers_paper_idx ON public.park_papers (paper_id)",
        "ANALYZE public.research_papers",
        "ANALYZE public.species_papers",
        "ANALYZE public.park_papers",
    ]
    with conn.cursor() as cur:
        for sql in stmts:
            cur.execute(sql)
        conn.commit()
    print(f"Indexes & ANALYZE finished in {time.perf_counter()-t4:.1f}s", flush=True)


def verify(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT
              count(*) AS total_papers,
              count(*) FILTER (WHERE is_oa) AS oa_papers,
              count(*) FILTER (WHERE abstract IS NOT NULL AND abstract <> '') AS with_abstract,
              count(*) FILTER (WHERE doi IS NOT NULL) AS with_doi,
              max(cited_by) AS max_cited,
              min(year) AS min_year,
              max(year) AS max_year
            FROM public.research_papers
        """)
        print("research_papers:", cur.fetchone(), flush=True)
        cur.execute("SELECT source, count(*), count(*) FILTER (WHERE is_oa), count(*) FILTER (WHERE abstract IS NOT NULL) FROM public.research_papers GROUP BY source ORDER BY count(*) DESC")
        print("by_source:", cur.fetchall(), flush=True)
        cur.execute("SELECT count(*), count(DISTINCT taxon_id) FROM public.species_papers")
        print("species_papers (links, distinct_species):", cur.fetchone(), flush=True)
        cur.execute("""
            SELECT sc.taxon_group, count(DISTINCT sp.taxon_id) AS species, count(*) AS links
            FROM public.species_papers sp
            JOIN public.species_catalog sc ON sc.taxon_id = sp.taxon_id
            GROUP BY sc.taxon_group ORDER BY links DESC
        """)
        print("species_papers by group:", cur.fetchall(), flush=True)
        cur.execute("SELECT count(*), count(DISTINCT park_id) FROM public.park_papers")
        print("park_papers (links, distinct_parks):", cur.fetchone(), flush=True)
        cur.execute("""
            SELECT p.name, count(*) AS papers
            FROM public.park_papers pp
            JOIN public.parks p ON p.id = pp.park_id
            GROUP BY p.id, p.name ORDER BY papers DESC LIMIT 10
        """)
        print("top parks:", cur.fetchall(), flush=True)
        cur.execute("""
            SELECT sc.common_name, sc.sci_name, count(*) AS papers
            FROM public.species_papers sp
            JOIN public.species_catalog sc ON sc.taxon_id = sp.taxon_id
            WHERE sc.sci_name IN ('Panthera tigris','Ophiophagus hannah','Balaenoptera musculus','Elephas maximus','Ailuropoda melanoleuca')
            GROUP BY sc.taxon_id, sc.common_name, sc.sci_name ORDER BY papers DESC
        """)
        print("sample flagship species:", cur.fetchall(), flush=True)


def main():
    files = sorted(glob.glob(os.path.join(PAPERS_DIR, "*.jsonl.gz")))
    if not files:
        print(f"No *.jsonl.gz files found in {PAPERS_DIR}", file=sys.stderr)
        sys.exit(1)
    print(f"Found {len(files)} JSONL archives: {[os.path.basename(f) for f in files]}", flush=True)
    conn = connect_pg()
    species_map, taxon_group_by_id, valid_parks, park_by_anchor = load_reference_dicts(conn)
    papers = read_and_dedup(files, set(taxon_group_by_id.keys()), valid_parks)
    match_and_load(conn, papers, species_map, taxon_group_by_id, park_by_anchor)
    verify(conn)
    conn.close()


if __name__ == "__main__":
    main()
