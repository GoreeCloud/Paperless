"""Independent document fingerprint primitive; no upstream source used."""
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from typing import BinaryIO

CHUNK_SIZE = 65536
DEFAULT_MAX_BYTES = 1024 * 1024 * 1024

class DocumentTooLarge(ValueError):
    """The configured document limit was exceeded."""

@dataclass(frozen=True)
class Fingerprint:
    sha256_hex: str
    byte_count: int

    def __post_init__(self):
        if not isinstance(self.sha256_hex, str) or len(self.sha256_hex) != 64 or any(c not in "0123456789abcdef" for c in self.sha256_hex):
            raise ValueError("Expected a lowercase SHA-256 digest")
        if type(self.byte_count) is not int or self.byte_count < 0:
            raise ValueError("Expected a nonnegative byte count")

def fingerprint(stream: BinaryIO, *, max_bytes: int = DEFAULT_MAX_BYTES) -> Fingerprint:
    """Hash bytes from current stream position to EOF, subject to a hard limit.

    Does not close the stream, write data, seek, or identify a document owner.
    A digest is integrity evidence, not an authenticity or authorization proof.
    """
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("max_bytes must be a nonnegative integer")
    digest = sha256()
    count = 0
    while True:
        request = min(CHUNK_SIZE, max_bytes - count + 1)
        data = stream.read(request)
        if not isinstance(data, bytes):
            raise TypeError("Expected a blocking binary stream")
        if len(data) > request:
            raise ValueError("Stream exceeded requested read size")
        if not data:
            return Fingerprint(digest.hexdigest(), count)
        count += len(data)
        if count > max_bytes:
            raise DocumentTooLarge("Document exceeds configured byte limit")
        digest.update(data)

def verify(stream: BinaryIO, expected: Fingerprint, *, max_bytes: int = DEFAULT_MAX_BYTES) -> bool:
    """Verify content against a separately trusted fingerprint."""
    if not isinstance(expected, Fingerprint):
        raise TypeError("expected must be a Fingerprint")
    actual = fingerprint(stream, max_bytes=max_bytes)
    return compare_digest(actual.sha256_hex, expected.sha256_hex) and actual.byte_count == expected.byte_count
