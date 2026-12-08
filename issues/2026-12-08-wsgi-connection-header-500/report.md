# Issue: Rejected requests returned 500 when the app set a `Connection` header

Spec: `2026-12-08-vercel-wsgi` (found during task 2.1, before any review)

## Summary
The first WSGI version set `Connection: close` on early rejections (403, 413, 400). With the standard `wsgiref` server, each of those responses became a 500.

## Impact
- Every early rejection of the local server would return 500. The Host check, the body-size limit and the `Transfer-Encoding` check were all affected.
- Severity: high for the work in progress. The defect was found before review and never shipped.

## Reproduction
- Run the app through a real `wsgiref` handler (`wsgiref.simple_server` with `ServerHandler`) and send a request with a disallowed Host.
- Expected: 403 `BAD_HOST`. Observed: `HTTP/1.0 500`.
- Tests that encode it: `tests/test_wsgi_wsgiref.py`, `WsgirefRequestTests` (line 88), which runs the app through a real `wsgiref` handler.

## Investigation
- PEP 3333 forbids a WSGI application from setting hop-by-hop headers (`Connection`, `Keep-Alive`, `Transfer-Encoding` and the others). The server owns connection management.
- `wsgiref`'s `SimpleHandler` turns such a response into a 500.
- The direct-call unit tests passed, because they call the WSGI callable without a server and never see the server's check.
- Ruled out: the routing and the authentication. The failing responses were all early rejections, which set the header.
