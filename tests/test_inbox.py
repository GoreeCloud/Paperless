import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from paperless_core.archive import OriginalStore, ReviewedArchive, ArchiveIntegrityError
from paperless_core.catalog import Catalog, Conflict
from paperless_core.inbox import SmartInbox, Verdict

def uid():
    return str(uuid4())

class InboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.scope = uid()
        self.item = uid()
        self.doc = uid()
        q, a = root/"quarantine", root/"archive"
        q.mkdir(mode=0o700); a.mkdir(mode=0o700)
        self.q = OriginalStore(q, self.scope, max_bytes=32)
        self.a = OriginalStore(a, self.scope, max_bytes=32)
        self.catalog = Catalog(root/"catalog.sqlite", self.scope)
        self.archive = ReviewedArchive(self.a,self.catalog)
        self.path = root/"inbox.sqlite"
        self.inbox = SmartInbox(self.path,self.q,self.archive)

    def submit(self, content=b"synthetic"):
        return self.inbox.submit(self.item,self.doc,io.BytesIO(content),expected_revision=0)

    def clean(self):
        self.submit()
        return self.inbox.scan(self.item,lambda f: Verdict.CLEAN)

    def approved(self):
        self.clean()
        return self.inbox.review(self.item,lambda i: True)

    def test_submit_separate(self):
        item=self.submit()
        self.assertEqual(item.state,"pending")
        self.assertEqual(len(list(self.q.directory.iterdir())),1)
        self.assertEqual(list(self.a.directory.iterdir()),[])
        self.assertEqual(self.catalog.history(self.doc),())

    def test_pending_denied(self):
        self.submit()
        with self.assertRaises(Conflict): self.inbox.promote(self.item)
        with self.assertRaises(Conflict): self.inbox.review(self.item,lambda i: True)

    def test_clean_not_approved(self):
        self.assertEqual(self.clean().state,"clean")
        with self.assertRaises(Conflict): self.inbox.promote(self.item)

    def test_approved_archives(self):
        self.approved()
        version=self.inbox.promote(self.item)
        self.assertEqual(version.revision,1)
        self.assertEqual(self.inbox.get(self.item).state,"archived")
        with self.archive.open_revision(self.doc,1) as f:
            self.assertEqual(f.read(),b"synthetic")

    def test_screen_reject(self):
        self.submit()
        self.assertEqual(self.inbox.scan(self.item,lambda f: Verdict.REJECT).state,"rejected")
        with self.assertRaises(Conflict): self.inbox.promote(self.item)
        self.assertEqual(self.catalog.history(self.doc),())

    def test_review_reject(self):
        self.clean()
        self.assertEqual(self.inbox.review(self.item,lambda i: False).state,"rejected")
        with self.assertRaises(Conflict): self.inbox.promote(self.item)

    def test_unavailable_pending(self):
        self.submit()
        self.assertEqual(self.inbox.scan(self.item,lambda f: Verdict.UNAVAILABLE).state,"pending")
        with self.assertRaises(Conflict): self.inbox.promote(self.item)

    def test_unknown_verdict(self):
        self.submit()
        with self.assertRaises(ValueError): self.inbox.scan(self.item,lambda f: "clean")
        self.assertEqual(self.inbox.get(self.item).state,"pending")

    def test_screen_exception(self):
        self.submit()
        def fail(f): raise OSError("synthetic outage")
        with self.assertRaises(OSError): self.inbox.scan(self.item,fail)
        self.assertEqual(self.inbox.get(self.item).state,"pending")

    def test_review_unknown(self):
        self.clean()
        with self.assertRaises(ValueError): self.inbox.review(self.item,lambda i: 1)
        self.assertEqual(self.inbox.get(self.item).state,"clean")

    def test_scanner_gets_exact_bytes(self):
        self.submit()
        def scan(f):
            self.assertEqual(f.read(),b"synthetic")
            return Verdict.CLEAN
        self.inbox.scan(self.item,scan)

    def test_tampered_quarantine_denied(self):
        item=self.approved()
        p=self.q.directory/item.fingerprint.sha256_hex
        p.chmod(0o600);p.write_bytes(b"changed")
        with self.assertRaises(ArchiveIntegrityError): self.inbox.promote(self.item)
        self.assertEqual(self.catalog.history(self.doc),())

    def test_replay_submit(self):
        first=self.submit()
        self.assertEqual(first,self.submit())
        with self.assertRaises(Conflict): self.submit(b"different")
        self.assertEqual(self.inbox.get(self.item),first)

    def test_replay_promotion(self):
        self.approved()
        self.assertEqual(self.inbox.promote(self.item),self.inbox.promote(self.item))
        self.assertEqual(len(self.catalog.history(self.doc)),1)

    def test_reconcile_after_state_failure(self):
        self.approved()
        with patch.object(self.inbox,"_set",side_effect=OSError("synthetic write failure")):
            with self.assertRaises(OSError): self.inbox.promote(self.item)
        self.assertEqual(self.inbox.get(self.item).state,"approved")
        self.assertEqual(len(self.catalog.history(self.doc)),1)
        self.inbox.promote(self.item)
        self.assertEqual(len(self.catalog.history(self.doc)),1)

    def test_reopen_state(self):
        self.approved()
        other=SmartInbox(self.path,self.q,self.archive)
        self.assertEqual(other.get(self.item).state,"approved")

    def test_same_store_denied(self):
        with self.assertRaises(ValueError): SmartInbox(self.path,self.a,self.archive)

    def test_same_db_denied(self):
        with self.assertRaises(ValueError): SmartInbox(self.catalog.path,self.q,self.archive)

    def test_other_workspace_denied(self):
        other=OriginalStore(self.q.directory.parent,uid(),max_bytes=32)
        with self.assertRaises(ValueError): SmartInbox(self.path,other,self.archive)

    def test_workspace_scope(self):
        self.submit()
        scope=uid()
        q=OriginalStore(self.q.directory.parent,scope,max_bytes=32)
        a=OriginalStore(self.a.directory.parent,scope,max_bytes=32)
        other=SmartInbox(self.path,q,ReviewedArchive(a,Catalog(self.catalog.path,scope)))
        with self.assertRaises(LookupError): other.get(self.item)
        with self.assertRaises(LookupError): other.promote(self.item)
        self.assertEqual(other.page(),())

    def test_bounded_page(self):
        first=self.submit()
        second=self.inbox.submit(uid(),uid(),io.BytesIO(b"second"),expected_revision=0)
        ordered=sorted([first,second],key=lambda i:i.item_id)
        self.assertEqual(self.inbox.page(limit=1),(ordered[0],))
        self.assertEqual(self.inbox.page(after=ordered[0].item_id),(ordered[1],))
        for invalid in (0,101,True):
            with self.assertRaises(ValueError): self.inbox.page(limit=invalid)

    def test_concurrent_promotion(self):
        self.approved()
        with ThreadPoolExecutor(max_workers=4) as pool:
            versions=list(pool.map(lambda _: self.inbox.promote(self.item),range(4)))
        self.assertEqual(len(set(versions)),1)
        self.assertEqual(len(self.catalog.history(self.doc)),1)

    def test_no_scanner_or_reviewer(self):
        self.submit()
        with self.assertRaises(ValueError): self.inbox.scan(self.item,None)
        self.inbox.scan(self.item,lambda f: Verdict.CLEAN)
        with self.assertRaises(ValueError): self.inbox.review(self.item,None)
        with self.assertRaises(Conflict): self.inbox.promote(self.item)
