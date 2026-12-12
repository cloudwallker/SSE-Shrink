import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from sse_shrink.cli import main


class InspectTests(unittest.TestCase):
    def inspect(self, data, *options, code=0):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "capture.sse"
            capture.write_bytes(data)
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["inspect", str(capture), "--json", *options]), code)
            self.assertEqual(list(capture.parent.iterdir()), [capture])
            self.assertEqual(capture.read_bytes(), data)
            self.assertNotIn("payload", output.getvalue())
            return json.loads(output.getvalue())

    def test_mixed_endings_and_incomplete_tail(self):
        data = b"\xef\xbb\xbf\r\ndata: payload\r\n\r\ndata: x"
        self.assertEqual(self.inspect(data), {
            "bytes": len(data), "prefix_bytes": 5, "events": 2,
            "largest_event_bytes": 17, "largest_event_line": 2, "incomplete_tail_line": 4,
        })

    def test_empty_and_complete_streams(self):
        self.assertIsNone(self.inspect(b"\n")["largest_event_line"])
        self.assertIsNone(self.inspect(b"data: x\n\n")["incomplete_tail_line"])

    def test_limits(self):
        for flag, value in (("--max-events", "1"), ("--max-bytes", "2"),
                            ("--max-bytes", str(sys.maxsize + 1))):
            result = self.inspect(b"a\n\nb", flag, value, code=2)
            self.assertEqual(result["category"], "input")
