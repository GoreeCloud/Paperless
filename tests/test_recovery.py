import io
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from paperless_core.archive import OriginalStore, ReviewedArchive
from paperless_core.catalog import Catalog
from paperless_core.capsule import export_revision, open_capsule, Manifest
from paperless_core.reconcile import inspect_archive

def uid(): return str(uuid4())

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.scope=uid();self.doc=uid()
        self.store=OriginalStore(self.root,self.scope,max_bytes=32)
        self.catalog=Catalog(self.root/"catalog.sqlite",self.scope)
        self.archive=ReviewedArchive(self.store,self.catalog)
        self.path=self.root/"revision.capsule"
        self.v=self.archive.append_reviewed(self.doc,io.BytesIO(b"first"),expected_revision=0,operation_id=uid())

    def export(self): return export_revision(self.archive,self.doc,1,self.path)

    def test_clean_inventory(self):
        result=inspect_archive(self.archive)
        self.assertEqual(result.checked,1)
        self.assertFalse(result.missing or result.invalid or result.unreferenced or result.staging or result.unexpected)

    def test_missing(self):
        (self.store.directory/self.v.fingerprint.sha256_hex).unlink()
        self.assertEqual(inspect_archive(self.archive).missing,(self.v.fingerprint.sha256_hex,))

    def test_corrupt(self):
        p=self.store.directory/self.v.fingerprint.sha256_hex
        p.chmod(0o600);p.write_bytes(b"wrong")
        self.assertEqual(inspect_archive(self.archive).invalid,(p.name,))
        self.assertEqual(p.read_bytes(),b"wrong")

    def test_orphan_staging_unexpected(self):
        orphan=self.store.put(io.BytesIO(b"orphan"))
        (self.store.directory/".incoming-abandoned").touch()
        (self.store.directory/"other").touch()
        r=inspect_archive(self.archive)
        self.assertEqual(r.unreferenced,(orphan.sha256_hex,))
        self.assertEqual(r.staging,(".incoming-abandoned",))
        self.assertEqual(r.unexpected,("other",))
        self.assertEqual(len(list(self.store.directory.iterdir())),4)

    def test_inventory_limits(self):
        self.store.put(io.BytesIO(b"other"))
        with self.assertRaises(ValueError): inspect_archive(self.archive,max_entries=1)
        with self.assertRaises(ValueError): inspect_archive(self.archive,max_bytes=4)

    def test_catalog_limit(self):
        self.archive.append_reviewed(self.doc,io.BytesIO(b"second"),expected_revision=1,operation_id=uid())
        with self.assertRaises(ValueError): inspect_archive(self.archive,max_entries=1)

    def test_workspace_isolation(self):
        scope=uid(); other=OriginalStore(self.root,scope,max_bytes=32)
        cat=Catalog(self.catalog.path,scope)
        self.assertEqual(inspect_archive(ReviewedArchive(other,cat)).checked,0)

    def test_capsule_roundtrip(self):
        m=self.export()
        self.assertEqual(m,Manifest(self.doc,1,self.v.fingerprint))
        with open_capsule(self.path,expected=m) as stream:
            self.assertEqual(stream.read(),b"first")

    def test_old_revision_export(self):
        self.archive.append_reviewed(self.doc,io.BytesIO(b"second"),expected_revision=1,operation_id=uid())
        m=self.export()
        with open_capsule(self.path,expected=m) as stream: self.assertEqual(stream.read(),b"first")

    def test_no_overwrite(self):
        self.path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError): self.export()
        self.assertEqual(self.path.read_bytes(),b"keep")
        self.assertFalse(list(self.root.glob(".capsule-*")))

    def test_payload_corruption(self):
        m=self.export();data=self.path.read_bytes()
        self.path.write_bytes(data[:-1]+b"x")
        with self.assertRaises(ValueError):
            with open_capsule(self.path,expected=m): pass

    def test_trailing_or_truncated(self):
        m=self.export();data=self.path.read_bytes()
        for bad in (data+b"x",data[:-1]):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                with open_capsule(self.path,expected=m): pass

    def test_wrong_manifest(self):
        m=self.export()
        with self.assertRaises(ValueError):
            with open_capsule(self.path,expected=Manifest(uid(),1,m.fingerprint)): pass

    def test_missing_revision(self):
        with self.assertRaises(LookupError): export_revision(self.archive,self.doc,2,self.path)
        self.assertFalse(self.path.exists())

    def test_size_limit(self):
        m=self.export()
        with self.assertRaises(ValueError):
            with open_capsule(self.path,expected=m,max_bytes=4): pass

    def test_no_export_inside_storage(self):
        with self.assertRaises(ValueError):
            export_revision(self.archive,self.doc,1,self.store.directory/"other")

    def test_capsule_rejects_symlink(self):
        m=self.export();link=self.root/"link";link.symlink_to(self.path)
        with self.assertRaises(OSError):
            with open_capsule(link,expected=m): pass

    def test_invalid_header(self):
        m=self.export();self.path.write_bytes(b"GCPPL-CAPSULE-1\n"+(999999).to_bytes(4,"big"))
        with self.assertRaises(ValueError):
            with open_capsule(self.path,expected=m): pass
