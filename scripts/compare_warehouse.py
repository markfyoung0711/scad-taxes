"""Compare two scad warehouses table by table.

Usage: python scripts/compare_warehouse.py EXPECTED.duckdb ACTUAL.duckdb

For every table and view in either file, compares the column list, the row
count and an order-independent content checksum (the sum of each row's hash),
so two builds from the same inputs match even if rows land in a different
order or the file bytes differ. Exits 1 on any difference.
"""
from __future__ import annotations

import sys

import duckdb


def profile(path: str) -> dict[str, tuple]:
    con = duckdb.connect(path, read_only=True)
    try:
        objects = con.execute(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('information_schema', 'pg_catalog') "
            "ORDER BY 1, 2"
        ).fetchall()
        out = {}
        for schema, name in objects:
            ref = f'"{schema}"."{name}"'
            cols = tuple(r[0] for r in con.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position",
                [schema, name]).fetchall())
            rows, checksum = con.execute(
                f"SELECT count(*), coalesce(sum(hash(t)::HUGEINT), 0) FROM {ref} t"
            ).fetchone()
            out[f"{schema}.{name}"] = (cols, rows, checksum)
        return out
    finally:
        con.close()


def main(expected: str, actual: str) -> int:
    a, b = profile(expected), profile(actual)
    bad = 0
    for key in sorted(a.keys() | b.keys()):
        if key not in b:
            print(f"MISSING  {key}"); bad += 1; continue
        if key not in a:
            print(f"EXTRA    {key}"); bad += 1; continue
        (ca, ra, ha), (cb, rb, hb) = a[key], b[key]
        if ca != cb:
            print(f"COLUMNS  {key}: {set(ca) ^ set(cb)}"); bad += 1
        elif ra != rb:
            print(f"ROWS     {key}: {ra} != {rb}"); bad += 1
        elif ha != hb:
            print(f"CONTENT  {key}: {ra} rows, checksum differs"); bad += 1
        else:
            print(f"ok       {key}: {ra} rows")
    print(f"\n{len(a.keys() | b.keys()) - bad} match, {bad} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
