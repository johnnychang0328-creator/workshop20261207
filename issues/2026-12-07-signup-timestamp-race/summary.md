# Resolution: Sign-up timestamp read before the write lock

Spec: `2026-12-07-volunteer-scheduling` (Fix F1.1)

## Root Cause
- `sign_up` called `db.now_str()` outside `db.tx`. The timestamp was taken before `BEGIN IMMEDIATE`, so `(created_at, id)` order could differ from commit order.

## Fix Applied
- `vsched/signups.py` `sign_up` (lines 49-50): when `created_at` is `None`, the timestamp is now read inside `with db.tx(conn):`. A caller-supplied `created_at` (paper import) is stored unchanged.

## Prevention
- `SignUpClockTests.test_clock_is_read_while_the_write_transaction_is_open` in `tests/test_signups.py` (line 435) checks that the clock is read while the write transaction is open.
- `test_sequential_sign_ups_on_full_shift_rank_in_clock_order` (line 448) runs its sign-ups one at a time, so it does not guard the race by itself.
- `ConcurrencyTests` in `tests/test_signups.py` (line 271) still passes.

## Lessons Learned
- **Pattern**: A time or sequence value that decides ordering is read outside the transaction that writes it.
- **Detection**: Assert that the clock is read while the write transaction is open.
- **Best Practice**: Read any time or sequence value that decides ordering inside the same transaction that writes it.

## Knowledge Base Updates
- [ ] Update tech.md: `docs/tech.md` — add "ordering values are read inside the write transaction" under "### SQLite" (line 17)

## Status
RESOLVED
