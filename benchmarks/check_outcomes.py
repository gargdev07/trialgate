"""Recount raw categories in SQL without importing the TrialGate decision code."""
import argparse
import json
from pathlib import Path

import duckdb


def check(folder):
    db = duckdb.connect()
    db.execute("CREATE TABLE tasks AS SELECT instance_id AS id FROM read_parquet(?)",
               [str(folder / "test.parquet")])
    db.execute("CREATE TABLE events(category VARCHAR, id VARCHAR)")
    data = json.loads((folder / "results.json").read_bytes())
    db.executemany("INSERT INTO events VALUES (?, ?)", [(k, i) for k in data for i in data[k]])
    db.execute("""
        CREATE VIEW flags AS
        SELECT tasks.id,
            count(*) FILTER (WHERE category='generated') > 0 AS gen,
            count(*) FILTER (WHERE category='no_generation') > 0 AS empty_patch,
            count(*) FILTER (WHERE category='applied') > 0 AS applied,
            count(*) FILTER (WHERE category='resolved') > 0 AS solved,
            count(*) FILTER (WHERE category IN
                ('test_timeout','test_errored','install_fail','reset_failed')) > 0 AS fault
        FROM tasks LEFT JOIN events USING(id) GROUP BY tasks.id
    """)
    records = db.execute("""
        WITH labels AS (SELECT *, gen <> empty_patch AND NOT fault AS usable FROM flags)
        SELECT count(*), countif(usable), countif(usable AND gen), countif(usable AND gen AND solved),
               countif(usable AND gen AND NOT solved), countif(usable AND applied AND NOT solved),
               countif(usable AND NOT gen AND solved), countif(usable AND NOT applied AND solved),
               countif(usable AND gen <> applied)
        FROM labels
    """).fetchall()[0]
    ref = json.loads(Path(__file__).with_name("outcomes-v1.json").read_text())["archive"]
    early = ref["early"]
    first, last = ref["reference"], ref["current"]
    expected = (ref["total"], last["decisions"], early["closure"]["closed"],
                early["outcomes"]["CONFIRMED"], first["false_acceptance"]["wrong"],
                last["false_acceptance"]["wrong"], first["false_rejection"]["wrong"],
                last["false_rejection"]["wrong"], ref["transitions"]["CONFIRMED/REFUTED"]
                + ref["transitions"].get("REFUTED/CONFIRMED", 0))
    if records != expected:
        raise ValueError((records, expected))
    print("Independent SQL counts matched", records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    check(parser.parse_args().folder)
