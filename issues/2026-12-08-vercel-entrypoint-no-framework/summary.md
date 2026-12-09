# Resolution: 第一次 Vercel 部署失敗，`app.py` 不是函式

## Root Cause
沒有偵測到框架預設時，Vercel 只把 `api/` 內的每個 `.py` 檔當作一個函式（官方文件：「Without a detected Python framework preset, each `.py` file inside `/api` becomes a separate Vercel Function.」）。本專案沒有框架依賴，所以根目錄的 `app.py` 不是函式，`vercel.json` 中 `functions["app.py"]` 因此無法匹配任何檔案。

設計假設根目錄的 `app.py` 是入口。這個假設來自描述「有框架預設」模式的文件頁，套用到了沒有框架預設的專案。

## Fix Applied
- `api/index.py`（新增，18 行）：轉接殼。把儲存庫根目錄加入 `sys.path`，然後 `from app import app` 並設定 `application = app`。沒有任何邏輯。
- `vercel.json`：`functions` 的鍵改為 `api/index.py`，`includeFiles` 為 `{app.py,vsched/**,static/**,data/**}`，`excludeFiles` 與 `maxDuration`（30）不變；`rewrites` 把 `/(.*)` 導向 `/api/index`。
- `.vercelignore`：新增 `__pycache__/`。`api/`、`app.py`、`vsched/`、`static/`、`data/` 不被忽略。
- `tests/test_api_entry.py`（新增，12 項）與 `tests/test_deploy_files.py`（24 項，改為新結構）。
- 文件：`README.md` 第 13 節（13.1、13.3、13.5、13.12）與第 8、11 節；`docs/vercel-deployment-analysis.md` 第 1、2、3、9 節；`.kiro/specs/2026-12-08-vercel-wsgi/decisions.md`（F3.2 條目）。
- 未變更：`app.py`、`vsched/`、`static/`。

## Prevention
- `tests/test_deploy_files.py` 檢查：`functions` 的鍵必須指向 `api/` 內實際存在的檔案，rewrite 的目的地必須是 `/api/index`，`includeFiles` 必須包含運行所需的程式與資料。
- `tests/test_api_entry.py` 檢查：`api/` 內只有一個 `.py` 檔，轉接殼匯入時沒有副作用，且經由轉接殼的請求可以得到正確回應。
- README 13.5 的診斷表：部署後第一項檢查是 `/api/identities`。失敗時，請附上 Build Logs 開頭幾行與 Runtime Logs 的錯誤行。
- 測試無法檢查平台模式是否選錯，只有實際部署可以。因此診斷表是必要的。

## Lessons Learned
**Pattern**: 一個標為 UNVERIFIED 的假設後來被證明錯誤。錯在套用的文件來源：Vercel 的入口偵測頁描述的是「有框架預設」模式，而本專案屬於「沒有框架預設」模式，應該閱讀的是另一種模式的文件。

**Detection**: 採用平台文件前，先確認專案實際屬於哪一種模式，並對照該頁的前提條件。以 Vercel 為例，檢查 `requirements.txt`、`pyproject.toml` 或 `Pipfile` 是否列出框架。

**Best Practice**: 無法在本機測試的平台行為，選擇與專案實際狀態相符的文件化模式，先讀該模式的文件，並把所選模式與其前提條件記錄在 `decisions.md`。儘早請使用者做第一次部署，並附上診斷頁，讓一次部署就能看出是哪一層出錯。

## Knowledge Base Updates
- [ ] Update tech.md: `docs/tech.md` — Vercel Python 章節，註明「沒有框架預設時只有 `api/*.py` 成為函式」以及偵測條件。

## Status
RESOLVED in code（程式與設定已修正，測試通過）。UNVERIFIED on Vercel：在下一次實際部署之前，無法確認 Vercel 交給函式的請求路徑、`includeFiles` 的打包結果與冷啟動。見 README 13.12。
