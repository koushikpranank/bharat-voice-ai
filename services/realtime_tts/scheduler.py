"""Single inference lane, FIFO rotation between calls, finite queues and turn invalidation."""
import asyncio
import threading
import time
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from services.realtime_tts.engine import InferenceCancelled, PhraseBudgetExceeded


class Rejected(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass
class Turn:
    key: tuple
    number: int
    voice: str = "srinivas"
    seed: int | None = None
    cancel: threading.Event = field(default_factory=threading.Event)
    touched: float = field(default_factory=time.monotonic)
    serving: bool = True


@dataclass
class Job:
    turn: Turn
    text: str
    delivery: str
    previous: str | None
    future: asyncio.Future
    enqueued: float = field(default_factory=time.monotonic)


class Scheduler:
    def __init__(self, engine, *, max_pending=32, max_wait=.5, max_calls=64, idle_ttl=120):
        self.engine = engine
        self.max_pending, self.max_wait = max_pending, max_wait
        self.max_calls, self.idle_ttl = max_calls, idle_ttl
        self.turns, self.pending = {}, OrderedDict()
        self.wake = asyncio.Event()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tts-inference")
        self.runner = None
        self.active = None
        self.counts = Counter()
        self.queue_ms, self.render_ms = [], []
        self.last_delivery = {}

    async def start(self):
        self.runner = asyncio.create_task(self.run())

    def begin(self, key, number, voice="srinivas", seed=None):
        now = time.monotonic()
        for old_key, old in list(self.turns.items()):
            if not old.serving and now - old.touched > self.idle_ttl:
                self.turns.pop(old_key)
                self.last_delivery.pop(old_key, None)
        old = self.turns.get(key)
        if old and number <= old.number:
            raise Rejected("stale_turn")
        if not old and (len(self.turns) >= self.max_calls * 4 or
                        sum(turn.serving for turn in self.turns.values()) >= self.max_calls):
            raise Rejected("call_capacity")
        if old:
            self.stop(old)
            if old.voice != voice or old.seed != seed:
                self.last_delivery.pop(key, None)
        turn = Turn(key, number, voice, seed)
        self.turns[key] = turn
        return turn

    def stop(self, turn, *, count=True):
        if count and not turn.cancel.is_set():
            self.counts["interrupts"] += 1
        turn.cancel.set()
        turn.touched = time.monotonic()
        job = self.pending.get(turn.key)
        if job and job.turn is turn:
            self.pending.pop(turn.key)
            if not job.future.done():
                job.future.set_exception(Rejected("cancelled"))

    def interrupt(self, key, number):
        turn = self.turns.get(key)
        if turn and turn.number <= number:
            self.stop(turn)
            # A delayed request with this turn number can never resurrect its audio.
            turn.number = number
        elif not turn:
            tombstone = self.begin(key, number)
            self.stop(tombstone)
            tombstone.serving = False

    def finish(self, turn):
        turn.serving = False
        turn.touched = time.monotonic()

    async def submit(self, turn, text, delivery):
        if turn.cancel.is_set():
            raise Rejected("cancelled")
        if turn.key in self.pending:
            raise Rejected("call_already_queued")
        if len(self.pending) >= self.max_pending:
            self.counts["queue_full"] += 1
            raise Rejected("queue_full")
        future = asyncio.get_running_loop().create_future()
        job = Job(turn, text, delivery, self.last_delivery.get(turn.key), future)
        self.pending[turn.key] = job
        self.wake.set()

        def expire():
            if self.pending.get(turn.key) is job:
                self.pending.pop(turn.key)
                self.counts["queue_deadline"] += 1
                if not future.done():
                    future.set_exception(Rejected("queue_deadline"))

        deadline = asyncio.get_running_loop().call_later(self.max_wait, expire)
        try:
            return await asyncio.wait_for(asyncio.shield(future), self.max_wait + 30)
        except (asyncio.CancelledError, TimeoutError):
            self.stop(turn)
            if not future.done():
                future.cancel()
            elif not future.cancelled():
                future.exception()
            raise
        finally:
            deadline.cancel()

    async def run(self):
        while True:
            await self.wake.wait()
            if not self.pending:
                self.wake.clear()
                continue
            _, job = self.pending.popitem(last=False)
            wait = time.monotonic() - job.enqueued
            if job.future.done():
                continue
            if job.turn.cancel.is_set() or wait > self.max_wait:
                code = "cancelled" if job.turn.cancel.is_set() else "queue_deadline"
                self.counts[code] += 1
                job.future.set_exception(Rejected(code))
                continue
            self.active = job
            start = time.monotonic()
            try:
                arguments = (job.text, job.delivery, job.turn.cancel, job.previous, job.turn.voice)
                if job.turn.seed is not None:
                    arguments += (job.turn.seed,)
                audio = await asyncio.get_running_loop().run_in_executor(
                    self.executor, self.engine.render, *arguments)
                if job.turn.cancel.is_set():
                    raise InferenceCancelled()
                elapsed = time.monotonic() - start
                self.queue_ms = (self.queue_ms + [wait * 1000])[-1024:]
                self.render_ms = (self.render_ms + [elapsed * 1000])[-1024:]
                self.last_delivery[job.turn.key] = job.delivery
                self.counts["generated"] += 1
                if not job.future.done():
                    job.future.set_result((audio, wait * 1000, elapsed * 1000))
            except InferenceCancelled:
                self.counts["cancelled"] += 1
                if not job.future.done():
                    job.future.set_exception(Rejected("cancelled"))
            except PhraseBudgetExceeded:
                self.counts["phrase_budget"] += 1
                if not job.future.done():
                    job.future.set_exception(Rejected("phrase_budget"))
            except Exception:
                self.counts["failed"] += 1
                if not job.future.done():
                    job.future.set_exception(Rejected("inference_failed"))
            finally:
                self.active = None

    async def close(self):
        for turn in self.turns.values():
            self.stop(turn)
        if self.runner:
            self.runner.cancel()
            await asyncio.gather(self.runner, return_exceptions=True)
        self.executor.shutdown(wait=True, cancel_futures=True)
