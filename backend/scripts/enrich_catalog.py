"""One-time enrichment of the catalog for better RAG matching (not training).

Citizens write informally ("ka lënë dheun në trotuar"); the regulation is
formal ("moslargimi i materialit të tepërt nga sipërfaqet publike"). For every
catalog row this script asks Gemini for 3–6 plain-language keywords, ONE
example sentence as a citizen would write it, and the row's subcategory (one of
the 13 of "Shërbime Publike", an enum, so always valid). They are saved in
backend/data/shp_catalog_enriched.json (the subcategory can be corrected there by
hand). The RAG index adds keywords + example to the row's text and stores the
subcategory, so a search can stay inside the complaint's subcategory
(scripts/build_rag_index.py --rebuild).

Rows are sent in batches of 20 (≈18 calls for 343 rows). The file is saved
after every batch and the script skips rows already done (rows enriched before
the subcategory existed are done again), so if the free quota runs out it can
simply be run again later.

Run from inside backend/:
    venv\\Scripts\\python.exe scripts\\enrich_catalog.py
    venv\\Scripts\\python.exe scripts\\build_rag_index.py --rebuild
"""

import argparse
import json
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

with warnings.catch_warnings():
    warnings.simplefilter("ignore", FutureWarning)
    import google.generativeai as genai

from app.ai.catalog import load_catalog  # noqa: E402
from app.ai.prompt import SUBCATEGORIES, SUBCATEGORY_NAMES  # noqa: E402
from app.ai.rag import ENRICHED_PATH  # noqa: E402
from app.core import config  # noqa: E402

INSTRUCTIONS = (
    """Je ndihmës i Inspektoratit të Komunës së Vushtrrisë.
Për çdo shkelje nga Rregullorja për shërbime publike që të jepet (me numrin nr), shkruaj:
- fjale_kyce: 3 deri 6 fjalë ose shprehje të shkurtra të përditshme, siç do t'i përdorte një qytetar (jo terma juridikë);
- shembull: NJË fjali në shqip, siç do ta shkruante një qytetar ankesën për këtë rast (pa emra, pa adresa, pa numra nenesh);
- nenkategoria: nënkategoria ku bën pjesë shkelja, SAKTËSISHT një nga lista më poshtë.
Ktheje përgjigjen vetëm si JSON, një element për çdo nr të dhënë.

Nënkategoritë:
""" + "\n".join(f'- "{name}": {description}' for name, description in SUBCATEGORIES)
)

SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "nr": {"type": "integer"},
            "fjale_kyce": {"type": "array", "items": {"type": "string"}},
            "shembull": {"type": "string"},
            "nenkategoria": {"type": "string", "format": "enum", "enum": SUBCATEGORY_NAMES},
        },
        "required": ["nr", "fjale_kyce", "shembull", "nenkategoria"],
    },
}


def load_existing():
    if ENRICHED_PATH.exists():
        return json.loads(ENRICHED_PATH.read_text(encoding="utf-8"))
    return {"modeli": None, "krijuar": None, "rreshta": {}}


def save(data):
    ENRICHED_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Enrich the catalog with plain-language keywords")
    parser.add_argument("--model", default=config.GEMINI_MODEL)
    parser.add_argument("--batch", type=int, default=20)
    parser.add_argument("--delay", type=float, default=13.0, help="seconds between calls (free tier: 5 per minute)")
    args = parser.parse_args()

    if not config.GEMINI_API_KEY:
        sys.exit("GEMINI_API_KEY mungon në backend/.env")
    genai.configure(api_key=config.GEMINI_API_KEY)
    model = genai.GenerativeModel(
        args.model,
        system_instruction=INSTRUCTIONS,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json", response_schema=SCHEMA, temperature=0.2
        ),
    )

    data = load_existing()
    data["modeli"], data["krijuar"] = args.model, data["krijuar"] or datetime.now().isoformat(timespec="seconds")
    # rows enriched before the subcategory existed are done again
    todo = [row for nr, row in sorted(load_catalog().items())
            if not data["rreshta"].get(str(nr), {}).get("nenkategoria")]
    print(f"Për t'u pasuruar: {len(todo)} nga {len(load_catalog())} rreshta (modeli {args.model})")

    for start in range(0, len(todo), args.batch):
        batch = todo[start:start + args.batch]
        request = json.dumps([{"nr": r["nr"], "shkelja": r["shkelja"], "pershkrimi": r["pershkrimi"][:300]}
                              for r in batch], ensure_ascii=False)
        try:
            answer = json.loads(model.generate_content(request, request_options={"timeout": 120}).text)
        except Exception as error:
            save(data)
            first_line = str(error).splitlines()[0][:200]
            print(f"\nNdaluar: {type(error).__name__}: {first_line}")
            print(f"U ruajtën {len(data['rreshta'])} rreshta. Ekzekutojeni sërish më vonë për të vazhduar.")
            return
        wanted = {r["nr"] for r in batch}
        for item in answer:
            if item.get("nr") in wanted and item.get("shembull") and item.get("nenkategoria") in SUBCATEGORY_NAMES:
                data["rreshta"][str(item["nr"])] = {
                    "fjale_kyce": [k.strip() for k in item.get("fjale_kyce", []) if k.strip()][:6],
                    "shembull": item["shembull"].strip(),
                    "nenkategoria": item["nenkategoria"],
                }
        save(data)
        done = sum(1 for v in data["rreshta"].values() if v.get("nenkategoria"))
        print(f"  {done}/{len(load_catalog())} rreshta të pasuruar")
        if start + args.batch < len(todo):
            time.sleep(args.delay)

    print(f"\nGati: {len(data['rreshta'])} rreshta në {ENRICHED_PATH}")
    print("Tani rindërtoni indeksin: venv\\Scripts\\python.exe scripts\\build_rag_index.py --rebuild")


if __name__ == "__main__":
    main()
