# Resolution: Static route accepts UNC paths and Windows device names

Spec: `2026-12-07-volunteer-scheduling` (Fix F4.1 and F5.1)

## Root Cause
- The static route built and resolved a `Path` from request data before validating it. The old regex allowed `/`, device names, and segments that start with a dot.

## Fix Applied
- `vsched/server.py` `_STATIC_REL_RE` (line 327) and `_static_rel_is_allowed` (around lines 333-343): allow-list of segments `[A-Za-z0-9][A-Za-z0-9._-]*` joined by single `/`, max 200 characters. This rejects `..`, dot-prefixed names, and UNC forms.
- Same function: rejects any segment whose text before the first `.` is `CON`, `PRN`, `AUX`, `NUL`, `COM0`-`COM9`, or `LPT0`-`LPT9` (case-insensitive).
- `vsched/server.py` `_static_response` (line 346): calls the check before any `Path` operation. `resolve()`, `is_relative_to()`, and the extension allow-list stay as second and third layers.

## Prevention
- `StaticPathTests.test_rejected_static_paths_are_404_and_never_reach_path_resolve` in `tests/test_http_e2e.py` (line 433): hostile paths return 404, and `Path.resolve` is never called. The `REJECTED` list (lines 418-428) includes `/static/NUL`, `/static/nul.js`, `/static/CON.css`, `/static/dir/NUL`, and `/static/.env`.
- `test_resolve_patch_is_effective` (line 444): a positive control that proves the `resolve` patch works.
- `test_valid_static_paths_still_serve` (line 453): real assets still load.

## Lessons Learned
- **Pattern**: Request data becomes a filesystem path before it is validated.
- **Detection**: Patch `Path.resolve` and assert it is never called for hostile input.
- **Best Practice**: On Windows, validate request paths with an allow-list before building a `Path`. `Path(root) / "//host/share"` becomes a UNC path.

## Status
RESOLVED
