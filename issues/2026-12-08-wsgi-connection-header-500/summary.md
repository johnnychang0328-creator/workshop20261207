# Resolution: Rejected requests returned 500 when the app set a `Connection` header

Spec: `2026-12-08-vercel-wsgi` (found during task 2.1)

## Root Cause
`Connection` is a hop-by-hop header. A WSGI application must not set it, because the server decides the connection handling. The first version set it on early rejections, and `wsgiref` replaced each of those responses with a 500.

## Fix Applied
- `vsched/wsgi.py`: the app sets no hop-by-hop header. `_check_headers` (around lines 114-130) raises `RuntimeError` if a response would contain one or a non-string header, so a regression fails in the unit tests instead of as a 500 on the wire. `is_hop_by_hop` from `wsgiref.util` decides which names are refused.
- `tests/test_wsgi_wsgiref.py`: `WsgirefRequestTests` runs the app through a real `wsgiref` handler. `HopByHopScanTests` checks that no response from a set of representative requests carries a hop-by-hop header. `HopByHopGuardTests` checks that every hop-by-hop name is refused in any letter case.

## Prevention
- The tests in `tests/test_wsgi_wsgiref.py` fail if a hop-by-hop header returns, because the real server path is exercised.
- `_check_headers` makes the refusal explicit at the application layer.
- Lessons Learned below.

## Status
RESOLVED

## Lessons Learned
- **Pattern**: A WSGI application can pass every direct call and still fail under a real server. The server adds rules of its own (PEP 3333 hop-by-hop headers, header typing) that a direct call never checks.
- **Detection**: Run each WSGI application through at least one real server implementation (`wsgiref`, or the target server) in the test suite, and scan the responses for forbidden headers.
- **Best Practice**: Do not set hop-by-hop headers in a WSGI response. Let the server manage connections. Add a guard that raises when such a header is about to be emitted.

## Knowledge Base Updates
- [ ] Update tech.md: `docs/tech.md`, add the PEP 3333 hop-by-hop rule to a WSGI section, with the `wsgiref.util.is_hop_by_hop` helper. No steering doc or skill covers WSGI yet.
