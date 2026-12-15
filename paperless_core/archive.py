"""Local POSIX archive primitives for trusted, already-reviewed input only."""
import hashlib
import os
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from paperless_core.catalog import Catalog, _id
from paperless_core.fingerprint import (
    CHUNK_SIZE, DEFAULT_MAX_BYTES, DocumentTooLarge, Fingerprint, verify,
)

class ArchiveIntegrityError(IOError):
    """Stored content is unsafe or fails verification."""

def _private_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Archive directory must be private and owned by the operator")

def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

class OriginalStore:
    """Workspace-specific content-addressed originals on a qualified local filesystem.

    The root and all ancestors must be trusted operator-controlled paths.
    Not safe for an adversary who can write the archive directory. No auth,
    scanning, encryption, remote filesystem qualification or public API.
    """
    def __init__(self, root: Path, workspace: str, *, max_bytes=DEFAULT_MAX_BYTES):
        if not isinstance(root, Path) or not root.is_absolute():
            raise ValueError("Expected absolute archive directory")
        if type(max_bytes) is not int or not 0 <= max_bytes <= DEFAULT_MAX_BYTES:
            raise ValueError("Invalid archive byte limit")
        _private_directory(root)
        self.workspace = _id(workspace)
        self.directory = root / self.workspace
        self.max_bytes = max_bytes
        try:
            self.directory.mkdir(mode=0o700)
        except FileExistsError:
            pass
        _private_directory(self.directory)
        _sync_directory(root)

    @contextmanager
    def open_verified(self, expected: Fingerprint):
        """Verify the opened file, then yield it rewound. Caller must close context."""
        if not isinstance(expected, Fingerprint):
            raise TypeError("Expected a Fingerprint")
        if expected.byte_count > self.max_bytes:
            raise ArchiveIntegrityError("Stored original exceeds configured limit")
        fd = None
        try:
            fd = os.open(self.directory / expected.sha256_hex,
                         os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise ArchiveIntegrityError("Unsafe stored original")
            with os.fdopen(fd, "rb") as stream:
                fd = None
                try:
                    valid = verify(stream, expected, max_bytes=self.max_bytes)
                except DocumentTooLarge as exc:
                    raise ArchiveIntegrityError("Stored original exceeds configured limit") from exc
                if not valid:
                    raise ArchiveIntegrityError("Stored original failed verification")
                stream.seek(0)
                yield stream
        finally:
            if fd is not None:
                os.close(fd)

    def put(self, stream: BinaryIO) -> Fingerprint:
        """Stage bounded bytes, sync, publish without replacement, verify existing duplicates."""
        fd, name = tempfile.mkstemp(prefix=".incoming-", dir=self.directory)
        path = Path(name)
        try:
            digest = hashlib.sha256()
            count = 0
            with os.fdopen(fd, "wb") as target:
                while True:
                    request = min(CHUNK_SIZE, self.max_bytes - count + 1)
                    data = stream.read(request)
                    if not isinstance(data, bytes) or len(data) > request:
                        raise ValueError("Expected bounded binary input")
                    if not data:
                        break
                    count += len(data)
                    if count > self.max_bytes:
                        raise DocumentTooLarge("Document exceeds configured byte limit")
                    digest.update(data)
                    target.write(data)
                target.flush()
                os.fchmod(target.fileno(), 0o400)
                os.fsync(target.fileno())
            result = Fingerprint(digest.hexdigest(), count)
            try:
                os.link(path, self.directory / result.sha256_hex, follow_symlinks=False)
            except FileExistsError:
                with self.open_verified(result):
                    pass
            _sync_directory(self.directory)
            return result
        finally:
            path.unlink(missing_ok=True)

class ReviewedArchive:
    """Internal coordinator, not an intake or authorization endpoint.

    Caller must already authorize document, workspace, input, and approve
    required scanning/review. Publish bytes before catalog commit; failures may
    leave unreferenced originals, never remove them automatically. Replay the
    same operation to reconcile. A full orphan inventory/GC is not provided.
    """
    def __init__(self, store: OriginalStore, catalog: Catalog):
        if store.workspace != catalog.workspace:
            raise ValueError("Mismatched archive scope")
        self.store = store
        self.catalog = catalog

    def append_reviewed(self, document_id, stream, *, expected_revision, operation_id):
        _id(document_id)
        _id(operation_id)
        if type(expected_revision) is not int or not 0 <= expected_revision < 2**63 - 1:
            raise ValueError("Invalid revision")
        value = self.store.put(stream)
        return self.catalog.append(document_id, value, expected_revision=expected_revision,
                                   operation_id=operation_id)

    @contextmanager
    def open_revision(self, document_id, revision):
        if type(revision) is not int or not 1 <= revision < 2**63 - 1:
            raise ValueError("Invalid revision")
        rows = self.catalog.history(document_id, after=revision - 1, limit=1)
        if not rows or rows[0].revision != revision:
            raise LookupError("Document revision not found")
        with self.store.open_verified(rows[0].fingerprint) as stream:
            yield stream
