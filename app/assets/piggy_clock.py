"""Piggy Clock. A foreground bedside clock for landscape and round touchscreens."""

import time
import os
import lvgl as lv
from mpos import Activity, AudioManager, SharedPreferences, TimeZone
from mpos import time as clock
from piggy_blocks import BlockFeed, mosaic

APP = "com.lightningpiggy.clock"
SOUND_DIR = "/apps/com.lightningpiggy.displaywallet/res/sounds/"
SOUNDS = (
    ("Oink", "pig_oink.mp3"),
    ("Squeal", "pig_squeal.mp3"),
    ("Hungry pig", "pig_hungry.mp3"),
    ("Bitcoin!", "bitcoin_shout.mp3"),
)
COLOURS = (
    ("Pink", 0xFF388A),
    ("Green", 0x48F987),
    ("Amber", 0xFFAB32),
    ("Blue", 0x4ADCFF),
    ("White", 0xE7EEFF),
)
BG = 0x000000
PANEL = 0x16161A
TEXT = 0xF5F4F7
GREY = 0xACACB8
DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
MONTHS = (
    "JANUARY",
    "FEBRUARY",
    "MARCH",
    "APRIL",
    "MAY",
    "JUNE",
    "JULY",
    "AUGUST",
    "SEPTEMBER",
    "OCTOBER",
    "NOVEMBER",
    "DECEMBER",
)
# Standard order a,b,c,d,e,f,g. The final glyph is the unsynchronised dash.
MASKS = (63, 6, 91, 79, 102, 109, 125, 7, 127, 111, 64)
ZONES = ("System", "Budapest", "London", "Wi-Fi Budapest", "Wi-Fi London")
# key, default, exclusive upper bound
OPTIONS = (
    ("colour", 0, len(COLOURS)),
    ("hour", 7, 24),
    ("minute", 0, 60),
    ("enabled", 0, 2),
    ("twelve", 0, 2),
    ("dim", 0, 2),
    ("volume", 60, 101),
    ("sound", 0, len(SOUNDS)),
    ("zone", 0, len(ZONES)),
    ("blocks", 0, 2),
)
SNOOZE_MS = 5 * 60000


def wifi_id():
    """Fingerprint the connected network locally. Never scan or send it."""
    try:
        import network
        import hashlib
        import binascii

        wlan = network.WLAN(network.STA_IF)
        if wlan.isconnected():
            name = wlan.config("ssid")
            if name:
                data = name.encode() if isinstance(name, str) else name
                return binascii.hexlify(hashlib.sha256(data).digest()).decode()
    except (ImportError, OSError, AttributeError, ValueError, TypeError):
        pass
    return None


def shade(c, level):
    r, g, b = c >> 16, (c >> 8) & 255, c & 255
    return ((r * level // 100) << 16) | ((g * level // 100) << 8) | (b * level // 100)


def pixel(c):
    val = ((c >> 8) & 0xF800) | ((c >> 5) & 0x7E0) | ((c >> 3) & 31)
    return bytes((val & 255, val >> 8))


def digit_buffer(n, small, colour, dim, geometry=None):
    # Hexagonal bar ends and a slight forward lean give the face its vintage
    # LED shape. Each glow pass is scanline-filled, with no per-pixel loop.
    w, h, radius, lean, pad = geometry or ((58, 106, 4, 6, 4) if small else (142, 254, 11, 14, 8))
    buf = bytearray(w * h * 2)
    a, b = pad + radius, w - pad - radius - lean
    top, mid, bottom = a, h // 2, h - a
    gap = 1 if h < 80 else 3
    bars = (
        (a + gap, top, b - gap, top),
        (b, top + gap, b, mid - gap),
        (b, mid + gap, b, bottom - gap),
        (a + gap, bottom, b - gap, bottom),
        (a, mid + gap, a, bottom - gap),
        (a, top + gap, a, mid - gap),
        (a + gap, mid, b - gap, mid),
    )
    mask = MASKS[n]
    # Paint the glow first so it never obscures the narrow segment joints.
    levels = (
        ((3, 5), (1, 21), (0, 100))
        if small
        else ((7, 4), (5, 7), (3, 13), (1, 25), (0, 85), (-1, 100))
    )
    off = pixel(shade(colour, 6 if dim else 12))
    for expand, intensity in levels:
        on = pixel(shade(colour, intensity * (31 if dim else 100) // 100))
        radius_now = radius + expand
        for bit, (x0, y0, x1, y1) in enumerate(bars):
            lit = mask & (1 << bit)
            if not lit and expand != 0:
                continue
            ink = on if lit else off
            horizontal = y0 == y1
            first = (y0 - radius_now) if horizontal else (y0 - expand)
            end = (y1 + radius_now) if horizontal else (y1 + expand)
            for y in range(first, end):
                if horizontal:
                    cut = max(y0 - y - 1, y - y0)
                    left, right = x0 + cut - expand, x1 - cut + expand
                else:
                    half = min(radius_now, y - first + 1, end - y)
                    left, right = x0 - half, x0 + half
                skew = (h - y) * lean // h
                start = 2 * (y * w + left + skew)
                count = right - left
                buf[start : start + 2 * count] = ink * count
    return w, h, buf


def descriptor(w, h, buf):
    return lv.image_dsc_t(
        {
            "header": {
                "magic": lv.IMAGE_HEADER_MAGIC,
                "w": w,
                "h": h,
                "stride": w * 2,
                "cf": lv.COLOR_FORMAT.RGB565,
            },
            "data_size": len(buf),
            "data": buf,
        }
    )


class Display:
    def __init__(self, parent, circular=False):
        self.circular = circular
        self.cache = {}
        self.theme = None
        self.images = []
        self.last = [None] * 6
        if circular:
            positions = ((46, 194), (193, 194), (382, 194), (529, 194), (367, 463), (417, 463))
            dots = ((353, 258), (345, 365))
        else:
            positions = ((18, 102), (165, 102), (354, 102), (501, 102), (658, 250), (720, 250))
            dots = ((324, 166), (316, 273))
        for x, y in positions:
            im = lv.image(parent)
            im.set_pos(x, y)
            self.images.append(im)
        self.dots = [box(parent, x, y, 22, 22, BG, 11) for x, y in dots]

    def show(self, digits, colour, dim):
        if self.theme != (colour, dim):
            self.theme = colour, dim
            for dot in self.dots:
                paint(dot, shade(colour, 31 if dim else 100))
            # Hold the last descriptors alive until all six sources are replaced.
            _old = self.cache
            self.cache = {}
            self.last = [None] * 6
        for i, n in enumerate(digits):
            if self.last[i] == n:
                continue
            key = (n, i >= 4)
            if key not in self.cache:
                geometry = (46, 77, 4, 4, 4) if self.circular and i >= 4 else None
                w, h, buf = digit_buffer(n, i >= 4, colour, dim, geometry)
                desc = descriptor(w, h, buf)
                self.cache[key] = (desc, buf)
            self.images[i].set_src(self.cache[key][0])
            self.last[i] = n


def paint(obj, colour):
    obj.set_style_bg_color(lv.color_hex(colour), 0)


def tint(obj, colour):
    obj.set_style_text_color(lv.color_hex(colour), 0)


def show(obj, value):
    if value:
        obj.remove_flag(lv.obj.FLAG.HIDDEN)
    else:
        obj.add_flag(lv.obj.FLAG.HIDDEN)


def box(parent, x, y, w, h, colour, radius=0):
    p = lv.obj(parent)
    p.set_pos(x, y)
    p.set_size(w, h)
    p.set_style_pad_all(0, 0)
    p.set_style_border_width(0, 0)
    p.set_style_radius(radius, 0)
    p.set_style_bg_opa(lv.OPA.COVER, 0)
    paint(p, colour)
    p.remove_flag(lv.obj.FLAG.SCROLLABLE)
    p.remove_flag(lv.obj.FLAG.CLICKABLE)
    return p


def label(parent, x, y, text, size=20, colour=TEXT):
    t = lv.label(parent)
    t.set_style_text_font(getattr(lv, "font_montserrat_%d" % size), 0)
    t.set_text(text)
    t.set_pos(x, y)
    tint(t, colour)
    t.remove_flag(lv.obj.FLAG.CLICKABLE)
    return t


def caption(btn, text):
    btn[1].set_text(text)
    btn[1].center()


def button(parent, x, y, w, text, cb, size=20, h=54, repeat=False):
    face = box(parent, x, y, w, h, PANEL, 15)
    face.add_flag(lv.obj.FLAG.CLICKABLE)
    face.set_style_bg_color(lv.color_hex(0x47474D), lv.STATE.PRESSED)
    event = lv.EVENT.PRESSED if repeat else lv.EVENT.CLICKED
    face.add_event_cb(cb, event, None)
    if repeat:
        face.add_event_cb(cb, lv.EVENT.LONG_PRESSED_REPEAT, None)
    t = label(face, 0, 0, text, size)
    t.center()
    return face, t


def hour_display(hour, twelve):
    if twelve:
        return (hour % 12 or 12), ("PM" if hour >= 12 else "AM")
    return hour, ""


def daily_key(now, settings):
    h, m = settings["hour"], settings["minute"]
    return "%04d%02d%02d-%02d%02d" % (now[0], now[1], now[2], h, m)


class BlockFace:
    """The height is confirmed. Only the coloured block is a projection."""

    def __init__(self, parent, circular=False):
        self.circular = circular
        self.panel = (
            box(parent, 0, 0, 720, 555, BG) if circular else box(parent, 0, 0, 800, 380, BG)
        )
        p = self.panel
        self.time_digits = [lv.image(p) for _ in range(4)]
        dx, dy = (128, 85) if circular else (0, 0)
        for im, x in zip(self.time_digits, (30, 65, 112, 147)):
            im.set_pos(x + dx, 21 + dy)
        self.time_dots = [box(p, 103 + dx, y + dy, 6, 6, BG, 3) for y in (39, 60)]
        self.minute_key = None
        self.time_cache = {}
        self.period = label(p, 187, 54, "", 16)
        self.date = label(p, 246, 40, "", 20)
        # Keep the three captions on one baseline, including on round glass.
        self.caption_y = 261 if circular else 113
        self.status_x = 187 if circular else 198
        self.title = label(p, 32 if circular else 34, self.caption_y, "BLOCK HEIGHT", 18)
        self.state = label(p, self.status_x, self.caption_y, "", 18)
        self.next = label(p, 0, self.caption_y, "", 18)
        # Centre the odd-sized dot on the 13-pixel caps (rows 5 through 17).
        self.dot = box(p, self.status_x, self.caption_y + 7, 9, 9, BG, 5)
        self.live = False
        self.pulse = 0
        show(self.dot, False)
        self.detail_y = 502 if circular else 322
        self.detail = label(p, 34, self.detail_y, "", 20)
        self.symbols = [lv.image(p) for _ in range(7)]
        self.cache = {}
        self.last = self.style = None
        self.tiles = []
        if circular:
            self.period.set_pos(313, 140)
            self.date.align(lv.ALIGN.TOP_MID, 0, 62)
            self.detail.align(lv.ALIGN.TOP_MID, 0, self.detail_y)
        self.cell = 17 if circular else 19
        side = 14 * self.cell
        x, y = (439, 241) if circular else (499, 98)
        self.grid = box(p, x, y, side, side, BG, 4)
        self.frame = 0
        self.layout = []
        self.key = None

    def draw_height(self, value, col, dim):
        if self.last == (value, col, dim):
            return
        self.last = value, col, dim
        digits = str(value) if value is not None else "------"
        if self.circular:
            step = 54 if len(digits) == 7 else 63
            x, geometry = 36, (step - 1, 135, 6, 7, 4)
        else:
            step = 62 if len(digits) == 7 else 72
            x, geometry = 29, (step - 1, 145, 6, 8, 4)
        # Centre the digits between the visible caption and fee text.
        # Montserrat 18 capitals end at +17. The 20px slash begins at +2.
        y = (self.caption_y + 18 + self.detail_y + 2 - geometry[1]) // 2
        theme = (col, dim, step)
        if self.style != theme:
            self.style = theme
            _old = self.cache
            self.cache = {}
        for j, im in enumerate(self.symbols):
            show(im, j < len(digits))
            if j >= len(digits):
                im.set_src(None)
                continue
            n = 10 if digits[j] == "-" else int(digits[j])
            if n not in self.cache:
                w, h, buf = digit_buffer(n, True, col, dim, geometry)
                self.cache[n] = descriptor(w, h, buf), buf
            im.set_pos(x + j * step, y)
            im.set_src(self.cache[n][0])

    def update(self, feed, now, c):
        dim = c["dim"]
        base = COLOURS[c["colour"]][1]
        col = shade(base, 35 if dim else 100)
        white = shade(TEXT, 35 if dim else 100)
        muted = shade(GREY, 35 if dim else 100)
        key = (now[:5] if now else None, col, c["twelve"])
        if self.minute_key != key:
            if not self.minute_key or self.minute_key[1] != col:
                _old = self.time_cache
                self.time_cache = {}
            self.minute_key = key
            if now:
                h, ap = hour_display(now[3], c["twelve"])
                digits = (h // 10, h % 10, now[4] // 10, now[4] % 10)
                self.period.set_text(ap)
                self.date.set_text("%s   %02d %s" % (DAYS[now[6]], now[2], MONTHS[now[1] - 1][:3]))
            else:
                digits = (10,) * 4
                self.period.set_text("")
                self.date.set_text("Syncing time")
            for im, n in zip(self.time_digits, digits):
                if n not in self.time_cache:
                    w, h, buf = digit_buffer(n, True, base, dim, (35, 63, 3, 3, 4))
                    self.time_cache[n] = descriptor(w, h, buf), buf
                im.set_src(self.time_cache[n][0])
            for dot in self.time_dots:
                paint(dot, col)

        signature = (feed.height, feed.projection, feed.status, col)
        if signature == self.key:
            return
        new_block = self.key is None or self.key[0] != feed.height or self.key[1] is None
        same_projection = (
            not new_block
            and feed.projection is not None
            and self.key[3] == col
            and self.key[1][0] == feed.projection[0]
            and self.key[1][1] // 1000 == feed.projection[1] // 1000
        )
        self.key = signature
        self.draw_height(feed.height, base, dim)
        for t, ink in (
            (self.period, col),
            (self.date, muted),
            (self.title, white),
            (self.next, col),
            (self.detail, white),
            (self.state, col if feed.status == "Live" else muted),
        ):
            tint(t, ink)
        self.live = feed.status == "Live"
        self.dot_colour = shade(COLOURS[0][1], 35 if dim else 100)
        show(self.dot, self.live)
        self.state.set_pos(self.status_x + (17 if self.live else 0), self.caption_y)
        status = "LIVE" if self.live else feed.status
        # Reserve room for a seven-digit next height on the round face.
        if self.circular:
            if status == "Last known":
                status = "Cached"
            elif status == "Connecting":
                status = "Linking"
        self.state.set_text(status)
        self.next.set_text("Next #" + str(feed.height + 1) if feed.height is not None else "")
        self.next.align(lv.ALIGN.TOP_RIGHT, -294 if self.circular else -342, self.caption_y)
        if feed.projection is None:
            if feed.status == "Connecting":
                detail = "Waiting for block data"
            elif feed.status in ("Offline", "Last known"):
                detail = "No estimate yet. Retrying"
            else:
                detail = "Updating next block"
            self.detail.set_text(detail)
            count, size, fee = 0, 0, 0
        else:
            count, size, fee = feed.projection
            rate = ("%.1f" % fee).rstrip("0").rstrip(".")
            self.detail.set_text("Est. %d tx    /    %s sat/vB median" % (count, rate))
        # Rounded fee and transaction text can change without a visible size change.
        if same_projection:
            return
        self.flash = (col & 0xFEFEFE) // 2 + (white & 0xFEFEFE) // 2
        self.palette = [shade(col, level) for level in (30, 43, 57, 72, 85, 100)] + [self.flash]
        paint(self.grid, shade(col, 7))
        # Rebuild on data changes, then reuse the same LVGL objects while moving.
        previous = set(self.layout)
        self.layout = list(mosaic(feed.height or 0, size, count))
        self.arrivals = set()
        while len(self.tiles) < len(self.layout):
            self.tiles.append(box(self.grid, 0, 0, 1, 1, BG, 2))
        for i, tile in enumerate(self.tiles):
            show(tile, i < len(self.layout))
            if i < len(self.layout):
                x, y, w, k = self.layout[i]
                if new_block or self.layout[i] not in previous:
                    self.arrivals.add(i)
                    show(tile, False)
                tile.set_pos(x * self.cell + 1, y * self.cell + 1)
                tile.set_size(w * self.cell - 2, w * self.cell - 2)
                paint(tile, self.palette[k])
        self.frame = -32 if new_block else (-12 if self.arrivals else max(self.frame, 0))
        self.drop_frames = 32 if new_block else 12
        self.animate()

    def animate(self):
        # A gentle 2.24 s pulse on the existing 70 ms timer. A cached
        # snapshot is never live, even when it still has animated tiles.
        if self.live:
            self.pulse = (self.pulse + 1) % 32
            paint(self.dot, shade(self.dot_colour, 68 + 2 * abs(16 - self.pulse)))
        # A rolling wave of tiles settling into the estimate. No progress timer.
        if not self.layout:
            return
        for i, (x, y, w, k) in enumerate(self.layout):
            tile = self.tiles[i]
            if self.frame < 0:
                if i not in self.arrivals:
                    continue
                # The bottom rows arrive first. Ease each tile into its slot.
                age = self.frame + self.drop_frames
                if self.drop_frames == 32:
                    age -= (14 - y - w) + ((x * 5 + k) % 9)
                else:
                    age -= (x + k) % 3
                if 0 <= age <= 9:
                    show(tile, True)
                    tile.set_y(y * self.cell + 1 - (9 - age) ** 2 * 2)
                continue
            phase = (self.frame - 3 * x - 2 * (14 - y - w) - k) % 72
            if phase > 12:
                continue
            amount = (0, 1, 2, 4, 6, 8, 7, 5, 4, 3, 2, 1, 0)[phase]
            # Animate inside each cell so adjacent transactions stay distinct.
            pad = (amount * w + 3) // 4
            tile.set_pos(x * self.cell + 1 + pad, y * self.cell + 1)
            tile.set_size(w * self.cell - 2 - 2 * pad, w * self.cell - 2 - 2 * pad)
            paint(tile, self.palette[min(6, k + amount // 2)])
        self.frame += 1
        if self.frame == 72:
            self.frame = 0


def clock_canvas(screen, width, height):
    """Fit the reference layout into the display, with a circular safe area on P4 rounds."""
    if width == height and width in (720, 800):
        pad = (width - 720) // 2
        return box(screen, pad, pad, 720, 720, BG), True
    if width >= 800 and height >= 480 and (width, height) != (800, 480):
        # LVGL uses 256 for 1:1. Transform the common parent so touch coordinates
        # and rendered pixels use the same origin and scale in every view.
        scale = min(width * 256 // 800, height * 256 // 480)
        x = (width - 800 * scale // 256) // 2
        y = (height - 480 * scale // 256) // 2
        canvas = box(screen, x, y, 800, 480, BG)
        canvas.set_style_transform_pivot_x(0, 0)
        canvas.set_style_transform_pivot_y(0, 0)
        canvas.set_style_transform_scale(scale, 0)
        return canvas, False
    return screen, False


class PiggyClock(Activity):
    def onCreate(self):
        self.prefs = SharedPreferences(APP)
        self.cfg = {}
        for key, default, limit in OPTIONS:
            val = self.prefs.get_int(key, default)
            self.cfg[key] = val if 0 <= val < limit else default
        self.zone_wifi = self.prefs.get_string("zone_wifi", "")
        self.zone_checked = self.offset_cache = None
        self.local_zone = 0
        self.fired = self.prefs.get_string("fired", "")
        self.player = self.timer = self.next_sound = self.snooze = self.ring_at = None
        self.last_time = self.draft = None
        s = self.screen = lv.obj()
        s.set_style_pad_all(0, 0)
        s.set_style_border_width(0, 0)
        paint(s, BG)
        s.remove_flag(lv.obj.FLAG.SCROLLABLE)
        display = lv.display_get_default()
        canvas, self.circular = clock_canvas(
            s, display.get_horizontal_resolution(), display.get_vertical_resolution()
        )
        if self.circular:
            self.main = box(canvas, 0, 0, 720, 720, BG)
        else:
            self.main = box(canvas, 0, 0, 800, 480, BG)
        self.day = label(self.main, 34, 40, "", 24)
        self.display = Display(self.main, self.circular)
        self.suffix = label(self.main, 681, 165, "", 28)
        self.feed = BlockFeed(APP)
        self.block_face = None
        self.motion = None
        if self.circular:
            self.day.align(lv.ALIGN.TOP_MID, 0, 68)
            self.suffix.set_pos(264, 481)
            self.alarm = button(self.main, 255, 123, 210, "", self.alarm_button, 18)
        else:
            self.alarm = button(self.main, 495, 26, 274, "", self.alarm_button)
        try:
            lv.lodepng_init()
        except AttributeError:
            pass
        self.shortcuts = []
        for i, callback in enumerate(
            (self.toggle_mode, self.toggle_dim, self.open_piggy, self.open_settings)
        ):
            if self.circular:
                face = button(self.main, 150 + 108 * i, 567, 96, "", callback, h=64)[0]
            else:
                face = button(self.main, 30 + 188 * i, 397, 176, "", callback, h=62)[0]
            icon = lv.image(face)
            icon.remove_flag(lv.obj.FLAG.CLICKABLE)
            self.shortcuts.append((face, icon))
        if self.circular:
            self.make_round_settings(canvas)
        else:
            self.make_settings(canvas)
        self.make_alert(canvas)
        self.refresh_style()
        self.setContentView(s)

    def make_settings(self, s):
        p = self.panel = box(s, 0, 0, 800, 480, BG)
        label(p, 32, 29, "Clock settings", 28)
        self.zone_button = button(p, 246, 19, 238, "", self.next_zone, 18)
        button(p, 502, 19, 122, "Cancel", self.cancel)
        self.save_btn = button(p, 642, 19, 126, "Save", self.save)
        box(p, 32, 90, 736, 1, 0x34343A)
        label(p, 32, 110, "DAILY ALARM", 16, GREY)
        self.enable = button(p, 32, 143, 148, "", lambda e: self.flip("enabled"))
        label(p, 207, 110, "HOUR", 16, GREY)
        label(p, 458, 110, "MINUTE", 16, GREY)
        self.fields = {}
        for x, key in ((207, "hour"), (458, "minute")):
            button(p, x, 143, 56, "-", lambda e, k=key: self.step(k, -1), 28, repeat=True)
            self.fields[key] = label(p, x + 81, 151, "", 28)
            button(p, x + 142, 143, 56, "+", lambda e, k=key: self.step(k, 1), 28, repeat=True)
        self.ampm = label(p, 683, 157, "", 20)
        label(p, 32, 229, "Alarm volume", 20, GREY)
        button(p, 206, 214, 56, "-", lambda e: self.step("volume", -10), 28, repeat=True)
        self.vol = label(p, 267, 229, "")
        button(p, 349, 214, 56, "+", lambda e: self.step("volume", 10), 28, repeat=True)
        self.format = button(p, 441, 214, 137, "", lambda e: self.flip("twelve"), 18)
        self.mode = button(p, 592, 214, 176, "", lambda e: self.flip("blocks"), 18)
        label(p, 32, 278, "LED COLOUR", 16, GREY)
        self.make_choices(p, (32, 302, 150, 136), (32, 385, 187, 175))
        label(p, 32, 361, "ALARM SOUND", 16, GREY)
        label(p, 186, 361, "Tap to preview", 16, GREY)
        self.note = label(p, 32, 445, "", 16, GREY)
        show(p, False)

    def make_round_settings(self, s):
        p = self.panel = box(s, 0, 0, 720, 720, BG)

        def heading(text, y):
            label(p, 0, 0, text, 16, GREY).align(lv.ALIGN.TOP_MID, 0, y)

        label(p, 0, 0, "Clock settings", 28).align(lv.ALIGN.TOP_MID, 0, 53)
        self.zone_button = button(p, 135, 106, 250, "", self.next_zone, 18)
        self.format = button(p, 397, 106, 174, "", lambda e: self.flip("twelve"), 18)
        heading("DAILY ALARM", 178)
        self.enable = button(p, 81, 207, 104, "", lambda e: self.flip("enabled"))
        self.fields = {}
        for x, key in ((204, "hour"), (406, "minute")):
            button(p, x, 207, 54, "-", lambda e, k=key: self.step(k, -1), 28, repeat=True)
            self.fields[key] = label(p, x + 72, 215, "", 28)
            button(p, x + 128, 207, 54, "+", lambda e, k=key: self.step(k, 1), 28, repeat=True)
        self.ampm = label(p, 600, 222, "", 20)
        label(p, 53, 298, "Alarm volume", 18, GREY)
        button(p, 204, 283, 55, "-", lambda e: self.step("volume", -10), 28, repeat=True)
        self.vol = label(p, 272, 298, "")
        button(p, 348, 283, 55, "+", lambda e: self.step("volume", 10), 28, repeat=True)
        self.mode = button(p, 430, 283, 233, "", lambda e: self.flip("blocks"), 18)
        heading("LED COLOUR", 354)
        heading("ALARM SOUND", 450)
        self.make_choices(p, (52, 383, 125, 115), (88, 478, 139, 128))
        self.note = label(p, 0, 0, "", 16, GREY)
        self.note.set_width(440)
        self.note.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
        self.note.align(lv.ALIGN.TOP_MID, 0, 536)
        button(p, 207, 586, 144, "Cancel", self.cancel)
        self.save_btn = button(p, 369, 586, 144, "Save", self.save)
        show(p, False)

    def make_choices(self, p, colours, sounds):
        x, y, step, width = colours
        self.swatches = []
        for i, (name, col) in enumerate(COLOURS):
            btn = button(p, x + step * i, y, width, name, lambda e, idx=i: self.choose(idx), 18, 48)
            self.swatches.append(btn)
        x, y, step, width = sounds
        self.sounds = []
        for i, (name, filename) in enumerate(SOUNDS):
            btn = button(
                p, x + step * i, y, width, name, lambda e, idx=i: self.select_sound(idx), 18, 48
            )
            self.sounds.append(btn)

    def make_alert(self, s):
        # Keep the live digits visible above the large snooze and dismiss buttons.
        if self.circular:
            p = self.alert = box(s, 0, 548, 720, 116, BG)
            self.later = button(p, 148, 13, 204, "Snooze 5 min", self.snooze_alarm, 20, 68)
            self.stop_btn = button(p, 368, 13, 204, "Dismiss", self.dismiss, 20, 68)
        else:
            p = self.alert = box(s, 0, 367, 800, 113, BG)
            self.later = button(p, 32, 17, 352, "Snooze 5 min", self.snooze_alarm, 28, 78)
            self.stop_btn = button(p, 416, 17, 352, "Dismiss", self.dismiss, 28, 78)
        show(p, False)

    def refresh_style(self):
        dim = self.cfg["dim"] and self.ring_at is None
        colour = COLOURS[self.cfg["colour"]][1]
        tint(self.day, shade(colour, 39 if dim else 100))
        tint(self.suffix, shade(colour, 39 if dim else 100))
        icons = (
            "clock" if self.cfg["blocks"] else "box",
            "eye" if dim else "eye-off",
            "lightning-piggy",
            "settings",
        )
        for (face, icon), name in zip(self.shortcuts, icons):
            icon.set_src("M:apps/" + APP + "/res/" + name + ".png")
            icon.center()
            if name != "lightning-piggy":
                icon.set_style_image_recolor(lv.color_hex(colour), 0)
                icon.set_style_image_recolor_opa(lv.OPA.COVER, 0)
            icon.set_style_opa(92 if dim else 255, 0)
        for face, _ in self.shortcuts + [self.alarm]:
            face.set_style_border_width(1, 0)
            face.set_style_border_color(lv.color_hex(shade(colour, 24 if dim else 56)), 0)
            face.set_style_radius(14, 0)
            face.set_style_bg_color(
                lv.color_hex(shade(colour, 26 if dim else 43)), lv.STATE.PRESSED
            )
            paint(face, shade(colour, 3 if dim else 8))
        tint(self.alarm[1], shade(colour, 42 if dim else 100))
        self.last_time = None
        self.refresh_alarm()

    def refresh_alarm(self):
        c = self.cfg
        active = c["enabled"]
        h, suffix = hour_display(c["hour"], c["twelve"])
        if self.ring_at is not None:
            text = "Alarm ringing" if self.sound_ok else "Silent alarm"
        elif self.snooze is not None:
            text = "Cancel snooze"
        elif not active:
            text = "Alarm off"
        else:
            text = "Daily  %02d:%02d %s" % (h, c["minute"], suffix)
        if self.circular:
            if c["blocks"] and self.ring_at is None:
                self.alarm[0].set_pos(357, 110)
            else:
                self.alarm[0].set_pos(255, 123)
        caption(self.alarm, lv.SYMBOL.BELL + "  " + text.strip())
        if active:
            col = COLOURS[c["colour"]][1]
            tint(self.alarm[1], shade(col, 39 if c["dim"] and self.ring_at is None else 100))

    def toggle_mode(self, event):
        if self.ring_at is None and self.draft is None:
            self.cfg["blocks"] ^= 1
            self.prefs.edit().put_int("blocks", self.cfg["blocks"]).commit()
            self.refresh_style()
            self.tick(None)

    def toggle_dim(self, event):
        if self.ring_at is None:
            self.cfg["dim"] ^= 1
            self.prefs.edit().put_int("dim", self.cfg["dim"]).commit()
            self.refresh_style()
            self.tick(None)

    def alarm_button(self, event):
        if self.snooze is not None:
            self.snooze = None
            self.refresh_alarm()
        else:
            self.open_settings(event)

    def open_settings(self, event):
        if self.ring_at is not None:
            return
        self.draft = self.cfg.copy()
        self.preview()
        show(self.panel, True)
        show(self.main, False)

    def preview(self):
        c = self.draft
        col = COLOURS[c["colour"]][1]
        h, suffix = hour_display(c["hour"], c["twelve"])
        self.fields["hour"].set_text("%02d" % h)
        self.fields["minute"].set_text("%02d" % c["minute"])
        self.ampm.set_text(suffix)
        self.vol.set_text("%d%%" % c["volume"])
        caption(self.zone_button, "Zone: " + ZONES[c["zone"]])
        caption(self.mode, "Blockclock" if c["blocks"] else "Classic")
        paint(self.mode[0], col if c["blocks"] else PANEL)
        tint(self.mode[1], BG if c["blocks"] else TEXT)
        caption(self.enable, "On" if c["enabled"] else "Off")
        caption(self.format, "12 hour" if c["twelve"] else "24 hour")
        paint(self.enable[0], col if c["enabled"] else PANEL)
        tint(self.enable[1], BG if c["enabled"] else TEXT)
        paint(self.save_btn[0], col)
        tint(self.save_btn[1], BG)
        for i, btn in enumerate(self.swatches):
            active = i == c["colour"]
            paint(btn[0], COLOURS[i][1] if active else PANEL)
            tint(btn[1], BG if active else COLOURS[i][1])
        for i, btn in enumerate(self.sounds):
            active = i == c["sound"]
            paint(btn[0], col if active else PANEL)
            tint(btn[1], BG if active else TEXT)
        self.note.set_text(
            "Blockclock uses mempool.space. Keep the clock open for alarms."
            if c["blocks"]
            else "Keep Piggy Clock open for the alarm to ring."
        )

    def select_sound(self, index):
        if self.draft is None or self.ring_at is not None:
            return
        self.stop_sound()
        self.draft["sound"] = index
        self.preview()
        if not self.draft["volume"]:
            self.note.set_text("Volume is zero. The alarm will be silent.")
        elif not self.play(self.draft, preview=True):
            self.note.set_text("Preview unavailable. Check Lightning Piggy sounds and speaker.")

    def flip(self, key):
        self.draft[key] ^= 1
        self.preview()

    def step(self, key, delta):
        if key == "volume":
            self.draft[key] = max(0, min(100, self.draft[key] + delta))
        else:
            self.draft[key] = (self.draft[key] + delta) % (24 if key == "hour" else 60)
        self.preview()

    def choose(self, index):
        self.draft["colour"] = index
        self.preview()

    def next_zone(self, event):
        self.draft["zone"] = (self.draft["zone"] + 1) % len(ZONES)
        self.preview()
        if self.draft["zone"] >= 3:
            self.note.set_text(
                "Save links this Wi-Fi to the city. Elsewhere the system time applies."
            )

    def local_now(self, ticks):
        zone = self.cfg["zone"]
        if zone >= 3:
            if self.zone_checked is None or time.ticks_diff(ticks, self.zone_checked) >= 15000:
                network_id = wifi_id()
                # A temporary outage must not move the alarm by an hour.
                if network_id:
                    self.local_zone = zone - 2 if network_id == self.zone_wifi else 0
                self.zone_checked = ticks
        else:
            self.local_zone = zone
        if not self.local_zone:
            return clock.localtime()
        import localPTZtime

        now = time.time()
        cache = self.offset_cache
        if not cache or cache[0] != self.local_zone or not cache[2] <= now < cache[3]:
            rule = TimeZone.timezone_to_posix_time_zone("Europe/" + ZONES[self.local_zone])
            offset, _, start, end = localPTZtime.tzoffset(now, rule)
            cache = self.offset_cache = (self.local_zone, offset, start, end)
        return time.gmtime(int(now) + cache[1])

    def save(self, event):
        c = self.draft
        link = self.zone_wifi
        if c["zone"] < 3:
            link = ""
        elif c["zone"] != self.cfg["zone"] or not link:
            link = wifi_id()
            if not link:
                self.note.set_text("Connect to Wi-Fi or choose a fixed city.")
                return
        try:
            editor = self.prefs.edit()
            editor.put_string("zone_wifi", link)
            for k, v in c.items():
                editor.put_int(k, v)
            editor.commit()
        except Exception:
            self.note.set_text("Could not save. Check free space and try again.")
            return
        if not c["enabled"] or (c["hour"], c["minute"]) != (self.cfg["hour"], self.cfg["minute"]):
            self.snooze = None
        self.zone_wifi = link
        self.zone_checked = None
        self.cfg = c
        self.cancel(event)
        self.refresh_style()
        self.tick(None)

    def cancel(self, event):
        self.stop_sound()
        self.draft = None
        show(self.panel, False)
        show(self.main, True)

    def start_ring(self, ticks):
        self.snooze = None
        self.ring_at = ticks
        self.next_sound = ticks
        self.sound_ok = True
        self.cancel(None)
        show(self.alert, True)
        paint(self.later[0], COLOURS[self.cfg["colour"]][1])
        tint(self.later[1], BG)
        self.refresh_style()

    def stop_sound(self):
        if self.player:
            try:
                self.player.stop()
            except Exception:
                pass
            self.player = None

    def stop_ring(self):
        self.stop_sound()
        self.ring_at = None
        self.next_sound = None
        show(self.alert, False)
        self.refresh_style()

    def snooze_alarm(self, event):
        self.snooze = time.ticks_add(time.ticks_ms(), SNOOZE_MS)
        self.stop_ring()

    def dismiss(self, event):
        self.snooze = None
        self.stop_ring()

    def play(self, settings=None, preview=False):
        settings = self.cfg if settings is None else settings
        index = settings["sound"]
        path = SOUND_DIR + SOUNDS[index][1]
        try:
            if not settings["volume"] or os.stat(path)[6] <= 0:
                raise ValueError()
            speaker = AudioManager.find_output_by_kind("i2s")
            if not speaker:
                raise ValueError()
            player = AudioManager.player(
                file_path=path,
                output=speaker,
                volume=settings["volume"],
                stream_type=AudioManager.STREAM_ALARM,
            )
            player.set_repeat(1 if preview or index != 0 else 3)
            player.start()
            self.player = player
            return True
        except Exception:
            if not preview:
                self.sound_ok = False
                self.refresh_alarm()
            return False

    def animate(self, timer):
        if self.block_face and self.draft is None and self.ring_at is None:
            self.block_face.animate()

    def stop_blocks(self):
        self.feed.stop()
        if self.motion:
            self.motion.delete()
            self.motion = None

    def tick(self, timer):
        ticks = time.ticks_ms()
        now = self.local_now(ticks) if TimeZone.time_is_set() else None
        c = self.cfg
        if c["enabled"] and now and (now[3], now[4]) == (c["hour"], c["minute"]):
            key = daily_key(now, c)
            if self.fired != key:
                self.fired = key
                try:
                    self.prefs.edit().put_string("fired", key).commit()
                except Exception:
                    pass
                self.start_ring(ticks)
        elif self.snooze is not None and time.ticks_diff(ticks, self.snooze) >= 0:
            self.start_ring(ticks)
        if self.ring_at is not None:
            if time.ticks_diff(ticks, self.ring_at) >= 120000:
                self.dismiss(None)
            elif self.sound_ok and time.ticks_diff(ticks, self.next_sound) >= 0:
                self.stop_sound()
                self.play()
                self.next_sound = time.ticks_add(ticks, 5000)
        if c["blocks"] and self.ring_at is None:
            if self.block_face is None:
                self.block_face = BlockFace(self.main, self.circular)
                self.alarm[0].move_foreground()
            show(self.block_face.panel, True)
            if self.draft is None:
                if now:
                    self.feed.poll(ticks)
                if self.motion is None and self.timer is not None:
                    self.motion = lv.timer_create(self.animate, 70, None)
                self.block_face.update(self.feed, now, c)
                self.last_time = now
            return
        if self.block_face is not None:
            show(self.block_face.panel, False)
            if (
                self.motion is not None
                or self.feed.next_poll is not None
                or self.feed.task is not None
            ):
                self.stop_blocks()
        if now == self.last_time and now is not None:
            return
        colour = COLOURS[c["colour"]][1]
        if not now:
            self.day.set_text("Waiting for clock sync")
            self.suffix.set_text("")
            digits = (10,) * 6
        else:
            h, suffix = hour_display(now[3], c["twelve"])
            minute, second = now[4], now[5]
            digits = (h // 10, h % 10, minute // 10, minute % 10, second // 10, second % 10)
            if not self.last_time or self.last_time[:4] != now[:4]:
                city = ("   " + ZONES[self.local_zone]) if self.local_zone else ""
                month = MONTHS[now[1] - 1]
                if self.circular and city:
                    month = month[:3]
                self.day.set_text("%s   %02d %s%s" % (DAYS[now[6]], now[2], month, city))
                self.suffix.set_text(suffix or "24H")
        self.display.show(digits, colour, c["dim"] and self.ring_at is None)
        self.last_time = now

    def onResume(self, screen):
        super().onResume(screen)
        self.zone_checked = None
        self.timer = lv.timer_create(self.tick, 400, None)
        self.tick(None)

    def onPause(self, screen):
        if self.timer:
            self.timer.delete()
            self.timer = None
        self.dismiss(None)
        self.stop_blocks()
        super().onPause(screen)

    def onBackPressed(self, screen):
        if self.ring_at is not None:
            self.dismiss(None)
            return True
        if self.draft is not None:
            self.cancel(None)
            return True
        return False

    def open_piggy(self, event):
        from mpos import AppManager
        from mpos.ui.view import screen_stack

        if self.ring_at is not None or not self.has_foreground():
            return

        # Return through the launcher so the wallet's Exit still goes Home.
        def launch(timer):
            if len(screen_stack) == 1:
                AppManager.start_app("com.lightningpiggy.displaywallet")

        self.exit(event)
        lv.timer_create(launch, 650, None).set_repeat_count(1)

    def exit(self, event):
        self.dismiss(event)
        self.finish()
