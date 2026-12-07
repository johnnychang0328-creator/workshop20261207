---
name: playwright-visual-verification
description: Playwright-based rendered-screen analysis and verification using Playwright's bundled Chromium. Use for capturing actual UI states (HTML prototypes and running Angular apps), performing DOM assertions, and comparing visual outputs against reference designs. Includes local prototype serving, dev-server lifecycle management, and mock test-data injection.
---

# Playwright Visual Verification

> **Hard rule**: never launch the installed Chrome or Edge (it triggers the user's antivirus). Use Playwright's bundled browsers with no `channel`, always headless. See `.kiro/steering/browser-usage.md`.

## When to Use

- **Architects verifying reference prototypes** — render static HTML designs via `page.route` and verify layout/styling
- **Coders self-checking UI changes** — capture multiple app states (compact/full/responsive widths), assert DOM structure, write evidence to file
- **Reviewers verifying implementation** — inspect captured images with `read` tool (Image mode), compare against spec, confirm visual correctness

## Prerequisites

- `@playwright/test` installed in project (`devDependencies`; 1.64.1 installed, `package.json` range `^1.64.1`)
- Playwright's bundled browsers in `%LOCALAPPDATA%\ms-playwright` (no `channel`; never the installed Chrome or Edge). For Playwright 1.64.1 the cache holds `chromium-1248`, `chromium_headless_shell-1248`, `firefox-1555` and `webkit-2370`. Launch Chromium with `chromium.launch({ headless: true })`. If a build is missing, `npx playwright install chromium` (or `firefox` / `webkit`) needs the user's approval, because it downloads a binary.
- Firefox runs need the Playwright-managed Firefox build, installed with `npx playwright install firefox` (no prompts). Check it with `Test-Path "$env:LOCALAPPDATA\ms-playwright\firefox-*"`. The project machine has `firefox-1555` (Firefox 157.0). Launch it with `firefox.launch()`, which takes no channel.
- For app verification: Angular dev server (`ng serve`) callable; mock mode enabled in the frontend
- Shell environment: PowerShell on Windows; outputs redirected to files (shell truncates Chinese characters in stdout)

## Core Patterns

### 1. Serving Static HTML Prototype via `page.route`

**Purpose**: Render a local HTML prototype with CSS/assets without file:// (which breaks asset loading).

**Security check**: Verify that routed paths stay within the project root to prevent path traversal. Check file existence BEFORE calling realpathSync to avoid throwing on missing files.

```javascript
import { chromium } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve("public");  // Folder that holds the static prototype
const OUT = ".tmp-verify/prototype";  // Gitignored scratch folder
fs.mkdirSync(OUT, { recursive: true });

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript",
  ".svg": "image/svg+xml"
};

const browser = await chromium.launch({ headless: true }); // Playwright's bundled Chromium, no channel
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

await page.route("http://example.local/**", async (route) => {
  const u = new URL(route.request().url());
  const file = path.join(ROOT, decodeURIComponent(u.pathname));
  
  // Check file exists BEFORE calling realpathSync (realpathSync throws if file doesn't exist)
  if (!fs.existsSync(file)) {
    return route.fulfill({ status: 404, body: "not found" });
  }
  
  // Security: ensure file is within ROOT (use path.resolve for consistency)
  const resolvedFile = path.resolve(file);
  const resolvedRoot = path.resolve(ROOT);
  const rootWithSep = resolvedRoot.endsWith(path.sep) ? resolvedRoot : resolvedRoot + path.sep;
  
  if (!resolvedFile.startsWith(rootWithSep) && resolvedFile !== resolvedRoot) {
    return route.abort();
  }
  
  route.fulfill({
    status: 200,
    contentType: MIME[path.extname(file)] ?? "application/octet-stream",
    body: fs.readFileSync(file)
  });
});

await page.goto("http://example.local/hemodialysis-standalone.html", { waitUntil: "load" });
```

### 2. Waiting for Rendered Content (No Sleeps)

**Use ready markers** (e.g., `data-ready` attribute) instead of hardcoded timeouts.

```javascript
// Wait for an element this app renders after bootstrap (the font-scale toggle, as in scripts/verify-font-scale-slider.mjs)
await page.locator("button.font-scale-btn").waitFor({ state: "visible", timeout: 30000 });
```

### 3. Dev Server Lifecycle Management

**Important**: Only stop a dev server you started yourself. Reuse an existing one to avoid killing user's process.

```javascript
import { spawn, execFileSync } from "node:child_process";

function portListening(port) {
  try {
    const out = execFileSync("powershell", ["-NoProfile", "-Command",
      `(Get-NetTCPConnection -LocalPort ${port} -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count`
    ]).toString().trim();
    return parseInt(out, 10) > 0;
  } catch { return false; }
}

let server = null;
let startedByUs = false;

if (portListening(4200)) {
  console.log("Port 4200 already in use, reusing existing server");
} else {
  console.log("Starting dev server");
  server = spawn("cmd.exe", ["/c", "npm", "start", "--", "--port", "4200"],
    { cwd: "ai-center-website", stdio: "ignore" }); // Script runs from the repo root
  startedByUs = true;
}

// ... run tests ...

// Only stop if we started it
if (startedByUs && server) {
  server.kill();
  // Verify port is released
  await new Promise(r => setTimeout(r, 2000));
  console.log("Port 4200 released:", !portListening(4200));
}
```

### 4. Mock Test-Data Injection

**For Angular dev mode only**: Use `window.ng` (Angular debug API) to inject data.

> Example from another project. This repo has no login page and no `app-prompt-workspace` component, so the login steps and selectors below do not apply here. Reuse only the `window.ng` pattern, with a component from this app.

```javascript
// Guard: ensure app is in mock mode before using dummy credentials
if (!MOCK_MODE) {
  throw new Error("Cannot inject test data in production mode");
}

// Mock login with dummy credentials (only allowed in mock mode)
await page.locator("#account").fill("tester");
await page.locator("#password").fill("secret");
await page.getByRole("button", { name: "登入" }).click();
await page.waitForURL(/\/workspace/, { timeout: 30000 });

// Inject data via Angular debug API (dev mode only)
const injected = [
  { id: "901", name: "INJECTED-ITEM-1", status: "executable", market_status: "template" },
  { id: "902", name: "INJECTED-ITEM-2", status: "draft", market_status: null }
];

await page.evaluate((items) => {
  const ng = (window as any).ng;
  const componentRef = ng.getComponent(document.querySelector("app-prompt-workspace"));
  componentRef.instance.packages = items;
  ng.applyChanges(componentRef);
}, injected);
```

### 5. DOM Assertions Written to File

**Important**: Shell truncates Chinese characters. Write results to file and read with `read` tool.

```javascript
const lines = [];
let failCount = 0;

const check = (name, ok, detail = "") => {
  if (!ok) failCount++;
  const line = `${ok ? "PASS" : "FAIL"} | ${name}${detail ? " | " + detail : ""}`;
  lines.push(line);
  console.log(line.replace(/[^\x00-\x7F]/g, "?"));  // Replace non-ASCII for shell
};

// Run assertions
const sliders = await page.locator("input.slider").count();
check("Slider rendered once", sliders === 1, `found ${sliders}`);

const toggles = await page.locator("button.font-scale-btn").count();
check("Toggle rendered once", toggles === 1, `found ${toggles}`);

// Write results to file (.tmp-verify is gitignored)
fs.mkdirSync(".tmp-verify", { recursive: true });
fs.writeFileSync(".tmp-verify/app-check.txt", lines.join("\n") + "\n");
fs.appendFileSync(".tmp-verify/app-check.txt", `SUMMARY | failures=${failCount}\n`);
```

### 6. Visual Comparison: Screenshots + Analysis

After running Playwright:
1. Read captured screenshots with `read` tool in Image mode
2. Compare layout, spacing, colors, typography against reference
3. Document differences and whether they are acceptable
4. Write `visual-comparison.md` with findings

```markdown
# Visual Comparison

| Area | Reference | App | Verdict |
|---|---|---|---|
| Toolbar layout | Segmented switch + search + button | Same structure | Match |
| Row buttons | Outlined style | Initially filled, fixed to outlined | Fixed |
| Full mode metadata | Mono line with dept · version · table | Empty (no mock data) | Data-driven, acceptable |
| Icon colors | CSS variables | Same vars | Match |
| 375px breakpoint | Not in reference | Toolbar stacks, rows wrap | Acceptable |
```

### 7. Measuring a Range Thumb From Pixels

Patterns 7–11 were verified with `@playwright/test` 1.64.1 (lockfile) on Chrome 157 (the installed channel, now forbidden) and Firefox 157. Re-verify them on the bundled Chromium before relying on them.

`getComputedStyle(el, '::-webkit-slider-thumb')` returns the host element's values in Chromium. It cannot measure a range thumb. Either measure the thumb from pixels, or read the rule from the CSSOM (walk `document.styleSheets` and match the selector text).

```javascript
// Pixels are decoded in a blank page, so the app page is not touched (as in scripts/verify-font-scale-thumb-position.mjs).
const analysisContext = await browser.newContext();
const analysis = await analysisContext.newPage();
await analysis.goto("about:blank");

// Capture with a context that uses deviceScaleFactor: 4, so the 16px thumb spans many device pixels.
// Before capturing, expand the control and blur it (patterns 8 and 9), so the focus ring is not read as thumb pixels.
const png = await page.locator(".font-scale").screenshot();
const dataUrl = `data:image/png;base64,${png.toString("base64")}`;

// Values read from the page: slider value and bounds, the --blue token, and the pill and slider boxes
const state = await page.evaluate(() => {
  const s = document.querySelector("input.slider");
  const pill = document.querySelector(".font-scale").getBoundingClientRect();
  const box = s.getBoundingClientRect();
  return {
    value: s.value,
    min: s.min,
    max: s.max,
    blue: getComputedStyle(document.documentElement).getPropertyValue("--blue").trim(),
    pill: { x: pill.x, y: pill.y },
    slider: { x: box.x, y: box.y, w: box.width, h: box.height },
  };
});

const { centreX, run } = await analysis.evaluate(async ({ dataUrl, blue, slider, pill, dsf }) => {
  const img = new Image();
  img.src = dataUrl;
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = img.width;
  canvas.height = img.height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;

  // A 1px canvas turns any CSS colour (here the --blue token) into RGB
  const probe = document.createElement("canvas").getContext("2d");
  probe.fillStyle = blue;
  probe.fillRect(0, 0, 1, 1);
  const [tr, tg, tb] = probe.getImageData(0, 0, 1, 1).data;

  const isBlue = (x, y) => {
    const i = (y * canvas.width + x) * 4;
    return data[i + 3] >= 200 &&
      Math.abs(data[i] - tr) + Math.abs(data[i + 1] - tg) + Math.abs(data[i + 2] - tb) <= 40;
  };
  const x0 = Math.round((slider.x - pill.x) * dsf);
  const x1 = Math.round((slider.x - pill.x + slider.w) * dsf);
  const yc = Math.round((slider.y - pill.y + slider.h / 2) * dsf);

  // Centre of the blue pixels in a 4px band around the slider's middle line
  let sum = 0;
  let n = 0;
  for (let y = yc - 2 * dsf; y <= yc + 2 * dsf; y++)
    for (let x = x0; x < x1; x++)
      if (isBlue(x, y)) { sum += x + 0.5; n++; }
  if (n === 0) return { centreX: null, run: null };

  // Width of the blue run through the thumb centre, in CSS px
  const centre = Math.floor(sum / n);
  let a = centre;
  let b = centre;
  while (isBlue(a - 1, yc)) a--;
  while (isBlue(b + 1, yc)) b++;
  return { centreX: sum / n / dsf + pill.x, run: (b - a + 1) / dsf };
}, { dataUrl, blue: state.blue, slider: state.slider, pill: state.pill, dsf: 4 });

// The 16px thumb travels between the slider ends. In Chromium the blue run through the thumb is 12px
// (16px minus the 2px surface border on each side).
const THUMB = 16;
const frac = (Number(state.value) - Number(state.min)) / (Number(state.max) - Number(state.min));
const expectedX = state.slider.x + THUMB / 2 + frac * (state.slider.w - THUMB);
check("Thumb position", centreX !== null && Math.abs(centreX - expectedX) <= 1.5,
  `thumb=${centreX?.toFixed(1)} expected=${expectedX.toFixed(1)} run=${run?.toFixed(1)}`);
```

### 8. Waiting for Layout to Settle (No Sleeps)

The pill's `top` is set from `--spacing-nav-bottom` on init, on resize and by a ResizeObserver. For about 15–400 ms after load, the pill can sit under the nav, and a press in that window lands on the nav. Poll in the page with `requestAnimationFrame` until the pill's top is 12 px (±1) below the nav bottom for 5 consecutive frames. Stop at a 3 s cap and throw, so the case prints a FAIL row. The helper `requireSettled()` in `scripts/lib/font-scale-test-utils.mjs` is the same logic, so import it instead of copying.

```javascript
// Mirrors waitLayoutSettled() and requireSettled() in scripts/lib/font-scale-test-utils.mjs
const GAP = 12, GAP_TOL = 1, SETTLE_FRAMES = 5, SETTLE_CAP_MS = 3000;

async function requireSettled(page, label) {
  const { settled, gap, frames } = await page.evaluate(
    ({ gap, tol, frames, cap }) =>
      new Promise(resolve => {
        const start = performance.now();
        let run = 0;
        let last = NaN;
        let done = false;
        const finish = ok => {
          if (done) return;
          done = true;
          resolve({ settled: ok, gap: last, frames: run });
        };
        const frame = () => {
          if (done) return;
          const pill = document.querySelector(".font-scale");
          const nav = document.querySelector("app-navigation nav") ?? document.querySelector("app-navigation");
          last = pill && nav ? pill.getBoundingClientRect().top - nav.getBoundingClientRect().bottom : NaN;
          run = Math.abs(last - gap) <= tol ? run + 1 : 0;
          if (run >= frames) finish(true);
          else if (performance.now() - start > cap) finish(false);
          else requestAnimationFrame(frame);
        };
        setTimeout(() => finish(false), cap + 500); // Fallback when requestAnimationFrame stalls
        requestAnimationFrame(frame);
      }),
    { gap: GAP, tol: GAP_TOL, frames: SETTLE_FRAMES, cap: SETTLE_CAP_MS }
  );
  if (!settled) {
    throw new Error(`${label}: pill not settled under nav within ${SETTLE_CAP_MS / 1000}s (gap ${Number(gap).toFixed(2)}px, last run ${frames} frames, expected ${GAP} +-${GAP_TOL})`);
  }
}

// In a case: runCase("before press", () => requireSettled(page, "before press")). The thrown error prints a FAIL row.
```

### 9. Sampling Geometry During a Real Drag

Run an rAF loop inside the page while `page.mouse` drives the drag. Expand the control first and wait for its 260px width (see `waitExpanded` in `scripts/verify-font-scale-layout.mjs`). Press on the slider, move in about 20 steps, and release. The real component freezes the pill's `top` from pointerdown until release, so the loop samples `top` only while `.is-dragging` is set. Then assert the largest per-frame jump and the largest deviation from the start position. The selectors match the real component.

```javascript
await page.evaluate(() => {
  window.__top = [];
  window.__stopTop = false;
  const loop = () => {
    const pill = document.querySelector(".font-scale");
    // Record frames only while the drag is active (the component sets is-dragging on pointerdown)
    if (pill.classList.contains("is-dragging")) window.__top.push(pill.getBoundingClientRect().top);
    if (!window.__stopTop) requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
});

const box = await page.locator("input.slider").boundingBox();
const startX = box.x + box.width / 2;
const y = box.y + box.height / 2;
await page.mouse.move(startX, y);
await page.mouse.down();
await page.mouse.move(startX + 120, y, { steps: 20 });
await page.mouse.up();

const tops = await page.evaluate(() => { window.__stopTop = true; return window.__top; });
const maxStep = Math.max(...tops.slice(1).map((v, i) => Math.abs(v - tops[i])));
const maxDeviation = Math.max(...tops.map((v) => Math.abs(v - tops[0])));
check("Pill top stays frozen during drag", maxDeviation <= 1, `maxDeviation=${maxDeviation.toFixed(2)}`);
check("No per-frame jump", maxStep <= 1, `maxStep=${maxStep.toFixed(2)}`);
```

### 10. Real Input for `:focus-visible`

Programmatic clicks and dispatched events change the `:focus-visible` heuristics. Use real input: Tab, Enter, Escape, and `page.mouse.click`. Run each case in both engines, because they differed in three places in this spec (thumb width, focus ring after Escape, and pointer release outside the window).

```javascript
import { chromium, firefox } from "@playwright/test";

const BASE = "http://localhost:4200/"; // Same value as the scripts/verify-font-scale-*.mjs files

const engines = [
  { name: "chromium", launch: () => chromium.launch({ headless: true }) }, // bundled Chromium, no channel
  { name: "firefox", launch: () => firefox.launch() },
];

for (const engine of engines) {
  const browser = await engine.launch();
  const page = await browser.newPage();
  await page.goto(BASE);
  await requireSettled(page, "before keys"); // Pattern 8

  // Keyboard path: Tab to the control, press Enter, then Escape
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  const ringAfterEscape = await page.evaluate(() => document.activeElement?.matches(":focus-visible") ?? false);
  check("Focus ring after Escape", ringAfterEscape, `engine=${engine.name}`);

  // Mouse path: real click at the element's centre, never element.click()
  const box = await page.locator("button.font-scale-btn").boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);

  await browser.close();
}
```

### 11. Failing Loudly

A script that only prints PASS rows can hide a crash. Wrap each case so it prints a FAIL row, and catch errors that escape the cases. Add a `--selftest` mode that injects a defect and expects a non-zero exit. A selftest that passes means the checks cannot fail.

```javascript
const fail = (name, err) => check(name, false, String(err?.message ?? err));
process.on("uncaughtException", (err) => { fail("uncaughtException", err); process.exit(1); });
process.on("unhandledRejection", (err) => { fail("unhandledRejection", err); process.exit(1); });

async function runCase(name, fn) {
  try {
    await fn();
    check(name, true);
  } catch (err) {
    fail(name, err);
  }
}

if (process.argv.includes("--selftest")) {
  // Injected defect: the pill is pinned to the top of the page, so the gap check must FAIL
  // (the same defect that --selftest injects in scripts/verify-font-scale-layout.mjs; run it from ai-center-website/ and expect exit 1)
  await page.addStyleTag({ content: ".font-scale { top: 0 !important; }" });
}

// ... runCase(...) calls ...
process.exit(failCount > 0 ? 1 : 0);
```

## Common Pitfalls

### Pitfall 1: Shell Truncates Chinese Characters

**Problem**: Chinese text in stdout is lost or corrupted when run in shell.

**Detection**: Test output missing or showing "?" characters.

**Solution**: Redirect script output to a file and read with `read` tool.

```powershell
# WRONG: stdout is corrupted
node scripts/verify-font-scale-layout.mjs

# RIGHT: redirect to file, then read
node scripts/verify-font-scale-layout.mjs > out.txt
# Then: read out.txt with read tool
```

### Pitfall 2: Path Tools Cannot See `.agents/` Directory

**Problem**: Glob/grep/search tools fail because `.agents/` is in `.gitignore`.

**Detection**: `glob()` returns empty; `grep()` says "no files found".

**Solution**: Use exact paths; verify with `Test-Path`.

```powershell
# WRONG: glob doesn't find gitignored files
glob('**/*.mjs')

# RIGHT: use exact path
if (Test-Path 'ai-center-website\.tmp-verify\app-check.txt') { ... }
```

### Pitfall 3: `ng test` Stdout Lost in Shell

**Problem**: Test output containing TOTAL/FAILED lines is missing.

**Detection**: Cannot parse test results from console output.

**Solution**: Use `Start-Process` with `-RedirectStandardOutput`.

```powershell
$p = Start-Process -FilePath "cmd.exe" `
  -ArgumentList '/c','npx ng test --watch=false --browsers=ChromeHeadless' `
  -RedirectStandardOutput 'out.txt' `
  -NoNewWindow -Wait -PassThru
$output = [IO.File]::ReadAllText('out.txt')
[regex]::Matches($output, 'TOTAL: \d+ \w+') | ForEach-Object { Write-Host $_.Value }
```

### Pitfall 4: Killing a Dev Server You Didn't Start

**Problem**: Playwright script stops a dev server that was already running (from user's previous session).

**Detection**: User says "my server crashed"; port is no longer listening.

**Impact**: User loses their work; workflow interruption.

**Solution**: Check if port is listening before starting; only stop if you started it.

```javascript
if (!portListening(4200)) {
  server = spawn(...);
  startedByUs = true;
}
// ... later ...
if (startedByUs && server) server.kill();
```

### Pitfall 5: CDN Assets Need Network

**Problem**: Prototype uses CDN-hosted fonts/icons; offline environment fails.

**Detection**: Page renders but fonts/icons missing; network errors in console.

**Solution**: Either ensure network is available, or use project-local assets.

### Pitfall 6: Agent Claims Completion Without Running Anything

**Problem**: Previous agent marked "done" but never ran the script or viewed screenshots.

**Detection**: No image files created; verification.md is empty or generic.

**Solution**: Reviewer must re-run scripts and visually inspect images themselves; mark `[!]` if agent did not provide evidence.

### Pitfall 7: Parallel Runs Disturb Timing on Windows

**Problem**: Two Playwright scripts run at the same time against one dev server. Their timing interferes, so geometry and focus checks fail at random.

**Detection**: A case passes on a rerun with no code change. Failures move between cases from run to run.

**Solution**: Run scripts one at a time. In PowerShell, read `$LASTEXITCODE` directly after the run. In a cmd `for` loop, `%ERRORLEVEL%` reports stale values.

```powershell
node scripts/verify-font-scale-focus.mjs > .tmp-verify/out.txt 2>&1
if ($LASTEXITCODE -ne 0) { Write-Host "Script failed with exit code $LASTEXITCODE" }
```

---

### Pitfall 8: Script Arguments Used as File Paths

**Problem**: A label or `--shots` argument goes straight into a file path. A value such as `../../x` or a label with path separators writes outside the scratch directory.

**Detection**: Review the script for `path.join` or `fs.write*` calls that take raw argument values.

**Solution**: Validate the label against a strict pattern. Resolve `--shots` inside the scratch directory and reject anything outside it.

```javascript
import path from "node:path";

const SCRATCH_DIR = path.resolve(".tmp-verify");
const label = process.argv[2] ?? "";
if (!/^[a-z0-9-]{1,40}$/.test(label)) throw new Error(`Invalid label: ${label}`);

const shotsDir = path.resolve(SCRATCH_DIR, process.argv[3] ?? "shots"); // --shots value, parsed from argv
if (shotsDir !== SCRATCH_DIR && !shotsDir.startsWith(SCRATCH_DIR + path.sep)) {
  throw new Error("--shots must stay inside the scratch directory");
}
```

## Verification Commands

Before marking task complete:

```bash
# Full run from ai-center-website/ with the dev server on http://localhost:4200/
New-Item -ItemType Directory -Force .tmp-verify | Out-Null
node scripts/verify-font-scale-layout.mjs > .tmp-verify/layout.txt 2>&1
# Expected: exit 0; the "Summary:" line in layout.txt reports 0 FAIL

# Negative check: the injected defect must fail the run
node scripts/verify-font-scale-layout.mjs --selftest > .tmp-verify/selftest.txt 2>&1
# Expected: exit 1; FAIL rows in selftest.txt
```

## References

- **Tool**: @playwright/test 1.64.1 (installed in ai-center-website; `package.json` has `^1.64.1`, the lockfile pins 1.64.1)
- **Spec**: `ai-center-website/docs/font-scale.md` (font-scale checks in this repo)
- **Scripts**: `ai-center-website/scripts/verify-font-scale-*.mjs` and `scripts/lib/font-scale-test-utils.mjs` (working examples in this repo; some still pass `channel: 'chrome'`, which is forbidden. Copy `chromium.launch({ headless: true })` instead)
- **Documentation**: https://playwright.dev/, https://playwright.dev/docs/api/class-page
- **Date verified**: 2026-11-23
