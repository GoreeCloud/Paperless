"""Read-only reconciliation for a quiescent, trusted local archive."""
from contextlib import closing
from dataclasses import dataclass
import os
import sqlite3

from paperless_core.archive import ReviewedArchive, ArchiveIntegrityError
from paperless_core.fingerprint import Fingerprint

@dataclass(frozen=True)
class Inventory:
    checked: int
    missing: tuple[str, ...]
    invalid: tuple[str, ...]
    unreferenced: tuple[str, ...]
    staging: tuple[str, ...]
    unexpected: tuple[str, ...]

def inspect_archive(archive: ReviewedArchive, *, max_entries=1000, max_bytes=64*1024*1024):
    """Inspect a stopped/quiescent workspace; never delete or repair.

    Limits are strict: exceeding one aborts the inventory, not a partial
    clean report. Caller must authorize the whole workspace and prevent
    concurrent writes. Does not inspect quarantine or other workspaces.
    """
    if type(max_entries) is not int or not 1 <= max_entries <= 10000:
        raise ValueError("Invalid inventory limit")
    if type(max_bytes) is not int or not 0 <= max_bytes <= 1024**3:
        raise ValueError("Invalid inventory byte limit")
    with closing(sqlite3.connect(archive.catalog.path, timeout=5)) as db:
        rows = db.execute(
            "SELECT DISTINCT digest,byte_count FROM document_versions WHERE workspace=? LIMIT ?",
            (archive.catalog.workspace,max_entries+1)
        ).fetchall()
    if len(rows)>max_entries:
        raise ValueError("Catalog inventory limit exceeded")
    expected={}
    for digest,size in rows:
        fp=Fingerprint(digest,size)
        if digest in expected and expected[digest]!=fp:
            raise ValueError("Conflicting catalog fingerprints")
        expected[digest]=fp
    names=set()
    with os.scandir(archive.store.directory) as entries:
        for entry in entries:
            names.add(entry.name)
            if len(names)>max_entries:
                raise ValueError("File inventory limit exceeded")
    missing=[]; invalid=[]; checked=0; remaining=max_bytes
    for digest,fp in sorted(expected.items()):
        if digest not in names:
            missing.append(digest)
            continue
        if fp.byte_count>remaining:
            raise ValueError("Inventory byte limit exceeded")
        # Bound actual bytes read as well as declared bytes.
        path=archive.store.directory/digest
        try:
            if path.lstat().st_size!=fp.byte_count:
                invalid.append(digest)
                continue
            with archive.store.open_verified(fp):
                pass
        except FileNotFoundError:
            missing.append(digest)
        except (ArchiveIntegrityError,OSError):
            invalid.append(digest)
        else:
            checked+=1
        remaining-=fp.byte_count
    orphan=[]; staging=[]; unexpected=[]
    for name in sorted(names-set(expected)):
        if name.startswith(".incoming-"):
            staging.append(name)
        elif len(name)==64 and all(c in "0123456789abcdef" for c in name):
            orphan.append(name)
        else:
            unexpected.append(name)
    return Inventory(checked,tuple(missing),tuple(invalid),tuple(orphan),tuple(staging),tuple(unexpected))
