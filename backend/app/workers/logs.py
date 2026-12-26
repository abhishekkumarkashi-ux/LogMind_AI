import asyncio
import logging

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models.logs import Log, PendingLog
from app.services.log_processing import derive

logger = logging.getLogger(__name__)


async def process_batch(engine: AsyncEngine) -> int:
    async with AsyncSession(engine) as db:
        rows = (
            await db.execute(
                select(Log.id, Log.message, Log.error_type)
                .join(PendingLog)
                .order_by(PendingLog.log_id)
                .limit(engine.get_execution_options().get("log_batch_size", 64))
            )
        ).all()
        if not rows:
            return 0
        updates = []
        for row in rows:
            normalized, fingerprint = derive(row.message, row.error_type)
            updates.append(
                {"id": row.id, "normalized_message": normalized, "fingerprint": fingerprint}
            )
        await db.execute(update(Log), updates)
        await db.execute(delete(PendingLog).where(PendingLog.log_id.in_([row.id for row in rows])))
        await db.commit()
        return len(rows)


class LogWorker:
    """SQLite owns the work list. One coalesced wake-up is sufficient for any number of commits."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine
        self.queue: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
        self.closing = False
        self.task: asyncio.Task[None] | None = None

    def notify(self) -> None:
        if not self.queue.full():
            self.queue.put_nowait(None)

    def start(self) -> None:
        self.notify()
        self.task = asyncio.create_task(self.run(), name="log-processing")

    async def run(self) -> None:
        delay = 0.1
        while True:
            await self.queue.get()
            try:
                while await process_batch(self.engine):
                    delay = 0.1
                    await asyncio.sleep(0)
            except Exception as exc:
                # SQL exception strings can contain bound values.
                logger.warning("Log processing deferred (%s)", type(exc).__name__)
                if not self.closing:
                    await asyncio.sleep(delay)
                    delay = min(5, 2 * delay)
                    self.notify()
            finally:
                self.queue.task_done()
            if self.closing and self.queue.empty():
                return

    async def close(self) -> None:
        self.closing = True
        if self.task:
            self.notify()
            try:
                await asyncio.wait_for(self.task, timeout=8)
            except TimeoutError:
                logger.warning("Drain timed out. Remaining log jobs will resume on startup.")
