"""Demo data for every page, chart and report of the app (STEP 36).

    venv\\Scripts\\python.exe scripts\\seed_demo.py            seed it (if it is already there, nothing changes)
    venv\\Scripts\\python.exe scripts\\seed_demo.py --fresh    remove the demo data, then seed again (dates from today)
    venv\\Scripts\\python.exe scripts\\seed_demo.py --remove   remove ONLY the demo data
    venv\\Scripts\\python.exe scripts\\seed_demo.py --counts   what the demo data holds, per table

The database is the backend's (.env DB_NAME, or the environment variable DB_NAME). Run the migrations first
(alembic upgrade head): the demo register is the table demo_te_dhena (migration 0021).

- Every row this script makes is written to demo_te_dhena (its table and id) in the same transaction, so
  `--remove` deletes exactly those rows, newest first, and the files under uploads/demo/. Real rows are never
  changed or deleted. A demo row that real data came to depend on (e.g. a real procesverbal that picked a demo
  legal basis) is kept, and said so.
- No Gemini call, ever: AI is switched off in this process and the gateway refuses every call. The AI's results
  (subcategory, submission type, deadline, summary, the place) are written directly, as if already analyzed.
  The decisions' reasoning and the reports' wording come from the templates.
- Fictional people only: invented names, well-formed but fake personal numbers (10 digits), business numbers
  (9 digits), plates and VINs. The existing director and admin act in the story (they assign, accept reports,
  annul a decision); the existing inspectors are left alone.
- Spread over the last 12 months, located on real places of Vushtrri from the offline map data (exact
  addresses, villages, and some without a place).

The demo inspectors log in with their e-mail and the password DEMO_PASSWORD below.
"""

import argparse
import json
import os
import random
import re
import shutil
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config  # noqa: E402

# --- no Gemini in this process ------------------------------------------------------------------------------
config.AI_ENABLED = False
config.GEMINI_API_KEY = ""
from app.ai import gateway  # noqa: E402


def _no_gemini(*args, **kwargs):
    raise gateway.AIUnavailable("disabled", "seed_demo: Gemini is never called")


gateway.call = _no_gemini

from sqlalchemy import and_, delete, event, func, insert, or_, select, update  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402

from app.ai import raporti as ai_reports  # noqa: E402
from app.ai.catalog import load_catalog  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.models import (  # noqa: E402
    Ankese, Attachment, AuditLog, Base, BazaLigjore, BisedaLexuar, BisedaMesazh, DemoRresht, Kategori, Kerkese,
    KerkeseAI, KerkeseNen, KerkesaInspektor, LlojInspektimi, LlojMostre, LlojParashtrese, Lokacion,
    MaseShkallezimi, Njoftim, Perdorues, Procesverbal, ProcesverbalBaza, ProcesverbalInspektor,
    ProcesverbalMoster, Pushim, Raport, TitullPozite, VendimGjobe, VendMesuar,
)
from app.db.session import SessionLocal  # noqa: E402
from app.services import harta, raportet, vendim_gjobe  # noqa: E402
from app.services import procesverbal as pv_service  # noqa: E402
from app.services.assignment import notify  # noqa: E402
from app.services.kerkesa import next_tracking_number  # noqa: E402

ai_reports.phrase_weekly = lambda rows: {}
ai_reports.phrase_period = lambda facts: {}

DEMO_PASSWORD = "Demo-Vushtrri-2026"
# under UPLOAD_DIR, one folder per database: the test runs never touch the real database's demo files
DEMO_DIR = f"demo/{config.DB_NAME}"
SEED = 36
N_CASES = 200

INSPECTORS = [  # (first, last, phone, title key)
    ("Valon", "Rexhepi", "+383 44 210 301", "sektor"),
    ("Fitore", "Kastrati", "+383 44 210 302", "mbeturina"),
    ("Driton", "Shala", "+383 44 210 303", "sektor"),
    ("Blerta", "Morina", "+383 44 210 304", "uje"),
    ("Ilir", "Zeqiri", "+383 44 210 305", "sektor"),
    ("Mimoza", "Hasani", "+383 44 210 306", "sektor"),
    ("Shpend", "Gjinovci", "+383 44 210 307", "sektor"),
    ("Liridona", "Bajrami", "+383 44 210 308", "sektor"),
]
FIRST = ["Arbër", "Besa", "Dardan", "Erza", "Fatos", "Gresa", "Hekuran", "Jeta", "Kushtrim", "Lirie", "Mentor",
         "Njomza", "Petrit", "Rina", "Shkumbin", "Teuta", "Uran", "Vlora", "Yll", "Zana", "Agon", "Donika",
         "Egzon", "Flaka", "Gentrit", "Hana", "Jetmir", "Kaltrina", "Leotrim", "Merita"]
LAST = ["Abazi", "Beqiri", "Çeku", "Dauti", "Elshani", "Fazliu", "Gashi", "Haliti", "Islami", "Jashari", "Kurti",
        "Latifi", "Mehmeti", "Nimani", "Osmani", "Pacolli", "Qerimi", "Rama", "Sadiku", "Tahiri", "Ukaj",
        "Veseli", "Xhaferi", "Ymeri", "Zogaj", "Avdiu", "Bytyqi", "Dema", "Hoti", "Kelmendi"]
BUSINESSES = ["Kafe Bar Lumi", "Market Dardania", "Ndërtimi Vushtrria", "Transporti Ibri", "Furra Shkodrani",
              "Auto Larja Diamant", "Restorant Kalaja", "Mobileria Druri", "Betoni Shala", "Kasapi Halal Rina"]

# the 13 subcategories (migration 0003): texts of complaints ({ku} = the place), the AI's formal summary,
# the catalog articles that fit, the weight (how often)
SUBS = {
    "Ujë & Kanalizim": (3, [26, 22, 76], [
        "Prej disa ditësh rrjedh ujë nga gypi i ujësjellësit {ku}. Uji derdhet në rrugë dhe krijon pellgje.",
        "Kanalizimi është i bllokuar {ku} dhe ujërat e zeza dalin në sipërfaqe; era është e padurueshme.",
        "Një banor e ka lidhur shtëpinë në kanalizim pa leje {ku} dhe hapi kanalin në rrugë."],
        "Rrjedhje e ujit ose ujërave të zeza nga rrjeti publik {vend}."),
    "Mbeturina & Pastërti": (4, [241, 244, 84], [
        "Mbeturinat nuk janë marrë prej dy javësh {ku}; kontejnerët janë plot dhe mbeturinat janë hedhur përreth.",
        "Dikush hedh mbeturina ndërtimore natën {ku}, pranë rrugës.",
        "Kontejneri është djegur dhe mbeturinat shpërndahen nga era {ku}."],
        "Hedhje e mbeturinave jashtë vendeve të caktuara {vend}."),
    "Rrugë & Trotuar / Gërmime": (3, [55, 110], [
        "Gropa e madhe në asfalt {ku} rrezikon veturat dhe këmbësorët.",
        "Një firmë ka bërë gërmime {ku} dhe nuk e ka kthyer trotuarin në gjendjen e mëparshme.",
        "Materiali ndërtimor është lënë mbi trotuar {ku}; këmbësorët ecin nëpër rrugë."],
        "Dëmtim i rrugës ose i trotuarit dhe material i palarguar {vend}."),
    "Gjelbërim & Parqe": (2, [290, 324], [
        "Janë prerë pemët në hapësirën e gjelbër {ku} pa asnjë leje.",
        "Bari në hapësirën e gjelbër {ku} nuk është kositur me muaj.",
        "Lodrat e fëmijëve në parkun {ku} janë të thyera dhe të rrezikshme."],
        "Dëmtim ose mosmirëmbajtje e hapësirës së gjelbër {vend}."),
    "Kafshë & Qarkullim": (2, [], [
        "Një tufë qensh endacakë sillet {ku} dhe i tremb fëmijët që shkojnë në shkollë.",
        "Bagëtia kullot e lirë {ku} dhe del në rrugën kryesore.",
        "Një kafshë e ngordhur është lënë pranë rrugës {ku}."],
        "Kafshë të lira ose të ngordhura në hapësirë publike {vend}."),
    "Parkim": (2, [], [
        "Veturat parkohen mbi trotuar {ku} dhe këmbësorët nuk kanë ku të ecin.",
        "Një kamion parkohet çdo ditë në vendin për persona me aftësi të kufizuara {ku}.",
        "Vetura të braktisura qëndrojnë prej muajsh {ku}."],
        "Parkim i paligjshëm në sipërfaqe publike {vend}."),
    "Transport publik": (1, [], [
        "Autobusi i linjës nuk ndalet në stacionin {ku} dhe nxënësit mbesin në rrugë.",
        "Stacioni i autobusit {ku} është pa strehë dhe xhamat janë thyer.",
        "Furgonët e linjës ngarkojnë udhëtarë jashtë stacionit {ku}."],
        "Parregullsi në transportin publik të udhëtarëve {vend}."),
    "Reklama & Dekor": (1, [], [
        "Një pano e madhe reklamuese është vendosur pa leje {ku} dhe pengon dukshmërinë në kryqëzim.",
        "Afishe të shumta janë ngjitur në muret e shkollës {ku}.",
        "Tabela e dyqanit {ku} është gjysmë e rrëzuar dhe rrezikon kalimtarët."],
        "Vendosje e reklamave pa leje në hapësirë publike {vend}."),
    "Varreza": (1, [], [
        "Varrezat {ku} nuk mirëmbahen; gardhi është rrëzuar dhe hyjnë bagëtitë.",
        "Mbeturina hidhen pranë varrezave {ku}.",
        "Rruga hyrëse e varrezave {ku} është e pakalueshme pas shiut."],
        "Mosmirëmbajtje e varrezave {vend}."),
    "Ngrohje qendrore": (1, [], [
        "Në banesat kolektive {ku} radiatorët janë të ftohtë prej tri ditësh.",
        "Gypi i ngrohjes qendrore rrjedh {ku} dhe del avull nga toka.",
        "Ngrohja qendrore ndalet natën {ku} edhe pse e paguajmë rregullisht."],
        "Ndërprerje ose defekt i ngrohjes qendrore {vend}."),
    "Ndriçim publik": (2, [], [
        "Llambat e ndriçimit publik {ku} nuk punojnë prej një muaji; rruga është në terr.",
        "Një shtyllë e ndriçimit është e pjerrët dhe kabllot janë të zhveshura {ku}.",
        "Dritat e rrugës {ku} qëndrojnë ndezur gjatë gjithë ditës."],
        "Defekt i ndriçimit publik {vend}."),
    "Tregje": (1, [], [
        "Shitësit ambulantë shesin mallra mbi trotuar {ku} pa leje.",
        "Pas tregut të së enjtes mbeturinat mbesin në rrugë {ku}.",
        "Një shitës shet mish jashtë frigoriferit {ku}."],
        "Tregti e paligjshme ose mosmirëmbajtje e tregut {vend}."),
    "Të tjera": (1, [], [
        "Zhurma nga një lokal {ku} vazhdon deri pas mesnate.",
        "Një ndërtesë e braktisur {ku} është rrezik për fëmijët që hyjnë brenda.",
        "Uji i shiut nga çatia e fqinjit derdhet në oborrin tonë {ku}."],
        "Parregullsi tjetër në hapësirë publike {vend}."),
}
VAGUE = ["pranë shtëpisë sime", "në lagjen tonë", "afër shkollës", "te kthesa e rrugës", "pas ndërtesës"]
FINDINGS = {
    1: "U konstatua parregullsia e paraqitur; subjekti u njoftua dhe u paralajmërua me vërejtje.",
    2: "U konstatua parregullsia; subjektit iu caktua afat për ta mënjanuar atë.",
    3: "U konstatua parregullsia; do të bëhet riinspektim pas afatit të caktuar.",
    4: "U konstatua shkelja e dispozitave të Rregullores; u shqiptua masa ndëshkimore.",
}
# the penal article for (catalog article, a business?): the catalog row's own option for that kind of party
PENAL = {(55, False): "166.1.1", (55, True): "163.1.6", (26, True): "164.1.2", (26, False): "165.1.1"}
RETURN_COMMENTS = ["Plotësoni kolonën “Hapi pasues” për rastet e javës.",
                   "Mungon riinspektimi i së enjtes; shtojeni si rresht manual.",
                   "Përshkrimi i veprimit të ndërmarrë është shumë i shkurtër."]


# --- the register of demo rows ------------------------------------------------------------------------------

class Seeder:
    def __init__(self, db, today=None):
        self.db = db
        self.today = today or date.today()
        self.now = datetime.now() if self.today == date.today() else datetime.combine(self.today, time(18, 0))
        self.rng = random.Random(SEED)
        self.to_stamp = []  # (model, id): audit rows and notifications made since the last stamp()
        self.catalog = load_catalog()
        self.files = config.UPLOAD_DIR / DEMO_DIR
        event.listen(db, "after_flush", self._register)

    def _register(self, session, context):
        rows = []
        for obj in session.new:
            table = obj.__table__
            if table.name == DemoRresht.__tablename__:
                continue
            keys = list(table.primary_key.columns)
            if len(keys) != 1:
                continue  # a link row (composite key): it goes with its parent
            rows.append({"tabela": table.name, "rresht_id": getattr(obj, keys[0].key)})
            # a service's audit row / notification has no time of its own: stamp() gives it the story's
            if isinstance(obj, (AuditLog, Njoftim)) and obj.__dict__.get("created_at") is None:
                self.to_stamp.append((type(obj), obj.id))
        if rows:
            session.connection().execute(insert(DemoRresht.__table__), rows)

    def stamp(self, when, read=None):
        """The audit rows and notifications made since the last call happened at `when` (not now)."""
        by_model = {}
        for model, row_id in self.to_stamp:
            by_model.setdefault(model, []).append(row_id)
        for model, ids in by_model.items():
            values = {"created_at": when}
            if model is Njoftim:
                values["lexuar"] = (self.today - when.date()).days > 5 if read is None else read
            self.db.execute(update(model).where(model.id.in_(ids)).values(**values))
        self.to_stamp = []

    # --- helpers --------------------------------------------------------------------------------------------

    def at(self, day, hour=None, minute=None):
        return datetime.combine(day, time(hour if hour is not None else self.rng.randint(8, 15),
                                          minute if minute is not None else self.rng.choice((0, 10, 20, 30, 40, 50))))

    def office(self, when):
        """The staff work Monday to Friday, 8:00–16:00: a later or earlier moment moves to the next office hour
        (never into the future: then it stays as it was, at most a little before now)."""
        minute = self.rng.choice((0, 10, 20, 30))
        moved = when
        if moved.hour >= 16:
            moved = datetime.combine(moved.date() + timedelta(days=1), time(8, minute))
        elif moved.hour < 8:
            moved = datetime.combine(moved.date(), time(8, minute))
        while moved.weekday() >= 5:
            moved += timedelta(days=1)
        if moved <= self.now:
            return moved
        return min(when, self.now - timedelta(minutes=self.rng.randint(5, 40)))

    def workday(self, day):
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        return day

    def personal_number(self):
        return "1" + "".join(str(self.rng.randint(0, 9)) for _ in range(9))

    def person(self):
        return self.rng.choice(FIRST), self.rng.choice(LAST)

    def audit(self, user, veprimi, kerkese=None, when=None, old=None, new=None, entiteti="kerkesa", entitet_id=None):
        row = AuditLog(perdoruesi_id=user.id if user else None, veprimi=veprimi, entiteti=entiteti,
                       entitet_id=entitet_id or (kerkese.id if kerkese else None),
                       kerkesa_id=kerkese.id if kerkese else None, vlera_vjeter=old, vlera_re=new,
                       eshte_ai=user is None, created_at=when)
        self.db.add(row)
        return row

    def note(self, user_id, kerkese, lloji, kodi, teksti, when, shenim=None):
        notify(self.db, user_id, kerkese, lloji, kodi, teksti, shenim=shenim)
        self.db.flush()
        self.stamp(when)

    # --- files ----------------------------------------------------------------------------------------------

    def photo(self, sub, index):
        """A demonstration photo (generated: a colour field with the subcategory's name)."""
        from PIL import Image, ImageDraw
        name = f"foto-{harta.subcategory_key(sub)}-{index}.jpg"
        path = self.files / "foto" / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            hue = (abs(hash(sub)) % 160, 90 + index * 40, 120)
            image = Image.new("RGB", (800, 600), hue)
            draw = ImageDraw.Draw(image)
            for y in range(0, 600, 6):
                shade = tuple(min(255, c + y // 12) for c in hue)
                draw.line([(0, y), (800, y)], fill=shade, width=6)
            draw.rectangle([40, 470, 760, 560], fill=(255, 255, 255))
            draw.text((60, 490), f"Foto demonstruese - {sub} ({index})", fill=(20, 30, 50))
            draw.text((60, 520), "Inspektorati Komunal Vushtrri - te dhena demo", fill=(90, 100, 120))
            image.save(path, "JPEG", quality=82)
        return f"{DEMO_DIR}/foto/{name}"

    def pdf(self, name, title, lines):
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        path = self.files / "dokumente" / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            page = canvas.Canvas(str(path), pagesize=A4)
            page.setFont("Helvetica-Bold", 15)
            page.drawString(60, 780, title)
            page.setFont("Helvetica", 11)
            for i, line in enumerate(lines):
                page.drawString(60, 750 - i * 18, line)
            page.drawString(60, 90, "Dokument demonstrues (te dhena demo).")
            page.save()
        return f"{DEMO_DIR}/dokumente/{name}"

    # --- people and lists -----------------------------------------------------------------------------------

    def staff(self):
        db = self.db
        self.director = db.scalar(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True))
                                  .order_by(Perdorues.id))
        self.admin = db.scalar(select(Perdorues).where(Perdorues.role == "admin").order_by(Perdorues.id))
        if self.director is None or self.admin is None:
            raise SystemExit("The database needs a director and an admin first.")
        sector = db.scalar(select(Kategori).where(Kategori.parent_id.is_(None)).order_by(Kategori.id))
        self.subs = {k.emri: k for k in db.scalars(select(Kategori).where(Kategori.parent_id == sector.id))}
        missing = [name for name in SUBS if name not in self.subs]
        if missing:
            raise SystemExit(f"Missing subcategories: {missing}")
        general = db.scalar(select(TitullPozite).where(TitullPozite.kategori_id == sector.id).order_by(TitullPozite.id))
        if general is None:
            general = TitullPozite(emri="Inspektor i Shërbimeve Publike", kategori_id=sector.id,
                                   pershkrimi="Të gjitha nënkategoritë e shërbimeve publike")
            db.add(general)
        titles = {"sektor": general,
                  "mbeturina": TitullPozite(emri="Inspektor për Mbeturina dhe Pastërti",
                                            kategori_id=self.subs["Mbeturina & Pastërti"].id,
                                            pershkrimi="Mbeturinat, pastërtia dhe tregjet"),
                  "uje": TitullPozite(emri="Inspektor për Ujë dhe Kanalizim",
                                      kategori_id=self.subs["Ujë & Kanalizim"].id,
                                      pershkrimi="Rrjeti i ujësjellësit dhe i kanalizimit")}
        db.add_all([titles["mbeturina"], titles["uje"]])
        db.flush()
        hired = self.today - timedelta(days=400)
        password = hash_password(DEMO_PASSWORD)
        self.inspectors = []
        for index, (first, last, phone, title) in enumerate(INSPECTORS):
            ascii_name = f"{first}.{last}".lower().replace("ë", "e").replace("ç", "c")
            person = Perdorues(emri=first, mbiemri=last, email=f"{ascii_name}@demo.vushtrri.rks-gov.net",
                               password_hash=password, role="inspektor", sektori_id=sector.id, telefoni=phone,
                               aktiv=True, titull_id=titles[title].id, nr_karteles=f"KVU 00{21 + index}",
                               created_at=self.at(hired if index < 7 else self.today - timedelta(days=130), 9, 0))
            db.add(person)
            self.inspectors.append(person)
        db.flush()
        self.title_of = {p.id: titles[t] for p, (_, _, _, t) in zip(self.inspectors, INSPECTORS)}
        self.sector = sector

        self.types = {t.afati_dite: t for t in db.scalars(select(LlojParashtrese).where(
            LlojParashtrese.aktiv.is_(True), LlojParashtrese.parazgjedhur_per.is_(None)))}
        self.type_request = db.scalar(select(LlojParashtrese).where(LlojParashtrese.parazgjedhur_per == "kerkese"))
        self.type_appeal = db.scalar(select(LlojParashtrese).where(LlojParashtrese.parazgjedhur_per == "ankese"))
        self.measures = {m.rendi: m for m in db.scalars(select(MaseShkallezimi).where(
            MaseShkallezimi.kategori_id == sector.id))}
        self.kinds = {k.titulli: k for k in db.scalars(select(LlojInspektimi).where(LlojInspektimi.aktiv.is_(True)))}
        self.no_samples = db.scalar(select(LlojMostre).where(LlojMostre.emri.like("Nuk jan%")))
        for title, text in (("Inspektim tematik", "Kontroll i planifikuar sipas një teme (p.sh. pastërtia e tregjeve)."),
                            ("Inspektim kontrollues i masave", "Kontroll nëse janë zbatuar masat e shqiptuara.")):
            kind = LlojInspektimi(titulli=title, pershkrimi=text, aktiv=True)
            db.add(kind)
            self.kinds[title] = kind
        bases = []
        for name, title, lines in (
                ("udhezim-mbeturinat.pdf", "Udhëzim administrativ për menaxhimin e mbeturinave",
                 ["Detyrimet e banorëve dhe të bizneseve për hedhjen e mbeturinave.",
                  "Orari i grumbullimit dhe vendet e kontejnerëve."]),
                ("vendim-tregjet.pdf", "Vendim i Kuvendit Komunal për rregullimin e tregjeve",
                 ["Vendet e lejuara për tregti ambulante.", "Kushtet higjienike të tezgave."])):
            doc = Attachment(lloji="dokument", path=self.pdf(name, title.replace("ë", "e").replace("ç", "c"), lines),
                             uploaded_by=self.admin.id)
            db.add(doc)
            db.flush()
            basis = BazaLigjore(titulli=title, attachment_id=doc.id, kategori_id=sector.id, krijuar_nga=self.admin.id,
                                aktiv=True, pershkrimi=lines[0])
            db.add(basis)
            bases.append(basis)
        db.flush()
        self.bases = list(db.scalars(select(BazaLigjore).where(BazaLigjore.aktiv.is_(True))))
        self.audit(self.admin, "baza_ligjore_shtuar", when=self.at(hired + timedelta(days=3)), entiteti="baza_ligjore",
                   entitet_id=bases[0].id, new={"titulli": bases[0].titulli})

    # --- places ---------------------------------------------------------------------------------------------

    def places(self):
        villages = [v for v in harta.villages() if v.get("qendra")]
        self.villages = villages
        addresses = []
        for street_key, by_village in harta.addresses().items():
            for village, numbers in by_village.items():
                for number, point in numbers.items():
                    addresses.append((street_key, village, number, point))
        names = {}
        for street in harta.streets():
            names.setdefault(harta.street_key(street["emri"]), street["emri"])
        self.addresses = [(names.get(key, key.title()), village, number, point)
                          for key, village, number, point in addresses if key in names]
        self.rng.shuffle(self.addresses)

    def place(self, kind):
        """(text for the complaint, Lokacion, the AI's place fields)."""
        rng = self.rng
        if kind == "e_sakte":
            street, village, number, (lng, lat) = self.addresses.pop()
            text = f'në rrugën "{street}" nr. {number}, {village}'
            source = rng.choice(("qytetari", "qytetari", "ai", "drejtori"))
            loc = Lokacion(pershkrimi=f"Rr. {street} {number}, {village}", lagjja=None,
                           latitude=round(lat + rng.uniform(-0.00008, 0.00008), 6),
                           longitude=round(lng + rng.uniform(-0.00008, 0.00008), 6),
                           saktesia="e_sakte", vendbanimi=village, burimi=source)
            return text, loc, {"vendi_fshati": village, "vendi_rruga": street, "vendi_numri": str(number)}
        if kind == "e_perafert":
            village = rng.choice(self.villages)
            lng, lat = village["qendra"]
            text = rng.choice((f"në {village['emri']}", f"në fshatin {village['emri']}", f"në qendër të {village['emri']}"))
            loc = Lokacion(pershkrimi=village["emri"], latitude=round(lat + rng.uniform(-0.002, 0.002), 6),
                           longitude=round(lng + rng.uniform(-0.002, 0.002), 6), saktesia="e_perafert",
                           vendbanimi=village["emri"], burimi=rng.choice(("ai", "tekst", "mesuar")))
            return text, loc, {"vendi_fshati": village["emri"]}
        return rng.choice(VAGUE), Lokacion(pershkrimi=None, saktesia="pa_vendndodhje", burimi="ai"), {}

    # --- complaints -----------------------------------------------------------------------------------------

    def stage(self, age):
        """The lifecycle stage of a complaint `age` days old."""
        r = self.rng.random()
        if age <= 2:
            return "pritje_ai" if r < 0.3 else "e_re" if r < 0.6 else "per_caktim"
        if age <= 7:
            return "per_caktim" if r < 0.35 else "caktuar"
        if age <= 25:
            return "caktuar" if r < 0.3 else "pv_draft" if r < 0.6 else "pv_konfirmuar"
        if age > 90:  # an old case is mostly decided; the few still open are the ones past their deadline
            return ("mbyllur" if r < 0.76 else "anuluar" if r < 0.86 else "riinspektim" if r < 0.91
                    else "pv_konfirmuar" if r < 0.96 else "caktuar")
        if r < 0.55:
            return "mbyllur"
        if r < 0.70:
            return "pv_konfirmuar"
        if r < 0.76:
            return "riinspektim"
        if r < 0.85:
            return "anuluar"
        if r < 0.93:
            return "caktuar"
        return "per_caktim"

    def eligible(self, sub_name):
        sub = self.subs[sub_name]
        return [p for p in self.inspectors
                if self.title_of[p.id].kategori_id in (self.sector.id, sub.id)]

    def cases(self):
        db, rng = self.db, self.rng
        weights = [w for w, *_ in SUBS.values()]
        names = list(SUBS)
        subs = names + rng.choices(names, weights=weights, k=N_CASES - len(names))  # every subcategory at least once
        rng.shuffle(subs)
        ages = sorted((rng.randint(0, 30) if rng.random() < 0.25 else rng.randint(31, 360)) for _ in range(N_CASES))
        ages.reverse()  # the oldest first: the tracking numbers follow the dates
        kinds = rng.choices(("e_sakte", "e_perafert", "pa_vendndodhje"), weights=(55, 30, 15), k=N_CASES)
        self.created = []
        protocol = 31400
        turn = 0
        for index, (sub_name, age, kind) in enumerate(zip(subs, ages, kinds)):
            weight, articles, texts, summary = SUBS[sub_name]
            created = self.at(self.today - timedelta(days=age), rng.randint(7, 19))
            if created > self.now:  # today, later than now
                created = self.now - timedelta(minutes=rng.randint(30, 240))
            stage = self.stage(age)
            if index >= N_CASES - 2:
                stage = "pritje_ai"  # the two newest always wait for the AI (the queue's mark, the admin's card)
            place_text, loc, ai_place = self.place(kind)
            first, last = self.person()
            lloji = "ankese" if rng.random() < 0.15 else "kerkese"
            text = rng.choice(texts).format(ku=place_text)
            db.add(loc)
            db.flush()
            kerkese = Kerkese(
                numri_gjurmimit=next_tracking_number(db, created.year), teksti_origjinal=text,
                kanali=rng.choice(("portal",) * 6 + ("telefon", "fizik", "email")), lloji=lloji,
                aplikuesi_emri=first, aplikuesi_mbiemri=last, aplikuesi_numri_personal=self.personal_number(),
                aplikuesi_email=f"{first.lower()}.{last.lower()}{rng.randint(1, 99)}@example.com".replace("ë", "e")
                .replace("ç", "c") if rng.random() < 0.6 else None,
                aplikuesi_telefoni=f"+383 4{rng.randint(4, 9)} {rng.randint(100, 999)} {rng.randint(100, 999)}",
                aplikuesi_adresa=loc.vendbanimi or "Vushtrri", deklarata_pranuar=True, deklarata_emri=f"{first} {last}",
                lokacion_id=loc.id, urgjenca=rng.choice(("e_ulet", "mesme", "mesme", "e_larte")), status="e_re",
                created_at=created)
            db.add(kerkese)
            db.flush()
            vend = loc.vendbanimi and (f"në {loc.vendbanimi}") or "në territorin e komunës"
            proposed = self.type_appeal if lloji == "ankese" else rng.choice(
                [self.type_request] * 4 + [t for d, t in self.types.items() if d in (15, 30)])
            if stage == "pritje_ai":
                db.add(KerkeseAI(kerkesa_id=kerkese.id, ne_pritje=True, info_mungon=[]))
                self.audit(None, "ai_kategorizim_ne_pritje", kerkese, created + timedelta(minutes=1),
                           new={"arsyeja": "Kuota ditore e Gemini u arrit"})
            else:
                db.add(KerkeseAI(
                    kerkesa_id=kerkese.id, kategoria_propozuar=sub_name, besueshmeria=round(rng.uniform(0.62, 0.97), 2),
                    permbledhja=summary.format(vend=vend), kohezgjatja=rng.choice(("disa ditë", "dy javë", "një muaj")),
                    urgjenca_propozuar=kerkese.urgjenca, info_mungon=[] if rng.random() < 0.8 else ["vendndodhja"],
                    lloji_propozuar_id=proposed.id, besueshmeria_llojit=round(rng.uniform(0.55, 0.95), 2),
                    subjekti_nxjerre=None, lokacioni_nxjerre=place_text if kind != "pa_vendndodhje" else None,
                    model_perdorur=config.GEMINI_MODEL, ne_pritje=False, **ai_place))
                self.audit(None, "ai_kategorizim", kerkese, created + timedelta(minutes=1),
                           new={"kategoria": sub_name, "model": config.GEMINI_MODEL})
            info = {"kerkese": kerkese, "sub": sub_name, "age": age, "stage": stage, "created": created,
                    "articles": articles}
            self.created.append(info)
            if stage in ("pritje_ai", "e_re"):
                continue
            # the categorization confirmed, registered with a protocol number and a deadline type
            confirmed_at = self.office(created + timedelta(hours=rng.randint(2, 30)))
            protocol += rng.randint(3, 25)
            kerkese.kategori_id = self.subs[sub_name].id
            kerkese.numri_protokollit = f"13/{protocol}/{created.strftime('%y')}"
            kerkese.lloji_parashtreses_id = proposed.id
            kerkese.afati_dite = proposed.afati_dite
            kerkese.data_fillimit = created.date()
            kerkese.lloji_konfirmuar_nga = self.director.id
            kerkese.lloji_konfirmuar_at = confirmed_at
            kerkese.status = "per_caktim"
            self.audit(self.director, "kategorizim_konfirmuar", kerkese, confirmed_at, new={"kategoria": sub_name})
            if stage == "per_caktim":
                continue
            # assigned: round robin over who may take this subcategory, now and then a team
            pool = self.eligible(sub_name)
            primary = pool[turn % len(pool)]
            turn += 1
            assigned_at = self.office(confirmed_at + timedelta(hours=rng.randint(1, 20)))
            kerkese.status, kerkese.inspektori_id = "caktuar", primary.id
            kerkese.caktuar_nga, kerkese.caktuar_at = self.director.id, assigned_at
            db.add(KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=primary.id, kryesor=True,
                                    caktuar_nga=self.director.id, caktuar_at=assigned_at, aktiv=True))
            team = [primary]
            if rng.random() < 0.2:
                for other in rng.sample([p for p in pool if p.id != primary.id], k=min(len(pool) - 1, rng.randint(1, 2))):
                    db.add(KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=other.id, kryesor=False,
                                            caktuar_nga=self.director.id, caktuar_at=assigned_at, aktiv=True))
                    team.append(other)
            info["team"] = team
            self.audit(self.director, "caktim_propozuar", kerkese, assigned_at,
                       new={"inspektori_id": primary.id, "ekipi": [p.id for p in team]})
            db.flush()
            self.note(primary.id, kerkese, "caktim", "kerkesa_caktuar", "Ju është caktuar kërkesa {numri}.",
                      assigned_at)
            if stage == "caktuar":
                if rng.random() < 0.18 and age > 5:  # the inspector asked to cancel it
                    asked = assigned_at + timedelta(days=rng.randint(1, 4))
                    kerkese.anulim_kerkuar_nga, kerkese.anulim_kerkuar_at = primary.id, asked
                    kerkese.anulim_kerkuar_arsyeja = rng.choice((
                        "E njëjta parregullsi është raportuar edhe në një kërkesë tjetër.",
                        "Rasti është në kompetencë të një institucioni tjetër."))
                    self.audit(primary, "anulim_kerkese", kerkese, asked, new={"arsyeja": kerkese.anulim_kerkuar_arsyeja})
                    self.note(self.director.id, kerkese, "anulim", "anulim_kerkuar",
                              "Inspektori kërkon anulimin e kërkesës {numri}.", asked,
                              shenim=kerkese.anulim_kerkuar_arsyeja)
                continue
            if stage == "anuluar":
                when = assigned_at + timedelta(days=rng.randint(1, 6))
                kerkese.status = "anuluar"
                kerkese.arsyeja_anulimit = rng.choice(("Kërkesë e dyfishtë: e njëjta parregullsi është në shqyrtim.",
                                                       "Nuk është në kompetencë të Inspektoratit Komunal.",
                                                       "Parashtruesi e tërhoqi kërkesën."))
                kerkese.anuluar_nga, kerkese.anuluar_at = self.director.id, when
                kerkese.rezultati, kerkese.data_perfundimit = "hedhur_poshte", when.date()
                kerkese.zyrtari_vendosi_id = self.director.id
                self.audit(self.director, "anulim", kerkese, when, new={"arsyeja": kerkese.arsyeja_anulimit})
                self.note(primary.id, kerkese, "anulim", "kerkesa_anuluar", "Kërkesa {numri} u anulua nga drejtori.",
                          when, shenim=kerkese.arsyeja_anulimit)
                continue
            self.inspection(info, primary, team, assigned_at)
        db.flush()

    def confirm_articles(self, kerkese, numbers, who, when):
        for nr in numbers:
            article = self.catalog.get(nr)
            if not article:
                continue
            self.db.add(KerkeseNen(kerkesa_id=kerkese.id, nr_katalogut=nr, neni=(article.get("neni") or f"Nr. {nr}")[:255],
                                   shkelja=article.get("shkelja"), konfirmuar_nga=who.id,
                                   konfirmuar_at=when.replace(microsecond=0)))
        self.audit(who, "nenet_konfirmuar", kerkese, when, new={"nenet": list(numbers)})

    def inspection(self, info, primary, team, assigned_at, measure=None, subject=None, kind_title=None, day=None,
                   person=None, articles=None):
        """The procesverbal of a case (draft or confirmed), and what follows from it."""
        db, rng, kerkese = self.db, self.rng, info["kerkese"]
        stage = info["stage"]
        day = day or self.workday(min(self.today, (assigned_at + timedelta(days=rng.randint(1, 6))).date()))
        if day < assigned_at.date():
            day = assigned_at.date()
        articles = articles if articles is not None else (
            rng.sample(info["articles"], k=min(len(info["articles"]), rng.choice((1, 1, 2)))) if info["articles"] else [])
        if articles:
            self.confirm_articles(kerkese, articles, primary, self.at(day, 8, 30))
        measure = measure or rng.choices((1, 2, 3, 4), weights=(40, 25, 10, 25))[0]
        if not articles and measure == 4:
            measure = 2
        first, last = person or self.person()
        business = subject is not None or rng.random() < 0.35
        subject = subject or (rng.choice(BUSINESSES) if business else f"{first} {last}")
        loc = db.get(Lokacion, kerkese.lokacion_id)
        address = loc.pershkrimi if loc and loc.pershkrimi else "Vushtrri"
        if not address.startswith("Rr."):
            address = f"Rr. e Dëshmorëve, {address}"
        masa = self.measures.get(measure)
        kind = self.kinds.get(kind_title or rng.choice(("Inspektim sipas ankesës/parashtresës",) * 4 + (
            "Inspektim i paplanifikuar (ex officio)", "Inspektim i përbashkët")))
        pv = Procesverbal(
            kerkesa_id=kerkese.id, inspektori_id=primary.id, numri_serik=pv_service.next_serial(db, day.year),
            numri_references=kerkese.numri_protokollit, status="draft", data_fillimit=day,
            ora_fillimit=time(rng.randint(8, 12), rng.choice((0, 15, 30, 45))), subjekti=subject,
            udhehequr_nga=f"{first} {last}", adresa=address, lloji_inspektimit_id=kind.id if kind else None,
            me_miratim=True, objekti_inspektuar=f"{info['sub']}: vendi i paraqitur në kërkesë ({address}).",
            gjetjet=FINDINGS[measure], pretendimet_subjektit=rng.choice((None, "Subjekti deklaroi se do ta rregullojë.")),
            masa_id=masa.id if masa else None,
            masa_data=day + timedelta(days=15) if measure in (2, 3) else None,
            masa_emri_dates="Afati për përmirësim" if measure in (2, 3) else None,
            vendimi_detaje={1: "Vërejtje me shkrim.", 2: "Afat 15 ditë për mënjanimin e parregullsisë.",
                            3: "Riinspektim pas afatit.", 4: "Shqiptim i gjobës sipas Rregullores."}[measure],
            ai_sugjerime={"subjekti": subject}, created_at=self.at(day, 8, 45))
        db.add(pv)
        db.flush()
        for order, person_ in enumerate(team):
            db.add(ProcesverbalInspektor(procesverbal_id=pv.id, inspektori_id=person_.id,
                                         emri_plote=f"{person_.emri} {person_.mbiemri}", nr_karteles=person_.nr_karteles,
                                         email=person_.email, telefoni=person_.telefoni, renditja=order))
        for basis in self.bases[:2]:
            db.add(ProcesverbalBaza(procesverbal_id=pv.id, baza_id=basis.id))
        if self.no_samples:
            db.add(ProcesverbalMoster(procesverbal_id=pv.id, lloji_mostres_id=self.no_samples.id))
        self.audit(primary, "procesverbal_krijuar", kerkese, self.at(day, 8, 45), entiteti="procesverbal",
                   entitet_id=pv.id)
        if rng.random() < 0.45:
            for n in range(rng.randint(1, 3)):
                db.add(Attachment(lloji="foto", path=self.photo(info["sub"], n + 1), kerkesa_id=kerkese.id,
                                  uploaded_by=primary.id, created_at=self.at(day, 9, 10 + n)))
        info["pv"] = pv
        if stage == "pv_draft":
            return pv
        pv.status = "perfunduar"
        pv.data_perfundimit, pv.ora_perfundimit = day, time(13, rng.choice((0, 15, 30)))
        pv.perfunduar_nga, pv.perfunduar_at = primary.id, self.at(day, 13, 40)
        kerkese.status = "procesverbal"
        self.audit(primary, "procesverbal_perfunduar", kerkese, pv.perfunduar_at, entiteti="procesverbal",
                   entitet_id=pv.id, new={"numri_serik": pv.numri_serik})
        if stage == "riinspektim":
            kerkese.status = "riinspektim"
        if stage == "mbyllur":
            closed = min(self.today, day + timedelta(days=rng.randint(0, 6)))
            if kerkese.afati_dite and rng.random() < 0.15:  # decided after the legal deadline (Evidenca: "Jo")
                closed = min(self.today, kerkese.created_at.date() + timedelta(days=kerkese.afati_dite + rng.randint(2, 20)))
            kerkese.status = "mbyllur"
            kerkese.data_perfundimit = closed
            kerkese.rezultati = rng.choices(("miratuar", "refuzuar", "hedhur_poshte"), weights=(80, 12, 8))[0]
            kerkese.zyrtari_vendosi_id = primary.id
            kerkese.numri_references_dokumentit = pv.numri_serik
            self.audit(primary, "evidenca_ndryshuar", kerkese, self.at(closed, 15, 0), entiteti="kerkese",
                       new={"rezultati": kerkese.rezultati, "data_perfundimit": closed.isoformat()})
        return pv

    # --- the four scenarios of the fine decision ------------------------------------------------------------

    def decisions(self):
        """16 decisions over 2026: A / B / C / D, issued, delivered, paid (with and without the 50 % rule),
        appealed, unpaid past the deadline, one annulled and generated again, a draft, a manual number."""
        db, rng = self.db, self.rng
        start_2026 = date(self.today.year, 1, 1)
        plans = [  # (scenario, article, days before today, state)
            ("A", 241, 300, "paguar_50"), ("B", 241, 280, "paguar_plote"), ("C", 55, 250, "ankimuar"),
            ("D", 26, 220, "paguar_50"), ("A", 241, 190, "papaguar"), ("B", 241, 160, "paguar_50"),
            ("C", 55, 130, "papaguar"), ("D", 26, 100, "ankimuar"), ("A", 241, 70, "paguar_plote"),
            ("B", 241, 55, "papaguar"), ("C", 55, 40, "anuluar"), ("D", 26, 28, "dorezuar"),
            ("A", 241, 12, "leshuar"), ("C", 55, 9, "manual"), ("B", 241, 6, "dorezuar"), ("D", 26, 4, "draft"),
        ]
        sub_of = {241: "Mbeturina & Pastërti", 55: "Rrugë & Trotuar / Gërmime", 26: "Ujë & Kanalizim"}
        invoice = 1180
        self.decision_rows = []
        for index, (scenario, article, back, state) in enumerate(plans):
            day = self.workday(max(start_2026, self.today - timedelta(days=back)))
            sub_name = sub_of[article]
            first, last = self.person()
            business = rng.choice(BUSINESSES)
            pool = self.eligible(sub_name)
            primary = pool[index % len(pool)]
            earlier = None
            if scenario == "D":  # the earlier case: the order the subject did not comply with
                earlier = self.case_for(sub_name, day - timedelta(days=24), primary, business, (first, last),
                                        measure=2, stage="mbyllur", articles=[article])
            info = self.case_for(sub_name, day - timedelta(days=rng.randint(2, 6)), primary,
                                 business if scenario in ("B", "D") else None, (first, last), measure=4,
                                 stage="pv_konfirmuar", articles=[article], day=day,
                                 kind_title="Riinspektim" if scenario == "D" else None, photos=scenario != "B")
            pv = info["pv"]
            decision, _ = vendim_gjobe.create(db, pv, primary, scenario, article)
            # the penal article and the amount of the party's kind: a person (A, C) or a business (B, D)
            legal = scenario in ("B", "D")
            penal = PENAL.get((article, legal), decision.neni_ndeshkues)
            option = vendim_gjobe._option(vendim_gjobe.article_options(db, decision.kerkesa_id), article)
            ranges = (vendim_gjobe._penal(option, penal) or {}).get("intervalet") or [[decision.shuma, decision.shuma]]
            low, high = ranges[-1] if legal else ranges[0]
            amount = rng.choice((low, high, (low + high) // 2 // 10 * 10)) if high > low else low
            invoice += rng.randint(1, 9)
            changes = {"neni_ndeshkues": penal, "shuma": amount, "data_vendimit": day, "nr_fatures": str(invoice) if scenario != "B" else None,
                       "pala": self.party(scenario, first, last, business, pv)}
            if scenario in ("B", "C"):
                changes["automjeti"] = self.vehicle(scenario)
            if scenario == "C":
                changes["mpb_data"] = day - timedelta(days=2)
            if scenario == "D":
                changes.update(d_veprimi=rng.choice(("nuk_ka_vepruar", "pjeserisht")),
                               d_pershkrimi="mallrat nuk janë larguar nga trotuari",
                               pv_meparshem_nr=earlier["pv"].numri_serik, pv_meparshem_data=earlier["pv"].data_fillimit)
            if state == "manual":
                changes["numri_manual"] = True
            vendim_gjobe.update(db, decision, changes, primary)
            self.stamp(self.at(day, 10, 0))
            if state == "draft":
                self.decision_rows.append((decision, state))
                continue
            decision = vendim_gjobe.issue(db, decision, primary)
            issued = self.at(day, 11, 30)
            decision.leshuar_at = issued
            if decision.vendim_id:
                from app.db.models import Vendim
                db.get(Vendim, decision.vendim_id).nenshkruar_at = issued
            db.commit()
            self.stamp(issued)
            if state in ("leshuar", "manual"):
                self.decision_rows.append((decision, state))
                continue
            delivered = min(self.today, day + timedelta(days=rng.randint(1, 3)))
            vendim_gjobe.deliver(db, decision, delivered, primary)
            self.stamp(self.at(delivered, 12, 0))
            if state == "paguar_50":
                paid = min(self.today, delivered + timedelta(days=rng.randint(3, 12)))
                vendim_gjobe.pay(db, decision, paid, decision.shuma / 2, primary)
                self.stamp(self.at(paid, 12, 30))
            elif state == "paguar_plote":
                paid = min(self.today, delivered + timedelta(days=rng.randint(20, 30)))
                vendim_gjobe.pay(db, decision, paid, decision.shuma, primary)
                self.stamp(self.at(paid, 12, 30))
            elif state == "ankimuar":
                appealed = delivered + timedelta(days=rng.randint(2, 7))
                ankese = Ankese(vendim_id=decision.vendim_id, arsyeja="Pala pretendon se nuk ishte pronare e automjetit "
                                "në kohën e konstatimit." if scenario == "C" else "Pala e konsideron gjobën të lartë.",
                                statusi="ne_shqyrtim" if back < 150 else "refuzuar", lloji_parashtreses_id=self.type_appeal.id,
                                afati_dite=self.type_appeal.afati_dite, data_fillimit=appealed,
                                numri_protokollit=f"13/{59000 + index}/{appealed.strftime('%y')}",
                                rezultati="ne_proces" if back < 150 else "refuzuar",
                                data_perfundimit=None if back < 150 else appealed + timedelta(days=21),
                                zyrtari_vendosi_id=None if back < 150 else self.director.id,
                                created_at=self.at(appealed, 10, 0))
                db.add(ankese)
                self.audit(self.director, "ankese_regjistruar", db.get(Kerkese, decision.kerkesa_id),
                           self.at(appealed, 10, 5), entiteti="ankese", new={"vendimi": decision.numri})
            elif state == "anuluar":
                annulled = min(self.today, delivered + timedelta(days=2))
                # STEP 42: the case team annuls a decision (the director only reads)
                vendim_gjobe.annul(db, decision, "Pala e gjobitur ishte shënuar gabimisht; vendimi lëshohet përsëri.",
                                   primary)
                decision.anuluar_at = self.at(annulled, 9, 30)
                db.commit()
                self.stamp(self.at(annulled, 9, 30))
                again, _ = vendim_gjobe.create(db, pv, primary, scenario, article)
                vendim_gjobe.update(db, again, {**changes, "data_vendimit": annulled, "nr_fatures": str(invoice + 1)},
                                    primary)
                self.stamp(self.at(annulled, 10, 0))
                again = vendim_gjobe.issue(db, again, primary)
                again.leshuar_at = self.at(annulled, 11, 0)
                db.commit()
                self.stamp(self.at(annulled, 11, 0))
                self.decision_rows.append((again, "leshuar"))
            self.decision_rows.append((decision, state))

    def case_for(self, sub_name, created_day, primary, business, person, measure, stage, articles, day=None,
                 kind_title=None, photos=True):
        """A complaint made for a decision (its own story, in the same style as the others)."""
        db, rng = self.db, self.rng
        weight, _, texts, summary = SUBS[sub_name]
        created = self.at(created_day, rng.randint(8, 16))
        assigned = self.office(created + timedelta(hours=3))
        place_text, loc, ai_place = self.place("e_sakte" if self.addresses else "e_perafert")
        db.add(loc)
        db.flush()
        first, last = self.person()
        kerkese = Kerkese(
            numri_gjurmimit=next_tracking_number(db, created.year), teksti_origjinal=rng.choice(texts).format(ku=place_text),
            kanali="portal", lloji="kerkese", aplikuesi_emri=first, aplikuesi_mbiemri=last,
            aplikuesi_numri_personal=self.personal_number(), aplikuesi_telefoni=f"+383 49 {rng.randint(100, 999)} 111",
            aplikuesi_adresa=loc.vendbanimi, deklarata_pranuar=True, deklarata_emri=f"{first} {last}",
            lokacion_id=loc.id, urgjenca="mesme", status="procesverbal", kategori_id=self.subs[sub_name].id,
            numri_protokollit=f"13/{52000 + len(self.created)}/{created.strftime('%y')}",
            lloji_parashtreses_id=self.type_request.id, afati_dite=self.type_request.afati_dite,
            data_fillimit=created.date(), lloji_konfirmuar_nga=self.director.id, lloji_konfirmuar_at=created,
            inspektori_id=primary.id, caktuar_nga=self.director.id, caktuar_at=assigned,
            created_at=created)
        db.add(kerkese)
        db.flush()
        db.add(KerkeseAI(kerkesa_id=kerkese.id, kategoria_propozuar=sub_name, besueshmeria=0.91,
                         permbledhja=summary.format(vend=f"në {loc.vendbanimi}"), lloji_propozuar_id=self.type_request.id,
                         besueshmeria_llojit=0.88, model_perdorur=config.GEMINI_MODEL, ne_pritje=False, info_mungon=[],
                         **ai_place))
        db.add(KerkesaInspektor(kerkesa_id=kerkese.id, inspektori_id=primary.id, kryesor=True,
                                caktuar_nga=self.director.id, caktuar_at=assigned, aktiv=True))
        info = {"kerkese": kerkese, "sub": sub_name, "age": (self.today - created_day).days, "stage": stage,
                "created": created, "articles": articles}
        self.created.append(info)
        self.audit(self.director, "caktim_propozuar", kerkese, assigned,
                   new={"inspektori_id": primary.id})
        pv = self.inspection(info, primary, [primary], assigned, measure=measure, subject=business,
                             kind_title=kind_title, day=day or self.workday(created_day + timedelta(days=2)),
                             person=person, articles=articles)
        if photos and not db.scalar(select(func.count()).select_from(Attachment).where(
                Attachment.kerkesa_id == kerkese.id, Attachment.lloji == "foto")):
            db.add(Attachment(lloji="foto", path=self.photo(sub_name, 1), kerkesa_id=kerkese.id, uploaded_by=primary.id))
        if stage == "pv_konfirmuar" and kerkese.status != "procesverbal":
            kerkese.status = "procesverbal"
        db.commit()
        return {**info, "pv": pv}

    def party(self, scenario, first, last, business, pv):
        rng = self.rng
        village = rng.choice(self.villages)["emri"]
        if scenario == "A":
            return {"emri": first, "mbiemri": last, "nr_personal": self.personal_number(), "vendbanimi": village,
                    "rruga": (pv.adresa or "Dëshmorët").replace("Rr. ", "").split(",")[0]}
        if scenario == "B":
            return {"biznesi": business, "forma": "SHPK", "nrb": f"81{rng.randint(1000000, 9999999)}",
                    "adresa_selise": f"Rr. Adem Jashari {rng.randint(1, 60)}, Vushtrri"}
        if scenario == "C":
            return {"emri": first, "mbiemri": last, "vendbanimi": village, "nr_personal": self.personal_number()}
        return {"forma": "SHPK", "biznesi": business, "nrb": f"81{rng.randint(1000000, 9999999)}",
                "rruga": "Dëshmorët", "seli": "Vushtrri", "pergjegjesi": f"{first} {last}",
                "nr_personal": self.personal_number(), "urdhresa": "largimin e mallrave nga trotuari"}

    def vehicle(self, scenario):
        rng = self.rng
        letters = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"
        kind, brand = (("Kamion", "MAN"), ("Furgon", "Mercedes Sprinter"))[rng.randint(0, 1)] if scenario == "B" else \
            rng.choice((("Veturë", "VW Golf"), ("Veturë", "Audi A4"), ("Veturë", "Opel Astra")))
        return {"lloji": kind, "marka": brand, "ngjyra": rng.choice(("e bardhë", "e zezë", "gri", "e kuqe")),
                "targat": f"0{rng.randint(1, 7)}-{rng.randint(100, 999)}-{rng.choice(('AB', 'KS', 'DA', 'VU'))}",
                "vin": "".join(rng.choice(letters) for _ in range(17)),
                "regjistrim_deri": (self.today + timedelta(days=rng.randint(30, 300))).isoformat()}

    # --- leaves ---------------------------------------------------------------------------------------------

    def leaves(self):
        db, t = self.db, self.today
        p = self.inspectors
        rows = [  # (inspector, type, start, expected return, actual return, note)
            (p[0], "vjetor", t - timedelta(days=200), t - timedelta(days=186), t - timedelta(days=186), None),
            (p[1], "mjekesor", t - timedelta(days=150), t - timedelta(days=143), t - timedelta(days=140),
             "Kthim me vonesë: 3 ditë"),
            (p[2], "vjetor", t - timedelta(days=95), t - timedelta(days=81), t - timedelta(days=82), None),
            (p[3], "tjeter", t - timedelta(days=60), t - timedelta(days=57), t - timedelta(days=57), None),
            (p[4], "vjetor", t - timedelta(days=3), t + timedelta(days=8), None, None),  # on leave now
            (p[5], "mjekesor", t - timedelta(days=12), t - timedelta(days=2), None, None),  # overdue, no return
            (p[6], "vjetor", t + timedelta(days=9), t + timedelta(days=20), None, None),  # planned
            (p[7], "vjetor", t + timedelta(days=30), t + timedelta(days=37), None, None),  # planned
            (p[0], "tjeter", t - timedelta(days=30), t - timedelta(days=28), t - timedelta(days=25),
             "Kthim me vonesë: 3 ditë"),
        ]
        for inspector, kind, start, expected, actual, note in rows:
            on_time = None if actual is None else actual <= expected
            leave = Pushim(inspektori_id=inspector.id, lloji=kind, data_fillimit=start, data_parashikuar_kthimit=expected,
                           data_reale_kthimit=actual, ne_kohe=on_time, verejtje=note, krijuar_nga=self.director.id,
                           created_at=self.at(min(t, start) - timedelta(days=7)))
            db.add(leave)
            db.flush()
            self.audit(self.director, "pushim_caktuar", when=leave.created_at, entiteti="pushim", entitet_id=leave.id,
                       new={"inspektori_id": inspector.id, "lloji": kind})
        cancelled = Pushim(inspektori_id=p[3].id, lloji="vjetor", data_fillimit=t + timedelta(days=14),
                           data_parashikuar_kthimit=t + timedelta(days=19), krijuar_nga=self.director.id,
                           anuluar_me=self.at(t - timedelta(days=1), 10, 0), anuluar_nga=self.director.id,
                           arsyeja_anulimit="Inspektori kërkoi ta shtyjë pushimin.", created_at=self.at(t - timedelta(days=10)))
        db.add(cancelled)
        db.flush()
        self.audit(self.director, "pushim_anuluar", when=cancelled.anuluar_me, entiteti="pushim", entitet_id=cancelled.id,
                   new={"arsyeja": cancelled.arsyeja_anulimit})
        db.commit()

    # --- reports --------------------------------------------------------------------------------------------

    def reports(self):
        db, rng, today = self.db, self.rng, self.today
        this_monday = today - timedelta(days=today.weekday())
        for inspector in self.inspectors:
            start = inspector.created_at.date()
            monday = start - timedelta(days=start.weekday()) + timedelta(days=7)
            while monday <= this_monday:
                friday = monday + timedelta(days=4)
                current = monday == this_monday
                r = rng.random()
                if not current and r < 0.07:  # missing
                    monday += timedelta(days=7)
                    continue
                raport, _ = raportet.generate(db, inspector, "javor", monday)
                made = self.at(min(today, friday), 13, 0)
                raport.created_at = made
                self.stamp(made)
                if current or r < 0.12:  # still a draft
                    db.commit()
                    monday += timedelta(days=7)
                    continue
                raportet.send(db, raport, inspector)
                raport.derguar_at = self.at(friday, 15, 0)
                self.stamp(raport.derguar_at)
                decided = self.at(self.workday(friday + timedelta(days=3)), 10, 0)
                old_enough = decided.date() < today
                if old_enough and r < 0.20:
                    raportet.send_back(db, raport, rng.choice(RETURN_COMMENTS), self.director)
                    raport.kthyer_at = decided
                    self.stamp(decided)
                    if r < 0.17:  # corrected and sent again, then accepted
                        raportet.send(db, raport, inspector)
                        raport.derguar_at = decided + timedelta(hours=4)
                        self.stamp(raport.derguar_at)
                        raportet.accept(db, raport, self.director)
                        raport.pranuar_at = decided + timedelta(days=1)
                        self.stamp(raport.pranuar_at)
                elif old_enough and r < 0.93:
                    raportet.accept(db, raport, self.director)
                    raport.pranuar_at = decided
                    self.stamp(decided)
                db.commit()
                monday += timedelta(days=7)
        # six-month and annual: the first half of this year sent and accepted, the second half sent / draft
        first_half = date(today.year, 3, 1)
        second_half = date(today.year, 9, 1)
        for index, inspector in enumerate(self.inspectors):
            raport, _ = raportet.generate(db, inspector, "gjashtemujor", first_half)
            self.stamp(self.at(date(today.year, 6, 30), 11, 0))
            raportet.send(db, raport, inspector)
            raport.derguar_at = self.at(date(today.year, 7, 3), 10, 0)
            self.stamp(raport.derguar_at)
            raportet.accept(db, raport, self.director)
            raport.pranuar_at = self.at(date(today.year, 7, 6), 9, 0)
            self.stamp(raport.pranuar_at)
            if today.month >= 12 and today.day >= 15:
                raport, _ = raportet.generate(db, inspector, "gjashtemujor", second_half)
                self.stamp(self.at(today - timedelta(days=2), 11, 0))
                if index % 2 == 0:
                    raportet.send(db, raport, inspector)
                    self.stamp(self.at(today - timedelta(days=1), 14, 0))
                if index < 3:
                    raport, _ = raportet.generate(db, inspector, "vjetor", today)
                    self.stamp(self.at(today - timedelta(days=1), 15, 0))
            db.commit()
        # the directorate's consolidated reports
        raportet.generate(db, self.director, "gjashtemujor", first_half, whole_directorate=True)
        self.stamp(self.at(date(today.year, 7, 8), 9, 0))
        raportet.generate(db, self.director, "vjetor", today, whole_directorate=True)
        self.stamp(self.at(today - timedelta(days=1), 16, 0))
        db.commit()

    # --- chat, learned places, notifications ----------------------------------------------------------------

    def chat(self):
        db, rng, today = self.db, self.rng, self.today
        people = self.inspectors + [self.director]
        numbers = [c["kerkese"].numri_gjurmimit for c in self.created if c["stage"] not in ("pritje_ai", "e_re")][-30:]
        lines = [
            "Mirëmëngjes! Sot jam në terren në {fshat}.",
            "@{emri} a mund ta marrësh ti rastin #{numri}? Unë jam në riinspektim deri në drekë.",
            "Po, e marr unë. Do të shkoj pas orës 11.",
            "Rasti #{numri} është mbyllur, procesverbali u konfirmua.",
            "Kujdes: nesër pritet shi i dendur, gërmimet në {fshat} duhet të kontrollohen.",
            "@{emri} faleminderit për ndihmën te #{numri}.",
            "A ka dikush formularin e ri të procesverbalit për riinspektim?",
            "Kontejnerët te tregu u zbrazën sot në mëngjes.",
            "Raporti javor u dërgua. Nëse mungon diçka, më tregoni.",
            "Pala te #{numri} kërkoi edhe pesë ditë afat.",
        ]
        start = today - timedelta(days=24)
        moments = sorted(self.at(start + timedelta(days=rng.randint(0, 24)), rng.randint(7, 17), rng.randint(0, 59))
                         for _ in range(46))
        # STEP 37: the chat is read in id order, so every message, the director's two included, is
        # written in time order (else a day shows twice, and the list's day separators clash).
        pin_at, file_at = self.at(today - timedelta(days=6), 8, 5), self.at(today - timedelta(days=5), 9, 0)
        events = sorted([(moment, "chat") for moment in moments] + [(pin_at, "pin"), (file_at, "file")],
                        key=lambda event: event[0])
        messages = []
        index = -1
        for moment, kind in events:
            if kind == "pin":
                db.add(BisedaMesazh(autori_id=self.director.id, teksti=(
                    "NJOFTIM: Nga e hëna, raportet javore dërgohen deri të premten në ora 15:00. Rastet urgjente "
                    "(p.sh. #" + numbers[-1] + ") trajtohen brenda ditës."), permendjet=[],
                    ngulur_nga=self.director.id, ngulur_at=moment, perditesuar_at=moment, created_at=moment))
                db.flush()
                continue
            if kind == "file":
                doc = Attachment(lloji="dokument", path=self.pdf(
                    "orari-kujdestarise.pdf", "Orari i kujdestarise - dhjetor",
                    ["E hene - E merkure: Valon Rexhepi, Fitore Kastrati",
                     "E enjte - E premte: Driton Shala, Blerta Morina"]), uploaded_by=self.director.id)
                db.add(doc)
                db.flush()
                db.add(BisedaMesazh(autori_id=self.director.id, teksti="Orari i kujdestarisë për këtë muaj.",
                                    attachment_id=doc.id, skedari_emri="Orari i kujdestarisë.pdf", permendjet=[],
                                    created_at=moment))
                db.flush()
                continue
            index += 1
            author = rng.choice(people)
            other = rng.choice([p for p in self.inspectors if p.id != author.id])
            text = rng.choice(lines).format(fshat=rng.choice(self.villages)["emri"], numri=rng.choice(numbers),
                                            emri=f"{other.emri} {other.mbiemri}")
            mentioned = [other.id] if "@" in text else []
            message = BisedaMesazh(autori_id=author.id, teksti=text, permendjet=mentioned, created_at=moment)
            if index == 20:
                message.ndryshuar_at = moment + timedelta(minutes=3)
                message.perditesuar_at = message.ndryshuar_at
            if index == 33:
                message.fshire_at, message.teksti = moment + timedelta(minutes=1), None
                message.perditesuar_at = message.fshire_at
            db.add(message)
            db.flush()
            messages.append(message)
            for person_id in mentioned:
                db.add(Njoftim(perdoruesi_id=person_id, kerkesa_id=None, lloji="biseda", kodi="biseda_permendje",
                               teksti=f"{author.emri} {author.mbiemri} ju përmendi në Bisedën e ekipit",
                               parametrat={"emri": f"{author.emri} {author.mbiemri}", "mesazhi_id": message.id}))
                db.flush()
                self.stamp(moment)
        last = db.scalar(select(func.max(BisedaMesazh.id)))
        for person in self.inspectors:
            db.add(BisedaLexuar(perdoruesi_id=person.id, mesazhi_fundit_id=last - rng.randint(0, 9)))
        if db.get(BisedaLexuar, self.director.id) is None:
            db.add(BisedaLexuar(perdoruesi_id=self.director.id, mesazhi_fundit_id=last - 4))
        db.commit()

    def learned(self):
        db, rng = self.db, self.rng
        phrases = ["te shkolla e vjetër", "pranë xhamisë së fshatit", "te ura e lumit", "te stacioni i autobusëve",
                   "pas stadiumit të qytetit"]
        for index, phrase in enumerate(phrases):
            village = self.villages[(index * 7) % len(self.villages)]
            case = rng.choice(self.created)["kerkese"]
            text = f"{phrase} në {village['emri']}"
            key = harta.phrase_key(text)
            if db.scalar(select(VendMesuar).where(VendMesuar.fraza_norm == key)) is not None:
                continue
            lng, lat = village["qendra"]
            db.add(VendMesuar(fraza=text, fraza_norm=key, latitude=round(lat + 0.0012, 6), longitude=round(lng - 0.0009, 6),
                              vendbanimi=village["emri"], kerkesa_id=case.id, krijuar_nga_id=self.director.id))
        db.commit()

    def finish(self):
        """Older notifications are read; the newest stay unread."""
        db = self.db
        ids = [rid for (rid,) in db.execute(select(DemoRresht.rresht_id).where(DemoRresht.tabela == "njoftimet"))]
        if ids:
            db.execute(update(Njoftim).where(Njoftim.id.in_(ids),
                                             Njoftim.created_at < datetime.combine(self.today - timedelta(days=5), time()))
                       .values(lexuar=True))
        db.commit()

    # --- the numbers follow the dates ---------------------------------------------------------------------------

    NUMBER = re.compile(r"VU-\d{4}-\d{4}|PV-\d{4}-\d{4}|13/\d+/\d{2}|13 Nr\.\d+")

    def renumber(self):
        """The decisions' cases and procesverbale are made after the others, so their numbers came last:
        here every series is given again in date order (a case of February gets a February number). Each
        series reuses its own numbers (the protocol numbers are drawn again), so a real row's number is
        never taken; then every demo text that quotes an old number (notifications, audit, decisions) is
        updated in one pass. Before the reports and the chat, which quote numbers too."""
        db, rng = self.db, self.rng
        db.flush()
        ids = lambda model: select(DemoRresht.rresht_id).where(DemoRresht.tabela == model.__tablename__)  # noqa: E731
        mapping = {}

        def reassign(rows, attr, key, sort_number, temp):
            """Give the rows' own numbers back in the order of `key` (two steps: the column is unique)."""
            ordered = sorted(rows, key=key)
            numbers = sorted((getattr(r, attr) for r in rows), key=sort_number)
            changes = [(row, getattr(row, attr), new) for row, new in zip(ordered, numbers) if getattr(row, attr) != new]
            for row, _, _ in changes:
                setattr(row, attr, temp(row))
            db.flush()
            for row, old, new in changes:
                setattr(row, attr, new)
                mapping[old] = new
            db.flush()

        cases = list(db.scalars(select(Kerkese).where(Kerkese.id.in_(ids(Kerkese)))))
        for year in {c.numri_gjurmimit[3:7] for c in cases}:
            reassign([c for c in cases if c.numri_gjurmimit[3:7] == year], "numri_gjurmimit",
                     lambda c: (c.created_at, c.id), lambda n: int(n[-4:]), lambda c: f"T-{c.id}")

        # the protocol book: kerkesat and ankesat, drawn again in date order, never a real row's number
        appeals = list(db.scalars(select(Ankese).where(Ankese.id.in_(ids(Ankese)))))
        taken = set(db.scalars(select(Kerkese.numri_protokollit).where(Kerkese.numri_protokollit.is_not(None),
                                                                       Kerkese.id.not_in(ids(Kerkese)))))
        taken |= set(db.scalars(select(Ankese.numri_protokollit).where(Ankese.numri_protokollit.is_not(None),
                                                                       Ankese.id.not_in(ids(Ankese)))))
        books = sorted((r for r in cases + appeals if r.numri_protokollit), key=lambda r: (r.created_at, r.id))
        before = [row.numri_protokollit for row in books]
        for row in books:
            row.numri_protokollit = f"T-{type(row).__name__}-{row.id}"
        db.flush()
        counter = 31400
        for row, old in zip(books, before):
            counter += rng.randint(3, 25)
            new = f"13/{counter}/{row.created_at:%y}"
            while new in taken:
                counter += 1
                new = f"13/{counter}/{row.created_at:%y}"
            row.numri_protokollit = new
            if new != old:
                mapping[old] = new
        db.flush()

        pvs = list(db.scalars(select(Procesverbal).where(Procesverbal.id.in_(ids(Procesverbal)))))
        for year in {p.numri_serik[3:7] for p in pvs}:
            reassign([p for p in pvs if p.numri_serik[3:7] == year], "numri_serik",
                     lambda p: (p.data_fillimit, p.ora_fillimit or time(0), p.id), lambda n: int(n[-4:]),
                     lambda p: f"T-{p.id}")
        for pv in pvs:  # a procesverbal quotes its case's protocol number
            pv.numri_references = db.get(Kerkese, pv.kerkesa_id).numri_protokollit

        decisions = list(db.scalars(select(VendimGjobe).where(VendimGjobe.id.in_(ids(VendimGjobe)),
                                                             VendimGjobe.numri_rendor.is_not(None))))
        for year in {d.numri_viti for d in decisions}:
            group = sorted((d for d in decisions if d.numri_viti == year), key=lambda d: (d.leshuar_at, d.id))
            numbers = sorted(d.numri_rendor for d in group)
            olds = [(d, d.numri_rendor, d.numri) for d in group]
            for d in group:
                d.numri_rendor = -d.id
            db.flush()
            for (d, old_rendor, old_text), new_rendor in zip(olds, numbers):
                d.numri_rendor = new_rendor
                d.numri = re.sub(r"\d+$", str(new_rendor), old_text)
                if d.numri != old_text:
                    mapping[old_text] = d.numri
        db.flush()

        # every demo text that quotes an old number (the renumbered columns themselves are left alone)
        renumbered = {"numri_gjurmimit", "numri_protokollit", "numri_serik", "numri", "numri_rendor", "numri_references"}
        swap = lambda text: self.NUMBER.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)  # noqa: E731
        models = {m.class_.__tablename__: m.class_ for m in Base.registry.mappers}
        for table, in db.execute(select(DemoRresht.tabela).distinct()).all():
            model = models.get(table)
            if model is None:
                continue
            columns = [c for c in model.__table__.columns if c.key not in renumbered and not c.primary_key]
            for row in db.scalars(select(model).where(list(model.__table__.primary_key.columns)[0].in_(
                    select(DemoRresht.rresht_id).where(DemoRresht.tabela == table)))):
                for column in columns:
                    value = getattr(row, column.key)
                    if isinstance(value, str):
                        new = swap(value)
                    elif isinstance(value, (dict, list)):
                        new = json.loads(swap(json.dumps(value, ensure_ascii=False)))
                    else:
                        continue
                    if new != value:
                        setattr(row, column.key, new)
        db.commit()

    def minutes_pdfs(self):
        """Each confirmed procesverbal gets its PDF, as confirming one in the app makes it ("Shiko PDF"): the
        app's own builder, after the renumbering (the PDF prints the serial and the protocol number), into
        the demo folder, so --remove deletes the files with the rows (STEP 37: the demo procesverbale had no
        PDF, the button never showed)."""
        db = self.db
        db.flush()
        demo = select(DemoRresht.rresht_id).where(DemoRresht.tabela == Procesverbal.__tablename__)
        folder = self.files / "procesverbal"
        folder.mkdir(parents=True, exist_ok=True)
        for pv in db.scalars(select(Procesverbal).where(Procesverbal.id.in_(demo), Procesverbal.status == "perfunduar")
                             .order_by(Procesverbal.id)):
            name = f"{pv.numri_serik}.pdf"
            (folder / name).write_bytes(pv_service.build_pdf(pv_service.pdf_data(db, pv)))
            db.add(Attachment(lloji="dokument", path=f"{DEMO_DIR}/procesverbal/{name}", kerkesa_id=pv.kerkesa_id,
                              procesverbal_id=pv.id, uploaded_by=pv.perfunduar_nga, created_at=pv.perfunduar_at))
        db.flush()

    def run(self):
        self.staff()
        self.places()
        self.cases()
        self.db.commit()
        self.decisions()
        self.renumber()
        self.minutes_pdfs()
        self.leaves()
        self.reports()
        self.chat()
        self.learned()
        self.finish()


# --- the commands ---------------------------------------------------------------------------------------------

def counts(db):
    rows = db.execute(select(DemoRresht.tabela, func.count()).group_by(DemoRresht.tabela)
                      .order_by(func.count().desc())).all()
    return {table: n for table, n in rows}


# the audit entities and their tables: an audit row about a demo row goes with it
AUDIT_ENTITIES = {"kerkese": "kerkesat", "kerkesa": "kerkesat", "ankese": "ankesat", "procesverbal": "procesverbalet",
                  "raport": "raportet", "vendim_gjobe": "vendimet_gjobe", "pushim": "pushimet",
                  "biseda_mesazh": "biseda_mesazhet", "vend_mesuar": "vendet_e_mesuara", "perdorues": "perdoruesit"}


def app_rows_about_demo(db):
    """The audit rows the running app wrote later about demo data (its AI analysing a demo complaint, someone
    trying the app on a demo case, a demo inspector's action): not registered, but only there because of the
    demo data. Everything else that hangs on a demo row is deleted with it by the database (CASCADE)."""
    demo = lambda table: select(DemoRresht.rresht_id).where(DemoRresht.tabela == table)  # noqa: E731
    about = [AuditLog.kerkesa_id.in_(demo("kerkesat")), AuditLog.perdoruesi_id.in_(demo("perdoruesit"))]
    about += [and_(AuditLog.entiteti == entity, AuditLog.entitet_id.in_(demo(table))) for entity, table in AUDIT_ENTITIES.items()]
    return db.execute(delete(AuditLog).where(or_(*about), AuditLog.id.not_in(demo("audit_log")))).rowcount


def remove(db):
    """Deletes the registered demo rows, newest first; a row real data now depends on is kept. First the audit
    rows the app wrote about demo data afterwards (app_rows_about_demo)."""
    tables = Base.metadata.tables
    later = app_rows_about_demo(db)
    rows = db.execute(select(DemoRresht.id, DemoRresht.tabela, DemoRresht.rresht_id).order_by(DemoRresht.id.desc())).all()
    kept, removed = [], 0
    for register_id, table_name, row_id in rows:
        table = tables[table_name]
        key = list(table.primary_key.columns)[0]  # "id", or e.g. biseda_lexuar's perdoruesi_id
        try:
            with db.begin_nested():
                db.execute(delete(table).where(key == row_id))
            removed += 1
            db.execute(delete(DemoRresht).where(DemoRresht.id == register_id))
        except IntegrityError:
            kept.append((table_name, row_id))
    db.commit()
    shutil.rmtree(config.UPLOAD_DIR / DEMO_DIR, ignore_errors=True)
    try:
        (config.UPLOAD_DIR / "demo").rmdir()  # only when no other database's demo files are left in it
    except OSError:
        pass
    return removed, kept, later


def main(argv=None):
    parser = argparse.ArgumentParser(description="Demo data for the app (STEP 36)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fresh", action="store_true", help="remove the demo data, then seed again")
    group.add_argument("--remove", action="store_true", help="remove only the demo data")
    group.add_argument("--counts", action="store_true", help="print the demo rows per table")
    args = parser.parse_args(argv)
    print(f"Database: {config.DB_NAME}")
    with SessionLocal() as db:
        present = db.scalar(select(func.count()).select_from(DemoRresht))
        if args.counts:
            for table, n in counts(db).items():
                print(f"  {table:<28} {n}")
            print(f"  {'total':<28} {present}")
            return 0
        if args.remove or args.fresh:
            removed, kept, later = remove(db)
            print(f"Removed {removed} demo rows.")
            if later:
                print(f"  and {later} audit rows the app wrote later about the demo data")
            for table, row_id in kept:
                print(f"  kept {table} #{row_id}: real data refers to it")
            if args.remove:
                return 0
        elif present:
            print(f"The demo data is already there ({present} rows): nothing changed. Use --fresh to seed it again.")
            return 0
        Seeder(db).run()
        total = db.scalar(select(func.count()).select_from(DemoRresht))
        for table, n in counts(db).items():
            print(f"  {table:<28} {n}")
        print(f"Seeded {total} demo rows. Demo inspectors log in with the password {DEMO_PASSWORD}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main())
