import io
import os
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from paperless_core.archive import OriginalStore, ReviewedArchive, ArchiveIntegrityError
from paperless_core.catalog import Catalog, Conflict
from paperless_core.fingerprint import DocumentTooLarge, fingerprint

def uid():
    return str(uuid4())

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scope = uid()
        self.store = OriginalStore(self.root, self.scope, max_bytes=32)
        self.catalog = Catalog(self.root / "catalog.sqlite", self.scope)
        self.archive = ReviewedArchive(self.store, self.catalog)
        self.doc = uid()

    def append(self, data=b"original", rev=0, op=None):
        return self.archive.append_reviewed(self.doc, io.BytesIO(data),
                    expected_revision=rev, operation_id=op or uid())

    def test_preserve_and_verify(self):
        v = self.append()
        with self.archive.open_revision(self.doc, 1) as f:
            self.assertEqual(f.read(), b"original")
        self.assertEqual(v.fingerprint.byte_count, 8)

    def test_revision_restore(self):
        self.append()
        self.append(b"updated", 1)
        for n, expected in ((1,b"original"),(2,b"updated")):
            with self.archive.open_revision(self.doc,n) as f:
                self.assertEqual(f.read(),expected)

    def test_same_bytes_deduplicated(self):
        a = self.store.put(io.BytesIO(b"x"))
        b = self.store.put(io.BytesIO(b"x"))
        self.assertEqual(a,b)
        self.assertEqual(len(list(self.store.directory.iterdir())),1)

    def test_workspace_separation(self):
        a = self.store.put(io.BytesIO(b"x"))
        other = OriginalStore(self.root,uid(),max_bytes=32)
        with self.assertRaises(FileNotFoundError):
            with other.open_verified(a): pass
        self.assertEqual(other.put(io.BytesIO(b"x")),a)
        self.assertNotEqual(self.store.directory,other.directory)

    def test_limit_and_cleanup(self):
        with self.assertRaises(DocumentTooLarge):
            self.store.put(io.BytesIO(b"x"*33))
        self.assertEqual(list(self.store.directory.iterdir()),[])

    def test_exact_limit(self):
        self.assertEqual(self.store.put(io.BytesIO(b"x"*32)).byte_count,32)

    def test_invalid_stream(self):
        with self.assertRaises(ValueError):
            self.store.put(io.StringIO("text"))
        self.assertEqual(list(self.store.directory.iterdir()),[])

    def test_corrupt_duplicate_not_overwritten(self):
        value = self.store.put(io.BytesIO(b"original"))
        path=self.store.directory/value.sha256_hex
        path.chmod(0o600)
        path.write_bytes(b"corrupt")
        with self.assertRaises(ArchiveIntegrityError):
            self.store.put(io.BytesIO(b"original"))
        self.assertEqual(path.read_bytes(),b"corrupt")

    def test_missing_original(self):
        v=self.append()
        (self.store.directory/v.fingerprint.sha256_hex).unlink()
        with self.assertRaises(FileNotFoundError):
            with self.archive.open_revision(self.doc,1): pass

    def test_replay_after_catalog_failure(self):
        op=uid()
        with patch.object(self.catalog,"append",side_effect=OSError("synthetic failure")):
            with self.assertRaises(OSError): self.append(op=op)
        self.assertEqual(self.catalog.history(self.doc),())
        self.assertEqual(len(list(self.store.directory.iterdir())),1)
        v=self.append(op=op)
        self.assertEqual(self.append(op=op),v)
        self.assertEqual(len(self.catalog.history(self.doc)),1)

    def test_conflict_preserves_previous(self):
        self.append()
        with self.assertRaises(Conflict): self.append(b"other")
        with self.archive.open_revision(self.doc,1) as f:
            self.assertEqual(f.read(),b"original")

    def test_wrong_scope(self):
        with self.assertRaises(ValueError):
            ReviewedArchive(self.store,Catalog(self.root/"catalog.sqlite",uid()))

    def test_missing_revision(self):
        self.append()
        with self.assertRaises(LookupError):
            with self.archive.open_revision(self.doc,2): pass

    def test_private_root_required(self):
        self.root.chmod(0o755)
        try:
            with self.assertRaises(ValueError): OriginalStore(self.root,uid())
        finally:
            self.root.chmod(0o700)

    def test_symlink_not_followed(self):
        value=fingerprint(io.BytesIO(b"x"))
        outside=self.root/"outside"
        outside.write_bytes(b"x")
        (self.store.directory/value.sha256_hex).symlink_to(outside)
        with self.assertRaises(OSError):
            with self.store.open_verified(value): pass
        self.assertEqual(outside.read_bytes(),b"x")

    def test_no_bytes_on_invalid_request(self):
        with self.assertRaises(ValueError): self.append(rev=-1)
        self.assertEqual(list(self.store.directory.iterdir()),[])

    def test_sync_failure_no_catalog_commit(self):
        op=uid()
        with patch("paperless_core.archive._sync_directory",side_effect=OSError("synthetic sync failure")):
            with self.assertRaises(OSError): self.append(op=op)
        self.assertEqual(self.catalog.history(self.doc),())
        self.assertEqual(self.append(op=op).revision,1)

    def test_concurrent_duplicate_publication(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _: self.store.put(io.BytesIO(b"same")),range(8)))
        self.assertEqual(len(set(results)),1)
        self.assertEqual(len(list(self.store.directory.iterdir())),1)

    def test_read_failure_cleanup(self):
        class Broken(io.BytesIO):
            def read(self, size):
                if self.tell(): raise OSError("synthetic read failure")
                return super().read(size)
        with self.assertRaises(OSError): self.store.put(Broken(b"partial"))
        self.assertEqual(list(self.store.directory.iterdir()),[])
