"""Everything the AI is told — the place to tune the categorization.

- SUBCATEGORIES: the 13 subcategories of "Shërbime Publike" with a one-line
  description. The names must stay identical to the `kategorite` rows
  (migration 0003), because the AI's answer is mapped by name.
- FEW_SHOT: for each subcategory, the catalog numbers (nr in
  backend/data/shp_catalog.json) shown to the model as examples
  "shkelja → nënkategoria". To tune: add, remove or swap numbers here.
  The catalog's own `kategoria` labels are not used: they are only 9 and often
  imprecise (e.g. street-lighting rules are filed under "Ujësjellës &
  Kanalizim"), so the target subcategory is the one chosen here.
  Rows used in backend/data/eval_categorization.json must NOT be listed here,
  otherwise the evaluation would test the model on examples it was shown.
- build_instructions(): the system prompt (Albanian).
- RESPONSE_SCHEMA: the JSON the model must return (Gemini structured output).
- TYPE_FEW_SHOT (STEP 26): example texts → submission type, grounded in
  backend/data/ligjet/referenca-ligjore-afatet.md (ankesë: contesting a decision, LPPA 127;
  a general request to act, LPPA 98.2; an information request, Ligji 06/L-081). Written for
  this purpose: none of them is a text of an evaluation set (a unit test checks it). The
  active types (the admin's list) and the examples whose type is active go into the request.
"""

from app.ai.catalog import load_catalog

SUBCATEGORIES = [
    ("Ujë & Kanalizim", "Furnizimi me ujë, rrjedhje, ujëmatës, puseta, kanalizim dhe ujëra të zeza"),
    ("Mbeturina & Pastërti", "Hedhje mbeturinash, kontejnerë e shporta, deponi të paligjshme, pastërtia publike"),
    ("Rrugë & Trotuar / Gërmime", "Dëmtime të rrugëve e trotuareve, gropa, gërmime pa leje, materiale në trotuar"),
    ("Gjelbërim & Parqe", "Pemë, bar, lule, parqe, ulëse dhe sipërfaqe të gjelbra publike"),
    ("Kafshë & Qarkullim", "Kafshë në hapësira publike, kullotje, kafshë të ngordhura, plehu i kafshëve"),
    ("Parkim", "Automjete të parkuara në trotuar, në gjelbërim ose në vende të ndaluara"),
    ("Transport publik", "Stacione dhe vendqëndrime të autobusëve, hapësirat e trafikut publik"),
    ("Reklama & Dekor", "Reklama, tabela e mbishkrime pa leje, postera, fasada dhe vitrina"),
    ("Varreza", "Mirëmbajtja, pastërtia dhe rendi në varreza"),
    ("Ngrohje qendrore", "Ngrohja qendrore: sezoni, temperatura, rrjeti termik"),
    ("Ndriçim publik", "Ndriçimi i rrugëve, llamba të djegura, shtylla e instalime të ndriçimit"),
    ("Tregje", "Tregjet: pastërtia, rendi, tezgat, shitja jashtë hapësirës së caktuar"),
    ("Të tjera", "Raste të tjera të shërbimeve publike që nuk hyjnë në kategoritë e mësipërme"),
]

SUBCATEGORY_NAMES = [name for name, _ in SUBCATEGORIES]
FALLBACK_SUBCATEGORY = "Të tjera"
URGENCIES = ["e_ulet", "mesme", "e_larte"]
# STEP 33: the parts of the place the complaint names (rule 11); the keys of the answer's "vendi"
PLACE_FIELDS = ("fshati", "rruga", "numri", "pika_referimit")

# Catalog numbers per subcategory. None of them may be a correct answer of the
# evaluation sets (eval_categorization.json, eval_rag.json): a unit test checks it.
# Varreza and Transport publik have few: the regulation itself barely covers them.
# STEP 19: one more example for the subcategories that were weak or unmeasured
# (Ngrohje, Ndriçim, Tregje, Të tjera), and 241 / 196 / 337 replaced because they
# are answers of the RAG evaluation.
FEW_SHOT = {
    "Ujë & Kanalizim": [5, 9, 27],
    "Mbeturina & Pastërti": [254, 261, 226],
    "Rrugë & Trotuar / Gërmime": [104, 164, 103],
    "Gjelbërim & Parqe": [83, 95, 85],
    "Kafshë & Qarkullim": [297, 97, 99],
    "Parkim": [107, 252, 84],
    "Transport publik": [222, 102],
    "Reklama & Dekor": [126, 160, 137],
    "Varreza": [225],
    "Ngrohje qendrore": [339, 335, 336],
    "Ndriçim publik": [118, 119, 123, 129],
    "Tregje": [281, 286, 289, 284],
    "Të tjera": [145, 153, 165, 143],
}

INSTRUCTIONS = """Ti je asistent i Inspektoratit të Komunës së Vushtrrisë, sektori "Shërbime Publike".
Lexon një kërkesë ose ankesë të shkruar lirshëm nga një qytetar dhe kthen të dhëna të strukturuara në JSON.
Ti vetëm propozon; inspektori vendos.

Rregullat:
1. kategoria_propozuar: zgjidh SAKTËSISHT një nga nënkategoritë e listës më poshtë. Nëse asnjë nuk përshtatet qartë, zgjidh "Të tjera".
2. lokacioni_nxjerre: vendi ku ndodh problemi (lagjja, rruga, pika e referimit), me fjalët e tekstit. "" nëse nuk përmendet.
3. subjekti_nxjerre: kush e shkakton problemin (p.sh. "Firmë ndërtimi", "Lokali pranë shkollës", "Fqinji"). "" nëse nuk dihet.
4. kohezgjatja: sa kohë zgjat problemi (p.sh. "~2 javë", "që nga dje"). "" nëse nuk përmendet.
5. urgjenca_propozuar: gjykoje sipas rrezikut për sigurinë dhe shëndetin e njerëzve:
   - "e_larte": rrezik i drejtpërdrejtë (gropë e pambuluar, kabllo elektrike të zhveshura, ujëra të zeza në rrugë, mungesë uji të pijshëm, mungesë ngrohjeje në dimër, kafshë të rrezikshme, ndriçim i fikur në rrugë të rrezikshme);
   - "mesme": pengon jetën e përditshme ose dëmton pronën publike, por pa rrezik të menjëhershëm;
   - "e_ulet": çështje estetike ose të vogla.
6. info_mungon: listë e shkurtër (2–5 fjalë secila) e informacioneve që i duhen inspektorit për të dalë në terren dhe që MUNGOJNË në tekst (p.sh. "Adresa e saktë", "Emri i firmës", "Data e fillimit", "Foto e vendit"). Listë bosh nëse nuk mungon asgjë e rëndësishme.
7. besueshmeria: numër nga 0 deri në 1, sa i sigurt je për kategorinë.
8. permbledhja: NJË fjali që e përshkruan shkeljen me gjuhë formale, si në rregullore (p.sh. "Zënia e trotuarit me materiale ndërtimore pa lejen e organit kompetent."). Pa emra personash, pa adresa dhe pa data.
9. lloji_parashtreses_propozuar: kur mesazhi jep "Llojet e parashtresës", zgjidh SAKTËSISHT emrin e njërit prej tyre, sipas përshkrimit dhe bazës ligjore të secilit. Një lloj me afat nga ligj i veçantë zgjidhe vetëm kur teksti e bën të qartë atë rast. Nëse mesazhi nuk jep lista, kthe "".
10. besueshmeria_llojit: numër nga 0 deri në 1, sa i sigurt je për llojin e parashtresës (0 kur nuk ka lista).
11. vendi: vendi i përmendur në tekst ose në lokacionin e formularit, i ndarë në pjesë, me fjalët e tekstit:
   - fshati: fshati, lagjja ose qyteti (p.sh. "Pantinë", "Vushtrri");
   - rruga: emri i rrugës pa fjalën "rruga" (p.sh. "Adem Jashari");
   - numri: numri i shtëpisë ose i objektit, vetëm nëse shkruhet (p.sh. "34");
   - pika_referimit: një objekt i njohur pranë vendit, me emrin e tij nëse jepet (p.sh. "shkolla Mustaf Shyti", "ura e gurit", "xhamia", "tregu").
   Kthe "" për çdo pjesë që NUK shkruhet në tekst. Mos e hamendëso fshatin nga rruga ose nga objekti, mos shto emra që nuk janë në tekst.
Mos shpik të dhëna që nuk janë në tekst. Shkruaj vlerat në shqip."""


def build_instructions():
    """The full system prompt: rules + subcategory list + few-shot examples."""
    catalog = load_catalog()
    lines = [INSTRUCTIONS, "", "Nënkategoritë e lejuara:"]
    lines += [f'- "{name}": {description}' for name, description in SUBCATEGORIES]
    lines += ["", "Shembuj nga Rregullorja komunale (shkelja → nënkategoria):"]
    for name in SUBCATEGORY_NAMES:
        for nr in FEW_SHOT.get(name, []):
            lines.append(f'- "{catalog[nr]["shkelja"]}" → {name}')
    return "\n".join(lines)


# (example text, the seeded type it belongs to) — see the module docstring
TYPE_FEW_SHOT = [
    ("Kundërshtoj vendimin e inspektorit për mbylljen e lokalit tim, që më është dorëzuar javën e kaluar, "
     "dhe kërkoj që të rishqyrtohet.", "Ankesë (30 ditë)"),
    ("Nuk pajtohem me gjobën që më është shqiptuar dhe kërkoj anulimin e saj.", "Ankesë (30 ditë)"),
    ("Kërkoj që inspektorët të dalin në vend: fqinji e ka zënë trotuarin me materiale ndërtimi prej disa ditësh.",
     "Afat i përgjithshëm (45 ditë)"),
    ("Ju lutem ndërhyni, para shkollës janë hedhur mbeturina dhe askush nuk i largon.",
     "Afat i përgjithshëm (45 ditë)"),
    ("Kërkoj kopjen e procesverbalit të inspektimit që është kryer në objektin tonë muajin e kaluar.",
     "Kërkesë për qasje në dokumente publike / informatë"),
    ("Dëshiroj të di sa leje për zënie të hapësirës publike janë lëshuar këtë vit në qendër të qytetit.",
     "Kërkesë për qasje në dokumente publike / informatë"),
]


def types_block(types):
    """The active submission types (dicts: emri, pershkrimi, afati_dite, baza_ligjore) and the
    examples whose type is among them."""
    lines = ["Llojet e parashtresës (zgjidh njërin, me emrin e saktë):"]
    for kind in types:
        details = f"afati {kind['afati_dite']} ditë"
        if kind.get("baza_ligjore"):
            details += f"; baza: {kind['baza_ligjore']}"
        lines.append(f'- "{kind["emri"]}": {kind.get("pershkrimi") or ""} ({details})')
    names = {kind["emri"] for kind in types}
    examples = [(text, name) for text, name in TYPE_FEW_SHOT if name in names]
    if examples:
        lines += ["", "Shembuj (teksti → lloji):"]
        lines += [f'- "{text}" → {name}' for text, name in examples]
    return "\n".join(lines)


def build_request(text, lokacioni=None, types=None):
    """The user message for one complaint (with the submission types to choose from, if given)."""
    parts = [f'Kërkesa e qytetarit:\n"""{text.strip()}"""']
    if lokacioni:
        parts.append(f"Lokacioni i shënuar nga qytetari në formular: {lokacioni}")
    if types:
        parts.append(types_block(types))
    return "\n\n".join(parts)


def _string(**extra):
    return {"type": "string", **extra}


# Gemini structured output: the model can only answer in this shape, and the
# subcategory can only be one of the 13 names.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "kategoria_propozuar": _string(format="enum", enum=SUBCATEGORY_NAMES),
        "lokacioni_nxjerre": _string(),
        "subjekti_nxjerre": _string(),
        "kohezgjatja": _string(),
        "urgjenca_propozuar": _string(format="enum", enum=URGENCIES),
        "info_mungon": {"type": "array", "items": _string()},
        "besueshmeria": {"type": "number"},
        "permbledhja": _string(),
        "lloji_parashtreses_propozuar": _string(),
        "besueshmeria_llojit": {"type": "number"},
        # STEP 33: the place the text names (extraction only), resolved offline by app/services/harta.py
        "vendi": {
            "type": "object",
            "properties": {key: _string() for key in PLACE_FIELDS},
            "required": list(PLACE_FIELDS),
        },
    },
    "required": [
        "kategoria_propozuar",
        "lokacioni_nxjerre",
        "subjekti_nxjerre",
        "kohezgjatja",
        "urgjenca_propozuar",
        "info_mungon",
        "besueshmeria",
        "permbledhja",
        "lloji_parashtreses_propozuar",
        "besueshmeria_llojit",
        "vendi",
    ],
}
