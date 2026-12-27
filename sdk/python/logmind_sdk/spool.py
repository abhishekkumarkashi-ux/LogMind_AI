"""Single-client, bounded local storage for serialized events awaiting a receipt."""

import hashlib
import json
import sqlite3
from collections import deque
from pathlib import Path


class Spool:
    def __init__(self, path, destination, capacity):
        path = Path(path).expanduser().resolve()
        if any(part.lower().startswith("onedrive") for part in path.parts):
            raise ValueError("Keep the spool outside synchronized folders")
        self.db = sqlite3.connect(path, timeout=0, check_same_thread=False)
        self.capacity = capacity
        self.ids = deque()
        try:
            self.db.execute("PRAGMA locking_mode=EXCLUSIVE")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("BEGIN EXCLUSIVE")
            tables = self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            names = {row[0] for row in tables}
            scope = hashlib.sha256(json.dumps(destination).encode()).digest()
            if not names:
                self.db.execute("CREATE TABLE logmind_destination (scope BLOB NOT NULL)")
                self.db.execute("INSERT INTO logmind_destination VALUES (?)", (scope,))
                self.db.execute("CREATE TABLE outbox (id INTEGER PRIMARY KEY, body BLOB NOT NULL)")
            elif names != {"logmind_destination", "outbox"} or self.db.execute(
                "SELECT scope FROM logmind_destination"
            ).fetchone() != (scope,):
                raise ValueError("Choose a dedicated spool for this server, service and API key")
            self.size = self.db.execute("SELECT count(*) FROM outbox").fetchone()[0]
            if self.size > capacity:
                raise ValueError("Increase capacity to recover all queued events")
            self.db.commit()
        except BaseException:
            self.db.close()
            raise

    def recover(self):
        for row_id, body in self.db.execute("SELECT id, body FROM outbox ORDER BY id"):
            self.ids.append(row_id)
            yield body

    def append(self, body):
        if self.size >= self.capacity:
            return False
        with self.db:
            row = self.db.execute("INSERT INTO outbox(body) VALUES (?)", (body,))
        self.ids.append(row.lastrowid)
        self.size += 1
        return True

    def finish(self, count, delivered):
        rows = [(self.ids.popleft(),) for _ in range(count)]
        if delivered:
            with self.db:
                self.db.executemany("DELETE FROM outbox WHERE id=?", rows)
            self.size -= count
