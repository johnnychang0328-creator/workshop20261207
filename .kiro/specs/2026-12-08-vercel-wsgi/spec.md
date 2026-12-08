# Vercel 部署改造：WSGI 應用、時區、Host 白名單 (Vercel WSGI)

Source: user request 2026-12-08 and the analysis in `docs/vercel-deployment-analysis.md` (read it first: facts from Vercel docs, SQLite assessment, auth/PII review, DB migration proposal). Vercel error to fix: `[PYTHON_ENTRYPOINT_NOT_FOUND] Found app.py but it does not export a top-level "app", "application", or "handler" variable.`

## Scope of this spec
IN: a WSGI application with the same routes and behaviour, a top-level `app` in `app.py`, `vercel.json`, `requirements.txt`, `.python-version`, Asia/Taipei time, configurable Host allow-list, demo-mode DB path on Vercel, local run unchanged, tests, smoke test, README.
OUT (needs the user's confirmation, see the analysis doc sections 4 and 5.2): migration to a cloud database, any new login mechanism. No business-rule, API-path or front-end changes.

## Context (verified)
- Vercel Python runtime runs WSGI/ASGI apps; entrypoint file `app.py` must define top-level `app` or `application`. File system is read-only; `/tmp` is writable, per-instance and not persistent (so SQLite cannot persist data in production). System env vars: `VERCEL=1`, `VERCEL_ENV`, `VERCEL_URL`, `VERCEL_BRANCH_URL`, `VERCEL_PROJECT_PRODUCTION_URL` (host names without scheme).
- Current server: `vsched/server.py` (774 lines): `http.server` handler class with routes, auth, Host check, static serving, body limit; `make_server`/`run`/`--reset`; used by tests (`make_server(..., clock=...)`, `serve_forever`, `shutdown`, `server_address`), by `tests/ui_smoke/run_ui_smoke.py` and `tools/acceptance/run_capture.py`.

## Decisions

### V1 Architecture: stdlib WSGI, no framework
- New module `vsched/wsgi.py` exposes `create_app(db_path, data_dir=None, clock=None, allowed_hosts=None, demo_mode=False) -> WSGI callable`. It contains the request pipeline moved from `_Handler` in `server.py`: Host check, `Transfer-Encoding` rejection, `Content-Length` validation (`_content_length`), 1 MB body limit (413 before reading the body), route lookup, `_authenticate`, `RuleError` mapping, 500 handling without leaking details, JSON/`_Raw` responses, security headers (`X-Content-Type-Options`, `Cache-Control`, CSP for HTML), static files with the strict allow-list. Route handler functions (`_identities`, `_shifts`, …), `ROUTES`, `_find_route`, `_static_rel_is_allowed`, `_host_is_local` logic stay as they are (move or import; behaviour identical).
- WSGI details to get right:
  - `PATH_INFO` is already percent-decoded by the server: do NOT unquote again (double decoding turns `%252e%252e` into `..`); the strict static allow-list regex still applies to the decoded path and rejects `%`, `..`, `\`, `:`, NUL.
  - Method from `REQUEST_METHOD`; query from `QUERY_STRING`; body from `wsgi.input` read only up to `CONTENT_LENGTH` and only after the length checks; headers from `HTTP_*` (`HTTP_X_ROLE`, `HTTP_X_VOLUNTEER_ID`, `HTTP_HOST`, `HTTP_TRANSFER_ENCODING`, `CONTENT_TYPE`, `CONTENT_LENGTH`).
  - HEAD and OPTIONS keep returning 405 `METHOD_NOT_ALLOWED` as today.
  - Responses: status line `"{code} {phrase}"`, headers as list of tuples, body `[bytes]`; `Content-Length` always set.
  - On a rejected request whose body was not read, the application sends NO connection header: `Connection` is a hop-by-hop header and PEP 3333 reserves it for the server (found during implementation: `wsgiref` replaces such a response by a 500; the app now enforces this with `_check_headers` and tests run the app through a real `wsgiref` handler). The local `wsgiref` server is HTTP/1.0 style and closes after each reply; Vercel manages its own connections (whether it reuses a connection after an unread rejected body is UNVERIFIED locally).
- `vsched/server.py` keeps its public functions `make_server`, `run`, `ResetRefused`, `reconfigure_stdio` and the `--reset` backup logic with the same signatures and behaviour, but serves the WSGI app through `wsgiref.simple_server` (a threading subclass: `socketserver.ThreadingMixIn` + `WSGIServer`, `daemon_threads = True`, `allow_reuse_address = os.name != "nt"`, quiet request logging that writes `METHOD path status` to stderr like today, handler class that does not log bodies). The server object exposes `server_address`, `serve_forever`, `shutdown`, `server_close`, `db_path`, `clock` like today so existing tests and tools keep working. Existing tests must keep passing; any test that reached into private handler internals (`_Handler`) is updated minimally and listed.
- Why not Flask: see analysis doc section 2 (rewrite risk, extra dependency breaks the zero-install local start). The WSGI callable can later be mounted in Flask/any framework unchanged.

### V2 `app.py` entrypoint
- Top-level `app` is a light WSGI callable object (lazy): importing `app` has NO side effects (no DB created, no directory made, nothing read), because tests and tools import `app.py` and must never touch `var/volunteer.db`. On the first request it builds the real WSGI app via `create_app(...)` from the environment and caches it (thread-safe init lock). `application = app` alias is also exported.
- `main(argv)` and the CLI stay exactly as they are (`--host --port --db --open --reset`); local `python app.py` works with no third-party packages.
- Environment configuration (read lazily, in one function `config_from_environ(environ)` in `vsched/config.py`, unit tested):
  - `VSCHED_DB`: SQLite file path. Default: `var/volunteer.db` locally; on Vercel (`VERCEL` set) default `/tmp/volunteer.db`.
  - `VSCHED_TZ`: IANA zone, default `Asia/Taipei`.
  - `VSCHED_ALLOWED_HOSTS`: comma-separated extra host names (no scheme); defaults on Vercel: `VERCEL_URL`, `VERCEL_BRANCH_URL`, `VERCEL_PROJECT_PRODUCTION_URL` values are added automatically. Localhost and IP literals stay allowed as today (needed locally and harmless on Vercel: an IP literal Host cannot be a DNS-rebinding name). Comparison is case-insensitive, port ignored, trailing dot stripped; a host not in the list gets 403 `BAD_HOST` as today.
  - `VSCHED_DEMO_MODE`: `1`/`true` forces demo mode; demo mode is ON automatically when `VERCEL` is set and `DATABASE_URL` is not (there is no cloud DB yet). Demo mode means: DB under `/tmp`, seeded from `data/` on first request of an instance; a notice is returned by a new read-only field in `GET /api/identities`: `{"volunteers": [...], "roles": [...], "demo_mode": true}` (additive; existing consumers ignore it) and the front end shows a one-line banner 「展示模式：資料不會長期保存，請勿輸入真實個資」 when `demo_mode` is true. This banner is the only UI change; it uses `textContent`, is hidden when false, and is covered by the smoke test.
  - `DATABASE_URL`: reserved for the future cloud database; if set, the app refuses to start with a clear error 「尚未支援 DATABASE_URL（資料庫遷移待確認）」 instead of silently using SQLite (prevents a false sense of persistence).
- Seeding on a read-only or fresh `/tmp`: `make_db`/`init_schema` + `seed_if_empty` on first request; failure to open the database returns 500 `INTERNAL` with the generic message and logs the exception to stderr (no path leak).

### V3 Time zone Asia/Taipei
- New `vsched/clock.py` (or in `db.py`): `now()` returns an aware `datetime` in the configured zone; `now_str()` returns `YYYY-MM-DD HH:MM:SS` of that local time. Zone resolution: `zoneinfo.ZoneInfo(name)`; if the zone data is unavailable (Windows without `tzdata`) and the name is `Asia/Taipei`, fall back to fixed `UTC+08:00` (Taiwan has had no DST since 1979, the result is identical); any other unavailable zone raises a clear configuration error. Resolved once per process; testable by injecting the environment.
- All callers of `db.now_str()` keep calling it (signature unchanged); `server.py` backup timestamp (`datetime.now()`) uses the same zone.
- Stored values stay naive local strings `YYYY-MM-DD HH:MM:SS` (Asia/Taipei) so existing data, paper 登記時間 and string comparisons remain valid. The README states that all times are Asia/Taipei.
- Tests: with the process time zone forced to UTC (set `TZ=UTC` and `time.tzset()` where available; on Windows patch the clock source) `now_str()` equals the Taipei time (UTC+8, including the date rollover at 16:00 UTC); fallback path (`ZoneInfo` raising) gives the same; unknown zone name errors; `VSCHED_TZ` override works; boundary: an 08:30 shift is open at 08:29:59 Taipei and ended at 08:30:00 regardless of the process zone.

### V4 Deployment files
- `vercel.json`: `{"$schema": "https://openapi.vercel.sh/vercel.json", "functions": {"app.py": {"includeFiles": "{static/**,data/**}", "excludeFiles": "{tests/**,acceptance/**,tools/**,issues/**,docs/**,.kiro/**,.tmp-verify/**,var/**,**/__pycache__/**}", "maxDuration": 30}}, "rewrites": [{"source": "/(.*)", "destination": "/app"}]}` as a starting point. Verify each key against the current docs (`https://vercel.com/docs/project-configuration/vercel-json`) before finalizing; do not invent keys; if a key is not supported for Python zero-config, say so and use the documented alternative (for example `tool.vercel.entrypoint` in `pyproject.toml`). Because the Python framework presets detect Flask/FastAPI/Django by dependency and our app is plain WSGI, routing "every request to the app" is NOT guaranteed by detection; the explicit rewrite is there for that reason. This cannot be tested locally: the README and the final report list it as UNVERIFIED until the first real deployment, with the exact steps to confirm and what to change if it fails.
- `requirements.txt`: contains only comments (no runtime dependency) and the sentence explaining that the product has none; keep the file because the user asked for it and Vercel documents it as the dependency manifest. Do not add Flask.
- `.python-version`: `3.12` (Vercel default and supported; local development uses 3.14 and the code must stay compatible with 3.12: no 3.13/3.14-only syntax or stdlib; check with `python3.12` if available, otherwise by review and a compile check of syntax features; list the result).
- `.vercelignore`: exclude `acceptance/`, `tools/`, `tests/`, `issues/`, `docs/`, `.kiro/`, `.tmp-verify/`, `var/`, `*.csv`, `*.pdf`, `signups.csv`, `pm回覆.txt`, `產出驗收文件.txt`, `cortex*` so that personal-machine files and delivery documents never go to the build (verify `.vercelignore` semantics in the docs; it uses `.gitignore` syntax).
- `.gitignore` unchanged except additions if needed (`.vercel/`).

### V5 Security and privacy (checked, no new login in this spec)
- Behaviour preserved: role enforcement per route, 401/403 semantics, Host check (now with explicit allow-list), static allow-list, body limit, CSP, no CORS, errors without internals, no request-body logging.
- On Vercel the site is public unless Deployment Protection is enabled: README states this plainly and recommends enabling Vercel Deployment Protection before putting any real roster in; demo data is fictional.
- `/api/identities` remains public by design (needed for the dropdown); in README as a residual risk with the recommendation.
- No secrets in the repo; the only secrets are Vercel environment variables (none required today).

## Constraints
- Python standard library only in the product; Python 3.12 compatible; keep `python app.py` and the CLI flags as they are; `--reset` and backups stay local-only.
- Never open, modify or delete `var/volunteer.db` (user data). Tests use temp dirs/DBs. `import app` must not touch the file system.
- Cortex XDR rules (alert 2026-12-07): foreground commands only; no hidden/background processes; no `Start-Process`/`cmd /c`; servers only in-process inside Python tests/launchers. Node + Playwright (pinned 1.64.1 in git-ignored `.tmp-verify/`, bundled headless Chromium) only in the smoke-test task, which the user already approved for this project; `vercel` CLI, `npm`/`npx vercel`, deployments and any network call to Vercel are NOT run by agents: deployment is done by the user with the README steps.
- Existing 296 tests stay green (changes to tests only where they depended on `_Handler` internals; list them). Max 3 review cycles per group; do not loop on wording: FAIL only for factual errors, behaviour regressions, security problems or unmet requirements.

## Risks
- The WSGI refactor touches the request pipeline that two security reviews approved: regression risk (mitigate with the existing e2e tests, which run against the real HTTP server, plus new WSGI-level tests for hostile paths, double-encoded paths, Host variants, body limits).
- Vercel routing/detection for a framework-less WSGI app is undocumented in the pages read: unverified until a real deployment.
- `wsgiref` is single-purpose and not hardened for the Internet: it is used for local runs only; Vercel runs the WSGI app under its own server.
- Time zone fallback and DST: none in Taiwan, but a non-Taipei `VSCHED_TZ` with DST would shift stored naive strings around transitions; documented as unsupported for production (default only).
