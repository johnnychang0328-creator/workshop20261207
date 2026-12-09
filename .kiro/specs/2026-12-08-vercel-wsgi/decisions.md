# Decisions: Vercel WSGI deployment

Append-only log. Later tasks add entries at the end.

## 2026-12-08 — Task 1.2: Vercel deployment files (vercel.json, requirements.txt, .python-version, .vercelignore)

**Context**: Spec V4 needs `vercel.json`, `requirements.txt`, `.python-version` and `.vercelignore` for a plain WSGI app with no framework. Vercel's documentation was read on 2026-12-08 (pages below). Some points the docs do not cover for this case, so they are listed separately.

**Doc sources read (2026-12-08)**:
- https://vercel.com/docs/project-configuration/vercel-json (`last_updated: 2026-08-14`): `functions`, `rewrites`, `$schema`.
- https://vercel.com/docs/functions/runtimes/python (`last_updated: 2026-08-12`): entrypoints, dependencies, python version, bundling, `excludeFiles`.
- https://vercel.com/docs/functions/runtimes/python/python-version (`last_updated: 2026-04-10`): `.python-version`.
- https://vercel.com/docs/deployments/vercel-ignore (`last_updated: 2025-03-12`): `.vercelignore`.
- https://vercel.com/docs/functions/configuring-functions/duration (`last_updated: 2026-08-24`): `maxDuration` for Python.
- https://vercel.com/docs/deployments/build-features (default ignored files, read to check overlap).

**Statements relied on (short quotes)**:
- `functions` value keys: "`maxDuration` (optional): ... Set an integer number of seconds between `1` and your plan's maximum limit." `includeFiles` and `excludeFiles` are documented as glob patterns "to match files that should be included/excluded in your Vercel Function" (the vercel-json page adds that the behaviour of Community Runtimes may vary; Python is not one).
- Python entrypoints: `app.py` is in the search list. "The entrypoint file must define one of these top-level names: `app` for most ASGI or WSGI frameworks ... `application` for Django and other WSGI applications". Task 3.1 must export `app`.
- Python `excludeFiles` example uses the key `"app.py"` with a brace glob (`"{tests/**,...,static/**,assets/**}"`), which is the form used in `vercel.json` here.
- Bundling: "By default, Python Vercel Functions include all files from your project that are reachable at build time. There is no automatic tree-shaking for Python." `static/` and `data/` are opened by path at runtime, so they are not reachable from code the bundler can see. This is why `includeFiles` is needed.
- Routing: "Vercel then runs your app as Vercel Functions and routes every request to it". This sentence sits under the framework-preset paragraph ("Vercel detects your framework automatically when it finds a matching dependency in `requirements.txt`, `pyproject.toml`, or `Pipfile`"). For this app no framework is listed, so the detection path does not apply.
- Rewrites: `{ "source": "/(.*)", "destination": "/index.html" }` (SPA example) and `{ "source": "/resize/:width/:height", "destination": "/api/sharp" }` (function example).
- Python version: "**3.12** (default)", "**3.13**", "**3.14**". `.python-version` holds a plain version such as `3.13`. "Vercel uses Python 3.12 when your repository does not define a supported Python version."
- `.vercelignore`: "works similarly to a `.gitignore` file"; "should be placed in the root directory of your project". Negation is shown with a leading `!` after a `/*` allowlist line.
- Default exclusions (build-features page): `.vercel`, `.venv`, `venv`, `__pycache__`, `node_modules`, `.git` and others are already ignored, so `.gitignore` gets `.vercel/` only as local state.

**Decision (files as shipped)**:
1. `vercel.json`: `$schema`; `functions` with one key `app.py`: `includeFiles` `{static/**,data/**}`, `excludeFiles` `{tests/**,acceptance/**,tools/**,issues/**,docs/**,.kiro/**,.tmp-verify/**,var/**,**/__pycache__/**}`, `maxDuration` 30; `rewrites` `[{"source": "/(.*)", "destination": "/app"}]`. No other keys.
2. `requirements.txt`: comment lines only. No runtime dependency. Flask not added (also because listing it would make Vercel detect Flask and use the preset instead of `app.py`).
3. `.python-version`: `3.12`.
4. `.vercelignore`: private and delivery files only (task 1.2 list). `static/`, `data/`, `vsched/`, `app.py` are not ignored.
5. `.gitignore`: appended `.vercel/` under a comment. Existing lines unchanged.
6. `tests/test_deploy_files.py`: 16 static tests (no network, no clock).

**Choices where the docs are silent**:
- **Rewrite destination `/app`.** The docs show function destinations as URL paths such as `/api/sharp`. For a root-level `app.py`, no example exists. `/app` is the URL that matches the file name without extension, the same mapping the docs show for `api/*.js`. The spec's first draft used `/app`. Alternative `/app.py` was not chosen because no doc shows an extension in a destination.
- **`.vercelignore` uses `signups.csv`, not `*.csv`.** The spec V4 text says `*.csv`, but `data/paper_signups.csv` is read at runtime by `vsched/importer.py` (`SAMPLE_FILENAME`). A `*.csv` line would ignore a file the function needs, and the docs do not say how `.vercelignore` interacts with `includeFiles`. The task's explicit list (`signups.csv`) was followed instead.
- **`.vercelignore` includes `需求文檔.txt`** (from the task list). The file is absent in the workspace; the pattern is harmless.
- **`maxDuration` 30** is a value the docs accept (integer, within plan limit). The plan limit is not checked here.

**Not documented (needs a real deployment to confirm)**:
1. Whether a `rewrites` entry to `/app` reaches the Python function for a plain WSGI app with no framework. The "routes every request" sentence belongs to framework-detected apps. The rewrite is the only documented way to send every path to the function, so it stays. If requests return 404, the fallback is the documented `tool.vercel.entrypoint` in `pyproject.toml` (not added in this task).
2. Whether `includeFiles` is honoured for a Python function. The vercel-json page documents the key generically; the Python page documents only `excludeFiles`.
3. Whether a `requirements.txt` that contains only comments is accepted. The docs say dependencies are defined there but do not discuss an empty file.
4. Whether `.vercelignore` and `includeFiles` interact. Avoided by not ignoring any runtime path, and tested locally by `VercelIgnoreTests`.
5. Whether the deployed function's working directory is the project root, so `open("static/...")` and `open("data/...")` resolve. The Python page says the working directory is the project base, but this was not run on Vercel.
6. Whether `app.py` is picked up as the entrypoint without a framework dependency. The docs list `app.py` as a location, so it is likely.

**Tests**: `python -X utf8 -m unittest tests.test_deploy_files -v` → 16 tests, OK. No existing test changed.

**Unfixed suggestions**: none.

## 2026-12-08 — WSGI pipeline: hop-by-hop header defect found and fixed (task 2.1)
**Context**: the first WSGI app set `Connection: close` on early rejections. The architect checked with the real `wsgiref` library: such a response is turned into `HTTP/1.0 500` (PEP 3333 forbids applications from setting hop-by-hop headers). All direct-call unit tests passed because they bypass the server.
**Decision**: the app sets no hop-by-hop header; `_check_headers` raises if one would be emitted; new tests (`tests/test_wsgi_wsgiref.py`) run the app through a real `wsgiref` `SimpleHandler`. The spec bullet in V1 was corrected.
**Lesson**: a WSGI app must be tested through at least one real WSGI server implementation, not only by calling it.
**Path handling**: `PATH_INFO` arrives percent-decoded; the app re-encodes it with `quote(path, safe="/")` before routing so that the unchanged handler `unquote` calls decode exactly once (no double decoding). Task 3.1 removes both together when the old `_Handler` is gone.
**Open (UNVERIFIED locally)**: whether Vercel's server reuses a connection after a rejected request whose body was not read (413/400/403 paths do not drain the body).

## 2026-12-08 — Task 3.1: local server on WSGI, one decoding step, top-level `app`

**Changes**:
- `vsched/server.py`: `_Handler` and `VSchedServer` are gone. `make_server` serves `vsched.wsgi.create_app` through `wsgiref` on threads. Order is unchanged: bind, reset check and backup, then schema and seed.
- Path decoding happens once, in the WSGI server. The `quote(path, safe="/")` round trip in `wsgi.py` and the `unquote` calls in `routes.py` were removed together. `wsgi._path_text` only converts wsgiref's latin-1 text back to UTF-8, with `errors="replace"`, which gives the same text as the old `unquote(raw)`.
- Differences in path behaviour: a raw `%2F` now splits a segment, so it matches no one-segment route. The reply is 404 `NOT_FOUND` with the generic message 「找不到此頁面」, where the old code said 「找不到此報名」 or 「找不到此資料」. Status and code are the same.
- Access log: wsgiref calls `log_request(status)`, and the handler writes `METHOD path status` there. `log_message` is silenced, because it receives the raw request line and that line can contain a query string.
- `CONTENT_LENGTH` may be empty or absent (PEP 3333). wsgiref sets it to "" when the header is missing, and the app treats "" as 0. An explicit empty `Content-Length:` header is therefore accepted as 0, where the old server returned 400. wsgiref cannot tell the two cases apart.
- Unknown methods (spec item f): the app answers. Checked through the real server: PUT, DELETE and FOO on a known path give 405 JSON, an unknown path gives 404 JSON, and HEAD gives 405 as before. wsgiref does not dispatch `do_*` methods, so the 501 page of `http.server` no longer appears. Accepted.
- `make_server` and `run` gained keyword arguments `allowed_hosts=()` and `demo_mode=False`. Their defaults keep the old behaviour. The CLI reads them from `config_from_environ`.
- The CLI refuses to start with exit 1 when `DATABASE_URL` is set or `VSCHED_TZ` is unknown, as spec V2 says for the server.
- `import app` does no I/O. Tested by executing the module source with `open`, `os.makedirs`, `os.mkdir`, `os.replace`, `Path.mkdir` and `sqlite3.connect` patched to fail.

**Verified**: the existing e2e suite passes through the real `wsgiref` server without edits. The early rejections (403, 413, 400) arrive with the right status, and the access line has no query or body.

**Not verified**: Vercel's own routing and connection handling (no deployment was run).

## 2026-12-08 — Review cycle 1 triage (architect)
**Fixed (task F1.1)**: C5 configuration errors must not echo operator values to anonymous clients (generic body + reason code, detail only in the error log); C1 empty `PATH_INFO` is not silently `/` (404 like the old server, root only when `SCRIPT_NAME` is set); W2 the local `Server` header reveals no Python version; W3 barriers in tests get timeouts.
**Accepted, no change**:
- C2 duplicate `X-Role`/`X-Volunteer-Id` headers: WSGI servers join duplicates with a comma, so the request gets 401. The old server took the first value. Rejecting an ambiguous header is the safer behaviour and browsers never send duplicates.
- C3 `wsgiref` maps `X_Role` to `HTTP_X_ROLE` (header names with `_` and `-` are indistinguishable in `environ`). The role header is client-controlled by design (header-based identity is a documented residual risk), so this gives an attacker nothing they do not already have; it matters only if an upstream proxy filters `X-Role` by exact name. On Vercel, how the platform builds `environ` is UNVERIFIED.
- C4 request targets with a fragment (`/api/shifts#x`) or absolute form (`GET http://host/...`): browsers never send a fragment; absolute form appears only in proxy requests. These now get 404 instead of 200.
- W1 the local server is HTTP/1.0 style (closes after each reply): no impact for single-operator local use; recorded in spec V1.
- W4 the real `Asia/Taipei` zone data path is not exercised on this machine (no tz database on Windows, no `tzset`): the fixed UTC+8 fallback runs here; Vercel has zone data. To be run on a Linux machine or CI.
- W5 "the browser acceptance test was not run" was a review-rule limitation (reviewers may not run node): the architect ran `tests/ui_smoke/run_ui_smoke.py` independently after task 4.1: 10 PASS, 0 FAIL, 1 SKIP (6b), `var/volunteer.db` untouched.

## 2026-12-08 — Review C1 reversed: empty PATH_INFO is always the root (task F1.2, architect)

**Context**: Task F1.1 made an empty `PATH_INFO` with an empty `SCRIPT_NAME` a 404, to match the old `http.server` handler on `GET ?x` (review cycle 1, finding C1). The coder noted a risk: PEP 3333 allows `PATH_INFO` to be empty when the request targets the application root, and Vercel's Python adapter may send an empty `PATH_INFO` for `GET /`. If it does, the site root would return 404 on every real visit. Vercel's exact behaviour is not documented and cannot be checked locally.

**Decision**: An empty or missing `PATH_INFO` is always treated as `/`, whatever `SCRIPT_NAME` holds (`vsched/wsgi.py`, `_path_text`). The Host check still runs first, so an empty path with a disallowed Host still gets 403 BAD_HOST. A POST with an empty path gets 405, the same as `POST /`.

**Accepted deviation C1**: a request with an empty target (`GET ?x`) now gets the index page (200, HTML, CSP). The old server gave 404. The index page is the same response that `GET /` gives, so nothing extra is exposed. Browsers never send an empty target.

**Tests**: `tests/test_wsgi.py` — `test_empty_path_info_without_script_name_is_404_not_the_index` removed; new class `RootPathTests` (6 tests) pins the root contract. `tests/test_wsgi_paths.py` — `test_empty_path_info_stays_empty_without_a_script_name` renamed to `test_empty_path_info_is_the_root_path`; `test_empty_path_info_is_the_root_only_under_a_script_name` renamed to `test_non_empty_path_info_is_unchanged_by_script_name`; `test_empty_target_is_404_and_script_name_root_is_the_index` renamed to `test_empty_target_is_the_index_page_with_or_without_script_name`. `tests/test_app_entry.py` — `test_empty_request_target_is_404_through_the_real_server` renamed to `test_empty_request_target_is_the_index_through_the_real_server`.

**UNVERIFIED (Vercel)**: whether Vercel sends an empty `PATH_INFO` for `GET /`. This change cannot break the site root in either case. The rest of the Vercel behaviour in the 1.2 entry above is unchanged.

**Verification**: `python -X utf8 -m unittest tests.test_wsgi tests.test_wsgi_paths tests.test_app_entry` → 103 tests, OK. Full suite (`python -X utf8 -m unittest`) run twice → 537 tests, OK (skipped=3), exit 0. `py_compile vsched/wsgi.py` OK.

## 2026-12-08 — Review cycle 2 result and a note on "no I/O at import"
Cycle 2 PASS (no Critical, no Warning). Suggestion accepted without change: `app.py` computes `ROOT = Path(__file__).resolve().parent` at import time; that is a path computation, it reads no file content and creates or writes nothing, and the test that patches `open`/`makedirs`/`mkdir`/`sqlite3.connect`/`os.replace` to fail proves no creation or write happens at import. The docstring wording "no I/O" is read as "no file or database access".

## 2026-12-08 — Task 7.1: documentation, status and open items

**V1-V5 as decided** (`spec.md` unchanged by this task). Deviations from the text as written, all recorded where they occurred:
- V1 (WSGI, `wsgiref`): the app sends no `Connection` header (found in task 2.1, see above). The local server answers HTTP/1.0 and closes after each reply, not HTTP/1.1 with keep-alive (review W1). A request with an empty target (`GET ?x`) now gets the index page instead of 404 (review C1 reversal, F1.2).
- V2 (`app.py`, configuration): on the WSGI path a `DATABASE_URL` or bad setting gives a 500 `CONFIG` response with a reason code, not a startup error. The CLI still exits 1. The response text is fixed (review C5, F1.1).
- V3 (time zone): the spec says the zone is "resolved once per process". The code reads `VSCHED_TZ` on each call and caches the zone per name. Behaviour is correct. The spec wording should be aligned in the next spec revision (review Cycle 1 suggestion).
- V4 (deployment files): `.vercelignore` lists `signups.csv`, not `*.csv` (entry 1.2 above).
- V5 (security): every control kept. Public exposure is stated in README section 8 (14 points) and section 13. The volunteer cancel reply changed (F2.1, below), which the spec's "only the `demo_mode` field changes" constraint does not cover. README section 13.1 says so.

**Vercel documentation findings.** Sources and quoted statements are listed in the entry for task 1.2 above (`vercel-json`, Python runtime, `python-version`, `vercel-ignore`, `duration`, build features). `docs/vercel-deployment-analysis.md` adds the system environment variables and the storage and Marketplace pages (queried 2026-12-08). No Vercel page was fetched during this task.

**Findings made while writing the documentation (checked against the files):**
- CLI demo mode. `app.py` `main()` passes `cfg.demo_mode` to `server.run`. `cfg.demo_mode` is on when `VERCEL` is set and `DATABASE_URL` is not, so `python app.py` with `VERCEL=1` runs in demo mode. Without `VERCEL`, demo mode needs `VSCHED_DEMO_MODE=1`. README section 13.10 states this.
- Smoke test. `tests/ui_smoke/run.mjs` defines 11 check IDs (1, 2, 3, 4, 5, 6a, 6b, 7, 8, 9, 10). The architect's run in `.tmp-verify/ui-smoke/report.txt` reports 10 PASS and 6b SKIP. The earlier README said "9 PASS". The README now uses the report. The spec's wording "10 checks" counts the same items with 6b excluded.
- `acceptance/facts.json` still holds the 296-test snapshot of commit `09e31d7`. `tools/acceptance/build_pdfs.py` refuses to build (`facts_guard.check`). Not regenerated. README section 12 says so.
- Analysis document errors, corrected: route count 19 to 17 (the `_route(` count in `vsched/routes.py` is 17); the sentence about volunteers and names (now says that the roster is captain-only, `/api/identities` is public by design, and the cancel reply was fixed in F2.1); HTTPS shown as UNVERIFIED instead of "forced"; the log cell now separates the local server and Vercel.
- Test counts. The per-module `def test_` counts equal the list in the brief, and their sum equals the suite output: `Ran 552 tests`, `OK (skipped=3)`.

**Unverified (not run in this task; full list in README section 13.12):** Vercel routing of a framework-less WSGI app (`rewrites` to `/app`); `includeFiles` and `excludeFiles` for Python; `.vercelignore` in Git builds; an empty `requirements.txt`; how Vercel builds `environ` (`PATH_INFO` for `GET /`, underscore headers, duplicate headers, connection reuse after an unread body); Python 3.12 (only 3.14.6 is installed); real `Asia/Taipei` zone data (3 tests skipped); cold start; Deployment Protection availability; HTTPS and HSTS; which variables Marketplace integrations set.

**Suggestions accepted without change (open, recorded):**
- C2 (duplicate `X-Role` or `X-Volunteer-Id` gives 401) and C3 (`X_Role` maps to the same `environ` key as `X-Role`). Accepted in the Cycle 1 triage. C3 on Vercel is unverified.
- C4 (fragments and absolute-form targets now give 404). Accepted. Cycle 2 offered an optional local-only raw-target check; not done.
- W1 (HTTP/1.0 local server). Accepted, see V1 above.
- W4 (real zone data not exercised on this machine). Run the three skipped tests on Linux or in CI before the first deploy.
- S2 (guard that refuses non-demo mode on Vercel). Not implemented. Recommended for the database-migration spec, where it becomes blocking.
- S3 (`excludeFiles` does not name `pm回覆.txt`, `產出驗收文件.txt`, `signups.csv`, `*.pdf`, `cortex*`, `README.md`). Those are excluded by `.vercelignore` only. If `.vercelignore` does not apply to Git-integration builds, the files reach the function bundle. No route serves them. Adding them to `excludeFiles` is the second layer. Not done in this task.
- S4 (no rate limiting). Stated in README section 8 item 12 and section 13; mitigation depends on the plan (UNVERIFIED).
- S6 (a `CONFIG` reply is sent before the Host check). Accepted; optional hardening.
- S7 (`BAD_HOST` text names localhost; `rstrip(".")` removes all trailing dots). Harmless. The README explains the message. Wording only.
- S8 (a Marketplace `DATABASE_URL` takes the site down by design). README section 8 item 6 and section 13.4 warn about it.
- Cycle 2 suggestions still open: `tasks.md` line 71 still states the superseded C1 rule (a pointer to the F1.2 decision would prevent a later restore); `app.py:5` says "no I/O", which is exact only for data files (`Path(__file__).resolve()` runs at import).
- Cycle 1 suggestions still open: `vsched/routes.py:6` says `vsched.server` calls into it (the caller is `vsched.wsgi`); the `wait_for_log` sleep in `tests/test_app_entry.py`; the bracketed IPv6 branch in `vsched/config.py` never matches a request host (harmless).

**Task 7.2 issue records.** Written: `issues/2026-12-08-config-error-leaks-env-values/` (C5), `issues/2026-12-08-wsgi-connection-header-500/` (task 2.1), `issues/2026-12-08-cancel-reply-leaks-promoted-name/` (S5, F2.1). Not written, though the 7.2 accept criterion covers them: C1 (fixed in F1.2 after F1.1), W2 (`Server` header, fixed in F1.1) and W3 (test barrier timeouts, fixed in F1.1). The architect should decide whether to add them.


## 2026-12-08 — Task F3.1: Vercel entry moved to `api/index.py` (Fix Group 3)

**Context**: The first real deployment failed: `Error: [unused_function] The pattern "app.py" defined in functions doesn't match any Serverless Functions inside the api directory.` Entry 1.2 treated the root `app.py` as the entrypoint. That came from the framework-preset path, which this project does not use (no framework dependency).

**Doc sources (read 2026-12-08, read-only)**:
- https://vercel.com/docs/functions/runtimes/python/api-directory (`last_updated: 2026-08-12`):
  - "Without a detected Python framework preset, each `.py` file inside `/api` becomes a separate Vercel Function. Vercel serves each function at its file path. For example, `api/index.py` serves `/api`, and `api/users.py` serves `/api/users`."
  - "Each `.py` file must define one of these top-level names: `app` for an ASGI or WSGI application; `application` for a WSGI application; `handler` for a class that inherits from `BaseHTTPRequestHandler`."
  - "A Python framework preset takes precedence over file-based functions."
  - The configuration example uses the key `"api/**/*.py"` with `excludeFiles`.
- https://vercel.com/docs/project-configuration/vercel-json (selective reads of "rewrites" and "includeFiles"; `last_updated` was not in the extract):
  - `functions` key: "A glob pattern that matches the paths of the Vercel functions you would like to customize", with examples `api/*.js`, `api/**/*.ts`, `api/test.js`.
  - `includeFiles`: "A glob pattern to match files that should be included in your Vercel Function. If you're using a Community Runtime, the behavior might vary."
  - `excludeFiles`: the same wording, for exclusion.
  - `maxDuration`: "Set an integer number of seconds between `1` and your plan's maximum limit."
  - `framework`: "To select 'Other' as the Framework Preset, use `null`."
  - `rewrites` examples: `{ "source": "/(.*)", "destination": "/index.html" }` (SPA) and `{ "source": "/resize/:width/:height", "destination": "/api/sharp" }` (function destination written as a URL path, no file extension).

**Decision (files as shipped)**:
1. `api/index.py` (new): re-export only. It inserts the repository root (computed from `__file__`) into `sys.path` if it is absent, then `from app import app` and `application = app`. It defines no function, class or `handler`, and there is no `api/__init__.py`.
2. `vercel.json`: `functions` key `api/index.py` with the same `includeFiles`, `excludeFiles` and `maxDuration` 30. `rewrites`: `[{"source": "/(.*)", "destination": "/api/index"}]`. No `framework` key.
3. `.vercelignore`: added `__pycache__/` (it was missing; `.gitignore` already had it). `api/`, `app.py`, `vsched/`, `static/`, `data/` are not ignored.

**Relied on from the docs**: the file-path mapping (`api/index.py` is a Function), the `app`/`application` names for WSGI, the glob form of the `functions` key, the documented `includeFiles`/`excludeFiles` keys, and the rewrite destination written as a URL path (`/api/sharp`), which the shim follows with `/api/index`.

**Not in the docs (UNVERIFIED, needs a real deployment)**:
1. **`PATH_INFO` after the rewrite.** The docs do not say whether the Python adapter receives the original path (`/api/identities`) or the destination (`/api/index`). The rewrite is the only documented way to send every path to one file, so it is kept. If the destination is passed, every page returns 404 from the app. The test `test_api_index_is_not_a_route_of_the_app` pins the app side. Diagnostic: Runtime Logs show the status code, and `GET /api/identities` should return JSON. Nothing was added to `app.py` or the shim to cover this.
2. **`includeFiles` / `excludeFiles` on a Python function.** The vercel-json page defines them generically. Its example applies `excludeFiles` to `api/**/*.py`, so the key is documented for Python functions. The docs do not say what `includeFiles` does for the entry file or for Python bundles.
3. **Whether `app.py` and `vsched/` reach the bundle.** Neither page says how the bundle is built for `api/index.py`. The shim imports `app` normally, and the include list names only `static/**` and `data/**`. If the bundle holds only the entry file plus the include list, the first cold-start import fails with `ModuleNotFoundError`. The Python runtime page, which entry 1.2 quotes ("include all files from your project that are reachable at build time"), was not re-read in this task.
4. **Rewrite precedence.** The docs do not say whether a rewrite applies before or after a filesystem match. The source `/(.*)` also matches `/api/index`. The docs do not say whether that re-enters the rewrite.
5. **`framework`.** `framework: null` selects "Other". It is not added because the task allows it only when required. The dashboard preset must be "Other". The docs say a detected preset takes precedence over file-based functions, and they do not say how a root `app.py` without a framework dependency is treated under auto-detection.

**Existing tests changed (listed per the global rule)**:
- `tests/test_deploy_files.py`: `_runtime_files` now includes `api/index.py` (the shim is a runtime file); `_is_ignored_by_vercelignore` matches slash-free patterns against any path component (so `__pycache__/` covers `api/__pycache__/...`). Reason: the new contract and the new ignore rule.
- `tests/test_deploy_files.py`: the functions, maxDuration, includeFiles, excludeFiles and rewrite tests use `api/index.py` and `/api/index` in place of `app.py` and `/app`. The include exemption uses `CODE_FILES` (`app.py`, `api/index.py`). Reason: the entry moved.
- New tests in `tests/test_deploy_files.py`: `test_functions_key_names_an_existing_file_under_api`, `test_pycache_folders_are_ignored_at_any_depth`.
- New file `tests/test_api_entry.py` (12 tests): `ShimContractTests` (4), `ImportFromForeignDirectoryTests` (4), `ImportHasNoSideEffectsTests` (1), `ServesThroughShimTests` (3).
- No test in `app.py`, `vsched/`, `static/` or other test files changed.

**Verification**:
- `python -X utf8 -m unittest tests.test_deploy_files tests.test_api_entry -v` → 30 tests (18 deploy, 12 entry), OK.
- `python -X utf8 -m unittest discover -s tests -t .` run twice → `Ran 566 tests`, `OK (skipped=3)` both times (552 before this task, plus 14 new).
- `vercel.json` parses as JSON. `python -B -X utf8 -c "...import api.index..."` → `app is application`: True.
- `api/` contains only `index.py`; no `api/__pycache__` after the test run.

**Risk in how the bundle imports `app.py`**: the shim finds `app.py` because it inserts the root at `sys.path[0]`, so the root module wins over any installed package named `app`. This only works if Vercel bundles `app.py` and `vsched/` (open point 3). The import of `app` does no I/O (tested), and the database is created lazily on the first request under the path from `VSCHED_DB` or `/tmp` (entry 3.1).

## 2026-12-08 — Task F3.3: runtime code listed explicitly in `includeFiles` (architect)

**What**: `vercel.json` `functions["api/index.py"].includeFiles` is now `{app.py,vsched/**,static/**,data/**}`. It was `{static/**,data/**}`. `excludeFiles` and `maxDuration` are unchanged. The brace-glob form is the one the Python runtime page uses in its `excludeFiles` example.

**Why**: `api/index.py` imports `app`, and `app.py` imports `vsched/`. Nothing in the docs fixes how the bundle follows an import from `api/` to a module outside `api/`. The Python runtime page says that by default a function "include[s] all files from your project that are reachable at build time". Whether the shim's import counts as reachable for Vercel's bundler is not documented. If it does not, the first cold start fails with `ModuleNotFoundError: app`. Listing the runtime code costs nothing and removes that doubt.

**Status of the default-bundling behaviour**: still UNVERIFIED. Nothing in the docs confirms it, and no deployment has run since this change. The config no longer relies on it: `app.py` and `vsched/` are named in `includeFiles`, so the bundle should contain them with or without default reachability. A real deployment must confirm that the cold start imports `app`.

**Checked**: `excludeFiles` (`tests/**,acceptance/**,tools/**,issues/**,docs/**,.kiro/**,.tmp-verify/**,var/**,**/__pycache__/**`) does not match `app.py`, `vsched/*.py`, `static/**` or `data/**`. The `**/__pycache__/**` entry matches bytecode only. `.vercelignore` does not ignore any of these paths either.

**Tests** (`tests/test_deploy_files.py`): the include test now requires exactly `app.py`, `vsched/**`, `static/**`, `data/**`. New tests: `test_runtime_files_are_included_and_not_excluded_or_ignored` (replaces the earlier static/data/app test), `test_entry_shim_is_not_excluded_or_ignored`, `test_no_included_file_is_excluded` (walks the real tree), `test_include_files_do_not_match_personal_or_delivery_files` (walks the real tree), and `GlobMatcherTests` (3 tests) for the matcher the checks use. The repository walk uses `os.walk`, skips `.git`, `.tmp-verify`, `node_modules`, and also `__pycache__`. Skipping `__pycache__` is needed: `vsched/**` matches the bytecode that Python writes into `vsched/__pycache__/`, and `excludeFiles` removes that bytecode on purpose.

## 2026-12-08 — Task F3.2: first real deployment failed, documentation of the fix

**Failure**: the first real Vercel deployment failed at build time with `Error: [unused_function] The pattern "app.py" defined in functions doesn't match any Serverless Functions inside the api directory.`

**Root cause**: Vercel's documentation (`https://vercel.com/docs/functions/runtimes/python/api-directory`, `last_updated: 2026-08-12`, read 2026-12-08): "Without a detected Python framework preset, each `.py` file inside `/api` becomes a separate Vercel Function." This project has no framework dependency, so no preset is detected. The root `app.py` is therefore not a function, and the `functions` key `"app.py"` matched nothing. Entries 1.2 and F3.1 had assumed that the root `app.py` is the entrypoint.

**Fix**: F3.1 and F3.3 as recorded above. `api/index.py` re-exports `app` and `application` from the root `app.py`. `vercel.json` names `api/index.py` under `functions`, lists `{app.py,vsched/**,static/**,data/**}` in `includeFiles`, and rewrites `/(.*)` to `/api/index`. README sections 13.1, 13.3, 13.5 and 13.12, section 11, and `docs/vercel-deployment-analysis.md` sections 1, 2, 3 and 9 describe this structure.

**Superseded**: the entry point `app.py` and the rewrite destination `/app` from entry 1.2 no longer apply. Entry 1.2 stays as written, as history.

**Correction to the README**: README 13.1 and 13.5 had named the error `PYTHON_ENTRYPOINT_NOT_FOUND`. The deployment never printed that code. Both places now quote the error that was printed.

**Lesson**: the assumption that the root `app.py` is the entrypoint was flagged UNVERIFIED, and that flag was correct. The wrong step was the source used to settle it. The Vercel page on entrypoint detection describes the mode with a framework preset. This project is in the other mode (no preset). The docs for the no-preset mode were not read before the design was written. In short, documentation for one mode (framework preset, entrypoint detection) was applied to another (no preset, only `api/` files).

**Mitigation for next time**:
1. Before relying on a platform page, identify the mode that the project is actually in, and check the page's precondition against the project state. For Vercel, that means checking whether `requirements.txt`, `pyproject.toml` or `Pipfile` name a framework.
2. When a platform behaviour cannot be tested locally, prefer the documented mode that matches the actual project state. Write the chosen mode and its precondition in this file.
3. Ask the user to run a first deployment early, with a diagnostic (here `/api/identities` and the README 13.5 table), so that one deployment shows which layer fails. Repository tests cannot catch a wrong platform mode. Only a deployment can.

**Still UNVERIFIED** (no deployment has run since this change): the path that Vercel passes to the function after the rewrite (`/api/identities` or `/api/index`), `includeFiles` for Python functions, importing `app.py` and `vsched/` from the bundle, and the working directory for `static/` and `data/`. These are listed in README 13.12. The next deployment decides them.

**Issue record**: `issues/2026-12-08-vercel-entrypoint-no-framework/` (report and summary).
