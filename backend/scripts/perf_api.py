"""API timings (STEP 37, phase 4): p50 / p95 of every GET route and a few writes, with the SQL query count.

    set DB_NAME=inspektorati_perf     (a COPY of the database: some writes are measured)
    venv\\Scripts\\python.exe scripts\\perf_api.py --runs 20 --out perf.json

In process (FastAPI's TestClient, no network): the server's own time. Each route is called twice to warm
up, then `--runs` times as the role that sees the most (the director, else the inspector with the most
cases, else the admin). The queries of each call are counted (a count that grows with the data is an
N+1). Targets: reads < 200 ms, writes < 500 ms (p95). Refuses to run on the real database name.
"""

import argparse
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

for key, value in {"AI_ENABLED": "false", "RAG_WARMUP": "false", "AFAT_NJOFTIME_AKTIVE": "false",
                   "RAPORT_KUJTESE_AKTIVE": "false", "AI_RIANALIZA_AKTIVE": "false", "EMAIL_ENABLED": "false",
                   "KUFIRI_KYCJE": "100000", "KUFIRI_KYCJE_IP": "100000", "KUFIRI_KERKESA_ORE": "100000"}.items():
    os.environ[key] = value
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event, func, select  # noqa: E402

from app.core import config  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.db.models import (  # noqa: E402
    Attachment, Kerkese, Perdorues, Procesverbal, Raport, VendimGjobe,
)
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

READ_TARGET_MS, WRITE_TARGET_MS = 200, 500
QUERIES = {"n": 0}


@event.listens_for(engine, "before_cursor_execute")
def _count(*_args, **_kwargs):
    QUERIES["n"] += 1


QUERY = {"/raportet": "?lloji=javor"}  # the routes whose query parameter is required


def routes():
    """The GET routes of the role matrix (test/integration/test_role_matrix.py)."""
    matrix = Path(__file__).resolve().parents[2] / "test" / "integration" / "test_role_matrix.py"
    for line in matrix.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*'GET (\S+)': '(\S+) (\S+) (\S+) (\S+)'", line)
        if match:
            path, _, inspector, director, admin = match.groups()
            yield path, {"drejtor": director == "A", "inspektor": inspector == "A", "admin": admin == "A"}


def ids(db, inspector):
    case = db.scalar(select(Kerkese.id).where(Kerkese.inspektori_id == inspector.id).order_by(Kerkese.id.desc()))
    # a finished one with its PDF, else the case's own
    pv = db.scalar(select(Procesverbal.id).join(Attachment, Attachment.procesverbal_id == Procesverbal.id)
                   .where(Procesverbal.status == "perfunduar").order_by(Procesverbal.id.desc())) \
        or db.scalar(select(Procesverbal.id).where(Procesverbal.kerkesa_id == case))
    return {
        "kerkesa_id": case, "procesverbal_id": pv,
        "vendim_id": db.scalar(select(VendimGjobe.id).order_by(VendimGjobe.id.desc())),
        "raport_id": db.scalar(select(Raport.id).where(Raport.inspektori_id == inspector.id).order_by(Raport.id.desc())),
        "attachment_id": db.scalar(select(Attachment.id).where(Attachment.kerkesa_id == case)),
        "numri": db.scalar(select(Kerkese.numri_gjurmimit).where(Kerkese.id == case)),
    }


def measure(client, method, url, headers, runs, **kwargs):
    for _ in range(2):
        client.request(method, url, headers=headers, **kwargs)
    times, counts = [], []
    status = size = None
    for _ in range(runs):
        QUERIES["n"] = 0
        start = time.perf_counter()
        response = client.request(method, url, headers=headers, **kwargs)
        times.append((time.perf_counter() - start) * 1000)
        counts.append(QUERIES["n"])
        status, size = response.status_code, len(response.content)
    times.sort()
    return {"p50": round(statistics.median(times), 1), "p95": round(times[max(0, round(0.95 * len(times)) - 1)], 1),
            "max": round(times[-1], 1), "queries": max(counts), "status": status, "bytes": size}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--out")
    parser.add_argument("--only", help="a substring of the paths to measure")
    args = parser.parse_args()
    if config.DB_NAME == "inspektorati":
        sys.exit("Run it on a copy (DB_NAME=...): some writes are measured.")
    client = TestClient(app)
    with SessionLocal() as db:
        director = db.scalar(select(Perdorues).where(Perdorues.role == "drejtor", Perdorues.aktiv.is_(True)))
        admin = db.scalar(select(Perdorues).where(Perdorues.role == "admin", Perdorues.aktiv.is_(True)))
        inspector = db.scalar(select(Perdorues).join(Kerkese, Kerkese.inspektori_id == Perdorues.id)
                              .where(Perdorues.aktiv.is_(True)).group_by(Perdorues.id)
                              .order_by(func.count(Kerkese.id).desc()))
        values = ids(db, inspector)
        users = {"drejtor": director, "inspektor": inspector, "admin": admin}
        draft = db.scalar(select(VendimGjobe).where(VendimGjobe.statusi == "draft"))
        draft_team = draft and db.get(Perdorues, draft.inspektori_id)
    headers = {role: {"Authorization": f"Bearer {create_access_token(u.id, u.role)}"} for role, u in users.items() if u}
    results = {}
    for path, allowed in routes():
        if args.only and args.only not in path:
            continue
        role = next((r for r in ("drejtor", "inspektor", "admin") if allowed[r] and r in headers), None)
        if role is None and all(allowed.values()):
            role = "drejtor"
        missing = [name for name in re.findall(r"\{(\w+)\}", path) if not values.get(name)]
        if role is None or missing:
            results[f"GET {path}"] = {"skipped": "no role" if role is None else f"no {missing[0]} in the data"}
            continue
        url = re.sub(r"\{(\w+)\}", lambda m: str(values[m.group(1)]), path) + QUERY.get(path, "")
        results[f"GET {path}"] = {"role": role, **measure(client, "GET", url, headers[role], args.runs)}
        print(f"GET {path}: {results[f'GET {path}']}", flush=True)
    # writes (on the copy)
    form = {"lloji": "ankese", "emri": "Test", "mbiemri": "Matje", "numri_personal": "1234567890",
            "email": "matje@example.com", "telefoni": "+383 44 123 456", "adresa": "Rruga Skënderbeu 12, Vushtrri",
            "lokacioni": "Rruga Dëshmorët", "deklarata_pranuar": "true",
            "pershkrimi": "Matje e performancës: mbeturina pranë tregut çdo mbrëmje, prej disa javësh."}
    writes = [("POST /kerkesa", "POST", "/kerkesa", {}, {"data": form})]
    if "drejtor" in headers:
        writes.append(("POST /biseda/mesazhet", "POST", "/biseda/mesazhet", headers["drejtor"],
                       {"data": {"teksti": "Matje e performancës."}}))
    if draft is not None and draft_team is not None:
        team = {"Authorization": f"Bearer {create_access_token(draft_team.id, draft_team.role)}"}
        writes.append(("PATCH /vendim-gjobe/{vendim_id}", "PATCH", f"/vendim-gjobe/{draft.id}", team,
                       {"json": {"nr_fatures": "1201"}}))
    for name, method, url, head, kwargs in writes:
        if args.only and args.only not in url:
            continue
        results[name] = {"write": True, **measure(client, method, url, head, args.runs, **kwargs)}
        print(f"{name}: {results[name]}", flush=True)
    slow = {k: v for k, v in results.items() if "p95" in v and v["p95"] > (WRITE_TARGET_MS if v.get("write") else READ_TARGET_MS)}
    print(f"\n{len([r for r in results.values() if 'p95' in r])} measured, {len(slow)} over the target: {sorted(slow)}")
    if args.out:
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
