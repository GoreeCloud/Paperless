import hashlib
import io
import unittest
from paperless_core.fingerprint import CHUNK_SIZE, DocumentTooLarge, Fingerprint, fingerprint, verify

class LimitedReader(io.BytesIO):
    def read(self, n=-1):
        if not 0 < n <= CHUNK_SIZE:
            raise AssertionError("unbounded read")
        return super().read(n)

class FingerprintTests(unittest.TestCase):
    def test_known_vector(self):
        self.assertEqual(fingerprint(io.BytesIO(b"abc")), Fingerprint("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", 3))

    def test_empty(self):
        self.assertEqual(fingerprint(io.BytesIO(), max_bytes=0), Fingerprint(hashlib.sha256(b"").hexdigest(), 0))

    def test_large_and_bounded(self):
        content = b"x" * (CHUNK_SIZE * 3 + 7)
        self.assertEqual(fingerprint(LimitedReader(content)), Fingerprint(hashlib.sha256(content).hexdigest(), len(content)))

    def test_exact_limit(self):
        self.assertEqual(fingerprint(io.BytesIO(b"123"), max_bytes=3).byte_count, 3)

    def test_exceeds_limit(self):
        with self.assertRaises(DocumentTooLarge):
            fingerprint(io.BytesIO(b"1234"), max_bytes=3)

    def test_zero_limit_rejects_nonempty(self):
        with self.assertRaises(DocumentTooLarge):
            fingerprint(io.BytesIO(b"a"), max_bytes=0)

    def test_verify_original(self):
        expected = fingerprint(io.BytesIO(b"synthetic record"))
        self.assertTrue(verify(io.BytesIO(b"synthetic record"), expected))

    def test_verify_modified(self):
        expected = fingerprint(io.BytesIO(b"synthetic record"))
        self.assertFalse(verify(io.BytesIO(b"synthetic Record"), expected))

    def test_verify_bad_size(self):
        expected = fingerprint(io.BytesIO(b"abc"))
        self.assertFalse(verify(io.BytesIO(b"abc"), Fingerprint(expected.sha256_hex, 4)))

    def test_invalid_limits(self):
        for limit in (-1, True, 1.5, None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                fingerprint(io.BytesIO(b"x"), max_bytes=limit)

    def test_text_rejected(self):
        with self.assertRaises(TypeError):
            fingerprint(io.StringIO("text"))

    def test_stream_remains_open(self):
        stream = io.BytesIO(b"abc")
        fingerprint(stream)
        self.assertFalse(stream.closed)

    def test_invalid_fingerprints(self):
        for h,n in (("a"*63,0),("A"*64,0),("z"*64,0),("a"*64,-1),("a"*64,True)):
            with self.subTest(h=h,n=n), self.assertRaises(ValueError):
                Fingerprint(h,n)

    def test_invalid_expected(self):
        with self.assertRaises(TypeError):
            verify(io.BytesIO(b"abc"), None)

    def test_current_position(self):
        stream=io.BytesIO(b"prefixabc")
        stream.seek(6)
        self.assertEqual(fingerprint(stream), fingerprint(io.BytesIO(b"abc")))

if __name__ == "__main__":
    unittest.main()
