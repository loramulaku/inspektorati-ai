# Plani i prezantimit: mbrojtja e temës së diplomës

**Tema:** Sistem i menaxhimit të kërkesave dhe ankesave për Inspektoratin komunal të Vushtrrisë, me ndihmën e AI-së
**Kohëzgjatja:** rreth 15 minuta (12 min prezantim + demo, 3 min rezervë për pyetje)

| Pjesa | Koha |
|---|---|
| 1. Problemi dhe qëllimi | 1:30 |
| 2. Arkitektura | 2:00 |
| 3. Demo e drejtpërdrejtë | 7:00 |
| 4. Rezultatet | 1:30 |
| 5. Kufizimet dhe puna e ardhshme | 1:00 |
| 6–7. Pyetjet dhe lista para prezantimit | rezervë |

---

## 1. Problemi dhe qëllimi (1:30)

- **Konteksti:** Drejtoria për Inspektime e Komunës së Vushtrrisë pranon kërkesa dhe ankesa nga qytetarët
  (mbeturina, ndërtime pa leje, zhurmë, kanalizim, parkim etj.) me telefon, në zyrë, me email ose në letër.
- **Problemi:**
  - kërkesat regjistrohen me dorë, në Excel; nuk dihet lehtë kush e ka rastin dhe në çfarë faze është;
  - afatet ligjore (LPPA, Ligji Nr. 05/L-031; Ligji për inspektimet 08/L-067) kalojnë pa u vërejtur;
  - procesverbalet dhe vendimet për gjobë shkruhen me dorë: gabime dhe kohë e humbur;
  - gjetja e nenit të saktë ligjor për një shkelje kërkon kohë.
- **Qëllimi:** një aplikacion i vetëm web ku:
  - qytetari paraqet kërkesën pa llogari dhe e ndjek me numrin e gjurmimit (VU-2026-xxxx);
  - AI-ja e lexon kërkesën, sugjeron nënkategorinë, urgjencën dhe nenet ligjore (vetëm sugjerim, vendos njeriu);
  - drejtori cakton inspektorin ose ekipin; inspektori bën procesverbalin; vendimi për gjobë gjenerohet vetë;
  - afatet, raportet, evidenca e lëndëve dhe harta janë gjithmonë të përditësuara.

## 2. Arkitektura (2:00)

```
 Qytetari / Inspektori / Drejtori / Admini  (shfletuesi)
                     │
        React 19 + Vite (SPA, i18n sq/en/sr, harta lokale)
                     │  HTTPS · JWT access (localStorage) + refresh (cookie httpOnly)
                     ▼
              FastAPI (Python) ── WebSocket (biseda e ekipit)
        ┌────────────┼──────────────────────────┐
        ▼            ▼                          ▼
     MySQL      AI gateway ──► Gemini (Google, vetëm free tier:
  (SQLAlchemy +   buxheti ditor, prioritetet,    kategorizimi, arsyetimi
   Alembic)       cache, rezerva me shabllon)    i vendimit, teksti i raportit)
                     │
              RAG lokal: bge-m3 (embeddings) + Chroma
              (nenet e ligjeve, pa internet, pa kuotë)
```

- **Frontend:** React 19, Vite, Tailwind; tri gjuhë (shqip, anglisht, serbisht); modaliteti i errët.
- **Backend:** FastAPI, SQLAlchemy 2, Alembic (25 migrime), MySQL; PDF me ReportLab.
- **Siguria:** JWT access (jetëshkurtër) + refresh token në cookie httpOnly, me rrotullim; nëse një refresh
  token i vjetër përdoret përsëri (vjedhje), mbyllen të gjitha seancat. Rolet: qytetar, inspektor, drejtor, admin.
- **AI:** çdo thirrje te Gemini kalon nga një "gateway" që mban buxhetin e free tier-it (20 thirrje/ditë),
  prioritetet dhe cache-in. Kur AI-ja s'është në dispozicion, sistemi përdor shabllonin: asgjë nuk bllokohet.
- **RAG lokal:** nenet e ligjeve indeksohen me modelin bge-m3 në Chroma, në kompjuterin lokal.
- **Harta:** lokale (pa shërbim të jashtëm geocoding), me kufijtë e Komunës dhe fshatrat.

## 3. Demo e drejtpërdrejtë (7:00)

**Hyrjet** (fjalëkalimi i inspektorëve demo: `Demo-Vushtrri-2026`; drejtori dhe admini me fjalëkalimin tuaj):

| Roli | Email |
|---|---|
| Admin | admin@vushtrri.rks-gov.net |
| Drejtor | drejtor@vushtrri.rks-gov.net |
| Inspektor (demo) | driton.shala@demo.vushtrri.rks-gov.net |
| Inspektor (demo) | blerta.morina@demo.vushtrri.rks-gov.net |

Hapni katër dritare (ose profile) të shfletuesit, një për çdo rol, që të mos kyçeni/çkyçeni gjatë demos.

**Rastet demo** (nga të dhënat tuaja reale; kontrollojini një ditë më parë, sepse numrat ndryshojnë kur punoni):

| Hapi | Rasti |
|---|---|
| Kërkesë e re për caktim | VU-2026-0229 ("e kan hap nje kanalizim pa leje"), VU-2026-0227 |
| E caktuar, pa procesverbal (Blerta Morina) | VU-2026-0221 (kanalizim pa leje) |
| E caktuar me nene, pa procesverbal (Driton Shala + Ilir Zeqiri) | VU-2026-0220 (mbeturina ndërtimore) |
| Vendim i lëshuar për ta parë/printuar | 13 Nr.16 (VU-2026-0006), 13 Nr.15 (VU-2026-0198) |

**Skenari, hap pas hapi:**

1. **Qytetari** (0:45): faqja kryesore → "Paraqit kërkesë" → shkruani p.sh. "Dikush hedh mbeturina natën pranë
   urës në rrugën Dëshmorët", zgjidhni vendin në hartë, bashkëngjitni një foto → "Dërgo". Tregoni numrin
   e gjurmimit, pastaj "Gjurmo kërkesën" me atë numër.
2. **Analiza me AI** (0:45): si drejtor, hapni kërkesën e re: nënkategoria, urgjenca dhe përmbledhja e AI-së,
   me shënimin "verifikoni". (Nëse kuota e Gemini ka mbaruar, tregoni rastin VU-2026-0229 që është analizuar.)
3. **Drejtori cakton** (1:00): "Caktimi i kërkesave" → skeda "Në pritje" → rasti → "Zgjidh tjetër" → inspektori →
   "Cakto". Pastaj në "Të caktuarat" → "Shto inspektor në ekip" për një ekip. Tregoni edhe skedën
   "Kërkesa për anulim" ("Konfirmo anulimin" / "Refuzo").
4. **Inspektori** (2:30), si driton.shala:
   - "Kërkesat e mia" → hapni VU-2026-0220 → "Kompetenca & shkallëzimi" → zgjidhni hapin "4 · Gjobë" → "Konfirmo zgjedhjen";
   - "Gjej nenin" → nenet e sugjeruara me arsyen → zgjidhni → "Ruaj";
   - "Krijo procesverbal" → të dhënat janë të paraplotësuara nga kërkesa → plotësoni orët, gjetjet,
     masa "Gjobë" → "Konfirmo përfundimin";
   - **vendimi gjenerohet automatikisht**: butoni "Gjenero vendim" (ose "Po përgatitet…" për një çast) e hap
     draftin gati → plotësoni nr. personal dhe vendbanimin → "Lësho" → "Printo".
     (Nëse i njëjti subjekt ka pasur procesverbal të konfirmuar më parë, drafti del si skenari D, shkelje e
     përsëritur. Për demonstrim përdorni një subjekt të ri, ose ndryshoni skenarin dhe plotësoni fushat që
     ai i shënon si mungesë.)
5. **Drejtori shikon** (0:30): "Procesverbalet e përfunduara" dhe "Vendimet": vetëm lexim, printim, shkarkim.
6. **Pjesët e tjera** (1:30, shkurt):
   - **Harta** (/harta): rastet në hartën lokale të Vushtrrisë, kërkimi, "Udhëzimet" nga Komuna;
   - **Biseda e ekipit** (/biseda): mesazhe në kohë reale me @përmendje;
   - **Kalendari i pushimeve**: kush është në pushim, "+N të tjerë";
   - **Raportet**: raporti javor dhe statistikor, "Printo";
   - **Evidenca e lëndëve**: tabela përmbledhëse sipas afateve, "Regjistri i plotë i lëndëve", eksport PDF/Excel.

## 4. Rezultatet (1:30)

- **Testet** (ekzekutimi i fundit, STEP 44, 30.12.2026): **1 068 teste backend** (pytest + MySQL), **299 teste
  Selenium** në shfletues të vërtetë, **356 teste Vitest**; lint pa asnjë problem; build në rregull. Gabimet e
  gjetura u rregulluan dhe u testuan përsëri (tabela në fund të `docs/44`).
  Testet backend (pytest + MySQL), Selenium në shfletues të vërtetë (Edge), Vitest, lint dhe build.
- **Vlerësimi i AI-së** (docs/19, 26 ankesa testuese, 2 për çdo nënkategori):
  - nënkategoria e saktë nga Gemini: **26/26 = 100 %**;
  - kërkimi i nenit me RAG lokal, pas pasurimit të katalogut: nen i saktë **në vendin e parë 50 %**,
    **në tri të parat 85 %**; i kufizuar në nënkategorinë e saktë: **62 % / 88 %**;
  - Gemini pa RAG (pa katalog) e gjen nenin e saktë **0/26**: kjo tregon pse duhet RAG-u.
- **Performanca** (docs/37-perf, 72 endpoint-e): mediana p50 **9 ms**; edhe më i ngadalti p95 nën **170 ms**;
  faqet kryesore ngarkohen për më pak se 0,1 s në rrjet lokal.

## 5. Kufizimet dhe puna e ardhshme (1:00)

- **Kuota falas e Gemini** (20 thirrje në ditë): mjafton për një komunë të vogël; kur mbaron, punohet me
  shabllone dhe me RAG lokal. Me buxhet, një model më i madh ose një model lokal.
- **AI-ja jep vetëm sugjerime:** nenet dhe nënkategoria verifikohen gjithmonë nga inspektori.
- **Nënshkrimi elektronik** i vendimeve dhe dorëzimi elektronik nuk janë ende.
- **Integrimet** me sistemet shtetërore (ARBK për bizneset, MPB për automjetet) janë me dorë.
- **Aplikacion mobil** për inspektorët në terren (foto, GPS) dhe punë pa internet.

## 6. Pyetje të mundshme nga profesorët (përgjigje të shkurtra)

- **Si e keni siguruar aplikacionin?** JWT me jetë të shkurtër + refresh token në cookie httpOnly (JavaScript
  s'e lexon), rrotullim në çdo përdorim dhe zbulim i vjedhjes; rolet kontrollohen në server për çdo kërkesë
  (testi i matricës së roleve); fjalëkalimet me hash; audit log për veprimet e rëndësishme.
- **Sa e saktë është AI-ja dhe çfarë rreziqesh ka?** Nënkategoria 100 % në 26 raste; nenet 85 % në tri të parat.
  Rreziku kryesor është sugjerimi i gabuar, ndaj çdo sugjerim shënohet "verifikoni" dhe vendos inspektori.
  Teksti i arsyetimit kontrollohet: nëse AI-ja shton fakte që s'janë në procesverbal, përdoret shablloni.
- **Po kufijtë e free tier-it?** Gateway-i numëron thirrjet, mban rezervë për punën manuale dhe përdor cache;
  kur mbarojnë, sistemi punon me shabllone. Asnjë çelës me pagesë, asnjë billing.
- **Privatësia e të dhënave?** Te Gemini dërgohet teksti i ankesës dhe faktet e rastit, jo fushat e kontaktit
  të qytetarit (emri, emaili, telefoni); për arsyetimin e vendimit as identiteti i palës së ndëshkuar (emrat
  hiqen nga gjetjet). RAG-u dhe harta janë lokale; kopjet rezervë të bazës mbahen lokalisht.
- **Pse këto teknologji?** React: ndërfaqe e shpejtë dhe e njohur; FastAPI: Python (AI, PDF) dhe dokumentim
  automatik i API-së; MySQL: e zakonshme në institucione; Gemini: model i fortë me nivel falas; bge-m3:
  shumëgjuhësh (edhe shqip), punon lokalisht.
- **Si e keni testuar?** Testet e integrimit për çdo rregull të biznesit, Selenium për rrjedhat e plota në
  shfletues (qytetar → drejtor → inspektor → vendim), testet e aksesueshmërisë (axe), Vitest për logjikën e frontend-it.

## 7. Para prezantimit: lista e kontrollit

**Një ditë më parë**
- [ ] Bëni kopje rezervë të bazës: `mysqldump` në `backend/backups/` (dhe kontrolloni që rikthehet).
- [ ] Kontrolloni rastet demo të tabelës më sipër (statusi, inspektorët); zgjidhni të tjera nëse kanë ndryshuar.
- [ ] Bëni një provë të plotë të demos me orë në dorë.

**Komandat e nisjes** (dy terminale):
```
cd backend
venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

cd frontend
npm run dev        (http://localhost:5173)
```
- [ ] MySQL është i ndezur; `http://localhost:8000/docs` hapet; faqja kryesore hapet.
- [ ] Katër dritaret e kyçura (admin, drejtor, dy inspektorë); zmadhimi i shfletuesit 100–110 %.

**Plani rezervë**
- **Kuota e Gemini ka mbaruar** (rifillon në 09:00): kategorizimi tregohet në një rast të analizuar më parë
  (VU-2026-0229); vendimi gjenerohet me shabllonin (pa AI), pra demo vazhdon njësoj.
- **Pa internet:** gjithçka punon lokalisht (baza, RAG, harta, PDF); vetëm Gemini mungon (si më sipër).
- **Diçka nuk hapet:** pamjet e ekranit në `docs/*-screenshots/` (p.sh. docs/40-screenshots për rrjedhën e plotë,
  docs/42–43 për ndërfaqen) dhe PDF-të e printuara paraprakisht të një procesverbali dhe një vendimi.
- **Kompjuteri:** kopje e projektit dhe e bazës në USB; laptopi në rrymë; njoftimet e sistemit të fikura.
