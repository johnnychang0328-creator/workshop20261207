# Issue: Static route accepts UNC paths and Windows device names

Spec: `2026-12-07-volunteer-scheduling`

## Summary
The static route built a `Path` from the request before validating it. UNC paths and Windows device names reached `Path.resolve()`.

## Impact
- Security, found by security review cycle 1 (W1). On Windows, `/static///host/share/x` could make the server open an SMB or WebDAV path to another host. That can leak NTLM credentials of the account that runs the server.
- Delta review (Fix Group 4, cycle 1) found that `NUL`, `CON`, `COM1`, and dot-prefixed names also reached `resolve()`.

## Reproduction
- Not executed. This task forbids network requests and real-filesystem probes.
- In-process check: `PureWindowsPath(root) / "//host/share/x"` gives `\\host\share\x`.
- Code reading: `vsched/server.py` rejected only NUL and `\`. Forward slashes were allowed, and `resolve()` ran before the containment check.

## Investigation
- `NUL`, `CON.js`, `COM1`, `LPT9.css`, `.env`, and `...` all matched the old regex.
- The containment check (`is_relative_to`) would have returned 404 for a UNC target. The damage happened earlier, at `resolve()`.
