# Issue: Sign-up timestamp read before the write lock

Spec: `2026-12-07-volunteer-scheduling`

## Summary
`sign_up` read the clock before it took the write lock, so waitlist order could disagree with commit order.

## Impact
- Waitlist positions could be wrong. Two volunteers could both be shown position 1.
- Severity: medium. Capacity was never exceeded.

## Reproduction
- Found by the HTTP end-to-end work (task 4.1).
- In-process, with a patched clock: V002 created at `12:00:02` got position 1, and V003 created at `12:00:01` also got position 1. The roster showed V003=1, V002=2.
- The race needs two sign-ups that read the clock on either side of a second boundary and then commit in reverse order. The e2e race test did not hit it in 4 runs.

## Investigation
- `vsched/signups.py` read `db.now_str()` before `db.tx` (which runs `BEGIN IMMEDIATE`).
- `cancel` and `fill_open_seats` set `cancelled_at` and `promoted_at` only. Neither timestamp decides order, so neither needed a change.
