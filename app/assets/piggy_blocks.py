"""Opt-in Bitcoin data for the foreground clock. No wallet access or LVGL calls."""

import json
import time

API = "https://mempool.space/api"
STREAM = "wss://mempool.space/api/v1/ws"
REFRESH_MS = 30_000


def height_from(raw):
    value = raw.strip()
    if not 1 <= len(value) <= 7 or not all(48 <= n <= 57 for n in value):
        raise ValueError("Invalid height")
    return int(value)


def projection_from(blocks):
    if not isinstance(blocks, list):
        raise ValueError("Invalid projection")
    if not blocks:
        return (0, 0, 0)
    block = blocks[0]
    count, size, fee = block["nTx"], block["blockVSize"], block["medianFee"]
    if not (
        type(count) is int
        and 0 <= count <= 100000
        and 0 <= size <= 1000000
        and 0 <= fee <= 100000000
    ):
        raise ValueError("Invalid projected block")
    return count, int(size), round(fee, 1)


async def read_api(path, ctx, limit):
    import aiohttp

    async with aiohttp.ClientSession() as session:
        async with session.get(
            API + path,
            ssl=ctx,
            timeout=8,
            headers={"Accept-Encoding": "identity", "User-Agent": "LightningPiggyClock/1.3"},
        ) as response:
            if response.status != 200 or response.url != API + path:
                raise OSError("Block feed unavailable")
            data = bytearray()
            while True:
                # The OS wraps chunk framing in response.read only for chunked bodies.
                stream = response if hasattr(response, "chunk_size") else response.content
                part = await stream.read(min(1024, limit + 1 - len(data)))
                if not part:
                    return bytes(data)
                data.extend(part)
                if len(data) > limit:
                    raise ValueError("Response too large")


def tls_context(app):
    import ssl

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.verify_mode = ssl.CERT_REQUIRED
    with open("apps/" + app + "/res/sectigo-r46.der", "rb") as f:
        ctx.load_verify_locations(cadata=f.read())
    return ctx


class BlockFeed:
    def __init__(self, app):
        self.app = app
        self.height = self.projection = None
        self.status = "Connecting"
        self.task = self.next_poll = None
        self.generation = 0
        self.projected_at = None
        self.retry_ms = 5000

    def stop(self):
        self.generation += 1
        if self.task is not None:
            self.task.cancel()
            self.task = None
        self.next_poll = None
        self.status = "Last known" if self.height is not None else "Connecting"

    def unavailable(self):
        self.status = "Last known" if self.height is not None else "Offline"
        self.projection = None

    def poll(self, ticks):
        from mpos import TaskManager

        # Returning from Classic can reuse recent tiles without resetting their age.
        if self.projection is not None and self.projected_at is not None:
            age = time.ticks_diff(ticks, self.projected_at)
            if not 0 <= age < REFRESH_MS:
                self.projection = None
                self.status = "Updating"
        if self.task is not None or (
            self.next_poll is not None and time.ticks_diff(ticks, self.next_poll) < 0
        ):
            return
        self.next_poll = time.ticks_add(ticks, REFRESH_MS)
        self.status = "Updating" if self.height is not None else "Connecting"
        try:
            self.task = TaskManager.create_task(self.fetch(self.generation))
        except Exception:
            self.task = None
        if self.task is None:
            self.unavailable()

    def apply_message(self, message):
        # The initial snapshot contains several blocks. Subsequent messages
        # can contain just one new block or a fresh list of projections.
        height = self.height
        blocks = message.get("blocks")
        if blocks:
            height = max(b["height"] for b in blocks)
        if message.get("block"):
            height = message["block"]["height"]
        if type(height) is not int or not 0 <= height <= 9999999:
            raise ValueError("Missing or invalid chain tip")
        projected = self.projection if height == self.height else None
        if "mempool-blocks" in message:
            projected = projection_from(message["mempool-blocks"])
            self.projected_at = time.ticks_ms()
            self.retry_ms = 5000
            self.status = "Live"
        elif projected is None:
            self.status = "Updating"
        self.height, self.projection = height, projected

    async def stream(self, ctx, generation):
        import aiohttp
        from mpos import TaskManager

        async with aiohttp.ClientSession() as session:
            # Time out the initial handshake too, including DNS and TLS.
            channel = session.ws_connect(STREAM, ssl=ctx)
            ws = await TaskManager.wait_for(channel.__aenter__(), 12)
            try:
                await TaskManager.wait_for(
                    ws.send_str('{"action":"want","data":["blocks","mempool-blocks"]}'), 5
                )
                # Even a busy socket can stop delivering estimates.
                deadline = time.ticks_add(time.ticks_ms(), REFRESH_MS)
                while generation == self.generation:
                    remaining = time.ticks_diff(deadline, time.ticks_ms())
                    if remaining <= 0:
                        raise OSError("Block estimate timed out")
                    message = await TaskManager.wait_for(ws.__anext__(), (remaining + 999) // 1000)
                    if generation != self.generation:
                        return
                    if message.type != 1:
                        continue
                    if len(message.data) > 65536:
                        raise ValueError("Oversized block update")
                    data = json.loads(message.data)
                    self.apply_message(data)
                    if "mempool-blocks" in data:
                        deadline = time.ticks_add(self.projected_at, REFRESH_MS)
            finally:
                await channel.__aexit__(None, None, None)

    async def fetch(self, generation):
        from mpos import TaskManager

        try:
            if generation != self.generation:
                return
            ctx = tls_context(self.app)
            try:
                await self.stream(ctx, generation)
            except Exception:
                if generation != self.generation:
                    return
                self.status = "Updating" if self.height is not None else "Connecting"
            if generation != self.generation:
                return
            raw = await TaskManager.wait_for(read_api("/blocks/tip/height", ctx, 32), 12)
            if generation != self.generation:
                return
            height = height_from(raw)
            if height != self.height:
                self.projection = None
            self.height = height
            self.status = "Updating"
            raw = await TaskManager.wait_for(read_api("/v1/fees/mempool-blocks", ctx, 16384), 12)
            if generation == self.generation:
                self.projection = projection_from(json.loads(raw))
                self.projected_at = time.ticks_ms()
                self.status = "Snapshot"
                self.retry_ms = 5000
        except Exception:
            if generation == self.generation:
                self.unavailable()
        finally:
            if generation == self.generation:
                self.task = None
                delay = REFRESH_MS if self.status == "Snapshot" else self.retry_ms
                self.next_poll = time.ticks_add(time.ticks_ms(), delay)
                if self.status != "Snapshot":
                    self.retry_ms = min(REFRESH_MS, 2 * delay)


def mosaic(seed, size, count=0):
    """Pack a 14 by 14 grid from the bottom. Tiles group virtual bytes, not individual txs."""
    cells = min(196, (size * 196 + 500000) // 1000000)
    if size and not cells:
        cells = 1
    used = bytearray(196)
    boundary = max(0, cells - 56)
    for i in range(cells):
        # Keep the lower tiles stable and repack the top as the projection changes.
        if i == boundary:
            seed ^= count
        if used[i]:
            continue
        row, x = divmod(i, 14)
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        width = min((1, 1, 1, 2, 2, 2, 3, 4)[seed >> 29], 14 - x)
        while width > 1 and (
            i + 14 * (width - 1) + width > cells
            or any(used[i + j + 14 * k] for j in range(width) for k in range(width))
        ):
            width -= 1
        for k in range(width):
            for j in range(width):
                used[i + j + 14 * k] = 1
        yield x, 14 - row - width, width, (seed >> 21) % 7
