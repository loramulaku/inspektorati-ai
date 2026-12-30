"""Every API call of the frontend exists in the backend (STEP 37, phase 2): method + path against OpenAPI.

frontend/src is scanned for api.get / post / put / patch / delete, authApi.*, openFile and downloadFile
(both GET). A `${…}` inside a path is a path parameter; a query string is dropped. The few paths built
from a variable are listed in DYNAMIC with every value they take. A call to a route that does not exist
(a typo, a renamed or removed route) fails here instead of as a 404 / 405 in the browser.
"""

import re
from pathlib import Path

from app.main import app

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
CALL = re.compile(r"\b(?:api|authApi)\.(get|post|put|patch|delete)\(\s*(`[^`]*`|'[^']*'|\"[^\"]*\"|\w+)")
FILE = re.compile(r"\b(?:openFile|downloadFile)\(\s*(`[^`]*`|'[^']*')")
# the paths built from a variable: (file, the expression) → every path it can be
DYNAMIC = {
    ("pages/admin/Kategorite.jsx", "base"): ["/admin/kategorite", "/admin/nenkategorite"],
    ("pages/admin/Kategorite.jsx", "`${base}/${target.row.id}`"): ["/admin/kategorite/{id}", "/admin/nenkategorite/{id}"],
    ("pages/admin/Kategorite.jsx", "`${kind === 'kategori' ? '/admin/kategorite' : '/admin/nenkategorite'}/${row.id}`"):
        ["/admin/kategorite/{id}", "/admin/nenkategorite/{id}"],
    ("pages/konfigurimi/ListaEmrave.jsx", "endpoint"): ["/admin/arsyet-devijimit", "/admin/llojet-mostrave"],
    ("pages/konfigurimi/ListaEmrave.jsx", "`${endpoint}/${entry.id}`"):
        ["/admin/arsyet-devijimit/{id}", "/admin/llojet-mostrave/{id}"],
    ("utils/download.js", "path"): [],  # openFile / downloadFile themselves: their callers are scanned
    # the follow-up form's post(path): 'numri', 'dorezimi', 'pagesa'
    ("pages/vendim/VendimGjobe.jsx", "`/vendim-gjobe/${v.id}/${path}`"):
        ["/vendim-gjobe/{id}/numri", "/vendim-gjobe/{id}/dorezimi", "/vendim-gjobe/{id}/pagesa"],
    # the exports: .pdf and .xlsx
    ("pages/evidenca/useEvidenca.js", "`/evidenca/eksport.${extension}${query ? `"): ["/evidenca/eksport.pdf", "/evidenca/eksport.xlsx"],
    ("pages/raporti/Raporti.jsx", "`/raporti/eksport.${extension}${query ? `"): ["/raporti/eksport.pdf", "/raporti/eksport.xlsx"],
}


def frontend_calls():
    for file in sorted(FRONTEND_SRC.rglob("*.js*")):
        if ".test." in file.name:
            continue
        name = file.relative_to(FRONTEND_SRC).as_posix()
        text = file.read_text(encoding="utf-8")
        found = [(m.group(1), m.group(2)) for m in CALL.finditer(text)] + [("get", m.group(1)) for m in FILE.finditer(text)]
        for method, expression in found:
            if (name, expression) in DYNAMIC:
                for path in DYNAMIC[(name, expression)]:
                    yield name, method, path
                continue
            assert expression[0] in "`'\"", f"{name}: {method} {expression} is built from a variable: add it to DYNAMIC"
            # a nested template (`…${query ? `?${query}` : ''}`) is cut at its inner backtick: drop the rest
            path = re.sub(r"\$\{[^}]*\}", "{id}", expression[1:-1].split("${query")[0]).split("?")[0]
            yield name, method, path


def route_patterns():
    routes = []
    for path, methods in app.openapi()["paths"].items():
        pattern = re.compile("^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(path)) + "$")
        routes += [(method, pattern) for method in methods]
    return routes


def test_every_frontend_call_is_a_route_of_the_backend():
    routes = route_patterns()
    calls = list(frontend_calls())
    assert len(calls) > 100  # the scan works
    missing = [f"{name}: {method.upper()} {path}" for name, method, path in calls
               if not any(m == method and p.match(path.replace("{id}", "1")) for m, p in routes)]
    assert missing == []
