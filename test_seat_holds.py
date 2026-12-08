import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from seat_holds import EventNotOpen, Reservation, SeatHolds


class SeatHoldTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.database = Path(directory) / "event.sqlite3"
        self.now = 36_000
        self.store = SeatHolds(self.database, opens_at=36_000, clock=lambda: self.now)

    def test_hold_expires_and_confirmation_survives_reopening(self) -> None:
        self.now = 35_999
        with self.assertRaises(EventNotOpen):
            self.store.hold("ada")

        self.now = 36_000
        hold = self.store.hold("ada")
        self.assertIsNotNone(hold)
        self.assertEqual(hold.expires_at, 36_300)
        self.now = 36_299
        self.assertEqual(self.store.hold("ada"), hold)
        self.assertFalse(self.store.confirm("other-person", hold.hold_token))

        self.now = 36_300
        self.assertFalse(self.store.confirm("ada", hold.hold_token))
        replacement = self.store.hold("ada")
        self.assertIsNotNone(replacement)
        self.assertEqual(replacement.seat_id, hold.seat_id)
        self.assertNotEqual(replacement.hold_token, hold.hold_token)
        self.assertFalse(self.store.confirm("ada", hold.hold_token))
        self.assertTrue(self.store.confirm("ada", replacement.hold_token))

        self.now = 37_000
        reopened = SeatHolds(self.database, opens_at=36_000, clock=lambda: self.now)
        self.assertEqual(
            reopened.hold("ada"), Reservation(hold.seat_id, replacement.hold_token, None)
        )
        self.assertTrue(reopened.confirm("ada", replacement.hold_token))

    def test_concurrent_requests_sell_500_distinct_seats_to_500_people(self) -> None:
        workers = 12
        starting_line = Barrier(workers)
        people = [f"person-{index}" for index in range(510)]
        requests = [person for person in people for _ in range(2)]

        def book(request: tuple[int, str]) -> int | None:
            index, person = request
            if index < workers:
                starting_line.wait(timeout=10)
            reservation = self.store.hold(person)
            if reservation is None:
                return None
            self.assertTrue(self.store.confirm(person, reservation.hold_token))
            return reservation.seat_id

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(book, enumerate(requests)))

        self.assertEqual(results[::2], results[1::2])
        sold_seats = [seat for seat in results[::2] if seat is not None]
        self.assertEqual(len(sold_seats), 500)
        self.assertEqual(set(sold_seats), set(range(1, 501)))
        self.assertIsNone(self.store.hold("late-arrival"))


if __name__ == "__main__":
    unittest.main()
