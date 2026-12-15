import io
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from paperless_core.catalog import Catalog, Conflict, MissingDocument
from paperless_core.fingerprint import Fingerprint, fingerprint

def uid():
    return str(uuid4())

def fp(content=b"synthetic"):
    return fingerprint(io.BytesIO(content))

class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "catalog.sqlite"
        self.scope = uid()
        self.doc = uid()
        self.catalog = Catalog(self.path, self.scope)

    def add(self, expected=0, value=None, operation=None):
        return self.catalog.append(self.doc, value or fp(), expected_revision=expected, operation_id=operation or uid())

    def test_create(self):
        v = self.add()
        self.assertEqual(v.revision, 1)
        self.assertEqual(self.catalog.latest(self.doc), v)

    def test_reopen(self):
        v = self.add()
        self.assertEqual(Catalog(self.path, self.scope).latest(self.doc), v)

    def test_append_preserves_previous(self):
        v = self.add()
        v2 = self.add(1, fp(b"updated"))
        self.assertEqual(self.catalog.history(self.doc), (v, v2))

    def test_idempotent_replay(self):
        op = uid()
        v = self.add(operation=op)
        self.add(1)
        self.assertEqual(self.add(operation=op), v)
        self.assertEqual(len(self.catalog.history(self.doc)), 2)

    def test_conflicting_replay(self):
        op = uid()
        self.add(operation=op)
        with self.assertRaises(Conflict): self.add(value=fp(b"different"), operation=op)

    def test_conflicting_document_replay(self):
        op = uid()
        self.add(operation=op)
        with self.assertRaises(Conflict):
            self.catalog.append(uid(), fp(), expected_revision=0, operation_id=op)

    def test_conflicting_expected_revision_replay(self):
        op = uid()
        self.add(operation=op)
        with self.assertRaises(Conflict): self.add(1, operation=op)

    def test_stale_revision(self):
        self.add()
        with self.assertRaises(Conflict): self.add()
        self.assertEqual(len(self.catalog.history(self.doc)), 1)

    def test_workspace_isolation(self):
        v = self.add()
        other = Catalog(self.path, uid())
        self.assertEqual(other.history(self.doc), ())
        with self.assertRaises(MissingDocument): other.latest(self.doc)
        own = other.append(self.doc, fp(b"other"), expected_revision=0, operation_id=v.operation_id)
        self.assertNotEqual(own.fingerprint, v.fingerprint)
        self.assertEqual(self.catalog.latest(self.doc), v)

    def test_pagination(self):
        v1 = self.add()
        v2 = self.add(1)
        v3 = self.add(2)
        self.assertEqual(self.catalog.history(self.doc, limit=2), (v1,v2))
        self.assertEqual(self.catalog.history(self.doc, after=2), (v3,))

    def test_missing(self):
        self.assertEqual(self.catalog.history(self.doc), ())
        with self.assertRaises(MissingDocument): self.catalog.latest(self.doc)

    def test_invalid_inputs(self):
        for bad in ("", "not-uuid", self.doc.upper(), None, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError): self.catalog.latest(bad)
        for rev in (-1, True, 1.5, 2**63):
            with self.subTest(rev=rev), self.assertRaises(ValueError): self.add(rev)
        for limit in (0,101,True):
            with self.assertRaises(ValueError): self.catalog.history(self.doc,limit=limit)
        with self.assertRaises(ValueError): self.add(value=Fingerprint("a"*64,2**63))

    def test_unknown_schema(self):
        with sqlite3.connect(self.path) as db: db.execute("PRAGMA user_version=9")
        with self.assertRaises(ValueError): Catalog(self.path,self.scope)

    def test_concurrent_append(self):
        self.add()
        def attempt(_):
            try:
                return self.add(1)
            except Conflict:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(attempt, range(4)))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(len(self.catalog.history(self.doc)),2)

    def test_absolute_path_required(self):
        with self.assertRaises(ValueError): Catalog(Path("relative.sqlite"),self.scope)

    def test_equal_content_new_version(self):
        v1=self.add()
        v2=self.add(1)
        self.assertEqual(v1.fingerprint,v2.fingerprint)
        self.assertEqual(v2.revision,2)

    def test_refuses_unrelated_database(self):
        path = self.path.parent / "unrelated.sqlite"
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE unrelated (value TEXT)")
        with self.assertRaises(ValueError): Catalog(path, self.scope)
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [("unrelated",)])
