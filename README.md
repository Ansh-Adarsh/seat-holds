# Seat holds

A Python and SQLite prototype for a 500-seat event. Each person can hold one seat for five minutes and confirm it with their hold token. Start with [DESIGN.md](DESIGN.md) for the data model, request flow, and tradeoff.

Run the prototype through its two tests with Python 3.11 or newer. It uses the standard library and a temporary database.

```sh
python -m unittest -v
```

The tests cover the opening time, retries, expiry at the five-minute boundary, confirmation across a database reopen, and 510 people competing for 500 seats with duplicate requests.
