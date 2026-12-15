"""Portable single-revision capsule, no executable or compressed payloads."""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat
import tempfile

from paperless_core.archive import ReviewedArchive, _private_directory, _sync_directory
from paperless_core.catalog import _id, _revision
from paperless_core.fingerprint import Fingerprint, CHUNK_SIZE, DEFAULT_MAX_BYTES, verify

MAGIC=b"GCPPL-CAPSULE-1\n"
MAX_HEADER=4096

@dataclass(frozen=True)
class Manifest:
    document_id: str
    revision: int
    fingerprint: Fingerprint

def _header(manifest):
    return json.dumps({
        "document_id":manifest.document_id,
        "revision":manifest.revision,
        "sha256":manifest.fingerprint.sha256_hex,
        "byte_count":manifest.fingerprint.byte_count
    },sort_keys=True,separators=(",",":")).encode("ascii")

def _parse(raw):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!={"document_id","revision","sha256","byte_count"}:
        raise ValueError("Invalid capsule manifest")
    m=Manifest(_id(obj["document_id"]),_revision(obj["revision"]),
               Fingerprint(obj["sha256"],obj["byte_count"]))
    if _header(m)!=raw:
        raise ValueError("Noncanonical capsule manifest")
    return m

@contextmanager
def open_capsule(path: Path, *, expected: Manifest, max_bytes=DEFAULT_MAX_BYTES):
    """Verify against separately trusted manifest before yielding payload.

    Caller must protect the local file and ancestors from concurrent changes.
    A capsule is plaintext; digest checks are not authenticity or encryption.
    No extraction paths, execution, automatic archive import or authorization.
    """
    if not isinstance(path,Path) or not path.is_absolute():
        raise ValueError("Expected absolute capsule path")
    if not isinstance(expected,Manifest):
        raise ValueError("Trusted manifest required")
    if type(max_bytes) is not int or not 0<=max_bytes<=DEFAULT_MAX_BYTES:
        raise ValueError("Invalid capsule limit")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Expected regular capsule")
        if stream.read(len(MAGIC))!=MAGIC:
            raise ValueError("Invalid capsule format")
        size=int.from_bytes(stream.read(4),"big")
        if not 1<=size<=MAX_HEADER:
            raise ValueError("Invalid header size")
        raw=stream.read(size)
        if len(raw)!=size:
            raise ValueError("Truncated capsule header")
        manifest=_parse(raw)
        if manifest!=expected or manifest.fingerprint.byte_count>max_bytes:
            raise ValueError("Unexpected capsule manifest or size")
        offset=stream.tell()
        if os.fstat(stream.fileno()).st_size!=offset+manifest.fingerprint.byte_count:
            raise ValueError("Unexpected capsule length")
        if not verify(stream,manifest.fingerprint,max_bytes=max_bytes):
            raise ValueError("Capsule content failed verification")
        stream.seek(offset)
        yield stream

def export_revision(archive: ReviewedArchive, document_id, revision, destination: Path):
    """Publish a single revision to a private directory without overwriting.

    Caller authorizes the exact revision and plaintext export destination.
    Returns the manifest to retain separately in a trusted record.
    """
    _id(document_id); _revision(revision)
    if not isinstance(destination,Path) or not destination.is_absolute():
        raise ValueError("Expected absolute destination")
    _private_directory(destination.parent)
    # Export must not publish into the archive content namespace.
    if archive.store.directory.resolve() in destination.parent.resolve().parents or destination.parent.resolve()==archive.store.directory.resolve():
        raise ValueError("Cannot export inside original storage")
    rows=archive.catalog.history(document_id,after=revision-1,limit=1)
    if not rows or rows[0].revision!=revision:
        raise LookupError("Document revision not found")
    manifest=Manifest(document_id,revision,rows[0].fingerprint)
    raw=_header(manifest)
    fd,name=tempfile.mkstemp(prefix=".capsule-",dir=destination.parent)
    temp=Path(name)
    try:
        with os.fdopen(fd,"wb") as out:
            out.write(MAGIC);out.write(len(raw).to_bytes(4,"big"));out.write(raw)
            with archive.open_revision(document_id,revision) as source:
                while chunk:=source.read(CHUNK_SIZE):
                    out.write(chunk)
            out.flush();os.fsync(out.fileno())
        with open_capsule(temp,expected=manifest,max_bytes=archive.store.max_bytes):
            pass
        os.link(temp,destination,follow_symlinks=False)
        _sync_directory(destination.parent)
        return manifest
    finally:
        temp.unlink(missing_ok=True)
