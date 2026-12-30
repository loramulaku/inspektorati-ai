"""API access matrix (QA): every route of the app × (not logged in, inspektor, drejtor, admin).

Ids that do not exist (999999) are used, so only the access guards answer: 401 = not logged in,
403 = the wrong role, A = let in (whatever the route then answers: 200 / 404 / 422 …).
The table was generated from the running app and reviewed route by route; a new route makes this
test fail until it is added here deliberately (with its intended roles).
"""

from app.core.security import create_access_token
from app.main import app

EXPECTED = {
    'GET /admin/ai-perdorimi': '401 403 403 A',
    'GET /admin/arsyet-devijimit': '401 403 403 A',
    'POST /admin/arsyet-devijimit': '401 403 403 A',
    'DELETE /admin/arsyet-devijimit/{entry_id}': '401 403 403 A',
    'PATCH /admin/arsyet-devijimit/{entry_id}': '401 403 403 A',
    'GET /admin/audit': '401 403 403 A',
    'GET /admin/kategorite': '401 403 403 A',
    'POST /admin/kategorite': '401 403 403 A',
    'DELETE /admin/kategorite/{kategori_id}': '401 403 403 A',
    'PATCH /admin/kategorite/{kategori_id}': '401 403 403 A',
    'GET /admin/llojet-inspektimit': '401 403 403 A',
    'POST /admin/llojet-inspektimit': '401 403 403 A',
    'DELETE /admin/llojet-inspektimit/{type_id}': '401 403 403 A',
    'PATCH /admin/llojet-inspektimit/{type_id}': '401 403 403 A',
    'GET /admin/llojet-mostrave': '401 403 403 A',
    'POST /admin/llojet-mostrave': '401 403 403 A',
    'DELETE /admin/llojet-mostrave/{entry_id}': '401 403 403 A',
    'PATCH /admin/llojet-mostrave/{entry_id}': '401 403 403 A',
    'GET /admin/masat': '401 403 403 A',
    'POST /admin/masat': '401 403 403 A',
    'DELETE /admin/masat/{masa_id}': '401 403 403 A',
    'PATCH /admin/masat/{masa_id}': '401 403 403 A',
    'GET /admin/nenkategorite': '401 403 403 A',
    'POST /admin/nenkategorite': '401 403 403 A',
    'DELETE /admin/nenkategorite/{kategori_id}': '401 403 403 A',
    'PATCH /admin/nenkategorite/{kategori_id}': '401 403 403 A',
    'GET /admin/paneli': '401 403 403 A',
    'GET /admin/perdorues': '401 403 403 A',
    'POST /admin/perdorues': '401 403 403 A',
    'DELETE /admin/perdorues/{user_id}': '401 403 403 A',
    'PATCH /admin/perdorues/{user_id}': '401 403 403 A',
    'GET /admin/statistika': '401 403 403 A',
    'GET /admin/tituj': '401 403 403 A',
    'POST /admin/tituj': '401 403 403 A',
    'DELETE /admin/tituj/{title_id}': '401 403 403 A',
    'PATCH /admin/tituj/{title_id}': '401 403 403 A',
    'GET /admin/users': '401 403 403 A',
    'POST /admin/users': '401 403 403 A',
    'PATCH /admin/users/{user_id}': '401 403 403 A',
    'POST /admin/users/{user_id}/deactivate': '401 403 403 A',
    'GET /afatet/paralajmerime': '401 403 A A',
    'GET /attachments/{attachment_id}/download': '401 A A A',
    'GET /attachments/{attachment_id}/miniatura': '401 A A A',  # STEP 42: the gallery's thumbnail
    'POST /auth/login': 'A A A A',
    'POST /auth/logout': 'A A A A',
    'GET /auth/me': '401 A A A',
    'POST /auth/refresh': '401 401 401 401',
    'GET /auth/sektoret': 'A A A A',
    'GET /baza-ligjore': '401 A A A',
    'POST /baza-ligjore': '401 403 A A',
    'DELETE /baza-ligjore/{baza_id}': '401 403 A A',
    'PATCH /baza-ligjore/{baza_id}': '401 403 A A',
    'POST /drejtor/inspektore': '401 403 A 403',
    'GET /drejtor/paneli': '401 403 A 403',
    'GET /evidenca': '401 403 A A',
    'GET /evidenca/eksport.pdf': '401 403 A A',
    'GET /evidenca/eksport.xlsx': '401 403 A A',
    'GET /evidenca/zyrtaret': '401 403 A A',
    'PATCH /evidenca/{burimi}/{case_id}': '401 403 A A',
    # STEP 32: the map of complaints (the director and inspectors; never the admin); the places are public
    'GET /harta/pa-vendndodhje': '401 403 A 403',
    'GET /harta/rastet': '401 A A 403',
    # STEP 33: an inspector reaches it; only the case's PRIMARY inspector may place (403 otherwise,
    # test_vendndodhja_ai.py)
    'PUT /harta/rastet/{kerkesa_id}/vendndodhja': '401 A A 403',
    'GET /harta/vendet': 'A A A A',
    'GET /harta/vendet-e-mesuara': '401 403 A 403',
    'PATCH /harta/vendet-e-mesuara/{alias_id}': '401 403 A 403',
    'DELETE /harta/vendet-e-mesuara/{alias_id}': '401 403 A 403',
    'GET /inspektor/paneli': '401 A 403 403',
    'GET /inspektore': '401 403 A 403',
    'POST /inspektore/{inspektori_id}/pushim': '401 403 A 403',
    'GET /kategorite': '401 A A 403',
    'GET /kerkesa': '401 A A 403',
    'POST /kerkesa': 'A A A A',
    'GET /kerkesa/anuluara': '401 A A A',
    'GET /kerkesa/caktimi': '401 403 A 403',
    'GET /kerkesa/gjurmo/{numri}': 'A A A A',
    'GET /kerkesa/per-caktim': '401 403 A 403',
    'GET /kerkesa/te-caktuara': '401 403 A 403',
    'GET /kerkesa/te-miat': '401 A 403 403',
    'GET /kerkesa/{kerkesa_id}': '401 A A 403',
    'POST /kerkesa/{kerkesa_id}/analyze': '401 A A 403',
    'POST /kerkesa/{kerkesa_id}/anulo': '401 403 A 403',
    'POST /kerkesa/{kerkesa_id}/cakto': '401 403 A 403',
    'POST /kerkesa/{kerkesa_id}/hiq-caktimin': '401 403 A 403',
    'GET /kerkesa/{kerkesa_id}/ekipi': '401 403 A A',
    'POST /kerkesa/{kerkesa_id}/ekipi': '401 403 A A',
    'DELETE /kerkesa/{kerkesa_id}/ekipi/{inspektori_id}': '401 403 A A',
    'PATCH /kerkesa/{kerkesa_id}/kategorizim': '401 A A 403',
    # STEP 41: past the role guard the director is refused in the service (test_step41_kompetenca)
    'PATCH /kerkesa/{kerkesa_id}/kompetenca': '401 A A 403',
    'POST /kerkesa/{kerkesa_id}/kerko-anulim': '401 A 403 403',
    'GET /kerkesa/{kerkesa_id}/nenet': '401 A A 403',
    'POST /kerkesa/{kerkesa_id}/nenet/{nr}': '401 A A 403',
    'DELETE /kerkesa/{kerkesa_id}/nenet/{nr}': '401 A A 403',
    'GET /kerkesa/{kerkesa_id}/lloji': '401 A A 403',
    'PUT /kerkesa/{kerkesa_id}/lloji': '401 A A 403',
    'POST /kerkesa/{kerkesa_id}/procesverbal': '401 A 403 403',
    'POST /kerkesa/{kerkesa_id}/refuzo-anulim': '401 403 A 403',
    'POST /ligji/kerko': '401 A A 403',
    'GET /llojet-parashtreses': '401 403 A A',
    'POST /llojet-parashtreses': '401 403 403 A',
    'DELETE /llojet-parashtreses/{lloji_id}': '401 403 403 A',
    'PATCH /llojet-parashtreses/{lloji_id}': '401 403 403 A',
    'GET /njoftimet': '401 A A 403',
    'GET /procesverbal/{procesverbal_id}': '401 A A A',
    'PATCH /procesverbal/{procesverbal_id}': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'GET /procesverbal/{procesverbal_id}/opsionet': '401 A A A',
    'GET /procesverbal/{procesverbal_id}/pdf': '401 A A A',
    'POST /procesverbal/{procesverbal_id}/perfundo': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /procesverbal/{procesverbal_id}/rihap': '401 A 403 403',  # STEP 42: the case team (before: the director)
    'GET /procesverbalet': '401 A A A',
    'POST /pushim/{pushim_id}/anulo': '401 403 A 403',
    'PATCH /pushim/{pushim_id}/kthim': '401 403 A 403',
    'GET /pushimet': '401 403 A 403',
    'GET /pushimet/te-mia': '401 A 403 403',
    'GET /raporti': '401 403 A A',
    'GET /raporti/eksport.pdf': '401 403 A A',
    'GET /raporti/eksport.xlsx': '401 403 A A',
    # the work reports (STEP 30): the inspector writes, the director decides, the admin reads
    'GET /raportet': '401 403 A A',
    'POST /raportet': '401 A 403 403',
    'POST /raportet/drejtoria': '401 403 A 403',
    'GET /raportet/statusi': '401 A 403 403',
    'GET /raportet/te-mia': '401 A 403 403',
    'GET /raportet/{raport_id}': '401 A A A',
    'PATCH /raportet/{raport_id}': '401 A A 403',
    'POST /raportet/{raport_id}/dergo': '401 A 403 403',
    'POST /raportet/{raport_id}/kthe': '401 403 A 403',
    'GET /raportet/{raport_id}/pdf': '401 A A A',
    'POST /raportet/{raport_id}/prano': '401 403 A 403',
    'POST /raportet/{raport_id}/rifresko': '401 A A 403',
    'POST /raportet/{raport_id}/rreshtat': '401 A 403 403',
    'DELETE /raportet/{raport_id}/rreshtat/{row_id}': '401 A 403 403',
    'PATCH /raportet/{raport_id}/rreshtat/{row_id}': '401 A 403 403',
    'GET /tituj': '401 403 A A',
    # the team chat (STEP 31): inspectors + directors; pinning is the director's
    'GET /biseda/anetaret': '401 A A 403',
    'GET /biseda/kerko': '401 A A 403',
    'POST /biseda/lexuar': '401 A A 403',
    'GET /biseda/mesazhet': '401 A A 403',
    'POST /biseda/mesazhet': '401 A A 403',
    'DELETE /biseda/mesazhet/{mesazh_id}': '401 A A 403',
    'PATCH /biseda/mesazhet/{mesazh_id}': '401 A A 403',
    'DELETE /biseda/mesazhet/{mesazh_id}/ngulur': '401 403 A 403',
    'POST /biseda/mesazhet/{mesazh_id}/ngulur': '401 403 A 403',
    'GET /biseda/ngulura': '401 A A 403',
    'GET /biseda/statusi': '401 A A 403',
    'GET /biseda/te-reja': '401 A A 403',
    # the fine decision (STEP 35): any logged-in role passes the route; the decision's own checks answer
    # (the case team edits and issues, the director annuls, the admin reads — test_vendim_gjobe.test_roles);
    # the template settings are the admin's
    'GET /procesverbal/{procesverbal_id}/vendim-gjobe': '401 A A A',
    'POST /procesverbal/{procesverbal_id}/vendim-gjobe': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'GET /vendim-gjobe/{vendim_id}': '401 A A A',
    'GET /vendim-gjobe/{vendim_id}/pdf': '401 A A A',
    'PATCH /vendim-gjobe/{vendim_id}': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /vendim-gjobe/{vendim_id}/anulo': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /vendim-gjobe/{vendim_id}/korrigjo': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'GET /vendim-gjobe/{vendim_id}/versionet': '401 A A A',
    'GET /vendim-gjobe/{vendim_id}/versionet/{versioni}': '401 A A A',
    'GET /vendim-gjobe/{vendim_id}/versionet/{versioni}/pdf': '401 A A A',
    'POST /vendim-gjobe/{vendim_id}/arsyetimi': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /vendim-gjobe/{vendim_id}/dorezimi': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /vendim-gjobe/{vendim_id}/lesho': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /vendim-gjobe/{vendim_id}/numri': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'POST /vendim-gjobe/{vendim_id}/pagesa': '401 A 403 403',  # STEP 42: the inspector's; the director and the admin read
    'GET /vendimet-gjobe': '401 A A A',
    'GET /shablloni-vendimit': '401 A A A',
    'GET /admin/shablloni-vendimit': '401 403 403 A',
    'PUT /admin/shablloni-vendimit': '401 403 403 A',
}

IDS = ("kerkesa_id", "procesverbal_id", "user_id", "kategori_id", "title_id", "baza_id", "lloji_id", "entry_id",
       "type_id", "masa_id", "inspektori_id", "pushim_id", "attachment_id", "case_id", "nr", "raport_id", "row_id",
       "mesazh_id", "vendim_id", "versioni")


def concrete(path):
    for name in IDS:
        path = path.replace("{" + name + "}", "999999")
    return path.replace("{burimi}", "kerkese").replace("{numri}", "VU-1999-0001")


def test_every_route_is_in_the_matrix():
    routes = {f"{m.upper()} {p}" for p, ops in app.openapi()["paths"].items() for m in ops}
    assert routes == set(EXPECTED), (sorted(routes - set(EXPECTED)), sorted(set(EXPECTED) - routes))


def test_the_access_guards_of_every_route(client, make_user):
    tokens = {}
    for role in ("inspektor", "drejtor", "admin"):
        user = make_user(role)
        tokens[role] = create_access_token(user.id, user.role)
    wrong = []
    for key, expected in EXPECTED.items():
        method, path = key.split(" ", 1)
        got = []
        for who in ("anon", "inspektor", "drejtor", "admin"):
            headers = {} if who == "anon" else {"Authorization": f"Bearer {tokens[who]}"}
            body = {"json": {}} if method in ("POST", "PUT", "PATCH") else {}
            code = client.request(method, concrete(path), headers=headers, **body).status_code
            got.append(str(code) if code in (401, 403) else "A")
        if " ".join(got) != expected:
            wrong.append(f"{key}: expected {expected}, got {' '.join(got)}")
    assert not wrong, "\n".join(wrong)
