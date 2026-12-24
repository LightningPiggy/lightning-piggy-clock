import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app/assets"))
import piggy_blocks as blocks  # noqa: E402

PROJECTION = [{"nTx": 2012, "medianFee": 2.53, "blockVSize": 899000.5}]


class BlockTests(unittest.TestCase):
    @patch.object(blocks, "time", Mock(ticks_ms=lambda: 0))
    def test_snapshot_and_stream(self):
        feed = blocks.BlockFeed("clock")
        feed.apply_message(
            {"blocks": [{"height": 999998}, {"height": 999999}], "mempool-blocks": PROJECTION}
        )
        self.assertEqual(feed.height, 999999)
        self.assertEqual(feed.projection, (2012, 899000, 2.5))
        feed.apply_message({"mempool-blocks": []})
        self.assertEqual(feed.projection, (0, 0, 0))
        feed.apply_message({"block": {"height": 1000000}})
        self.assertEqual(feed.height, 1000000)
        self.assertIsNone(feed.projection)
        feed.unavailable()
        self.assertEqual(feed.status, "Last known")
        self.assertEqual(feed.height, 1000000)

    def test_invalid_input(self):
        for raw in (b"", b"-1", b"1234.1", b"10000000", b"error"):
            with self.assertRaises(ValueError):
                blocks.height_from(raw)
        for key, value in (("nTx", -1), ("blockVSize", 1000001), ("medianFee", float("nan"))):
            with self.assertRaises(ValueError):
                blocks.projection_from([{**PROJECTION[0], key: value}])

    def test_tiles_fill_and_never_overlap(self):
        for size in (0, 1, 125000, 500000, 800000, 998000, 1000000):
            for seed in range(10):
                occupied = set()
                for x, y, w, k in blocks.mosaic(seed, size, seed * 25):
                    self.assertIn(k, range(7))
                    for i in range(w):
                        for j in range(w):
                            self.assertIn(x + i, range(14))
                            self.assertIn(y + j, range(14))
                            self.assertNotIn((x + i, y + j), occupied)
                            occupied.add((x + i, y + j))
                self.assertEqual(len(occupied), max(int(size > 0), int(size * 196 / 1000000 + 0.5)))

    def test_fallback_and_reconnect(self):
        feed = blocks.BlockFeed("clock")
        tm = types.SimpleNamespace(wait_for=asyncio.wait_for)
        with (
            patch.dict(sys.modules, {"mpos": types.SimpleNamespace(TaskManager=tm)}),
            patch.object(blocks, "time", Mock(ticks_ms=lambda: 200, ticks_add=lambda a, b: a + b)),
            patch.object(blocks, "tls_context", return_value=object()),
            patch.object(feed, "stream", AsyncMock(side_effect=OSError)),
            patch.object(blocks, "read_api", AsyncMock(side_effect=[b"920000", b"[]", OSError()])),
        ):
            asyncio.run(feed.fetch(0))
            self.assertEqual(feed.status, "Snapshot")
            self.assertEqual(feed.next_poll, 30200)
            self.assertEqual(feed.height, 920000)
            feed.status = "Updating"
            asyncio.run(feed.fetch(0))
            self.assertEqual(feed.status, "Last known")
            self.assertEqual(feed.next_poll, 5200)
            self.assertIsNone(feed.projection)
            feed.apply_message({"block": {"height": 920001}, "mempool-blocks": PROJECTION})
            self.assertEqual(feed.status, "Live")
            self.assertEqual(feed.height, 920001)

    def test_partial_snapshot_retries_and_never_reuses_old_height_tiles(self):
        feed = blocks.BlockFeed("clock")
        tm = types.SimpleNamespace(wait_for=asyncio.wait_for)
        with (
            patch.dict(sys.modules, {"mpos": types.SimpleNamespace(TaskManager=tm)}),
            patch.object(blocks, "time", Mock(ticks_ms=lambda: 0, ticks_add=lambda a, b: a + b)),
            patch.object(blocks, "tls_context", return_value=object()),
            patch.object(feed, "stream", AsyncMock(side_effect=OSError)),
            patch.object(blocks, "read_api", AsyncMock(side_effect=[b"101", OSError(), OSError()])),
        ):
            feed.apply_message({"block": {"height": 100}, "mempool-blocks": PROJECTION})
            feed.stop()
            asyncio.run(feed.fetch(feed.generation))
            self.assertEqual(feed.height, 101)
            self.assertIsNone(feed.projection)
            self.assertEqual(feed.status, "Last known")
            self.assertEqual(feed.next_poll, 5000)
            asyncio.run(feed.fetch(feed.generation))
            self.assertEqual(feed.next_poll, 10000)

    def test_cancelled_fetch_cannot_overwrite_reconnected_feed(self):
        feed = blocks.BlockFeed("clock")

        async def late_response(*args):
            feed.stop()
            feed.apply_message({"block": {"height": 102}, "mempool-blocks": PROJECTION})
            return b"101"

        tm = types.SimpleNamespace(wait_for=asyncio.wait_for)
        with (
            patch.dict(sys.modules, {"mpos": types.SimpleNamespace(TaskManager=tm)}),
            patch.object(blocks, "time", Mock(ticks_ms=lambda: 200)),
            patch.object(blocks, "tls_context", return_value=object()),
            patch.object(feed, "stream", AsyncMock(side_effect=OSError)),
            patch.object(blocks, "read_api", late_response),
        ):
            asyncio.run(feed.fetch(0))
            self.assertEqual(feed.height, 102)
            self.assertEqual(feed.status, "Live")
            self.assertIsNone(feed.next_poll)
