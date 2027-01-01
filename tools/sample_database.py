"""Write a small sample of the current ``state.db`` or ``catalog.db`` format, for the upgrade tests (decision #301).

Run it once for every new format, before the release that brings it:

    python tools/sample_database.py state
    python tools/sample_database.py catalog

It writes ``tests/old_databases/<name>-<format>.sql``: the whole structure and two made-up rows per table, as text,
because databases are never committed. ``tests/test_old_databases.py`` upgrades every sample to the newest format. A
sample that is already there is never overwritten: a format, once released, doesn't change.

``--code FOLDER`` uses another copy of the code (an older version taken from git), and ``--out FILE`` another name.
Standard library only.
"""
import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SAMPLES = REPO / "tests" / "old_databases"
ROWS = (1, 2)


def made_up(column: str, kind: str, place: int, i: int):
    """A made-up value that differs from column to column, so a mixed-up column shows. IDs are the row number, so the
    rows of one table fit those of another."""
    if "BLOB" in kind.upper():
        return bytes([place * 10 + i]) * 20
    if "INT" not in kind.upper():
        return f"{column}{i}"
    if column == "status":
        return {1: 6, 2: 1}[i]  # an uploaded and a waiting file
    return i if column == "id" or column.endswith("_id") else place * 10 + i


def fill(con: sqlite3.Connection) -> None:
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
    for table in tables:
        if table == "totals":
            continue  # its rows come from the triggers on files
        columns = con.execute(f"PRAGMA table_info({table})").fetchall()
        for i in ROWS:
            con.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(columns))})",
                        [made_up(c[1], c[2], c[0], i) for c in columns])
    if "peer_ledger" in tables:  # state.db from format 2: where the other computers' claim files were read up to
        con.execute("INSERT INTO state VALUES ('peer_claim_positions', '{}')")


def dump(con: sqlite3.Connection) -> str:
    settings = [f"PRAGMA {name} = {con.execute(f'PRAGMA {name}').fetchone()[0]};"
                for name in ("auto_vacuum", "application_id", "user_version")]
    return "\n".join([*settings, *con.iterdump()]) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a sample of the current database format.")
    parser.add_argument("which", choices=("state", "catalog"))
    parser.add_argument("--code", type=Path, default=REPO)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.code.resolve()))
    from flickrsync import db

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "data"
        db.Database(folder).close()
        con = sqlite3.connect(folder / f"{args.which}.db")
        try:
            fill(con)
            con.commit()
            out = args.out or SAMPLES / f"{args.which}-{con.execute('PRAGMA user_version').fetchone()[0]}.sql"
            text = dump(con)
        finally:
            con.close()  # Windows can't remove the folder while it is open
    try:
        with open(out, "x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except FileExistsError:
        print(f"{out} is already there; nothing was written")
        return 1
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
