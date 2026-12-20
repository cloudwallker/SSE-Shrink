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
        self.assertEqual(
            self.inspect(data),
            {
                "bytes": len(data),
                "prefix_bytes": 5,
                "events": 2,
                "largest_event_bytes": 17,
                "largest_event_line": 2,
                "incomplete_tail_line": 4,
            },
        )

    def test_nearest_rank_frame_sizes_exclude_prefix_and_include_tail(self):
        data = b"\xef\xbb\xbf\n" + b"a\n\n" * 18 + b"data: payload\n\n" + b"tail"
        stats = self.inspect(data, "--distribution", "--over-bytes", "3")
        self.assertEqual(stats["event_size_bytes"], {"p50": 3, "p90": 3, "p95": 4, "p99": 15})
        self.assertEqual(stats["oversized_events"], 2)
        empty = self.inspect(b"\n", "--distribution")
        self.assertTrue(all(value is None for value in empty["event_size_bytes"].values()))

    def test_empty_and_complete_streams(self):
        self.assertIsNone(self.inspect(b"\n")["largest_event_line"])
        self.assertIsNone(self.inspect(b"data: x\n\n")["incomplete_tail_line"])

    def test_largest_events_have_exact_offsets_and_stable_tie_order(self):
        prefix = b"\xef\xbb\xbf\n"
        frames = [b"a\n\n", b"data: payload\r\n\r\n", b"b\n\n", b"data: tail"]
        data = prefix + b"".join(frames)
        locations = self.inspect(data, "--largest", "9")["largest_events"]
        self.assertEqual([row["index"] for row in locations], [1, 3, 0, 2])
        self.assertEqual([row["line"] for row in locations], [4, 8, 2, 6])
        self.assertFalse(locations[1]["complete"])
        for row in locations:
            start = row["offset"]
            self.assertEqual(data[start : start + row["bytes"]], frames[row["index"]])
        self.assertEqual(self.inspect(data, "--largest", "2")["largest_events"], locations[:2])
        self.assertEqual(self.inspect(b"\n", "--largest", "1")["largest_events"], [])
        self.assertEqual(self.inspect(data, "--largest", "0", code=2)["category"], "input")

    def test_byte_threshold_counts_tail_and_keeps_largest_independent(self):
        data = b"abc\n\nlong\n\ntail incomplete"
        result = self.inspect(data, "--over-bytes", "5", "--largest", "1")
        self.assertEqual(result["oversized_events"], 2)
        self.assertEqual(result["over_bytes"], 5)
        self.assertEqual(result["largest_events"][0]["index"], 2)
        self.assertFalse(result["largest_events"][0]["complete"])
        self.assertEqual(self.inspect(data, "--over-bytes", "0", code=2)["category"], "input")

    def test_limits(self):
        for flag, value in (
            ("--max-events", "1"),
            ("--max-bytes", "2"),
            ("--max-bytes", str(sys.maxsize + 1)),
        ):
            result = self.inspect(b"a\n\nb", flag, value, code=2)
            self.assertEqual(result["category"], "input")
