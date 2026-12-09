import hashlib
import unittest

from sse_shrink.bundle import build_report
from sse_shrink.framing import frame_stream
from sse_shrink.minimizer import ShrinkResult


class ReportHashes(unittest.TestCase):
    def test_hashes_preserve_the_exact_bytes_including_line_endings(self):
        original = b"data: one\r\n\r\ndata: two\n\n"
        reduced = b"data: two\n\n"
        result = ShrinkResult(reduced, (1,), 2, 0, "completed", True, True)
        report = build_report(original, frame_stream(original), result, synthetic_demo=True)
        self.assertEqual(report["original_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(report["reduced_sha256"], hashlib.sha256(reduced).hexdigest())
        self.assertNotEqual(report["original_sha256"], report["reduced_sha256"])
