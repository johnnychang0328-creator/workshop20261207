# Issue: 第一次 Vercel 部署失敗，`app.py` 不是函式

## Summary
第一次實際部署失敗。錯誤為 `Error: [unused_function] The pattern "app.py" defined in functions doesn't match any Serverless Functions inside the api directory.`

## Impact
- 部署無法完成，網站沒有上線。這是第一次部署，尚無使用者受影響。
- 失敗發生在建置階段，沒有執行期資料受影響。
- 嚴重度：阻擋上線。

## Reproduction
1. 在 Vercel 匯入專案，Framework Preset 選 Other。
2. 修正前的 `vercel.json` 把 `functions` 的鍵設為 `app.py`，並把所有路徑 rewrite 到 `/app`。
3. 建置失敗，Build Logs 出現上述錯誤行。

環境：專案的 `requirements.txt` 只有註解，沒有 Flask、FastAPI 或 Django 等框架依賴。`app.py` 位於根目錄，本機 `python -X utf8 -c "import app; print(app.app)"` 可以正常執行。

## Investigation
- 查閱 Vercel 文件（`https://vercel.com/docs/functions/runtimes/python/api-directory`，2026-12-08）。文件原文：「Without a detected Python framework preset, each `.py` file inside `/api` becomes a separate Vercel Function.」
- 檢查專案：沒有框架依賴，因此沒有偵測到框架預設。根目錄的 `app.py` 不在 `api/` 內，所以不會成為函式。
- 錯誤訊息與此一致：`functions` 的鍵 `app.py` 無法匹配 `api/` 內的任何函式。
- 排除：`app.py` 的內容沒有問題。本機可以匯入並取得頂層 `app`。問題在檔案位置與入口模式，不在程式本身。
- 根因來源：先前的設計（任務 1.2）假設根目錄的 `app.py` 就是入口。這個假設來自描述「有框架預設」模式的文件頁，當時標為 UNVERIFIED，但實際適用的是「沒有框架預設」模式。
- 無法在本機驗證的部分：Vercel 的建置本身。修正後仍需一次實際部署確認（見 `summary.md`）。

Related spec: `.kiro/specs/2026-12-08-vercel-wsgi/` (tasks F3.1 to F3.3, decisions entries for F3.2).
