"""SQLite reservation store for a single event."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import time
from uuid import uuid4


SEAT_COUNT = 500
HOLD_SECONDS = 5 * 60
BUSY_TIMEOUT_SECONDS = 30


class EventNotOpen(Exception):
    """The event is still closed to holds."""


@dataclass(frozen=True)
class Reservation:
    seat_id: int
    hold_token: str
    expires_at: float | None  # Unix timestamp, or None once confirmed.


class SeatHolds:
    def __init__(
        self, database: str | Path, *, opens_at: float, clock: Callable[[], float] = time
    ) -> None:
        self._database = database
        self._opens_at = opens_at
        self._clock = clock

        with closing(sqlite3.connect(self._database, timeout=BUSY_TIMEOUT_SECONDS)) as connection:
            connection.execute("PRAGMA journal_mode = WAL").fetchone()

        with self._write_transaction() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS seats (
                    seat_id INTEGER PRIMARY KEY,
                    person_id TEXT UNIQUE,
                    hold_token TEXT UNIQUE,
                    expires_at REAL,
                    CHECK (
                        (person_id IS NULL AND hold_token IS NULL AND expires_at IS NULL)
                        OR (person_id IS NOT NULL AND hold_token IS NOT NULL)
                    )
                )
            """)
            connection.executemany(
                "INSERT INTO seats (seat_id) VALUES (?) ON CONFLICT (seat_id) DO NOTHING",
                ((seat_id,) for seat_id in range(1, SEAT_COUNT + 1)),
            )

    @contextmanager
    def _write_transaction(self) -> Iterator[sqlite3.Connection]:
        with (
            closing(sqlite3.connect(self._database, timeout=BUSY_TIMEOUT_SECONDS)) as connection,
            connection,
        ):
            connection.execute("BEGIN IMMEDIATE")
            yield connection

    def hold(self, person_id: str) -> Reservation | None:
        """Return the person's reservation, or None when all seats are taken."""
        with self._write_transaction() as connection:
            now = self._clock()
            if now < self._opens_at:
                raise EventNotOpen

            connection.execute("""
                UPDATE seats SET person_id = NULL, hold_token = NULL, expires_at = NULL
                WHERE expires_at <= ?
            """, (now,))
            existing = connection.execute("""
                SELECT seat_id, hold_token, expires_at FROM seats WHERE person_id = ?
            """, (person_id,)).fetchone()
            if existing is not None:
                return Reservation(*existing)

            free_seat = connection.execute("""
                SELECT seat_id FROM seats WHERE person_id IS NULL ORDER BY seat_id LIMIT 1
            """).fetchone()
            if free_seat is None:
                return None

            seat_id = free_seat[0]
            hold_token = uuid4().hex
            expires_at = now + HOLD_SECONDS
            connection.execute("""
                UPDATE seats SET person_id = ?, hold_token = ?, expires_at = ?
                WHERE seat_id = ?
            """, (person_id, hold_token, expires_at, seat_id))
            return Reservation(seat_id, hold_token, expires_at)

    def confirm(self, person_id: str, hold_token: str) -> bool:
        """Confirm an unexpired hold belonging to this person, including retries."""
        with self._write_transaction() as connection:
            result = connection.execute("""
                UPDATE seats SET expires_at = NULL
                WHERE person_id = ? AND hold_token = ?
                  AND (expires_at IS NULL OR expires_at > ?)
            """, (person_id, hold_token, self._clock()))
            return result.rowcount == 1
