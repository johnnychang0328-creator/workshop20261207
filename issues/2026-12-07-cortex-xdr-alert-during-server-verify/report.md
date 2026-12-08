# Issue: Cortex XDR alert during server verification (task 3.2)

Spec: `2026-12-07-volunteer-scheduling`

## Summary
Cortex XDR raised a behavioural alert (`amsi_malicious_js_activity`, code `c0400067`, dynamic analysis, host application Windows Terminal Host, user `hp`) at 2026-12-07 16:03:07 while an agent verified task 3.2.

## Impact
- Endpoint-protection alert on the user's machine, caused by agent activity. No data loss, no product defect.
- Planned browser smoke test (task 4.2: Node, npm, Playwright, headless Chromium) put on hold, since it is the activity most likely to alert again.

## Reproduction / evidence
- File times: `.tmp-verify/srv.pid`, `srv.out` and `var/test-3-2.db` were written at 16:03:05. `srv.err` at 16:03:06 shows one `GET /api/identities 200`. Alert at 16:03:07.
- Task 3.2's verify step started `python app.py --port 8765 ...` as a background process from the shell (output redirected to files, PID saved), then called it over HTTP on loopback with a second Python process, then stopped it.
- The alert text carries no process name or command line, so the exact trigger is not proven. `node --check static/app.js` (task 1.3) ran earlier and no alert was reported for it.
- The server process (PID 26484) had already exited; `var/test-3-2.db` and `.tmp-verify/srv.*` were removed afterwards.

## Investigation
- Most likely match: a hidden background process started from a shell that then receives loopback HTTP traffic.
- Ruled out: leftover server (not running), data in `var/` (empty).
- Not ruled out: the JavaScript served from `static/app.js` (it builds Blob downloads and sets request headers, patterns that scripting heuristics can dislike), or the shell-wrapper pattern itself.
