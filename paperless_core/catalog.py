"""Local metadata catalog; trusted callers only, no content or network access."""
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from paperless_core.fingerprint import Fingerprint

MAX_PAGE = 100

class Conflict(ValueError):
    """A request conflicts with committed metadata."""

class MissingDocument(LookupError):
    """No document found in this workspace."""

def _id(value):
    if not isinstance(value, str):
        raise ValueError("Expected canonical UUID")
    try:
        parsed = UUID(value)
    except ValueError:
        raise ValueError("Expected canonical UUID") from None
    if str(parsed) != value:
        raise ValueError("Expected canonical UUID")
    return value

def _revision(value, *, allow_zero=False):
    if type(value) is not int or not (0 if allow_zero else 1) <= value < 2**63 - 1:
        raise ValueError("Invalid revision")
    return value

def _fingerprint(value):
    if not isinstance(value, Fingerprint) or value.byte_count > 2**63 - 1:
        raise ValueError("Invalid catalog fingerprint")
    return value

@dataclass(frozen=True)
class Version:
    document_id: str
    revision: int
    fingerprint: Fingerprint
    operation_id: str

_SCHEMA = """
CREATE TABLE IF NOT EXISTS document_versions (
 workspace TEXT NOT NULL, document TEXT NOT NULL,
 revision INTEGER NOT NULL CHECK(revision > 0),
 digest TEXT NOT NULL CHECK(length(digest) = 64),
 byte_count INTEGER NOT NULL CHECK(byte_count >= 0),
 operation TEXT NOT NULL,
 PRIMARY KEY(workspace, document, revision),
 UNIQUE(workspace, operation)
);
"""

class Catalog:
    """One trusted workspace scope over a caller-managed local database.

    Workspace selection is not authentication. Caller must enforce permissions,
    directory ownership, secure storage, and lifecycle. Stores metadata only;
    does not confirm document bytes exist or authorize cross-workspace access.
    """
    def __init__(self, path: Path, workspace: str):
        if not isinstance(path, Path) or not path.is_absolute():
            raise ValueError("Expected absolute local database Path")
        self.path = path
        self.workspace = _id(workspace)
        with self._transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone():
                    raise ValueError("Refusing nonempty unversioned database")
                db.execute(_SCHEMA)
                db.execute("PRAGMA user_version = 1")
            elif version != 1:
                raise ValueError("Unsupported catalog schema")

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

    @staticmethod
    def _version(row):
        return Version(row[0], row[1], Fingerprint(row[2], row[3]), row[4])

    def append(self, document_id: str, value: Fingerprint, *, expected_revision: int, operation_id: str) -> Version:
        """Append a version or replay an identical committed operation.

        expected_revision=0 creates a new document. An existing operation with
        different arguments fails. No version is replaced; equal content may
        deliberately be a new version under a different operation ID.
        """
        document_id, operation_id = _id(document_id), _id(operation_id)
        value = _fingerprint(value)
        expected_revision = _revision(expected_revision, allow_zero=True)
        with self._transaction() as db:
            row = db.execute(
                "SELECT document,revision,digest,byte_count,operation FROM document_versions WHERE workspace=? AND operation=?",
                (self.workspace, operation_id),
            ).fetchone()
            if row:
                prior = self._version(row)
                if prior.document_id != document_id or prior.fingerprint != value or prior.revision != expected_revision + 1:
                    raise Conflict("Operation conflicts with committed metadata")
                return prior
            head = db.execute(
                "SELECT COALESCE(MAX(revision),0) FROM document_versions WHERE workspace=? AND document=?",
                (self.workspace, document_id),
            ).fetchone()[0]
            if head != expected_revision:
                raise Conflict("Revision does not match")
            result = Version(document_id, head + 1, value, operation_id)
            db.execute(
                "INSERT INTO document_versions VALUES(?,?,?,?,?,?)",
                (self.workspace, document_id, result.revision, value.sha256_hex, value.byte_count, operation_id),
            )
            return result

    def history(self, document_id: str, *, after: int = 0, limit: int = MAX_PAGE) -> tuple[Version, ...]:
        document_id = _id(document_id)
        after = _revision(after, allow_zero=True)
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ValueError("Invalid page limit")
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            rows = db.execute(
                "SELECT document,revision,digest,byte_count,operation FROM document_versions WHERE workspace=? AND document=? AND revision>? ORDER BY revision LIMIT ?",
                (self.workspace, document_id, after, limit),
            ).fetchall()
        return tuple(self._version(row) for row in rows)

    def latest(self, document_id: str) -> Version:
        document_id = _id(document_id)
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            row = db.execute(
                "SELECT document,revision,digest,byte_count,operation FROM document_versions WHERE workspace=? AND document=? ORDER BY revision DESC LIMIT 1",
                (self.workspace, document_id),
            ).fetchone()
        if row is None:
            raise MissingDocument("Document not found")
        return self._version(row)
