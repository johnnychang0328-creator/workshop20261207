# Review: Vercel 部署改造：WSGI 應用、時區、Host 白名單 (Vercel WSGI)

## Cycle 1 — 2026-12-08
Reviewing: Groups 1-4 (tasks 1.1, 1.2, 2.0, 2.1, 3.1, 4.1). Baseline for parity: `git show HEAD:vsched/server.py` (`_Handler` at lines 449-583, `make_server` at 684).

Scope: Groups 5-7 (this review gate, the security gate, README) are not reviewed. The changes under `acceptance/`, `tools/acceptance/`, `tests/test_acceptance_builder.py` and `tests/test_facts_guard.py` belong to the acceptance-pack spec and are not judged here.

Method: full unit suite run twice (foreground). Pipeline parity read step by step against the baseline. Four in-process probes on a temporary database (no server, no `var/`). `py_compile` of all changed modules. `python -X utf8 app.py --help`. Reads of stdlib `wsgiref` and `http.server` (Python 3.14.6, the only interpreter installed).

### Critical
- [vsched/wsgi.py:96] (C1, category a) `environ.get("PATH_INFO") or "/"` sends an empty path to the index page. A request line `GET ?x HTTP/1.1` gives 200 with the HTML page. The pre-change handler answered 404 `NOT_FOUND` (`git show HEAD:vsched/server.py`, `urlsplit(self.path).path` at line 493 is `""`, no route matches at line 520). Probed in-process: `PATH_INFO=""` returns `200 OK`. Fix: `environ.get("PATH_INFO", "")`, change the assertion in `tests/test_wsgi_paths.py:90` (it currently enshrines `"/"`), and add a 404 test for an empty target.
- [vsched/wsgi.py:77-87, 219] (C2, category a) Duplicate `X-Role` or `X-Volunteer-Id` headers. wsgiref joins repeated headers with a comma (`C:\Python314\Lib\wsgiref\simple_server.py:102-103`), so `HTTP_X_ROLE` becomes `"captain,captain"` and the request gets 401. The pre-change `_authenticate` read the first value (`git show HEAD:vsched/server.py` line 173, `headers.get("X-Role")`), so it gave 200. Probed: single `captain` gives 200, `captain,captain` gives 401. The exact first-value rule cannot be restored from `environ`, because a single header value that contains a comma looks the same. Fix: record the change as an accepted difference in `decisions.md` (it is stricter and no test sends duplicates), or reject duplicates in the local server before wsgiref joins them.
- [vsched/wsgi.py:77-87] (C3, category a) Underscore header names alias hyphen names. wsgiref maps `name.replace('-', '_').upper()` (`simple_server.py:98-105`), so `X_Role: captain` becomes `HTTP_X_ROLE` and is accepted as the role, and `Transfer_Encoding: chunked` becomes `HTTP_TRANSFER_ENCODING` and is refused with 400. The pre-change server ignored both (`headers.get("X-Role")`, `"Transfer-Encoding" in self.headers`). This creates no new privilege, because any client can already send `X-Role`, but it is a change to the request pipeline. Fix for the local server: override `get_environ` in `_LocalHandler` (`vsched/server.py:41`) to drop header names that contain `_`. Vercel's handling of underscores is UNVERIFIED locally. Alternatively, accept it in `decisions.md`.
- [vsched/wsgi.py:9-19, 216-219] (C4, category a) Request target fragments and absolute form. wsgiref splits only on `?` (`simple_server.py:80-85`), so PATH_INFO keeps `#fragment` and a leading `http://host`. The pre-change code used `urlsplit`, which removes both. Probed: `PATH_INFO="/api/shifts#x"` gives 404 (pre-change 200). `GET http://localhost:8000/api/shifts` also gives 404 (pre-change 200, by reading the same code path). Browsers strip fragments and send origin-form targets, so the reach is limited to hand-written requests. PATH_INFO cannot carry the raw target: a decoded `%23` and a raw `#` are the same string. An exact fix needs the raw request target from the local handler. Otherwise, accept it in `decisions.md`. This is a path-handling change, not a re-opened decision: the recorded decision concerns decoding once.
- [app.py:151-158, 172-177; vsched/config.py:230-233] (C5, category b) A `ConfigError` becomes a public 500 `CONFIG` body containing `str(exc)`. `_invalid_entry` puts the operator's raw `VSCHED_ALLOWED_HOSTS` entry in the message (`{entry.strip()!r}`). Other messages echo `VSCHED_TZ` and `VSCHED_DEMO_MODE` values. Any anonymous visitor sees these values while the deployment is misconfigured, and a mistyped secret would be published. The `_LazyApp` docstring says the messages "contain no secrets", which is not true for these messages (category c). Fix: return a fixed client message (for example 「服務設定有誤，請查看伺服器記錄」) and send `str(exc)` only to `wsgi.errors`. Add a test that a bad `VSCHED_TZ` value does not appear in the response body. The `DATABASE_URL` message is safe as written.

### Warning
- [vsched/server.py:41-60] (W1) Local connections are HTTP/1.0 and close after each reply. `wsgiref.simple_server.WSGIRequestHandler.protocol_version` is `HTTP/1.0` (verified). The pre-change handler used `protocol_version = "HTTP/1.1"` (`git show HEAD:vsched/server.py:450`) and kept connections alive. Spec V1 states this design, so it is a recorded choice, not an unrecorded regression. It is not in the accepted-difference list in the review brief, so the user should confirm it or record it in `decisions.md`. No functional effect in the UI.
- [vsched/server.py:41-60] (W2) The local `Server` response header is now `WSGIServer/0.2 Python/3.14.6` (`simple_server.py:25, 30`, `handlers.py:278-279`). The pre-change value was `vsched` (`git show HEAD:vsched/server.py:451-452`). It reveals the Python version on the local server only. Fix: set `server_software` on the handler's `ServerHandler`, or accept.
- [tests/test_wsgi_runtime.py:146-150, 167-170] (W3) `threading.Barrier(...).wait()` has no timeout. If one worker raises before the barrier, the suite waits forever. `tests/test_signups.py:284` already uses `timeout=30`. Add a timeout.
- [tests/test_clock.py:116-126, 210-212] (W4) On this machine two tests skip for lack of IANA zone data and one skips on Windows (`tzset`). The real `ZoneInfo("Asia/Taipei")` path was therefore not run here, and the "UTC process gives Taipei time" result was checked by injection and by reading. The conversion uses `astimezone(zone)` on an aware UTC value, so the process zone does not enter the result. Run the skipped tests once on Linux or in CI before the first deploy.
- [review scope] (W5) The browser smoke test (`tests/ui_smoke/run_ui_smoke.py`, task 4.1, 10 checks) was not run, by the review rules. The request's "run the existing acceptance tests" is therefore NOT verified by this review. The unit suite includes `tests/test_acceptance_builder.py` and `tests/test_facts_guard.py`, and they pass.

### Suggestion
- [vsched/routes.py:6] Docstring says "`vsched.server` calls into it". The caller is `vsched.wsgi`; `server.py` imports only constants and `create_app`.
- [app.py:5] "Importing this module does no I/O" is slightly too strong: `Path(__file__).resolve()` runs at import (`app.py`, `vsched/config.py:25`, `vsched/routes.py:21`). Reword to "reads and writes no data files".
- [vsched/clock.py:38] The spec (V3) says the zone is "resolved once per process". The code reads `VSCHED_TZ` on each call and caches the zone per name. The behaviour is correct; align the spec wording.
- [tests/test_app_entry.py:257-261] `wait_for_log` polls with `time.sleep(0.02)` for up to 5 s. It is bounded, but an `Event` set in `log_request` would remove the sleep.
- [vsched/config.py:35, 64-91, 207-211] IPv6 entries in `VSCHED_ALLOWED_HOSTS` keep their brackets, but the request host has them removed, so a bracketed entry never matches. Harmless, because IP literals are always accepted. Remove the branch or document it.
- [.vercelignore, spec.md V4] V4 asks for `*.csv`. The code ignores `signups.csv` instead, because `data/paper_signups.csv` is read at runtime (`vsched/importer.py:16, 26`). The deviation is correct and recorded in `decisions.md`; update the spec text to match.
- [decisions.md] Add entries for C2, C3 and C4 (accept or fix) and for W1, so the accepted differences are on record.

### Behaviour parity: pre-change `_Handler` against `vsched/wsgi.py`
| Step | Pre-change (HEAD server.py) | Now (wsgi.py) | Verdict |
|---|---|---|---|
| Host check first, all routes | 499-500 | 216-221 | Same result. Duplicate Host rejected (comma split). Allow-list addition per spec. Acceptable |
| Transfer-Encoding | 502-503, header name exact | 223-224, `HTTP_TRANSFER_ENCODING` | Underscore alias: C3 |
| Content-Length parse | 504-506 | 225-227 | Empty value counts as 0: accepted. Other cases identical |
| 413 before reading | 507-509 | 228-230, test `tests/test_wsgi.py:260` | Acceptable |
| Short body 400 | 510-512 | 231-233 | Acceptable |
| OPTIONS 405, HEAD | 514-515; `_write` skips body for HEAD | 235-236; `_respond` returns `[]` for HEAD (line 145) | Acceptable (HEAD keeps `Content-Length`) |
| Unknown path 404, wrong method 405 | 516-520 | 237-242 | Empty target and fragment/absolute form: C1, C4 |
| Route match | `fullmatch` on raw path, then `unquote` in handlers | `fullmatch` on decoded PATH_INFO, no second decode | Single decode: correct. `%2F` in an id: accepted |
| `_authenticate` | 169-188 | `routes.py` (moved unchanged) via `_Headers` | Duplicate headers: C2. Underscore names: C3 |
| Connection closed in `finally` | 553-555 | `wsgi.py` `_run_route` `finally` | Acceptable |
| RuleError mapping | 541-542 | same | Acceptable |
| 503 BUSY on locked or busy SQLite | 543-546 | same | Acceptable |
| 500 INTERNAL, traceback to stderr | 550-552 | `_log_exception` to `wsgi.errors` | Acceptable |
| JSON headers | 567-568 (`no-store`, `nosniff`, `Content-Length`) | 127-145, same headers | Acceptable |
| Static allow-list and resolve order | 364-392 | `routes.py` unchanged, validation before `resolve` | Acceptable |
| CSV headers and BOM | 330-361 | `routes.py` `_export_csv`, unchanged | Acceptable |
| CSP and Referrer-Policy on HTML | `_HTML_HEADERS` | same dict | Acceptable |
| `Connection: close` on early rejection | sent | not sent (PEP 3333) | Accepted difference |
| Access log `METHOD path status` | `_handle` line 487 | `_LocalHandler.log_request`, query and control characters removed | Acceptable |
| `Server` header | `vsched` | wsgiref value | W2 |
| Keep-alive | HTTP/1.1 | HTTP/1.0 | W1 |
| BrokenPipe and ConnectionReset | ignored in `_handle` | ignored in `wsgiref/handlers.py:139` and `_LocalServer.handle_error` | Acceptable |
| Unknown methods | 501 (no `do_` handler) | 404 or 405 | Accepted difference |
| Empty Content-Length header | 400 | 0 | Accepted difference |
| `/api/identities` `demo_mode` key | absent | present | Accepted difference (additive) |

### Checks (review brief 1-12)
1. Suite run twice: `Ran 516 tests`, `OK (skipped=3)` both times. The three skips are `tests/test_clock.py` `ZoneDataTests` (two, no IANA data on this machine) and `ProcessZoneTests` (one, `tzset` unavailable on Windows). No other skips. Matches the documented reasons.
2. Parity: see table above. Accepted differences confirmed as limited to the list, except that the Server header, keep-alive, and the four Criticals C1 to C4 are not on the list.
3. Path decoding: `PATH_INFO` decoded once (`wsgi.py:89-99`). `unquote` and `quote(` appear only in comments (`Select-String` over `vsched\*.py` and `app.py`). `_path_text` converts latin-1 to UTF-8 with `replace`. Hostile inputs rejected by `_STATIC_REL_RE` and the reserved-name check (`routes.py:364-375`), and `resolve` is reached only after validation (`routes.py:377-384`). Tests: `tests/test_wsgi_paths.py` covers `%2e%2e`, `%252e`, `//host/share`, backslash, NUL, device names, and `forbid_resolve`. Result: acceptable except C1.
4. `app.py`: top-level `app` and `application` (`app.py:191-192`). `import app` has no I/O: `ImportSideEffectTests` (`tests/test_app_entry.py`) guards `open`, `makedirs`, `mkdir`, `replace`, `Path.mkdir` and `sqlite3.connect`. Lazy build under a lock (`_ensure_built`, `app.py:186-190`). Failure not cached, covered by test. `ConfigError` path: C5. CLI unchanged except the two extra keyword arguments and exit 1 for configuration errors. `--help` run: lists the five environment variables. Relative `VSCHED_DB` resolves against the repository root (`app.py:121-124`, `_resolve_db_path`).
5. Time zone. `vsched/clock.py`: `get_zone` (63-84), `now` (86-108), `now_str` (110-124). Fallback to fixed UTC+8 only for `Asia/Taipei` (`_load_zone`, 43-61). Other missing zones raise `ConfigError`. Every `datetime` or `now` hit explained: `clock.py` (definition only); `db.py:130-135` delegates; `server.py:137` backup stamp uses `vclock.now()`; `rules.py:65`, `seed.py:51`, `signups.py:201, 248, 282, 299` default to `db.now_str()`; `importer.py:79, 93` uses `read_clock()` (default `db.now_str`), and `importer.py:245` only parses a stored paper timestamp (input, not "now"). The start-time rule `signups._is_ended` (`signups.py:16-30`) compares Taipei-local strings with `>=`, so 08:29:59 is open and 08:30:00 is ended (`tests/test_signups.py:487`). A UTC process gives Taipei results by construction (W4).
6. Configuration (`vsched/config.py`): host normalisation (URL, case, port, trailing dot, duplicates, wildcard rejected), demo-mode matrix (explicit value wins, otherwise on under Vercel without `DATABASE_URL`), Vercel defaults, `DATABASE_URL` guard (message does not echo the URL). `os.environ` is only read. Messages: C5.
7. Deployment files. `vercel.json` keys: `$schema`, `functions` with `includeFiles`, `excludeFiles`, `maxDuration`, and `rewrites`. `includeFiles` covers `static/**` and `data/**`. `data/paper_signups.csv`, `volunteers.json`, `shifts.json` and `attendance_nov.json` are read at runtime (`importer.py:26`, `seed.py:44-46`). `.vercelignore` excludes the private and delivery patterns and does not list `static`, `data`, `vsched` or `app.py`. `requirements.txt` contains comments only. `.python-version` is `3.12`. `.gitignore` adds `.vercel/`. Consistent with `decisions.md`.
   UNVERIFIED locally (no deployment, no network in this review): the `/app` rewrite destination for a framework-less WSGI app; that framework detection does not claim `app.py`; `includeFiles` bundling for Python; that an empty-comment `requirements.txt` is accepted; the interaction of `.vercelignore` with `includeFiles`; the working directory of the function; and the vercel.com documentation quoted in `decisions.md` (not re-checked here).
8. Python 3.12 compatibility: no 3.13 or 3.14 syntax or stdlib found by grep for `type` statements, `except A, B`, `warnings.deprecated`, `copy.replace`, `TypeIs`, `ReadOnly`, `itertools.batched`, `annotationlib`. Changed modules compile on 3.14. NOT RUN on 3.12: the only installed interpreter is 3.14.6 (`py -0p`). Review by reading only.
9. Front end. `static/app.js`: `showDemoBanner` (lines 637-643) builds the banner with `h()`, which calls `document.createElement`. No `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(` or `https?://` in `static/`. Line counts: `app.js` 666, `style.css` 253, `ui.js` 98, `index.html` 28. `git diff HEAD --stat -- static`: `app.js` +9 and `style.css` +11 only. Banner shown only when `demo_mode === true` (line 654). CSS contrast comment checked: `#7a4100` on `#fdf0d5` is 7.2:1. Correct.
10. Tests. Quality of new suites is good: direct WSGI calls with `forbid_resolve`, a real `wsgiref` handler (`test_wsgi_wsgiref.py`), real loopback servers in-process, `ImportSideEffectTests`, a clock injected through `_utcnow`. Existing tests changed: `tests/test_app.py` only. The changes are justified: keyword arguments added to `server.run` (`allowed_hosts=(), demo_mode=False`), `ENVIRONMENT_NAMES` cleared in `setUp`, and the backup timestamp patch target moved to `vsched.clock.now` (the backup now uses the clock). `tests/test_http_e2e.py` is unchanged. `tests/ui_smoke/run_ui_smoke.py` and `run.mjs` (task 4.1) read, not run. Sleeps: `test_app_entry.py:261` (S), barriers without timeout in `test_wsgi_runtime.py` (W3). No test writes to `/tmp` or `var/` (the `/tmp` path appears only as an expected value after mocking `create_app`). `test_acceptance_builder.py`, `test_facts_guard.py`, `tools/acceptance` belong to the acceptance-pack spec and were not judged. Note for that review: `--allow-stale-facts` was removed from the command line.
11. Hygiene. `git status`: the new vercel files are as listed in the spec. Untracked `.kiro/specs/2026-12-08-acceptance-pack/*`, `issues/2026-12-08-*` and the `acceptance/` changes come from other work in this tree. `var/volunteer.db` last written 15:03:30 (before this review); not opened or modified. `.tmp-verify/` is ignored (`.gitignore:3`). `__pycache__/` ignored (`.gitignore:4`). No `dummy*` files.
12. Product behaviour. `git diff HEAD --stat -- vsched`: only `vsched/db.py` and `vsched/server.py` are changed. `signups.py`, `rules.py`, `reports.py`, `importer.py`, `seed.py` are unchanged. `db.py` diff: the `now_str` body delegates to `clock.now_str()`, and the `datetime` import is replaced by `clock`. No other logic change. `routes.py` (new) holds the moved handlers. Changes versus the old text: `_identities` adds `demo_mode`, `_static` and `_lift_suspension` no longer call `unquote` (intended, task 3.1 addendum a), and `_host_is_local` gains `allowed_hosts`.

### Not run (stated, not silently skipped)
- Browser smoke test and any Node or Playwright run (review rules).
- Python 3.12 execution (not installed).
- The `vercel` CLI, deployments and any network access, including vercel.com documentation re-checks.
- Coverage measurement: no coverage tool was run, so the coverage checklist item below stays unchecked.

### Tests
- [x] All tests passing: 516 tests, OK, 3 skipped (documented), run twice.
- [ ] Test coverage adequate for changes (≥ 80% or project threshold): not measured.
- [ ] No untested critical paths: the empty target, fragment and absolute-form targets, duplicate headers and underscore names have no test (C1 to C4).
- [ ] Edge cases covered: the same gaps, plus the Windows-only skips (W4).

### Dependencies & Skills
- [x] Dependency versions pinned: no dependency added; `requirements.txt` has no package lines.
- [x] Dependencies released ≥7 days ago: not applicable (none added).
- [x] Skills referenced up to date: not applicable.
- [x] No deprecated APIs used: `zoneinfo`, `wsgiref.util.is_hop_by_hop`, `threading`, `HTTPStatus` are current on 3.12 and 3.14.

### Verdict: FAIL
Blocking items: C1 (empty request target answers 200), C2 (duplicate role headers), C3 (underscore header names alias hyphen names), C4 (fragment and absolute-form request targets), and C5 (configuration error text reaches anonymous clients). Each has a fix or an explicit acceptance entry in `decisions.md`. Warnings W1 to W5 do not block by themselves, but W1 needs a user decision.

## Cycle 2 — 2026-12-08
Reviewing: Fix group F1 (F1.1 and F1.2) against the Cycle 1 findings. Verdict rule as in Cycle 1: FAIL only for (a) a behaviour regression against the pre-change server, (b) a security problem, (c) a factual error in comments, docstrings or config that would mislead a deployment, (d) an unmet requirement of the request or the spec, (e) a failing test. Wording, cosmetics and naming are Suggestions.

Method: full unit suite run twice in the foreground, from a detached process with output to a temp log. Run 1 and run 2 each gave `Ran 537 tests`, `OK (skipped=3)`. The three skips are the documented ones: `tests/test_clock.py` `ZoneDataTests.test_fallback_and_real_zone_agree_on_several_instants` and `ZoneDataTests.test_real_zoneinfo_path_gives_taipei_time` (no IANA zone data on this machine), and `ProcessZoneTests.test_result_is_independent_of_process_timezone` (`tzset` not available on Windows). Stdlib source read with `inspect.getsource` on the installed Python 3.14.6. Not run: `app.py` (not even `--help`), node, the browser smoke test, `vercel`, network access. `var/volunteer.db` was not opened; only its metadata was read (LastWriteTime 2026/12/8 15:03:30, the same value as Cycle 1).

### Critical
None.

### Warning
None.

### Suggestion
- [.kiro/specs/2026-12-08-vercel-wsgi/tasks.md:71] The C1 text still states the superseded rule ("a missing or empty `PATH_INFO` is `404 NOT_FOUND` unless `SCRIPT_NAME` is set"). `decisions.md` records the reversal, but a later coder reading `tasks.md` could restore the 404. Add a one-line pointer to the F1.2 decision in that entry.
- [vsched/server.py:83-87] Optional. The local server can see the raw request target in `_LocalHandler`. A local-only check could keep the Cycle 1 result for `GET ?x` (404) without changing the Vercel path. This adds a local-only branch, so it is the architect's choice, not a requirement.
- [app.py:5] Carried from Cycle 1, still open: "Importing this module does no I/O" is not exact. `Path(__file__).resolve()` (app.py:30) reads the file system at import. `ImportSideEffectTests` does not guard `resolve`.

### Fix verification
**C5 (configuration errors) — fixed.**
- The only response that carries the CONFIG code is `app.py:181-188`, which sends the fixed `CONFIG_MESSAGE` (`app.py:35`) and `detail={"reason": exc.reason}`.
- Every `ConfigError` raise passes a constant reason, never operator text: `config.py:33-37` (constants), `config.py:54` (default), `config.py:201` (DATABASE_URL), `config.py:222` (demo mode, the message names only the variable), `clock.py:55` and `clock.py:60` (time zone). Raise sites were listed by search.
- The full exception text goes only to the error stream: `app.py:180` `print(f"CONFIG [{exc.reason}]: {exc}", file=_error_stream(environ))`. `_error_stream` (app.py:149) returns `wsgi.errors`, or stderr if absent.
- The other 500 path, `app.py:189-192`, sends the constant INTERNAL message and prints the traceback to `wsgi.errors`. The same holds for route errors: `wsgi.py:256-292` (`_run_route`), with `_log_exception` (`wsgi.py:174-177`).
- Headers: `error_response` (`wsgi.py:154-171`) and `_respond` (`wsgi.py:133-152`) add only `Content-Type`, `Content-Length`, `X-Content-Type-Options` and `Cache-Control`. No operator value.
- `str(exc)` also appears at `app.py:244`, `264` and `277`. Those prints go to the operator's terminal on the CLI, not to HTTP.
- `normalise_host` rejects `*` anywhere: `config.py:100`.
- Tests: `tests/test_app_entry.py:218-255` (`ConfigErrorLeakTests`) checks four variables (allowed hosts with `*`, time zone, demo mode, `DATABASE_URL`) in body and headers, and checks that the marker appears in the log. `tests/test_config.py:226-266` checks the reason codes.

**W2 (`Server` header) — fixed, and the copied `handle()` is compatible.**
- `server.py:48` sets `server_software = "vsched"` on `_LocalServerHandler` (`server.py:41`). The stdlib reads `server_software` only when the response has no `Server` header (`wsgiref/handlers.py:278-279`), so app responses get `Server: vsched`.
- `server.py:68-70` `version_string()` returns `vsched` for errors that `http.server` writes itself.
- Test: `tests/test_app_entry.py:424`, `450-452` (value `vsched`, and no `Python` or `WSGIServer` in it).
- `_LocalHandler.handle` (`server.py:72-87`) against the installed 3.14.6 `WSGIRequestHandler.handle` (read with `inspect.getsource`): the same 414 check, `parse_request`, `get_environ`, `get_stderr`, `ServerHandler(rfile, wfile, stderr, environ, multithread=False)`, `request_handler` back-pointer, `server.get_app()`. The one change is the handler class. Every name used exists in the 3.12 `wsgiref` API. None is 3.13+ (I checked the list against the 3.13 changes I know of; the 3.12 source is not installed here, so this is by reading, not by running).
- `_LocalHandler.log_request` (`server.py:89-102`) reads `self.path` with `getattr`, so a request that fails in `parse_request` gets a reply and a log line (the extra fix found by the coder).

**W3 (test timeouts) — fixed.**
- `tests/test_wsgi_runtime.py:150` and `:171` use `barrier.wait(timeout=10)`.
- The joins have timeouts (`join(30)` and `join(60)`), and each test asserts that no worker is still alive, and that every worker finished (`replies` has no `None`).
- `tests/test_app_entry.py` (live server setup) keeps its bounded `wait_for_log` polling. See the Cycle 1 Suggestion.

**C1 reversal (empty `PATH_INFO` is the root) — judged sound. Not a FAIL.**
- Code: `wsgi.py:102` `raw = environ.get("PATH_INFO") or "/"`. `SCRIPT_NAME` is not read.
- Routing: `routes.py:432` is the only pattern that matches `/` (`GET` to `_index`, `routes.py:398`). `routes.py:433` needs the `/static/` prefix, and no `/api/...` pattern matches `/`. An empty `PATH_INFO` can therefore reach only the index page, which is a constant file.
- Host check: `_dispatch` runs `_host_is_local` (`wsgi.py:232`) before `_path_text` (`wsgi.py:249`). The path does not affect the Host check. Test: `tests/test_wsgi.py:396-401`.
- Method: `_find_route` (`routes.py:437-447`) allows only `GET` for `/`. POST gives 405 (`tests/test_wsgi.py:392-394`). OPTIONS gets 405 before routing. HEAD gets 405, as `GET /` does.
- Query strings are not read by the index handler.
- Vercel cases: `PATH_INFO=""` gives `/` and then 200 index. `PATH_INFO="/"` gives 200 index. Tests: `tests/test_wsgi.py:370-389`, `tests/test_wsgi_paths.py:92-109`, and `tests/test_app_entry.py:400-409` through the real server.
- Reasoning: the WSGI environ has no raw target. `GET /` and `GET ?x` both give an empty `PATH_INFO` with an empty `SCRIPT_NAME`, so no environ-only rule can return 404 for one and 200 for the other. Mapping empty to root keeps the site root safe on either Vercel behaviour. The architect's reasoning is sound.
- The deviation is `GET ?x` now returns the index (pre-change: 404). Origin-form request targets always start with `/`, so only a hand-written request can produce this. It is recorded in `decisions.md`, with the same status as the accepted C2 to C4.

### Python 3.12 compatibility
- `ast.parse(..., feature_version=(3, 12))` passes on 23 changed modules (`app.py`, `vsched/*.py`, and the changed test modules).
- Search for 3.13+ names and syntax (`warnings.deprecated`, `copy.replace`, `TypeIs`, `ReadOnly`, `itertools.batched`, `process_cpu_count`, `Path.from_uri`, `type` statements, `except*`): no hits.
- `Path.is_relative_to` (`routes.py:387`) dates from 3.9.
- Not run on 3.12: only Python 3.14.6 is installed (`py -0p`).

### Hygiene
- `git status --short` (read only): the changed and new files match the spec. The acceptance-pack and `issues/` items belong to other work.
- `var/`: unchanged (metadata as above).
- Test grep: `/tmp/volunteer.db` at `tests/test_app_entry.py:133` and `:138` and `tests/test_config.py:45` is only an expected value, and `create_app` is patched at `tests/test_app_entry.py:135`. `tests/test_app.py:88`, `:107` and `:511` pass a path to `server.run`, which `_AppTestCase` patches (`tests/test_app.py:60`). `tests/test_app.py:197` uses a temp database. No new test writes to `/tmp` or `var/`. The acceptance builder tests belong to the acceptance-pack spec and were not read line by line.

### Tests
- [x] All tests passing: 537 tests, OK, skipped=3, run twice.
- [ ] Test coverage adequate for changes: not measured (unchanged from Cycle 1).
- [x] No untested critical paths in F1: the empty-target root and the configuration leak are tested.
- [x] Edge cases: the C2 to C4 gaps are accepted (recorded), and W4 remains open.

### Dependencies & Skills
- [x] No dependency added or changed in F1.
- [x] No deprecated API found in the changed code.

### Verdict: PASS
No Critical findings. No Warning findings. The fixes for C5, W2 and W3 are verified, and the C1 reversal is sound and recorded. Suggestions are optional.
