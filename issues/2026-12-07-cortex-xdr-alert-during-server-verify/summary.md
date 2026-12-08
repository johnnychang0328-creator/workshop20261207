# Resolution: Cortex XDR alert during server verification (task 3.2)

## Root Cause
Not proven. Best match: task 3.2's verify step started `python app.py` as a background process from the shell and called it over HTTP, and the alert came about two seconds later. The alert has no process name.

## Fix Applied
Workflow restrictions in `.kiro/specs/2026-12-07-volunteer-scheduling/tasks.md` ("Cortex XDR rule" under Global rules) and `decisions.md`:
- No background, hidden or detached processes; every command runs in the foreground.
- No `node`, `npm`, `npx`, Playwright, `wscript`, `cscript`, `mshta` or other script hosts until the user decides.
- The server runs only in-process inside Python tests (`make_server("127.0.0.1", 0, tmp_db)` on a thread), which is how `tests/test_http_e2e.py` and the later checks were done.
- Every delegation prompt after the alert repeated these rules. No further alert was reported through review cycles, fix groups and documentation.
- Task 4.2 (browser smoke test) is on hold, marked `[!]`.

## Prevention
- The rule stays in `tasks.md` Global rules and in the delegation prompts.
- Server verification lives in the unit-test suite (in-process), so no manual background server is needed.
- If the user wants the browser test, first ask the security team to allow-list the project folder or the Node and Playwright paths, or have the user run it manually.
- Note for the workflow steering docs (not changed here): the "long-running commands" guidance in `.kiro/steering/tool-call-optimization.md` suggests hidden `Start-Process` plus log polling. That pattern should not be used on this machine.

## Status
MITIGATED. Trigger unconfirmed; no repeat observed since the rules were applied.
