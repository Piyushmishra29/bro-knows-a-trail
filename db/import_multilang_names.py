#!/usr/bin/env python3
"""Import multi-language common names from iNaturalist taxonomy DwC-A zip into public.species_names.

Source (already on disk):
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/inaturalist-taxonomy.dwca.zip

Target:
  public.species_names (taxon_id, lang, lang_label, vernacular_name)

Safety / idempotency:
  - Checks pg_stat_activity for active pg_dump / COPY ... TO STDOUT before loading.
  - Filters to taxon_ids present in public.species_catalog.
  - NFC-normalizes, trims, removes control-char/blank/junk strings.
  - Skips exact case-insensitive duplicates of species_catalog.common_name for lang='en'.
  - Maps iNat lexicons (many of which have language='und' in the DwC-A) to clean ISO codes & labels.
  - Deduplicates (taxon_id, lang, vernacular_name) per language group.
  - Loads via temp staging COPY (CSV format) + INSERT ... ON CONFLICT DO NOTHING in committed chunks.
  - Builds btree + GIN trigram indexes and runs ANALYZE public.species_names.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import time
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

import psycopg2

ROOT = Path("/home/piyushmishra/bro-knows-a-trail")
ENV_PATH = ROOT / "db" / ".env"
ZIP_PATH = ROOT / "db" / "data" / "wildlife_global" / "inaturalist-taxonomy.dwca.zip"

CTRL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
WS_RE = re.compile(r"\s+")
HAS_WORD_RE = re.compile(r"[^\W\d_]", re.UNICODE)

# Non-language code/formula/placeholder lexicons to exclude
SKIP_SLUGS = {
    "hybrid-formula",
    "hybrid-formulae",
    "unknown",
    "aou-4-letter-codes",
    "aou-6-letter-codes",
    "vermont-flora-codes",
    "hodges-number",
    "u-s-d-a-symbol",
    "usda-plant-code",
    "6-letter-flora-codes",
    "ontario-plant-codes",
    "provisional-name",
    "informal-latinized-name-vernacular-concept-only",
    "author-publication-year",
    "l-number",
    "native-name",
    "latin",
    "ancient-egyptian-hieroglyphic",
    "golden-plovers",
    "namib-edelweiss",
    "aotearoa-new-zealand-bilingual-maori-and-english",
    "aotearoa-new-zealand-bilingual-english-and-maori",
    "nd",
}

# Canonical slug -> (lang_code, lang_label).
# Merges exact spelling variants (e.g. bangla+bengali -> bn, odia+oriya -> or)
# and fixes iNat DwC-A files that carry language='und' (e.g. Hindi, Tamil, Malayalam, etc.).
SLUG_TO_LANG: dict[str, tuple[str, str]] = {
    # Major global languages
    "english": ("en", "English"),
    "eng": ("en", "English"),
    "english-indian": ("en-IN", "English (India)"),
    "appalachian-english": ("en-US-app", "Appalachian English"),
    "spanish": ("es", "Spanish"),
    "spa": ("es", "Spanish"),
    "espanol-latinoamerica": ("es-419", "Spanish (Latin America)"),
    "spanish-costa-rica": ("es-CR", "Spanish (Costa Rica)"),
    "french": ("fr", "French"),
    "francais-du-canada": ("fr-CA", "French (Canada)"),
    "francais-de-nouvelle-caledonie": ("fr-NC", "French (New Caledonia)"),
    "cajun-french": ("frc", "Cajun French"),
    "jersey-french": ("nrf", "Jersey French"),
    "german": ("de", "German"),
    "ger": ("de", "German"),
    "low-german": ("nds", "Low German"),
    "swiss-german": ("gsw", "Swiss German"),
    "pennsylvania-german": ("pdc", "Pennsylvania German"),
    "japanese": ("ja", "Japanese"),
    "chinese": ("zh", "Chinese"),
    "chinese-simplified": ("zh-CN", "Chinese (Simplified)"),
    "chinese-traditional": ("zh-TW", "Chinese (Traditional)"),
    "mandarin-chinese": ("cmn", "Mandarin Chinese"),
    "cantonese": ("yue", "Cantonese"),
    "chinese-min-nan": ("nan", "Chinese (Min Nan)"),
    "min-dong-chinese": ("cdo", "Min Dong Chinese"),
    "min-chinese": ("zh-min", "Min Chinese"),
    "wuu-chinese": ("wuu", "Wu Chinese"),
    "hakka-chinese": ("hak", "Hakka Chinese"),
    "gan-chinese": ("gan", "Gan Chinese"),
    "literary-chinese": ("lzh", "Literary Chinese"),
    "portuguese": ("pt", "Portuguese"),
    "portuguese-brasil": ("pt-BR", "Portuguese (Brazil)"),
    "russian": ("ru", "Russian"),
    "arabic": ("ar", "Arabic"),
    "hassaniya-arabic": ("mey", "Hassaniya Arabic"),
    "italian": ("it", "Italian"),
    "ita": ("it", "Italian"),
    "dutch": ("nl", "Dutch"),
    "korean": ("ko", "Korean"),
    "thai": ("th", "Thai"),
    "northern-thai": ("nod", "Northern Thai"),
    "indonesian": ("id", "Indonesian"),
    "malay": ("ms", "Malay"),
    "vietnamese": ("vi", "Vietnamese"),
    "turkish": ("tr", "Turkish"),
    "tr": ("tr", "Turkish"),
    "swahili": ("sw", "Swahili"),
    "polish": ("pl", "Polish"),
    "swedish": ("sv", "Swedish"),
    "norwegian": ("nb", "Norwegian"),
    "nynorsk": ("nn", "Norwegian Nynorsk"),
    "finnish": ("fi", "Finnish"),
    "danish": ("da", "Danish"),
    "czech": ("cs", "Czech"),
    "slovak": ("sk", "Slovak"),
    "hungarian": ("hu", "Hungarian"),
    "hebrew": ("he", "Hebrew"),
    "ukrainian": ("uk", "Ukrainian"),
    "persian": ("fa", "Persian"),
    "greek": ("el", "Greek"),
    "romanian": ("ro", "Romanian"),
    "bulgarian": ("bg", "Bulgarian"),
    "croatian": ("hr", "Croatian"),
    "serbian": ("sr", "Serbian"),
    "slovenian": ("sl", "Slovenian"),
    "belarusian": ("be", "Belarusian"),
    "lithuanian": ("lt", "Lithuanian"),
    "latvian": ("lv", "Latvian"),
    "estonian": ("et", "Estonian"),
    "catalan": ("ca", "Catalan"),
    "galician": ("gl", "Galician"),
    "basque": ("eu", "Basque"),
    "albanian": ("sq", "Albanian"),
    "macedonian": ("mk", "Macedonian"),
    "georgian": ("ka", "Georgian"),
    "armenian": ("hy", "Armenian"),
    "azerbaijani": ("az", "Azerbaijani"),
    "kazakh": ("kk", "Kazakh"),
    "kyrgyz": ("ky", "Kyrgyz"),
    "uzbek": ("uz", "Uzbek"),
    "turkmen": ("tk", "Turkmen"),
    "tajik": ("tg", "Tajik"),
    "uyghur": ("ug", "Uyghur"),
    "mongolian": ("mn", "Mongolian"),
    "afrikaans": ("af", "Afrikaans"),
    "esperanto": ("eo", "Esperanto"),
    "icelandic": ("is", "Icelandic"),
    "faroese": ("fo", "Faroese"),
    "welsh": ("cy", "Welsh"),
    "irish": ("ga", "Irish"),
    "scottish-gaelic": ("gd", "Scottish Gaelic"),
    "manx": ("gv", "Manx"),
    "cornish": ("kw", "Cornish"),
    "breton": ("br", "Breton"),
    "occitan": ("oc", "Occitan"),
    "luxembourgish": ("lb", "Luxembourgish"),
    "frisian": ("fy", "Frisian"),
    "maltese": ("mt", "Maltese"),
    "asturian": ("ast", "Asturian"),
    "aragonese": ("an", "Aragonese"),
    "sardinian": ("sc", "Sardinian"),
    "sicilian": ("scn", "Sicilian"),
    "yiddish": ("yi", "Yiddish"),
    "kurdish": ("ku", "Kurdish"),
    "central-kurdish": ("ckb", "Central Kurdish"),
    "pashto": ("ps", "Pashto"),
    "burmese": ("my", "Burmese"),
    "khmer": ("km", "Khmer"),
    "lao": ("lo", "Lao"),
    "tibetan": ("bo", "Tibetan"),
    "tagalog": ("tl", "Tagalog"),
    "filipino": ("fil", "Filipino"),
    "cebuano": ("ceb", "Cebuano"),
    "ilokano": ("ilo", "Ilokano"),
    "waray-waray": ("war", "Waray-Waray"),
    "bikol": ("bcl", "Bikol"),
    "visayan": ("vis", "Visayan"),
    "javanese": ("jv", "Javanese"),
    "sundanese": ("su", "Sundanese"),
    "balinese": ("ban", "Balinese"),
    "bali": ("ban", "Balinese"),
    "aceh": ("ace", "Acehnese"),
    "acehnese": ("ace", "Acehnese"),
    "maori": ("mi", "Maori"),
    "cook-island-maori": ("rar", "Cook Islands Maori"),
    "hawaiian": ("haw", "Hawaiian"),
    "samoan": ("sm", "Samoan"),
    "tongan": ("to", "Tongan"),
    "fijian": ("fj", "Fijian"),
    "fij": ("fj", "Fijian"),
    "mon": ("mnw", "Mon"),
    "cre": ("cr", "Cree"),
    "palauan": ("pau", "Palauan"),
    "carolinian": ("cal", "Carolinian"),
    "chamorro": ("ch", "Chamorro"),
    "tahitian": ("ty", "Tahitian"),
    "tetum": ("tet", "Tetum"),
    "tok-pisin": ("tpi", "Tok Pisin"),
    # South Asian / Indian languages
    "hindi": ("hi", "Hindi"),
    "fiji-hindi": ("hif", "Fiji Hindi"),
    "tamil": ("ta", "Tamil"),
    "kannada": ("kn", "Kannada"),
    "kundapura-kannada": ("kn-kun", "Kundapura Kannada"),
    "malayalam": ("ml", "Malayalam"),
    "marathi": ("mr", "Marathi"),
    "bengali": ("bn", "Bengali"),
    "bangla": ("bn", "Bengali"),
    "telugu": ("te", "Telugu"),
    "gujarati": ("gu", "Gujarati"),
    "gujarati-kathiawadi": ("gu-kat", "Gujarati (Kathiawadi)"),
    "punjabi": ("pa", "Punjabi"),
    "punjab": ("pa", "Punjabi"),
    "western-punjabi": ("pnb", "Western Punjabi"),
    "nepali": ("ne", "Nepali"),
    "urdu": ("ur", "Urdu"),
    "assamese": ("as", "Assamese"),
    "odia": ("or", "Odia"),
    "oriya": ("or", "Odia"),
    "sanskrit": ("sa", "Sanskrit"),
    "konkani": ("kok", "Konkani"),
    "goan-konkani": ("gom", "Goan Konkani"),
    "manipuri": ("mni", "Manipuri"),
    "santali": ("sat", "Santali"),
    "sindhi": ("sd", "Sindhi"),
    "kashmiri": ("ks", "Kashmiri"),
    "maithili": ("mai", "Maithili"),
    "tulu": ("tcy", "Tulu"),
    "sinhala": ("si", "Sinhala"),
    "bhojpuri": ("bho", "Bhojpuri"),
    "dogri": ("doi", "Dogri"),
    "bodo": ("brx", "Bodo"),
    "khasi": ("kha", "Khasi"),
    "mizo": ("lus", "Mizo"),
    "newar": ("new", "Newar"),
    "dzongkha": ("dz", "Dzongkha"),
    "divehi": ("dv", "Divehi"),
    "kutchi": ("kfr", "Kutchi"),
    "hindko": ("hno", "Hindko"),
    "dangi": ("dangi", "Dangi"),
    # African languages
    "zulu": ("zu", "Zulu"),
    "xhosa": ("xh", "Xhosa"),
    "tswana": ("tn", "Tswana"),
    "setawana": ("tn", "Tswana"),
    "sotho": ("st", "Sotho"),
    "sotho-northern": ("nso", "Northern Sotho"),
    "sotho-southern": ("st", "Sotho"),
    "tsonga": ("ts", "Tsonga"),
    "venda": ("ve", "Venda"),
    "swati": ("ss", "Swati"),
    "shona": ("sn", "Shona"),
    "ndebele": ("nd", "Ndebele"),
    "ndebele-southern": ("nr", "Southern Ndebele"),
    "southern-ndebele": ("nr", "Southern Ndebele"),
    "ndebeke-southern": ("nr", "Southern Ndebele"),
    "herero": ("hz", "Herero"),
    "lozi": ("loz", "Lozi"),
    "silozi": ("loz", "Lozi"),
    "oshiwambo": ("kj", "Oshiwambo"),
    "kwangali": ("kwn", "Kwangali"),
    "mbukushu": ("mhw", "Mbukushu"),
    "amharic": ("am", "Amharic"),
    "amargna": ("am", "Amharic"),
    "oromo": ("om", "Oromo"),
    "oromiffaa": ("om", "Oromo"),
    "somali": ("so", "Somali"),
    "tigrinya": ("ti", "Tigrinya"),
    "hausa": ("ha", "Hausa"),
    "yoruba": ("yo", "Yoruba"),
    "igbo": ("ig", "Igbo"),
    "malagasy": ("mg", "Malagasy"),
    "kinyarwanda": ("rw", "Kinyarwanda"),
    "lunyarwanda": ("rw", "Kinyarwanda"),
    "kirundi": ("rn", "Kirundi"),
    "luganda": ("lg", "Luganda"),
    "runyankole": ("nyn", "Runyankole"),
    "lunyangkore": ("nyn", "Runyankole"),
    "chichewa": ("ny", "Chichewa"),
    "wolof": ("wo", "Wolof"),
    "bambara": ("bm", "Bambara"),
    "akan": ("ak", "Akan"),
    "twi": ("tw", "Twi"),
    "ewe": ("ee", "Ewe"),
    "ga": ("gaa", "Ga"),
    "lingala": ("ln", "Lingala"),
    "tshiluba": ("lua", "Tshiluba"),
    "kongo": ("kg", "Kongo"),
    "kikuyu": ("ki", "Kikuyu"),
    "kamba": ("kam", "Kamba"),
    "meru": ("mer", "Meru"),
    "kalenjin": ("kln", "Kalenjin"),
    "maasai": ("mas", "Maasai"),
    "luo": ("luo", "Luo"),
    "acholi": ("ach", "Acholi"),
    "ateso": ("teo", "Ateso"),
    "afar": ("aa", "Afar"),
    "comorian": ("zdj", "Comorian"),
    "sepedi": ("nso", "Northern Sotho"),
    # Americas / Indigenous / Creoles
    "maya": ("myn", "Maya"),
    "maya-peninsular": ("yua", "Yucatec Maya"),
    "nahuatl": ("nah", "Nahuatl"),
    "navajo": ("nv", "Navajo"),
    "ojibwe": ("oj", "Ojibwe"),
    "quechua": ("qu", "Quechua"),
    "guarani": ("gn", "Guarani"),
    "aymara": ("ay", "Aymara"),
    "cherokee": ("chr", "Cherokee"),
    "cree": ("cr", "Cree"),
    "inuktitut": ("iu", "Inuktitut"),
    "aleut": ("ale", "Aleut"),
    "arapaho": ("arp", "Arapaho"),
    "atikamekw": ("atj", "Atikamekw"),
    "haida": ("hai", "Haida"),
    "lushootseed": ("lut", "Lushootseed"),
    "secwepemc": ("shs", "Secwepemc"),
    "mi-kmaq": ("mic", "Mi'kmaq"),
    "nuuchahnulth": ("nuk", "Nuu-chah-nulth"),
    "tseltal": ("tzh", "Tseltal"),
    "tzotzil": ("tzo", "Tzotzil"),
    "mixteco": ("mix", "Mixteco"),
    "zoque": ("zoc", "Zoque"),
    "totonaco": ("tot", "Totonaco"),
    "haitian-creole": ("ht", "Haitian Creole"),
    "jamaican-patois": ("jam", "Jamaican Patois"),
    "mauritian-creole": ("mfe", "Mauritian Creole"),
    "sranan-tongo": ("srn", "Sranan Tongo"),
    "saramaccan": ("srm", "Saramaccan"),
    "papiamentu": ("pap", "Papiamentu"),
    "antillean-creole": ("acf", "Antillean Creole"),
    "french-guianese-creole": ("gcr", "French Guianese Creole"),
    "kweyol": ("acf", "Kwéyòl"),
    # Uralic / Turkic / Caucasian / East Asian minor
    "bashkir": ("ba", "Bashkir"),
    "chuvash": ("cv", "Chuvash"),
    "tatar": ("tt", "Tatar"),
    "hill-mari": ("mrj", "Hill Mari"),
    "avar": ("av", "Avar"),
    "avaric": ("av", "Avar"),
    "abkhazian": ("ab", "Abkhazian"),
    "adyghe": ("ady", "Adyghe"),
    "kabardian": ("kbd", "Kabardian"),
    "karelian": ("krl", "Karelian"),
    "ainu": ("ain", "Ainu"),
    "khakas": ("kjh", "Khakas"),
    "russian-buriat": ("bxr", "Buryat"),
    "aramaic": ("arc", "Aramaic"),
    "volapuk": ("vo", "Volapük"),
    "aromanian": ("rup", "Aromanian"),
    "alemannic": ("gsw-ale", "Alemannic"),
    "arpetan": ("frp", "Arpetan"),
}


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    with ENV_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def connect_db():
    env = load_env()
    return psycopg2.connect(
        host="127.0.0.1",
        port=5435,
        dbname="trails",
        user="trails",
        password=env["POSTGRES_PASSWORD"],
    )


def wait_for_no_dump(conn, max_wait_s: int = 120) -> None:
    waited = 0
    with conn.cursor() as cur:
        while waited < max_wait_s:
            cur.execute(
                """
                SELECT pid, left(query, 100)
                FROM pg_stat_activity
                WHERE state = 'active'
                  AND pid <> pg_backend_pid()
                  AND (query ILIKE '%pg_dump%' OR query ILIKE '%COPY % TO STDOUT%')
                """
            )
            rows = cur.fetchall()
            if not rows:
                return
            print(f"Waiting for active dump/export: {rows}", flush=True)
            time.sleep(5)
            waited += 5
    raise RuntimeError("Timed out waiting for active pg_dump / COPY TO STDOUT to finish")


def clean_name(raw: str) -> str | None:
    if not raw:
        return None
    s = unicodedata.normalize("NFC", raw).strip()
    if not s or len(s) > 200:
        return None
    if CTRL_RE.search(s):
        return None
    s = WS_RE.sub(" ", s)
    if not s or not HAS_WORD_RE.search(s):
        return None
    return s


def nice_label(slug: str, lexicon: str) -> str:
    lbl = (lexicon or "").strip()
    if lbl:
        # Clean stray trailing periods or unclosed parens from iNat lexicon names
        lbl = lbl.rstrip(".").strip()
        if lbl.count("(") > lbl.count(")"):
            lbl = lbl + ")"
        return lbl
    return slug.replace("-", " ").title()


def resolve_lang(zf: zipfile.ZipFile, filename: str) -> tuple[str, str] | None:
    slug = filename[len("VernacularNames-") : -4]
    if slug in SKIP_SLUGS:
        return None
    if slug in SLUG_TO_LANG:
        return SLUG_TO_LANG[slug]

    # Peek first non-header row for CSV language & lexicon
    csv_lang = ""
    lexicon = ""
    with zf.open(filename) as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
        next(r, None)
        for row in r:
            if len(row) > 6:
                if not csv_lang and row[2] and row[2] != "und":
                    csv_lang = row[2].strip()
                if not lexicon and row[6]:
                    lexicon = row[6].strip()
                if csv_lang and lexicon:
                    break
            elif len(row) > 2 and not csv_lang and row[2] and row[2] != "und":
                csv_lang = row[2].strip()

    label = nice_label(slug, lexicon)
    code = csv_lang if csv_lang and csv_lang != "und" else slug
    return (code, label)


def flush_batch(cur, rows: list[tuple[int, str, str, str]]) -> int:
    if not rows:
        return 0
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerows(rows)
    buf.seek(0)
    cur.execute(
        """
        CREATE TEMP TABLE IF NOT EXISTS _sn_stage (
            taxon_id integer NOT NULL,
            lang text NOT NULL,
            lang_label text,
            vernacular_name text NOT NULL
        ) ON COMMIT DELETE ROWS
        """
    )
    cur.copy_expert(
        "COPY _sn_stage (taxon_id, lang, lang_label, vernacular_name) FROM STDIN WITH (FORMAT csv)",
        buf,
    )
    cur.execute(
        """
        INSERT INTO public.species_names (taxon_id, lang, lang_label, vernacular_name)
        SELECT taxon_id, lang, lang_label, vernacular_name
        FROM _sn_stage
        ON CONFLICT (taxon_id, lang, vernacular_name) DO NOTHING
        """
    )
    return cur.rowcount


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--truncate", action="store_true", help="Truncate public.species_names before loading")
    parser.add_argument("--batch-size", type=int, default=50000, help="Rows per COPY/commit batch")
    parser.add_argument("--skip-indexes", action="store_true", help="Skip creating indexes after load")
    args = parser.parse_args()

    csv.field_size_limit(sys.maxsize)
    t0 = time.time()

    if not ZIP_PATH.exists():
        print(f"ERROR: zip not found at {ZIP_PATH}", file=sys.stderr)
        return 1

    conn = connect_db()
    conn.autocommit = False

    wait_for_no_dump(conn)

    print("Loading species_catalog taxon_id -> lower(common_name)...", flush=True)
    catalog_common: dict[int, str] = {}
    with conn.cursor() as cur:
        cur.execute("SELECT taxon_id, common_name FROM public.species_catalog")
        for tid, cname in cur.fetchall():
            catalog_common[tid] = cname.strip().lower() if cname else ""
    conn.commit()
    print(f"Loaded {len(catalog_common):,} species_catalog entries in {time.time() - t0:.1f}s", flush=True)

    if args.truncate:
        print("Truncating public.species_names...", flush=True)
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE public.species_names")
        conn.commit()

    # Group VernacularNames CSV files by canonical (lang_code, lang_label)
    groups: dict[str, tuple[str, list[str]]] = {}
    skipped_files: list[str] = []

    with zipfile.ZipFile(ZIP_PATH) as zf:
        vfiles = sorted(
            i.filename
            for i in zf.infolist()
            if i.filename.startswith("VernacularNames-") and i.filename.endswith(".csv")
        )
        print(f"Scanning {len(vfiles)} VernacularNames CSV files...", flush=True)
        for fn in vfiles:
            resolved = resolve_lang(zf, fn)
            if resolved is None:
                skipped_files.append(fn)
                continue
            code, label = resolved
            slug = fn[len("VernacularNames-") : -4]
            if code in groups:
                existing_label, flist = groups[code]
                flist.append(fn)
                if slug in SLUG_TO_LANG:
                    groups[code] = (label, flist)
            else:
                groups[code] = (label, [fn])

        print(
            f"Resolved {len(vfiles) - len(skipped_files)} files into {len(groups)} languages "
            f"(skipped {len(skipped_files)} non-language files)",
            flush=True,
        )

        # Process largest languages first for clear progress output
        sizes = {i.filename: i.file_size for i in zf.infolist()}
        ordered_codes = sorted(
            groups.keys(),
            key=lambda c: -sum(sizes[f] for f in groups[c][1]),
        )

        total_read = 0
        total_kept = 0
        total_inserted = 0
        total_skipped_en_dup = 0
        total_skipped_taxon = 0
        total_skipped_invalid = 0
        total_dedup = 0

        for idx, code in enumerate(ordered_codes, 1):
            label, files = groups[code]
            seen: set[tuple[int, str]] = set()
            batch: list[tuple[int, str, str, str]] = []
            lang_kept = 0
            lang_inserted = 0

            for fn in files:
                with zf.open(fn) as f:
                    reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
                    next(reader, None)  # skip header per meta.xml ignoreHeaderLines="1"
                    for row in reader:
                        if len(row) < 2:
                            continue
                        total_read += 1
                        raw_tid = row[0].strip()
                        if not raw_tid.isdigit():
                            total_skipped_invalid += 1
                            continue
                        tid = int(raw_tid)
                        cname_low = catalog_common.get(tid)
                        if cname_low is None:
                            total_skipped_taxon += 1
                            continue
                        name = clean_name(row[1])
                        if name is None:
                            total_skipped_invalid += 1
                            continue
                        if code == "en" and name.lower() == cname_low:
                            total_skipped_en_dup += 1
                            continue
                        key = (tid, name)
                        if key in seen:
                            total_dedup += 1
                            continue
                        seen.add(key)
                        batch.append((tid, code, label, name))
                        lang_kept += 1
                        total_kept += 1

                        if len(batch) >= args.batch_size:
                            with conn.cursor() as cur:
                                ins = flush_batch(cur, batch)
                            conn.commit()
                            lang_inserted += ins
                            total_inserted += ins
                            batch.clear()

            if batch:
                with conn.cursor() as cur:
                    ins = flush_batch(cur, batch)
                conn.commit()
                lang_inserted += ins
                total_inserted += ins
                batch.clear()

            if idx <= 30 or code in {"hi", "ta", "kn", "ml", "mr", "bn", "te", "gu", "pa", "ne", "ur", "as", "or", "sa"}:
                print(
                    f"  [{idx:>4}/{len(ordered_codes)}] {code:12s} ({label:28s}) "
                    f"kept={lang_kept:>9,} inserted={lang_inserted:>9,} files={len(files)}",
                    flush=True,
                )

    print(
        f"\nLoad complete in {time.time() - t0:.1f}s:\n"
        f"  total_read:           {total_read:,}\n"
        f"  total_skipped_taxon:  {total_skipped_taxon:,}\n"
        f"  total_skipped_inv:    {total_skipped_invalid:,}\n"
        f"  total_skipped_en_dup: {total_skipped_en_dup:,}\n"
        f"  total_dedup_in_lang:  {total_dedup:,}\n"
        f"  total_kept:           {total_kept:,}\n"
        f"  total_inserted:       {total_inserted:,}",
        flush=True,
    )

    if not args.skip_indexes:
        t_idx = time.time()
        print("\nCreating indexes (maintenance_work_mem=512MB)...", flush=True)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SET maintenance_work_mem = '512MB'")
            cur.execute("CREATE INDEX IF NOT EXISTS species_names_taxon_idx ON public.species_names (taxon_id)")
            print(f"  species_names_taxon_idx ready ({time.time() - t_idx:.1f}s)", flush=True)
            t_i2 = time.time()
            cur.execute("CREATE INDEX IF NOT EXISTS species_names_lang_idx ON public.species_names (lang)")
            print(f"  species_names_lang_idx ready ({time.time() - t_i2:.1f}s)", flush=True)
            t_i3 = time.time()
            cur.execute(
                "CREATE INDEX IF NOT EXISTS species_names_trgm_idx ON public.species_names USING gin (vernacular_name gin_trgm_ops)"
            )
            print(f"  species_names_trgm_idx ready ({time.time() - t_i3:.1f}s)", flush=True)
            t_an = time.time()
            cur.execute("ANALYZE public.species_names")
            print(f"  ANALYZE ready ({time.time() - t_an:.1f}s)", flush=True)

    # Verification stats
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT count(*), count(DISTINCT taxon_id), count(DISTINCT lang) FROM public.species_names")
        tot, dist_tax, dist_lang = cur.fetchone()
        print(f"\n=== FINAL STATS ===")
        print(f"Rows:               {tot:,}")
        print(f"Distinct taxon_id:  {dist_tax:,}")
        print(f"Distinct lang:      {dist_lang:,}")
        print("\nTop 20 languages:")
        cur.execute(
            """
            SELECT lang, min(lang_label) AS label, count(*) AS cnt
            FROM public.species_names
            GROUP BY lang
            ORDER BY cnt DESC
            LIMIT 20
            """
        )
        for lang, lbl, cnt in cur.fetchall():
            print(f"  {lang:12s} {str(lbl):26s} {cnt:>10,}")

    conn.close()
    print(f"\nAll done in {time.time() - t0:.1f}s.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
