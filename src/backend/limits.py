"""How much scoring work the API takes on at once.

These are the budgets inside the process. The rate, connection and time limits
at the edge are in src/frontend/nginx.conf, and the CPU and memory limits are in
deploy/docker-compose.yml. DEPLOYMENT.md lists all of them in one table.
"""
import asyncio
import os

from fastapi.concurrency import run_in_threadpool

from src.backend.errors import ApiError


def positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name) or default)
    if value < 1:
        raise ValueError(f"{name} must be 1 or more")
    return value


# A record is under 1 KB of JSON.
MAX_BODY_BYTES = positive_int("NADTFE_MAX_BODY_BYTES", 16 * 1024)
MAX_ACTIVE = positive_int("NADTFE_MAX_ACTIVE", 2)
MAX_WAITING = positive_int("NADTFE_MAX_WAITING", 16)
MAX_WAIT_SECONDS = positive_int("NADTFE_MAX_WAIT_SECONDS", 2)


class ScoringGate:
    """Lets a few records be scored at once and a few more wait briefly.

    Anything beyond that is refused before it reaches the model.
    """

    def __init__(self, active: int, waiting: int, wait_seconds: float):
        self.max_waiting = waiting
        self.wait_seconds = wait_seconds
        self.waiting = 0
        self._slots = asyncio.Semaphore(active)

    async def run(self, work, still_wanted):
        """Runs `work` in a worker thread once there is a free slot.

        `still_wanted` is asked right before the work starts.
        """
        await self._enter()
        try:
            if not await still_wanted():
                raise ApiError("busy")  # Nobody is left to read this.
        except BaseException:
            self._slots.release()
            raise
        # A thread can't be interrupted. If the request is cancelled the work
        # carries on by itself and keeps its slot until it is really done.
        task = asyncio.create_task(run_in_threadpool(work))
        task.add_done_callback(self._leave)
        return await asyncio.shield(task)

    async def _enter(self):
        if self._slots.locked() and self.waiting >= self.max_waiting:
            raise ApiError("busy")
        self.waiting += 1
        try:
            async with asyncio.timeout(self.wait_seconds):
                await self._slots.acquire()
        except TimeoutError:
            raise ApiError("busy") from None
        finally:
            self.waiting -= 1

    def _leave(self, task):
        self._slots.release()
        if not task.cancelled():
            task.exception()  # Marks it as seen when the request is already gone.


class BodyLimit:
    """ASGI middleware that stops reading a request body once it is too large."""

    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        seen = 0

        async def limited():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.max_bytes:
                raise ApiError("request_too_large")
            return message

        await self.app(scope, limited, send)
