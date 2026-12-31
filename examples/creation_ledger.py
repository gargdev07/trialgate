"""SQLite reference integration. Run only against a new disposable database."""
from trialgate.core import digest
from trialgate.forecast import timestamp


def initialize(db):
    db.executescript("""
        CREATE TABLE work(id TEXT PRIMARY KEY NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE events(
            id TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL, evidence TEXT,
            PRIMARY KEY(id, kind),
            CHECK(kind IN ('create', 'route', 'record')),
            CHECK((kind = 'record') = (evidence IS NOT NULL))
        );
        CREATE TRIGGER register AFTER INSERT ON work BEGIN
            INSERT INTO events VALUES(NEW.id, 'create', NEW.created_at, NULL);
        END;
        CREATE TRIGGER known_work BEFORE INSERT ON events
        WHEN NOT EXISTS (SELECT 1 FROM work WHERE id=NEW.id)
        BEGIN SELECT RAISE(ABORT,'unknown work'); END;
        CREATE TRIGGER immutable BEFORE UPDATE ON events
        BEGIN SELECT RAISE(ABORT,'immutable event'); END;
        CREATE TRIGGER retained BEFORE DELETE ON events
        BEGIN SELECT RAISE(ABORT,'immutable event'); END;
    """)


def record(db, key, checks, received):
    """The gate supplies received from its own clock. The worker cannot choose it."""
    db.execute("INSERT INTO events VALUES(?, 'record', ?, ?)", (key, received, digest(checks)))


def snapshots(db, cutoff):
    limit = timestamp(cutoff)
    work, routes, records = {}, {}, {}
    for key, kind, at, pin in db.execute("SELECT * FROM events"):
        if timestamp(at) > limit:
            continue
        if kind == "create":
            work[key] = dict(created_at=at, verdict=None)
        elif kind == "route":
            routes[key] = at
        else:
            records[key] = dict(recorded_at=at, checks_sha256=pin)
    for key, verdict in records.items():
        if key not in work:
            raise ValueError("Verdict without creation")
        work[key]["verdict"] = verdict
    return (dict(schema="work-source/v2", as_of=cutoff, items=work),
            dict(schema="work-routes/v2", as_of=cutoff, items=routes))
