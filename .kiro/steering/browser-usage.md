---
inclusion: always
---

# Browser Usage

## Principle

Agents never launch the real, system-installed Chrome or Edge. Launching it from automation triggers the user's antivirus software. To see a rendered page, agents use Playwright with the browsers that Playwright bundles in its own cache.

## Forbidden

Any route that starts the installed Chrome or Edge:

- Starting `chrome`, `chrome.exe`, `msedge` or `msedge.exe` from a shell: `Start-Process chrome`, `& "C:\Program Files\Google\Chrome\Application\chrome.exe"`, `cmd /c start chrome`, `chrome --headless`, `--remote-debugging-port`
- Playwright or Puppeteer with `channel: 'chrome'`, `'chrome-beta'`, `'msedge'` or an `executablePath` that points at an installed browser
- `chromium.launch({ channel: ... })`, Selenium, ChromeDriver, or any MCP or browser tool that drives the installed Chrome or Edge
- Opening a URL in the default browser: `start http://...`, `Invoke-Item <url>`, `explorer <url>`
- Installing the branded browsers: `npx playwright install chrome` or `msedge`
- Killing browsers by image name: `Stop-Process -Name chrome`, `taskkill /im chrome.exe`

## Required

Use Playwright's own bundled browsers, which live in `%LOCALAPPDATA%\ms-playwright`:

- `chromium.launch({ headless: true })`, with no `channel`
- `firefox.launch({ headless: true })`
- `webkit.launch({ headless: true })`

Always run headless and non-interactive. Point the page at the local dev server (`http://localhost:4200/`) or a static server. Get evidence from screenshots (read them with the image reader), `page.evaluate` geometry, and pixel analysis.

If a bundled browser is missing, run `npx playwright install chromium` only with the user's approval, because it downloads a binary.

## Run Discipline

- Launch the fewest browser sessions that the task needs. Reuse one browser across cases.
- Run one browser script at a time. Never run browser scripts in parallel.
- Stop and report to the architect, without retrying or switching browsers, if the launch is blocked or fails, the launch hangs longer than 90 seconds, or the user reports an antivirus alert.
- Stop only processes you started, by PID. Never stop browser processes by name. Your own browser windows must not be touched.
- If no rendered view is needed, use non-browser checks first: static analysis of source or `dist`, and unit tests.

## Exceptions

Only the architect can approve an exception, and only with explicit user consent in the current conversation. The architect records the exception, its reason, and the browser used in the spec's `decisions.md`.

## Examples

WRONG (forbidden):

```javascript
const browser = await chromium.launch({ channel: 'chrome' });
```

```powershell
Start-Process chrome "http://localhost:4200/"
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
Stop-Process -Name chrome -Force
```

RIGHT:

```javascript
// Playwright's bundled Chromium: headless, no channel
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1024, height: 768 } });
await page.goto('http://localhost:4200/');
await page.screenshot({ path: '.tmp-verify/home-1024.png' });
await browser.close();
```

```powershell
npx playwright test
node scripts/verify-something.mjs > .tmp-verify/out.txt 2>&1
Stop-Process -Id $serverPid   # only the PID you started
```

The WRONG examples are for reading. Do not run them.

## Enforcement

- `.kiro/hooks/guard-browser-launch.ps1` runs as PreToolUse on `execute_bash`, `execute_pwsh`, `fs_write`, `fs_append` and `str_replace`. It blocks matching commands and code writes with exit 2. Its self-test is `.kiro/hooks/guard-browser-launch.tests.ps1`.
- Every agent prompt repeats this rule. An agent without the hook in its config (see `hooks` in `.kiro/agents/*.json`) is covered only by this rule and its prompt.
- The hook matches patterns. It does not sandbox anything. It can miss obfuscated launches, so follow this rule even where the hook stays silent.

## Why

Launching the real, installed Chrome or Edge from automation triggers the user's antivirus software. Playwright's bundled browsers are separate builds, and launching them does not trigger it.
