"""The fixed rules of the fine decision ("Vendim për ndëshkim me gjobë", STEP 35), without the database:
the amount in Albanian words, the articles formatted like the officials write them, the fine of a
catalog row (its ranges and the "duhet verifikuar" flag), the required fields of each scenario, the
masking of personal numbers and the template defaults.

The frontend repeats the words and the required fields for the live preview
(frontend/src/pages/vendim/tekst.js); both are tested on the same examples.
"""

import re
import unicodedata

# --- the template (admin: "Shablloni i vendimit për gjobë"; versioned, audited) -------------------------------

DEFAULT_TEMPLATE = {
    "prefiksi": "13",
    "llogaria": "1000650310000041",
    "dite_pagese": 15,
    "dite_ankese": 8,
    "baza_ligjore": (
        "Bazuar në nenet 44 dhe 83 të Ligjit për Procedurën e Përgjithshme Administrative Nr. 05/L-031, nenet 56 "
        "dhe 58 të Ligjit për Kundërvajtje Nr. 05/L-087, si dhe në Rregulloren për Shërbimet Publike Komunale "
        "Nr. 155/13, datë 27.06.2013, Inspektorati Komunal nxjerr këtë:"),
    "keshilla_juridike": (
        "Kundër këtij vendimi, pala e pakënaqur mund të ushtrojë ankesë brenda {dite_ankese} ditëve pranë "
        "Komisionit për shqyrtimin e ankesave, përmes organit kompetent, Drejtorisë për Inspektime në Komunën e "
        "Vushtrrisë."),
    "verejtja": (
        "Nëse gjoba paguhet në afat prej {dite_pagese} ditësh nga dita e shqiptimit, personi juridik apo fizik "
        "paguan vetëm 50% të shumës së shqiptuar, në harmoni me Ligjin Nr. 05/L-087 për Kundërvajtje."),
    "shperndarja": ["1x1 Palës", "1x1 Arkivës"],
}
TEMPLATE_KEYS = tuple(DEFAULT_TEMPLATE)
TEXT_KEYS = ("baza_ligjore", "keshilla_juridike", "verejtja")
PLACEHOLDERS = {"dite_pagese", "dite_ankese"}
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")

# the texts of the layout (not editable)
REGULATION = "Rregulloren për Shërbimet Publike Komunale Nr. 155/13, datë 27.06.2013"
SUSPICION = ("sepse ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje bazuar në " + REGULATION + ".")
IN_FORCE = "Vendimi hyn në fuqi ditën e nënshkrimit."
CLOSING = "Andaj, nga e gjithë kjo që u cek më lartë, u vendos si në dispozitivin e këtij vendimi."
PAYMENT_COPY = ("Me rastin e pagesës së gjobës, një kopje e fletëpagesës i dorëzohet Inspektoratit Komunal në "
                "Komunën e Vushtrrisë.")
PHOTOS = "Bashkëngjitur me vendim mund të gjeni foto-dëshmitë e vendit të ngjarjes."


def fill(text, template):
    """A template text with its {dite_pagese} / {dite_ankese} filled."""
    return PLACEHOLDER.sub(lambda m: str(template.get(m.group(1), m.group(0))), text or "")


def unknown_placeholders(text):
    return sorted(set(PLACEHOLDER.findall(text or "")) - PLACEHOLDERS)


# --- the amount in words ------------------------------------------------------------------------------------

UNITS = ["", "një", "dy", "tre", "katër", "pesë", "gjashtë", "shtatë", "tetë", "nëntë"]
TEENS = ["dhjetë", "njëmbëdhjetë", "dymbëdhjetë", "trembëdhjetë", "katërmbëdhjetë", "pesëmbëdhjetë",
         "gjashtëmbëdhjetë", "shtatëmbëdhjetë", "tetëmbëdhjetë", "nëntëmbëdhjetë"]
TENS = ["", "", "njëzet", "tridhjetë", "dyzet", "pesëdhjetë", "gjashtëdhjetë", "shtatëdhjetë", "tetëdhjetë",
        "nëntëdhjetë"]


def _below_thousand(n):
    parts = []
    hundreds, rest = divmod(n, 100)
    if hundreds:
        parts.append(f"{UNITS[hundreds]}qind")
    if 10 <= rest < 20:
        parts.append(TEENS[rest - 10])
    else:
        tens, unit = divmod(rest, 10)
        if tens and unit:
            parts.append(f"{TENS[tens]} e {UNITS[unit]}")
        elif tens:
            parts.append(TENS[tens])
        elif unit:
            parts.append(UNITS[unit])
    return " e ".join(parts)


def number_words(n):
    """An amount in Albanian words: 150 → "njëqind e pesëdhjetë", 1250 → "një mijë e dyqind e pesëdhjetë"."""
    n = int(n)
    if n < 0 or n >= 1_000_000:
        raise ValueError(n)
    if n == 0:
        return "zero"
    thousands, rest = divmod(n, 1000)
    parts = []
    if thousands:
        parts.append(f"{_below_thousand(thousands)} mijë")
    if rest:
        parts.append(_below_thousand(rest))
    return " e ".join(parts)


def amount_text(amount):
    """100 → "100" (whole euros, as the decisions write them)."""
    return str(int(amount)) if amount is not None else ""


# --- the articles -------------------------------------------------------------------------------------------

ARTICLE = re.compile(r"Nen(?:i|it|in|et|eve)?\s+(\d+(?:\.\d+)*)", re.IGNORECASE)
AMOUNT = re.compile(r"(\d+)\s*(?:[–-]\s*(\d+))?\s*€")
PENAL_FROM = 160  # the penal provisions of the regulation are articles 163–168


def violated_text(neni):
    """The catalog's "Neni 126.3, pika 1" → "nenit 126.3, pika 1" (as written after "me dispozitat e")."""
    text = " ".join((neni or "").split())
    return re.sub(r"^nen(?:i|et)\s+", "nenit ", text, flags=re.IGNORECASE) if text else ""


def penal_text(number):
    """"165.1.15" → "nenit 165 paragrafi 1 lidhur me nënparagrafin 15 (165.1.15)"; "163.2" → "nenit 163
    paragrafi 2 (163.2)"; "168" → "nenit 168"."""
    number = (number or "").strip().rstrip(".")
    parts = number.split(".")
    if not number:
        return ""
    if len(parts) == 1:
        return f"nenit {parts[0]}"
    if len(parts) == 2:
        return f"nenit {parts[0]} paragrafi {parts[1]} ({number})"
    return f"nenit {parts[0]} paragrafi {parts[1]} lidhur me nënparagrafin {parts[2]} ({number})"


def basis_text(neni, penal):
    """The legal basis sentence of the reasoning: "nenit 126.3 të Rregullores …, e që është e ndëshkueshme
    sipas nenit 165 paragrafi 1 lidhur me nënparagrafin 15 (165.1.15)"."""
    text = f"{violated_text(neni)} të Rregullores për Shërbimet Publike Komunale Nr. 155/13"
    return f"{text}, e që është e ndëshkueshme sipas {penal_text(penal)}" if penal else text


def _penal_numbers(text):
    seen = []
    for number in ARTICLE.findall(text or ""):
        if int(number.split(".")[0]) >= PENAL_FROM and number not in seen:
            seen.append(number)
    return seen


def _fold(text):
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


# "100–500 € sipas Nenit 165.1.7", "… kur plotësohen kushtet e Nenit 168"
TIED = re.compile(r"(?:sipas|kushte(?:t|ve)\s+e)\s+Nen(?:i|it)\s+(\d+(?:\.\d+)*)", re.IGNORECASE)
LEADING = re.compile(r"^\s*(?:për\s+)?nen(?:i|in|it)\s+(\d+(?:\.\d+)*)\s*(:|parasheh)?", re.IGNORECASE)
SENTENCES = re.compile(r"\n|\.\s+(?=[A-ZËÇ])")


def _subject(text):
    """"për personin fizik/pronarin e punëtorisë zejtare" → "fizik"; "për subjektet juridike" → "juridik";
    both or neither → None."""
    folded = _fold(text)
    natural, legal = "fizik" in folded or "zejtar" in folded, "juridik" in folded
    return "fizik" if natural and not legal else "juridik" if legal and not natural else None


def _subjects_of(penal_field):
    """{"164.1.2": "juridik", "165.1.1": "fizik"} from "Neni 164.1.2 për personin juridik; neni 165.1.1 për
    personin fizik …" (an article named without a subject is left out)."""
    result = {}
    for segment in re.split(r"[;\n]", penal_field):
        subject = _subject(segment)
        for number in _penal_numbers(segment):
            if subject and number not in result:
                result[number] = subject
    return result


def fine_options(row):
    """The penal articles of a catalog row with the amounts each allows:
    {"opsionet": [{"neni": "165.1.7", "teksti": …, "intervalet": [[100, 500]], "verifiko": bool}], "verifiko": bool}.
    The "gjoba" text is read sentence by sentence and part by part (split by ";"). The amounts of a part
    belong, in this order, to: the article the part names ("sipas Nenit X", "Neni X: …", "Neni X parasheh …",
    "… nga Neni X"; "në Nenin 163.1" = the row's 163.1.x articles); the article the penal field names for the
    part's subject, when it names one article "për personin juridik" and another "për personin fizik"; the one
    article the sentence's "sipas Nenit X" / "kushtet e Nenit X" covers ("50 € për …; 100 € për …, sipas Nenit
    168."). The amounts of the other parts apply to every penal article of the row; a sentence that opens with
    a remark on an article ("Neni 168 nuk përmend …") gives no amount.
    "verifiko" = the catalog marks the row "duhet verifikuar", or it states no penal article; an option
    without an amount is to be verified too (the inspector checks the regulation)."""
    penal_field, fine_field = row.get("neni_ndeshkues") or "", row.get("gjoba") or ""
    penal = _penal_numbers(penal_field)
    subjects = _subjects_of(penal_field)
    general, by_article = [], {}

    def penal_of(number):  # "164.1.4" → itself; "163.1" (a paragraph) → the row's 163.1.x articles
        return [number] if number in penal else [n for n in penal if n.startswith(number + ".")]

    for sentence in (s for s in SENTENCES.split(fine_field) if s.strip()):
        leading = LEADING.match(sentence)
        if leading and not leading.group(2):
            continue  # "Neni 168 nuk përmend …": a remark on an article, its amounts are not a fine
        parts = [p for p in sentence.split(";") if p.strip()]
        named = [n for n in TIED.findall(sentence) if n in penal]  # "50 €…; 100 €…, sipas Nenit 168." (both)
        for part in parts:
            ranges = [[int(a), int(b or a)] for a, b in AMOUNT.findall(part)]
            if not ranges:
                continue
            tied = [n for n in TIED.findall(part) if int(n.split(".")[0]) >= PENAL_FROM]
            if leading and part is parts[0]:
                tied += penal_of(leading.group(1)) or [leading.group(1)]
            if not tied:  # "… që mbulohen nga Neni 165.1.14", "… të përfshira në Nenin 163.1"
                tied = [n for number in ARTICLE.findall(part) if int(number.split(".")[0]) >= PENAL_FROM
                        for n in (penal_of(number) or [number])]
            if not tied and _subject(part) and len(set(subjects.values())) == 2:  # one article per subject
                tied = [n for n in penal if subjects.get(n) == _subject(part)]
            if not tied and len(set(named)) == 1:
                tied = named
            if tied:
                for number in dict.fromkeys(tied):
                    by_article.setdefault(number, []).extend(ranges)
                    if number not in penal:
                        penal.append(number)
            else:
                general.extend(ranges)
    row_verify = "verifik" in _fold(penal_field + " " + fine_field)
    options = []
    for number in penal:
        ranges = _unique(by_article.get(number) or general)
        options.append({"neni": number, "teksti": penal_text(number), "intervalet": ranges,
                        "verifiko": row_verify or not ranges})
    return {"opsionet": options, "verifiko": row_verify or not options}


def _unique(ranges):
    result = []
    for item in ranges:
        if item not in result:
            result.append(item)
    return sorted(result)


def amount_allowed(amount, ranges):
    """True when the amount lies in one of the ranges (no ranges: any positive amount — to be verified)."""
    if amount is None or amount <= 0:
        return False
    return not ranges or any(low <= amount <= high for low, high in ranges)


# --- the fined party: required fields per scenario -----------------------------------------------------------

SCENARIOS = ("A", "B", "C", "D")
VEHICLE_SCENARIOS = ("B", "C")
PARTY_FIELDS = ("emri", "mbiemri", "nr_personal", "vendbanimi", "rruga", "biznesi", "forma", "nrb", "adresa_selise",
                "seli", "pergjegjesi", "urdhresa")
VEHICLE_FIELDS = ("lloji", "marka", "ngjyra", "targat", "vin", "regjistrim_deri")
REQUIRED = {
    "A": {"pala": ("emri", "mbiemri", "nr_personal", "vendbanimi", "rruga"), "automjeti": ()},
    "B": {"pala": ("biznesi", "forma", "nrb", "adresa_selise"), "automjeti": ("lloji", "marka", "ngjyra", "vin", "targat")},
    "C": {"pala": ("emri", "mbiemri", "vendbanimi"), "automjeti": ("lloji", "marka", "ngjyra", "targat", "vin")},
    "D": {"pala": ("forma", "biznesi", "nrb", "rruga", "seli", "pergjegjesi", "nr_personal", "urdhresa"),
          "automjeti": ()},
}
D_FIELDS = ("d_veprimi", "d_pershkrimi", "pv_meparshem_nr", "pv_meparshem_data")
D_ACTIONS = {"nuk_ka_vepruar": "nuk ka vepruar", "pjeserisht": "ka vepruar vetëm pjesërisht"}


def _filled(value):
    return value is not None and str(value).strip() != ""


def missing_fields(data):
    """The required fields still empty, as "pala.emri", "automjeti.vin", "shuma", … (the counter "N fusha
    mungojnë" and the check of "Lësho vendimin")."""
    scenario = data.get("skenari")
    if scenario not in SCENARIOS:
        return ["skenari"]
    party, vehicle = data.get("pala") or {}, data.get("automjeti") or {}
    missing = [f"pala.{f}" for f in REQUIRED[scenario]["pala"] if not _filled(party.get(f))]
    missing += [f"automjeti.{f}" for f in REQUIRED[scenario]["automjeti"] if not _filled(vehicle.get(f))]
    if scenario == "D":
        missing += [f for f in D_FIELDS if not _filled(data.get(f))]
    for field in ("nr_katalogut", "neni_ndeshkues", "shuma", "data_vendimit"):
        if not _filled(data.get(field)):
            missing.append(field)
    if not [p for p in data.get("arsyetimi") or [] if _filled(p)]:
        missing.append("arsyetimi")
    return missing


# --- masking ------------------------------------------------------------------------------------------------

def mask(value):
    """A personal number / VIN in a list: "1006543229" → "10065****29" (the first five and the last two)."""
    text = "".join(str(value or "").split())
    if not text:
        return text
    if len(text) <= 7:
        return "*" * len(text)
    return f"{text[:5]}****{text[-2:]}"


# --- the number of the decision -----------------------------------------------------------------------------

def number_text(prefix, sequence):
    """"13 Nr.45"; without a number (filled in by hand after the protocol): "13 Nr. ___"."""
    return f"{prefix} Nr.{sequence}" if sequence else f"{prefix} Nr. ___"


def fmt_date(value):
    return value.strftime("%d.%m.%Y") if value else ""
