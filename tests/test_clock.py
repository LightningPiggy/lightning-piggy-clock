import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app/assets"))
sys.modules["lvgl"] = Mock()
mpos = Mock()
mpos.Activity = type(
    "Activity",
    (),
    {
        "setContentView": lambda *a: None,
        "finish": lambda *a: None,
        "onPause": lambda *a: None,
        "onResume": lambda *a: None,
    },
)
sys.modules["mpos"] = mpos
import piggy_clock as pc  # noqa: E402 - install MicroPythonOS stubs before importing

pc.lv.SYMBOL = types.SimpleNamespace(HOME="H", SETTINGS="S", BELL="B", EYE_OPEN="A", EYE_CLOSE="Z")
pc.time = Mock()
pc.time.ticks_add.side_effect = lambda a, b: (a + b) % 2**30
pc.time.ticks_diff.side_effect = lambda a, b: ((a - b + 2**29) % 2**30) - 2**29
pc.os = Mock()
pc.os.stat.return_value = (0, 0, 0, 0, 0, 0, 1)


class Prefs(dict):
    get_int = get_string = dict.get

    def edit(self):
        return self

    def commit(self):
        return True

    def put_int(self, k, v):
        self[k] = v
        return self

    put_string = put_int


class ClockTest(unittest.TestCase):
    @patch("piggy_blocks.time", pc.time)
    def test_blockclock_both_modes_and_alarm(self):
        self.c.feed.poll = Mock()
        self.c.onResume(None)
        self.c.feed.poll.assert_not_called()
        self.c.toggle_mode(None)
        self.assertTrue(self.prefs["blocks"])
        self.assertEqual(len(self.c.shortcuts), 4)
        self.c.feed.apply_message(
            {
                "blocks": [{"height": 999999}],
                "mempool-blocks": [{"nTx": 1200, "blockVSize": 996000, "medianFee": 1.2}],
            }
        )
        self.c.tick(None)
        self.c.block_face.next.set_text.assert_called_with("Next #1000000")
        for _ in range(36):
            self.c.animate(None)
        self.assertTrue(self.c.block_face.layout)
        self.c.cfg.update(enabled=1, volume=0)
        self.c.tick(None)
        self.assertIsNotNone(self.c.ring_at)
        self.assertIsNone(self.c.motion)
        self.c.snooze_alarm(None)
        self.c.tick(None)
        self.assertIsNotNone(self.c.motion)
        self.c.alarm_button(None)
        self.assertIsNone(self.c.snooze)
        self.c.feed.task = task = Mock()
        self.c.toggle_mode(None)
        task.cancel.assert_called_once()
        self.assertFalse(self.prefs["blocks"])
        self.assertIsNone(self.c.motion)
        self.c.onPause(None)

    def test_live_indicator_and_shared_caption_baseline(self):
        cfg = dict(self.c.cfg, colour=2, dim=0)
        feed = types.SimpleNamespace(height=999999, projection=(125, 950000, 2), status="Live")
        for circular in (False, True):
            with patch.object(pc, "label", side_effect=lambda *a: Mock()) as labels:
                face = pc.BlockFace(Mock(), circular)
            title, status, upcoming = [call.args for call in labels.call_args_list[2:5]]
            self.assertEqual(title[4], 18)
            for caption in (status, upcoming):
                self.assertEqual((caption[2], caption[4]), (title[2], title[4]))
            # The centre of the pink indicator tracks the visible capitals.
            face.dot.set_pos.assert_any_call(face.status_x, title[2] + 7)
            face.dot.set_size.assert_any_call(9, 9)
            face.dot = Mock()  # LVGL stubs otherwise reuse one object for all boxes.
            feed.status = "Live"
            face.update(feed, None, cfg)
            face.next.align.assert_called_with(
                pc.lv.ALIGN.TOP_RIGHT, -294 if circular else -342, title[2]
            )
            face.state.set_pos.assert_called_with(face.status_x + 17, title[2])
            self.assertTrue(face.live)
            self.assertEqual(face.dot_colour, 0xFF388A)
            with patch.object(pc, "paint") as paint:
                for _ in range(32):
                    face.animate()
                colours = [c.args[1] for c in paint.call_args_list if c.args[0] is face.dot]
                self.assertEqual(len(colours), 32)
                self.assertEqual(max(colours), 0xFF388A)
                self.assertEqual(min(colours), pc.shade(0xFF388A, 68))
            face.update(feed, None, dict(cfg, dim=1))
            self.assertEqual(face.dot_colour, pc.shade(0xFF388A, 35))
            for status in ("Snapshot", "Last known", "Updating", "Offline", "Connecting"):
                feed.status = status
                face.update(feed, None, cfg)
                self.assertFalse(face.live)
                face.dot.add_flag.assert_called_with(pc.lv.obj.FLAG.HIDDEN)
                before = face.pulse
                face.animate()
                self.assertEqual(face.pulse, before)

    def test_block_height_has_equal_padding(self):
        for circular in (False, True):
            with patch.object(pc, "label", side_effect=lambda *a: Mock()) as labels:
                face = pc.BlockFace(Mock(), circular)
            title, _, _, detail = [call.args for call in labels.call_args_list[2:6]]
            face.symbols = [Mock() for _ in range(7)]
            for height in (981462, 1000000):
                face.draw_height(height, 0xFF388A, False)
                for symbol in face.symbols[: len(str(height))]:
                    y = symbol.set_pos.call_args.args[1]
                    # Four transparent rows at each end of the digit bitmap.
                    above = y + 4 - (title[2] + 18)
                    below = detail[2] + 2 - (y + (135 if circular else 145) - 4)
                    self.assertEqual(above, below)
                    self.assertEqual(above, 49 if circular else 28)

    def test_blockclock_quick_return(self):
        def start(coro):
            coro.close()
            return Mock()

        with (
            patch("piggy_blocks.time", pc.time),
            patch.object(mpos.TaskManager, "create_task", side_effect=start),
        ):
            self.c.onResume(None)
            self.c.toggle_mode(None)
            feed = self.c.feed
            feed.apply_message(
                {
                    "blocks": [{"height": 999999}],
                    "mempool-blocks": [{"nTx": 1200, "blockVSize": 996000, "medianFee": 1.2}],
                }
            )
            self.c.tick(None)
            face = self.c.block_face
            layout = face.layout
            self.c.toggle_mode(None)
            self.assertIsNone(feed.task)
            pc.time.ticks_ms.return_value = 1000
            self.c.toggle_mode(None)
            self.assertEqual(feed.status, "Updating")
            self.assertIs(face.layout, layout)
            self.assertEqual(feed.projection, (1200, 996000, 1.2))
            self.c.toggle_mode(None)
            pc.time.ticks_ms.return_value = 31000
            self.c.toggle_mode(None)
            self.assertIsNone(feed.projection)
            self.assertFalse(face.layout)
            face.detail.set_text.assert_called_with("Updating next block")
            feed.apply_message({"block": {"height": 1000000}})
            self.c.tick(None)
            face.detail.set_text.assert_called_with("Updating next block")
            feed.unavailable()
            self.c.tick(None)
            face.detail.set_text.assert_called_with("No estimate yet. Retrying")
            self.c.onPause(None)

    def test_blockclock_offline_and_unsynced(self):
        mpos.TimeZone.time_is_set.return_value = False
        self.c.feed.poll = Mock()
        self.c.toggle_mode(None)
        self.c.feed.poll.assert_not_called()
        self.c.block_face.date.set_text.assert_called_with("Syncing time")
        self.c.toggle_mode(None)
        self.assertEqual(self.c.display.last, [10] * 6)

    def setUp(self):
        mpos.reset_mock()
        display = pc.lv.display_get_default.return_value
        display.get_horizontal_resolution.return_value = 800
        display.get_vertical_resolution.return_value = 480
        pc.lv.label.side_effect = lambda *args: Mock()
        self.prefs = Prefs()
        mpos.SharedPreferences.return_value = self.prefs
        mpos.TimeZone.time_is_set.return_value = True
        mpos.time.localtime.return_value = (2026, 12, 24, 7, 0, 0, 3, 358)
        pc.time.ticks_ms.return_value = 0
        self.c = pc.PiggyClock()
        self.c.onCreate()

    def test_landscape_scaling(self):
        screen = Mock()
        self.assertEqual(pc.clock_canvas(screen, 800, 480), (screen, False))
        for w, h, x, y, scale in (
            (1024, 600, 12, 0, 320),
            (1280, 720, 40, 0, 384),
            (1280, 800, 1, 17, 409),
            (1920, 1080, 60, 0, 576),
        ):
            with self.subTest(w=w, h=h), patch.object(pc, "box") as box:
                canvas, circular = pc.clock_canvas(screen, w, h)
                self.assertFalse(circular)
                box.assert_called_once_with(screen, x, y, 800, 480, pc.BG)
                canvas.set_style_transform_scale.assert_called_once_with(scale, 0)
                canvas.set_style_transform_pivot_x.assert_called_once_with(0, 0)
                canvas.set_style_transform_pivot_y.assert_called_once_with(0, 0)

    def test_round_layout(self):
        for size in (720, 800):
            with self.subTest(size=size):
                display = pc.lv.display_get_default.return_value
                display.get_horizontal_resolution.return_value = size
                display.get_vertical_resolution.return_value = size
                self.prefs.clear()
                c = pc.PiggyClock()
                c.onCreate()
                self.assertTrue(c.circular)
                c.feed.poll = Mock()
                c.toggle_mode(None)
                self.assertEqual(c.block_face.cell, 17)
                c.feed.height = 1000000
                c.tick(None)
                self.assertEqual(c.block_face.style[2], 54)
                c.open_settings(None)
                c.step("minute", 1)
                c.flip("twelve")
                c.save(None)
                self.assertTrue(c.cfg["twelve"])
                self.assertEqual(c.cfg["minute"], 1)
                c.start_ring(0)
                c.snooze_alarm(None)
                self.assertIsNotNone(c.snooze)
                c.dismiss(None)
                self.assertIsNone(c.snooze)
                c.onPause(None)

    def test_wifi_zone(self):
        rules = Mock()
        rules.tzoffset.return_value = (3600, False, 0, 100000)
        pc.time.time.return_value = 123
        pc.time.gmtime.return_value = (2026, 12, 24, 8, 0, 0, 3, 358)
        with (
            patch.dict(sys.modules, {"localPTZtime": rules}),
            patch.object(pc, "wifi_id", return_value="link") as wifi,
        ):
            self.c.open_settings(None)
            for _ in range(3):
                self.c.next_zone(None)
            self.c.save(None)
            self.assertEqual(self.prefs["zone_wifi"], "link")
            self.assertEqual(self.c.display.last, [0, 8, 0, 0, 0, 0])
            pc.time.gmtime.assert_called_with(3723)
            wifi.return_value = None
            self.assertEqual(self.c.local_now(16000)[3], 8)
            wifi.return_value = "other"
            self.assertEqual(self.c.local_now(32000)[3], 7)
            wifi.return_value = "link"
            self.assertEqual(self.c.local_now(48000)[3], 8)
            self.c.open_settings(None)
            self.c.next_zone(None)
            self.c.next_zone(None)
            self.c.save(None)
            self.assertEqual(self.prefs["zone_wifi"], "")

    def test_zone_requires_connection(self):
        with patch.object(pc, "wifi_id", return_value=None):
            self.c.open_settings(None)
            self.c.draft["zone"] = 3
            self.c.save(None)
            self.assertEqual(self.c.cfg["zone"], 0)
            self.assertIsNotNone(self.c.draft)

    def test_dst_alarm(self):
        rules = Mock()
        rules.tzoffset.side_effect = [(3600, False, 0, 200), (7200, True, 200, 300)]
        pc.time.gmtime.side_effect = [
            (2026, 3, 29, 5, 59, 59, 6, 88),
            (2026, 3, 29, 7, 0, 0, 6, 88),
        ]
        try:
            with patch.dict(sys.modules, {"localPTZtime": rules}):
                self.c.cfg.update(zone=1, enabled=1)
                pc.time.time.return_value = 199
                self.c.tick(None)
                self.assertIsNone(self.c.ring_at)
                pc.time.time.return_value = 200
                self.c.tick(None)
                pc.time.gmtime.assert_called_with(7400)
                self.assertIsNotNone(self.c.ring_at)
        finally:
            pc.time.gmtime.side_effect = None

    def test_digits(self):
        for small in (True, False):
            masks = set()
            for n in range(11):
                w, h, buf = pc.digit_buffer(n, small, pc.COLOURS[0][1], False)
                self.assertEqual(len(buf), w * h * 2)
                self.assertFalse(any(buf[: w * 2]))
                self.assertFalse(any(buf[-w * 2 :]))
                masks.add(bytes(buf))
            self.assertEqual(len(masks), 11)

    def test_default(self):
        self.c.onResume(None)
        self.assertEqual(pc.BG, 0)
        self.assertEqual(pc.COLOURS[self.c.cfg["colour"]][0], "Pink")
        self.assertFalse(self.c.cfg["enabled"])
        mpos.AudioManager.player.assert_not_called()
        self.assertEqual(self.c.display.last, [0, 7, 0, 0, 0, 0])
        self.c.onPause(None)
        self.assertIsNone(self.c.timer)

    def test_display(self):
        self.c.open_settings(None)
        self.c.flip("twelve")
        self.c.choose(1)
        self.c.step("minute", -1)
        self.c.step("hour", -1)
        self.c.save(None)
        self.c.toggle_dim(None)
        self.assertEqual(self.c.cfg["minute"], 59)
        self.assertEqual(self.prefs["dim"], 1)
        self.assertEqual(self.prefs["colour"], 1)
        self.assertEqual(pc.hour_display(0, True), (12, "AM"))
        self.assertEqual(pc.hour_display(12, True), (12, "PM"))
        self.assertEqual(pc.hour_display(23, True), (11, "PM"))
        self.c.open_settings(None)
        self.c.choose(4)
        self.c.onBackPressed(None)
        self.assertEqual(self.c.cfg["colour"], 1)
        mpos.time.localtime.return_value = (2026, 12, 24, 15, 7, 19, 3, 358)
        self.c.tick(None)
        self.assertEqual(self.c.display.last, [0, 3, 0, 7, 1, 9])

    def test_no_sync(self):
        self.c.cfg["enabled"] = 1
        mpos.TimeZone.time_is_set.return_value = False
        self.c.tick(None)
        self.assertEqual(self.c.display.last, [10] * 6)
        mpos.AudioManager.player.assert_not_called()

    def test_sound_choice(self):
        self.c.open_settings(None)
        self.c.step("volume", 10)
        self.c.select_sound(1)
        self.assertTrue(
            mpos.AudioManager.player.call_args.kwargs["file_path"].endswith("pig_squeal.mp3")
        )
        self.assertEqual(mpos.AudioManager.player.call_args.kwargs["volume"], 70)
        self.c.player.set_repeat.assert_called_once_with(1)
        self.c.cancel(None)
        self.assertEqual(self.c.cfg["sound"], 0)
        self.c.open_settings(None)
        self.c.select_sound(2)
        self.c.save(None)
        self.assertEqual(self.prefs["sound"], 2)
        self.c.cfg["enabled"] = 1
        self.c.tick(None)
        self.assertTrue(
            mpos.AudioManager.player.call_args.kwargs["file_path"].endswith("pig_hungry.mp3")
        )
        self.assertEqual(self.c.player.set_repeat.call_args.args, (1,))

    def test_preview_muted(self):
        self.c.open_settings(None)
        self.c.draft["volume"] = 0
        self.c.select_sound(3)
        mpos.AudioManager.player.assert_not_called()
        self.c.cancel(None)
        self.assertEqual(self.c.cfg["volume"], 60)

    def test_alarm_snooze_wrap(self):
        start = 2**30 - 1000
        pc.time.ticks_ms.return_value = start
        self.c.cfg["enabled"] = 1
        self.c.tick(None)
        self.c.player.set_repeat.assert_called_once_with(3)
        mpos.AudioManager.player.assert_called_once()
        self.c.snooze_alarm(None)
        mpos.AudioManager.player.return_value.stop.assert_called_once()
        self.c.tick(None)
        mpos.AudioManager.player.assert_called_once()
        mpos.time.localtime.return_value = (2026, 12, 24, 7, 5, 0, 3, 358)
        pc.time.ticks_ms.return_value = 299000
        self.c.tick(None)
        self.assertEqual(mpos.AudioManager.player.call_count, 2)
        self.c.dismiss(None)
        self.c.tick(None)
        self.assertIsNone(self.c.ring_at)
        mpos.time.localtime.return_value = (2026, 12, 25, 7, 0, 15, 4, 359)
        self.c.tick(None)
        self.assertEqual(mpos.AudioManager.player.call_count, 3)
        self.c.onPause(None)
        self.assertIsNone(self.c.ring_at)

    def test_audio_disabled(self):
        self.c.cfg.update(enabled=1, volume=0)
        self.c.tick(None)
        self.assertFalse(self.c.sound_ok)
        mpos.AudioManager.player.assert_not_called()
        self.c.dismiss(None)
        self.c.tick(None)
        self.assertIsNone(self.c.ring_at)

    def test_timeout(self):
        self.c.cfg.update(enabled=1)
        self.c.tick(None)
        pc.time.ticks_ms.return_value = 5000
        self.c.tick(None)
        self.assertEqual(mpos.AudioManager.player.call_count, 2)
        pc.time.ticks_ms.return_value = 120000
        self.c.tick(None)
        self.assertIsNone(self.c.ring_at)


if __name__ == "__main__":
    unittest.main()
