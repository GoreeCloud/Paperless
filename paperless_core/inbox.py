"""Internal Smart Inbox state machine; trusted operator/callbacks only."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import sqlite3

from paperless_core.archive import OriginalStore, ReviewedArchive, _private_directory
from paperless_core.catalog import Conflict, _id, _revision
from paperless_core.fingerprint import Fingerprint

class Verdict(Enum):
    CLEAN = "clean"
    REJECT = "rejected"
    UNAVAILABLE = "unavailable"

@dataclass(frozen=True)
class Item:
    item_id: str
    document_id: str
    expected_revision: int
    fingerprint: Fingerprint
    state: str

_SCHEMA = """
CREATE TABLE inbox (
 workspace TEXT NOT NULL, item TEXT NOT NULL, document TEXT NOT NULL,
 expected_revision INTEGER NOT NULL CHECK(expected_revision >= 0),
 digest TEXT NOT NULL, byte_count INTEGER NOT NULL CHECK(byte_count >= 0),
 state TEXT NOT NULL CHECK(state IN ('pending','clean','rejected','approved','archived')),
 PRIMARY KEY(workspace,item)
)
"""

class SmartInbox:
    """Durable quarantine and review, not a public security boundary.

    Trusted caller authenticates and authorizes every operation. Scanner and
    reviewer are trusted callbacks supplied by the operator, not user verdicts.
    No real scanner, role enforcement, quotas, retention, or network API here.
    Quarantine remains separate and is never automatically deleted.
    """
    def __init__(self, path: Path, quarantine: OriginalStore, archive: ReviewedArchive):
        if not isinstance(path, Path) or not path.is_absolute():
            raise ValueError("Expected absolute inbox database")
        _private_directory(path.parent)
        if quarantine.workspace != archive.store.workspace:
            raise ValueError("Mismatched workspace")
        q = quarantine.directory.resolve()
        a = archive.store.directory.resolve()
        if q == a or q in a.parents or a in q.parents:
            raise ValueError("Quarantine and archive must be separate")
        if path.resolve() == archive.catalog.path.resolve():
            raise ValueError("Inbox and catalog databases must be separate")
        if q in path.resolve().parents or a in path.resolve().parents:
            raise ValueError("Inbox database must not be in content storage")
        self.path = path
        self.quarantine = quarantine
        self.archive = archive
        self.workspace = quarantine.workspace
        with self._transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone():
                    raise ValueError("Refusing nonempty unversioned database")
                db.execute(_SCHEMA)
                db.execute("PRAGMA application_id=1347176777")
                db.execute("PRAGMA user_version=1")
            elif version != 1 or db.execute("PRAGMA application_id").fetchone()[0] != 1347176777:
                raise ValueError("Unsupported inbox schema")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5, isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def _get(self, db, item_id):
        row = db.execute(
            "SELECT item,document,expected_revision,digest,byte_count,state FROM inbox WHERE workspace=? AND item=?",
            (self.workspace, _id(item_id)),
        ).fetchone()
        if row is None:
            raise LookupError("Inbox item not found")
        return Item(row[0], row[1], row[2], Fingerprint(row[3],row[4]), row[5])

    def _set(self, db, item, state):
        db.execute("UPDATE inbox SET state=? WHERE workspace=? AND item=?",
                   (state, self.workspace, item.item_id))
        return self._get(db, item.item_id)

    def get(self, item_id):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            return self._get(db, item_id)

    def page(self, *, after=None, limit=100):
        """Bounded workspace-only listing ordered by item identifier."""
        if after is not None:
            _id(after)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Invalid page limit")
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            rows = db.execute(
                "SELECT item,document,expected_revision,digest,byte_count,state FROM inbox WHERE workspace=? AND item>? ORDER BY item LIMIT ?",
                (self.workspace, after or "", limit),
            ).fetchall()
        return tuple(Item(r[0], r[1], r[2], Fingerprint(r[3], r[4]), r[5]) for r in rows)

    def submit(self, item_id, document_id, stream, *, expected_revision):
        _id(item_id)
        _id(document_id)
        _revision(expected_revision, allow_zero=True)
        value = self.quarantine.put(stream)
        with self._transaction() as db:
            try:
                prior = self._get(db, item_id)
            except LookupError:
                db.execute("INSERT INTO inbox VALUES(?,?,?,?,?,?,?)",
                           (self.workspace, item_id, document_id, expected_revision,
                            value.sha256_hex, value.byte_count, "pending"))
                return self._get(db, item_id)
            if (prior.document_id, prior.expected_revision, prior.fingerprint) != (document_id, expected_revision, value):
                raise Conflict("Inbox operation conflicts with existing item")
            return prior

    def scan(self, item_id, scanner):
        """Invoke a trusted screening adapter on verified quarantine bytes."""
        if not callable(scanner):
            raise ValueError("Scanner required")
        with self._transaction() as db:
            item = self._get(db, item_id)
            if item.state != "pending":
                raise Conflict("Item is not pending screening")
            with self.quarantine.open_verified(item.fingerprint) as content:
                verdict = scanner(content)
            if verdict is Verdict.CLEAN:
                return self._set(db, item, "clean")
            if verdict is Verdict.REJECT:
                return self._set(db, item, "rejected")
            if verdict is Verdict.UNAVAILABLE:
                return item
            raise ValueError("Unrecognized scanner verdict")

    def review(self, item_id, reviewer):
        """A trusted review adapter must return exactly True or False."""
        if not callable(reviewer):
            raise ValueError("Reviewer required")
        with self._transaction() as db:
            item = self._get(db, item_id)
            if item.state != "clean":
                raise Conflict("Item has not passed screening")
            decision = reviewer(item)
            if decision is True:
                return self._set(db, item, "approved")
            if decision is False:
                return self._set(db, item, "rejected")
            raise ValueError("Explicit review decision required")

    def promote(self, item_id):
        """Archive approved content; replay catalog commit after interruption.

        Inbox item ID is reserved as the catalog operation ID for this path.
        Archive access outside this coordinator must be restricted by caller.
        """
        with self._transaction() as db:
            item = self._get(db, item_id)
            if item.state not in ("approved", "archived"):
                raise Conflict("Item has not passed screening and review")
            with self.quarantine.open_verified(item.fingerprint) as content:
                version = self.archive.append_reviewed(
                    item.document_id, content, expected_revision=item.expected_revision,
                    operation_id=item.item_id,
                )
            self._set(db, item, "archived")
            return version
