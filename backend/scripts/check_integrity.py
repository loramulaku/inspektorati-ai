"""The database's integrity, read only (STEP 37, phase 2).

    venv\\Scripts\\python.exe scripts\\check_integrity.py          the backend's database (.env DB_NAME)
    venv\\Scripts\\python.exe scripts\\check_integrity.py --json   the same as JSON

Checks every table the models declare, for demo and real rows alike:
- orphans: a foreign-key value whose parent row does not exist (MySQL enforces the keys, so any orphan means
  a key is missing in the database or was switched off during an import);
- NOT NULL: a NULL in a column the model declares NOT NULL;
- UNIQUE: duplicate values in a column / column group the model declares unique;
- ON DELETE: each foreign key in the database has the rule the model declares (CASCADE / SET NULL / RESTRICT);
- the demo register (demo_te_dhena): every entry names a table that exists and a row that still exists.
Exit code 1 when anything is found. It changes nothing.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import UniqueConstraint, inspect, text  # noqa: E402

from app.db.models import Base  # noqa: E402
from app.db.session import engine  # noqa: E402


def _q(name):
    return f"`{name}`"


def check(conn):
    problems = []
    database = inspect(conn)
    tables = set(database.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            problems.append({"kind": "missing_table", "table": table.name})
            continue
        for fk in table.foreign_keys:
            child, parent = fk.parent, fk.column
            orphans = conn.execute(text(
                f"SELECT COUNT(*) FROM {_q(table.name)} c LEFT JOIN {_q(parent.table.name)} p "
                f"ON c.{_q(child.name)} = p.{_q(parent.name)} "
                f"WHERE c.{_q(child.name)} IS NOT NULL AND p.{_q(parent.name)} IS NULL")).scalar()
            if orphans:
                problems.append({"kind": "orphans", "table": table.name, "column": child.name,
                                 "parent": parent.table.name, "rows": orphans})
        for column in table.columns:
            if not column.nullable and not column.primary_key:
                nulls = conn.execute(text(
                    f"SELECT COUNT(*) FROM {_q(table.name)} WHERE {_q(column.name)} IS NULL")).scalar()
                if nulls:
                    problems.append({"kind": "null", "table": table.name, "column": column.name, "rows": nulls})
        groups = [[c.name for c in constraint.columns] for constraint in table.constraints
                  if isinstance(constraint, UniqueConstraint)]
        groups += [[c.name] for c in table.columns if c.unique]
        for columns in groups:
            names = ", ".join(_q(c) for c in columns)
            not_null = " AND ".join(f"{_q(c)} IS NOT NULL" for c in columns)
            duplicates = conn.execute(text(
                f"SELECT COUNT(*) FROM (SELECT {names} FROM {_q(table.name)} WHERE {not_null} "
                f"GROUP BY {names} HAVING COUNT(*) > 1) d")).scalar()
            if duplicates:
                problems.append({"kind": "duplicates", "table": table.name, "columns": columns, "groups": duplicates})
        declared = {(fk.parent.name, fk.column.table.name): (fk.ondelete or "RESTRICT").upper() for fk in table.foreign_keys}
        for fk in database.get_foreign_keys(table.name):
            key = (fk["constrained_columns"][0], fk["referred_table"])
            actual = (fk.get("options", {}).get("ondelete") or "RESTRICT").upper()
            if key in declared and declared[key] != actual and {declared[key], actual} != {"RESTRICT", "NO ACTION"}:
                problems.append({"kind": "ondelete", "table": table.name, "column": key[0],
                                 "declared": declared[key], "database": actual})
    if "demo_te_dhena" in tables:
        for name, count in conn.execute(text("SELECT tabela, COUNT(*) FROM demo_te_dhena GROUP BY tabela")).all():
            if name not in tables:
                problems.append({"kind": "demo_unknown_table", "table": name, "rows": count})
                continue
            model = Base.metadata.tables.get(name)
            key = list(model.primary_key.columns)[0].name if model is not None else "id"  # e.g. biseda_lexuar's perdoruesi_id
            gone = conn.execute(text(
                f"SELECT COUNT(*) FROM demo_te_dhena d LEFT JOIN {_q(name)} t ON t.{_q(key)} = d.rresht_id "
                f"WHERE d.tabela = :name AND t.{_q(key)} IS NULL"), {"name": name}).scalar()
            if gone:
                problems.append({"kind": "demo_row_gone", "table": name, "rows": gone})
    return problems


def summary(conn):
    tables = [t.name for t in Base.metadata.sorted_tables]
    rows = {t: conn.execute(text(f"SELECT COUNT(*) FROM {_q(t)}")).scalar() for t in tables}
    demo = conn.execute(text("SELECT COUNT(*) FROM demo_te_dhena")).scalar() if "demo_te_dhena" in tables else 0
    foreign_keys = sum(len(t.foreign_keys) for t in Base.metadata.sorted_tables)
    return {"tables": len(tables), "rows": sum(rows.values()), "demo_rows": demo, "foreign_keys": foreign_keys}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with engine.connect() as conn:
        problems, totals = check(conn), summary(conn)
    if args.json:
        print(json.dumps({"summary": totals, "problems": problems}, ensure_ascii=False, indent=2))
    else:
        print(f"{conn.engine.url.database}: {totals['tables']} tables, {totals['rows']} rows "
              f"({totals['demo_rows']} demo), {totals['foreign_keys']} foreign keys checked")
        for problem in problems:
            print("PROBLEM", problem)
        print("OK: no orphans, no NULLs in NOT NULL columns, no duplicates, ON DELETE as declared" if not problems
              else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
