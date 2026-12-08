# Issue: `--reset` deletes the database before the port is bound

Spec: `2026-12-07-volunteer-scheduling`

## Summary
`--reset` deleted the database before the server bound its port. A second `--reset` launch while another instance held the port deleted live data, then failed with "port in use".

## Impact
- Data loss: signups, waitlist order, suspension lifts, and import history.
- Security review cycle 1 (W3) rated it High.
- The delta review (Fix Group 4, cycle 1) also found that `--db` pointing at a directory was renamed, and that a non-SQLite file was deleted with no check.

## Reproduction
- Not executed in this task. Expected behaviour from code reading: start a second `python app.py --reset` while the port is held. The database is removed before the bind fails.

## Investigation
- The old `app.py` `_reset_database` unlinked `<db>`, `<db>-wal`, and `<db>-shm` before `server.run` bound the socket.
- No check tested the target type or its header.
