# 志工排班系統

醫院志工隊的離線排班網頁。志工可以在網頁上報名與取消班別。隊長可以看人手缺口、匯入紙本報名、處理缺席停權、計算服務時數並匯出 CSV。系統只使用 Python 標準函式庫與 SQLite，不需要安裝套件，也不連接外部網路。

設計決策與需求見 `.kiro/specs/2026-12-07-volunteer-scheduling/spec.md` 與 `decisions.md`。

## 1. 功能與畫面

**志工畫面**：依日期列出班別，顯示已報人數、名額與我的狀態。可以報名、取消，也能看「我的報名」。名額滿時自動排候補，並顯示候補順位。

未報名、有空位且沒有時段衝突的班別只顯示「報名」按鈕，沒有狀態標籤。額滿時按鈕為「排候補」。規格文字中的「可報名」僅指描述用語，畫面上沒有這個標籤。

**隊長畫面**（五個頁籤）：

| 功能 | 頁籤 | 說明 |
|---|---|---|
| 志工報名、取消與候補 | 志工畫面 | 名額滿時排候補。已確認的報名被取消時，依候補順序遞補。 |
| 人手不足的班別 | 總覽 | 每班顯示「缺 N 人」，可勾選「只看人手不足」。 |
| 紙本報名匯入 | 紙本匯入 | 上傳 CSV，或按「匯入示範資料」。每列套用報名規則，被拒絕的列會列出原因。 |
| 缺席停權與解除 | 志工與停權 | 缺席達 2 次即停權。隊長填寫原因後可解除，解除紀錄會保留。 |
| 服務時數報表 | 時數報表 | 每位志工的出席次數、缺席次數與服務時數，可依月份篩選。 |
| CSV 匯出 | 匯出 | 下載「總覽」、「報名名單」與「時數報表」三個檔案。 |

隊長也可以替志工報名（代為報名，表單在「總覽」頁）。代為報名使用同一套規則，來源記為「隊長代報」。

## 2. 快速開始

需要 Python 3.11 以上。本專案在 Python 3.14.6 上測試過。不需要 `pip install`，也沒有 requirements 檔。

```powershell
cd D:\workshop
python app.py
```

啟動後會印出網址，例如 `志工排班系統已啟動：http://127.0.0.1:8000/`。請用瀏覽器開啟這個網址。程式不會自動開啟瀏覽器，要加上 `--open` 才會。結束伺服器請按 Ctrl+C。

### 參數

| 參數 | 預設值 | 說明 |
|---|---|---|
| `--host` | `127.0.0.1` | 監聽位址。請保留預設值，見第 8 節。 |
| `--port` | `8000` | 埠號，範圍 0 到 65535。 |
| `--db` | `var/volunteer.db` | SQLite 檔案路徑。相對路徑以專案根目錄為準。 |
| `--open` | 關閉 | 啟動後以預設瀏覽器開啟首頁。 |
| `--reset` | 關閉 | 將既有資料庫改名備份，再重新建立示範資料。見第 3 節。 |

`--db` 沒有指定時，程式會讀取環境變數 `VSCHED_DB`。兩者都沒有時，才使用 `var/volunteer.db`。

```powershell
python app.py --help
python app.py --port 8080
python app.py --db D:\vsched-data\volunteer.db
```

### 資料庫與首次載入

資料庫預設在 `var/volunteer.db`，使用 WAL 模式，另外會有 `-wal` 與 `-shm` 檔案。第一次啟動時，程式會從 `data/` 載入資料：

- 30 位志工（`volunteers.json`）
- 26 個班別（`shifts.json`）
- 104 筆出席紀錄（`attendance_nov.json` 共 108 筆，扣除下列 4 筆資料問題）
- 4 筆資料問題：A105、A106、A107 是重複紀錄，A108 的志工 V031 不在名冊。這些問題列在「紙本匯入」頁。

資料只載入一次。之後重新啟動不會再次載入。`data/paper_signups.csv` 不會自動匯入，需要隊長按「匯入示範資料」。

## 3. 重設資料：`--reset`

```powershell
python app.py --reset
```

執行順序如下：

1. 先綁定埠號。埠號已被占用時會直接失敗，資料庫不會被動到。
2. 檢查資料庫路徑。如果路徑是資料夾或裝置，或既有檔案不是 SQLite 格式，程式會拒絕執行並結束，結束碼為 1。大小為 0 的檔案不做內容檢查，同樣會被改名備份。
3. 把資料庫、`-wal` 與 `-shm` 一起改名為 `<檔名>.bak-<時間戳記>`，例如 `volunteer.db.bak-20261207-101530`。
4. 建立新的資料庫，並載入示範資料。

程式不會刪除任何檔案。備份也不會自動清理，不再需要時請自行刪除。

- 請勿在另一個執行中的伺服器使用同一個資料庫時執行 `--reset`。程式無法偵測另一個伺服器是否正在使用該資料庫，請先自行停止它。
- 備份含有志工個人資料，包括姓名、隊別與出席、報名紀錄。`.gitignore` 已忽略 `*.bak-*`，但備份仍要依照個資規定保管或刪除。
- 資料庫檔不存在時，`--reset` 只會建立新的資料庫。

## 4. 規則

### 報名檢查順序

系統依下列順序檢查，遇到第一個失敗就回傳錯誤：

1. 志工不存在：`UNKNOWN_VOLUNTEER`（404）。
2. 班別不存在：`UNKNOWN_SHIFT`（404）。
3. 志工被停權：`SUSPENDED`（403）。錯誤訊息會列出缺席日期，例如「……因缺席紀錄過多已被停權，無法報名。缺席日期：2026-11-04 下午 13:30–17:00、2026-11-06 下午 13:30–17:00」。
4. 已報名此班別：`DUPLICATE_SIGNUP`（409）。
5. 同一日期與時段已報名其他班別：`SLOT_CONFLICT`（409）。
6. 名額未滿則確認，否則排候補。

### 缺席停權與去重

同一位志工的缺席事件達到 `SUSPEND_THRESHOLD`（值為 2）即停權。事件以「日期、時段、志工」為單位計算。同一位志工在同一日期、同一時段的重複紀錄只算一次，因為同一個人不會在同一時段缺席兩次。

`data/attendance_nov.json` 的實際情況如下：

| 志工 | 紀錄 | 結果 |
|---|---|---|
| V011 | 2026-11-04 下午與 2026-11-06 下午各缺席一次 | 停權。報名會被拒絕。 |
| V010 | A005 與 A105 為相同的 2026-11-03 上午缺席紀錄 | 計為 1 次，不停權。第 10 列（S003）可以報名。 |
| V031 | A108 的志工不在名冊 | 排除於計數之外，並記入資料問題。 |

**去重發生在載入資料時，不在計數函式裡。** `vsched/seed.py` 第 75–79 行只保留每組（日期、時段、志工）的第一筆紀錄，其餘寫入 `data_issues`。`vsched/db.py` 第 46 行的 `UNIQUE(date, slot, volunteer_id)` 也會拒絕重複資料。`vsched/rules.py` 的 `absences()`（第 13 行）則計算資料庫中的每一列。

#### 改為原始計數（不去重）

要改成直接計算每一筆缺席紀錄，請做以下三步：

1. `vsched/seed.py`：刪除第 75–78 行的 `if key in kept_by_key:` 區塊，並刪除第 79 行的 `kept_by_key[key] = rid`。
2. `vsched/db.py`：刪除第 46 行的 `UNIQUE(date, slot, volunteer_id)`，並把第 45 行結尾的逗號去掉。否則重複的紀錄寫入資料庫時會失敗。
3. 用 `python app.py --reset` 重建資料庫。已存在的資料庫仍保留舊的表格限制，只有新建立的資料庫會套用修改。

`vsched/rules.py` 不需要修改。`SUSPEND_THRESHOLD = 2`（第 10 行）也維持不變。

改完後，依據資料推算的結果如下（以閱讀程式碼與資料的方式推算，尚未實際執行）：

- V010 有兩筆 2026-11-03 上午的缺席紀錄，因此被停權。
- 紙本匯入的第 10 列（V010、S003）會被拒絕，代碼為 `SUSPENDED`。
- 匯入結果變為接受 27 筆（已確認 23、候補 4），拒絕 5 筆（第 10、11、18、19、20 列）。
- 時數報表會計入重複的出席紀錄 A106（V023）與 A107（V001）。這兩位志工的出席次數各多 1、時數各多 3.5 小時。V010 的缺席次數變為 2。
- V010 的停權訊息會把 2026-11-03 上午 08:30–12:00 列兩次。

### 解除停權

- 隊長在「志工與停權」頁，對停權中的志工按「解除停權」，並填寫原因。
- 原因去除前後空白後不可為空。空白時回傳 `BAD_REQUEST`（400）。
- 解除紀錄寫入 `suspension_lifts`，只新增，不修改也不刪除。出席紀錄不會被改動。
- 停權判斷為「缺席次數達門檻且沒有解除紀錄」。解除後即使新增缺席紀錄，也不會重新停權。
- 解除時，同一個交易會遞補該志工在候補中的班別（`signups.fill_open_seats_for_volunteer`）。
- 對已解除的志工再次解除，回傳 `NOT_SUSPENDED`（409）。

### 候補與遞補

- 候補順序依 `created_at`，相同時再依 `id`。`created_at` 是伺服器的本地時間，精確到秒。紙本匯入則使用「登記時間」。
- 已確認的報名被取消時，系統會找出候補中第一位未被停權的志工，改為已確認，並寫入 `promoted_at`。
- 被停權的候補者會被跳過，保留候補狀態。
- 取消候補不會遞補任何人。
- 志工被停權後，既有的報名不會自動取消。這些報名會列在總覽的 `suspended_signups` 中，供隊長查看。

## 5. 紙本報名匯入

### CSV 格式

標題列必須包含 `列號,志工編號,班別編號,登記時間`。檔案為 UTF-8，可含 BOM。登記時間可為 `YYYY-MM-DD HH:MM`，也可為 `YYYY-MM-DD HH:MM:SS`。

```csv
列號,志工編號,班別編號,登記時間
1,V001,S001,2026-12-01 09:16
2,V002,S001,2026-12-01 10:25
```

### 匯入規則

- 系統依「登記時間」、再依「列號」排序後逐列處理，不是依檔案順序。
- 每列都經過與網頁相同的報名規則（`signups.sign_up`，來源為 `paper`）。
- 被拒絕的列不會寫入資料庫。拒絕訊息會附上原始列號。
- 整個檔案在同一個交易中完成。發生非預期錯誤時，整批回復，不會留下部分資料。
- 欄位為空白或登記時間格式錯誤時，代碼為 `INVALID_ROW`，該列被拒絕。
- 標題缺少欄位、檔案不是 UTF-8、資料列超過 5,000 列（`MAX_DATA_ROWS`），都會回傳 `BAD_CSV`（400），且不寫入任何資料。
- 整個請求內容上限為 1 MB。超過時回傳 413 `PAYLOAD_TOO_LARGE`。

### 示範檔的結果

在剛載入示範資料的資料庫上匯入 `data/paper_signups.csv`（32 列）：

- 接受 28 筆：已確認 24、候補 4。
- 拒絕 4 筆：

| 列號 | 志工 | 班別 | 代碼 | 原因 |
|---|---|---|---|---|
| 11 | V011 | S003 | `SUSPENDED` | 停權中 |
| 18 | V001 | S001 | `DUPLICATE_SIGNUP` | 與第 1 列重複，已報名此班別 |
| 19 | V031 | S004 | `UNKNOWN_VOLUNTEER` | 志工不在名冊 |
| 20 | V020 | S027 | `UNKNOWN_SHIFT` | 班別不存在 |

- S001 的候補順序為 V005、V006、V007、V008。

重新匯入同一個檔案時，32 列全部被拒絕，沒有新增報名。其中 29 列是 `DUPLICATE_SIGNUP`，第 11、19、20 列沿用原本的代碼。

## 6. 服務時數與 CSV 匯出

### 時數

- 每筆出席紀錄的時數由班別時段字串計算（`reports.parse_slot_hours`）。`上午 08:30–12:00` 與 `下午 13:30–17:00` 都是 3.5 小時。
- 缺席紀錄不計時數。
- 時數報表可用 `month=YYYY-MM` 篩選。格式錯誤時回傳 400。

### CSV 匯出

| 檔名 | 內容 |
|---|---|
| `overview.csv` | 每個班別的確認人數、候補、缺額與狀態 |
| `signups.csv` | 有效報名名單，含候補順位與來源 |
| `hours.csv` | 每位志工的出席次數、缺席次數與時數，最後一列為「合計」 |

- 檔案為 UTF-8，開頭有 BOM，讓 Excel 正確顯示中文。換行為 CRLF。
- 防止公式注入：儲存格文字在忽略開頭的空白、定位字元與換行之後，若第一個字元為 `=`、`+`、`-` 或 `@`，前面會加上單引號 `'`。數字不加單引號。
- 匯出檔含有姓名，屬於個人資料。

## 7. HTTP API

所有回應為 JSON（UTF-8）。錯誤格式如下：

```json
{"error": {"code": "SUSPENDED", "message": "……", "detail": {}}}
```

身分由請求標頭決定：

- `X-Role: volunteer` 或 `X-Role: captain`。
- 志工身分必須加上 `X-Volunteer-Id`，例如 `V001`。
- 缺少或無效的身分回傳 401 `UNAUTHENTICATED`。志工呼叫隊長專用 API 回傳 403 `FORBIDDEN`。

| 方法 | 路徑 | 角色 | 說明 |
|---|---|---|---|
| GET | `/api/identities` | 不需要 | 名冊與身分列表。公開，見第 8 節。 |
| GET | `/api/shifts` | 任一 | 所有班別與人數。志工身分會附上 `my`。 |
| POST | `/api/signups` | 任一 | 內容 `{"volunteer_id", "shift_id"}`。志工只能替自己報名。隊長可替任何志工報名。 |
| POST | `/api/signups/{id}/cancel` | 任一 | 取消報名。本人或隊長可取消。回傳 `{cancelled, promoted}`。 |
| GET | `/api/my/signups` | 志工 | 我的有效報名與候補順位。 |
| GET | `/api/captain/overview?only_short=1` | 隊長 | 班別總覽、摘要與 `suspended_signups`。 |
| GET | `/api/captain/shifts/{id}/roster` | 隊長 | 班別的已確認與候補名單。 |
| GET | `/api/captain/volunteers` | 隊長 | 志工名冊、停權狀態與解除紀錄。 |
| POST | `/api/captain/suspensions/{vid}/lift` | 隊長 | 內容 `{"reason": "……"}`。回傳 `{lift, promoted}`。 |
| GET | `/api/captain/hours?month=2026-11` | 隊長 | 時數報表。 |
| POST | `/api/captain/import/paper` | 隊長 | 請求內容為原始 CSV 文字。伺服器不檢查 Content-Type。 |
| POST | `/api/captain/import/paper/sample` | 隊長 | 匯入 `data/paper_signups.csv`。 |
| GET | `/api/captain/import/history` | 隊長 | 匯入紀錄，不含完整報告。 |
| GET | `/api/captain/data-issues` | 隊長 | 資料問題列表。 |
| GET | `/api/captain/export/overview.csv`、`signups.csv`、`hours.csv` | 隊長 | CSV 下載，附 `Content-Disposition: attachment`。 |
| GET | `/` | 不需要 | 首頁 `static/index.html`。 |
| GET | `/static/{路徑}` | 不需要 | 靜態檔案，見第 8 節。 |

範例（PowerShell，伺服器需已在執行中）：

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/shifts `
  -Headers @{ 'X-Role' = 'volunteer'; 'X-Volunteer-Id' = 'V001' }

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/signups `
  -Headers @{ 'X-Role' = 'volunteer'; 'X-Volunteer-Id' = 'V001' } `
  -ContentType 'application/json' -Body '{"volunteer_id":"V001","shift_id":"S001"}'
```

其他錯誤代碼：`BAD_HOST`（403）、`NOT_FOUND`（404）、`METHOD_NOT_ALLOWED`（405）、`PAYLOAD_TOO_LARGE`（413）、`BUSY`（503，資料庫忙碌超過 5 秒）、`INTERNAL`（500，只回傳固定訊息，詳細錯誤寫在伺服器的 stderr）。

## 8. 安全與部署

以下內容請在部署前閱讀。

1. **「目前身分」下拉選單不是登入。** 沒有任何人會被驗證。能連到這個埠號的人，都可以選「隊長」並執行隊長的所有操作。
2. **不要把 `--host` 改成非本機位址（例如 `0.0.0.0`）。** 同一網路上的每台裝置都會取得隊長權限，可以讀取、匯出、取消任何報名、解除停權與匯入資料，而且沒有密碼。不要用在醫院、共用或訪客網路。
3. **`/api/identities` 是公開的。** 不需要任何標頭，就會回傳整份名冊（姓名與隊別）給能連到埠號的人。
4. **Host 標頭檢查。** 伺服器只接受 `localhost`、IP 位址（IPv4 或 IPv6）作為 Host。其他名稱（例如 `mypc.local`）會回傳 403 `BAD_HOST`。請使用 `http://localhost:8000/` 或 `http://127.0.0.1:8000/`。這項檢查用來防止 DNS rebinding。因為身分只靠標頭判斷，攻擊者網站若能把自己的網域指向 127.0.0.1，就能假冒本機請求。
5. **個人資料不可進入 git。** `var/` 與 `*.bak-*` 備份已列入 `.gitignore`。`data/` 內目前的志工姓名是虛構資料，而 `data/` 不在忽略清單中，會被 git 追蹤。首次載入只讀取 `data/`，沒有命令列參數可以改變來源。要使用真實名冊，必須替換 `data/` 內的檔案，因此請勿把真實名冊提交到 git。
6. **`--reset` 只能在沒有其他伺服器使用同一資料庫時執行。** 見第 3 節。
7. **輸入限制。** 請求內容上限 1 MB。每次匯入上限 5,000 列。
8. **沒有 socket timeout。** 慢速或閒置的連線會一直佔用執行緒與連線。因此本系統只適合單機使用，不可對區域網路或網際網路開放。

其他實作上的保護：

- 所有 SQL 都使用 `?` 參數，不拼接使用者輸入。
- 前端以 `textContent` 顯示資料，不使用 `innerHTML`。
- 靜態檔案只提供副檔名在允許清單（`.html`、`.js`、`.css`、`.svg`、`.ico`、`.png`、`.txt`）內的檔案。路徑每段必須以英文字母或數字開頭，只能包含英文字母、數字、`.`、`_`、`-`，且不得是 Windows 保留名稱（`CON`、`PRN`、`AUX`、`NUL`、`COM0`–`COM9`、`LPT0`–`LPT9`，不分大小寫）。目前 `static/` 只有 `index.html`、`app.js` 與 `style.css`。
- 伺服器的 stderr 每個請求只記錄方法、路徑與狀態碼，不記錄請求內容。發生非預期錯誤時，traceback 也會寫到 stderr，但不會回傳給用戶端。
- 伺服器不設定 CORS 標頭。
- 停權解除紀錄的 `lifted_by` 固定為 `captain`。因為所有隊長共用同一個身分，系統無法分辨是哪一位隊長操作。

## 9. 測試

```powershell
python -X utf8 -m unittest discover -s tests -t .
```

目前結果為 `Ran 157 tests`，最後一行為 `OK`。

| 測試檔 | 測試數 | 涵蓋範圍 |
|---|---|---|
| `tests/test_seed.py` | 21 | 首次載入的數量、去重、資料問題、重複載入不變。 |
| `tests/test_rules.py` | 15 | 缺席計數、停權判斷、解除停權。 |
| `tests/test_signups.py` | 28 | 報名規則、候補、取消、遞補、並行報名的名額上限。 |
| `tests/test_reports.py` | 19 | 時段時數、總覽、時數報表、CSV 格式。 |
| `tests/test_importer.py` | 14 | 紙本匯入的 28、24、4、4 結果、重複匯入、原子性、BAD_CSV。 |
| `tests/test_app.py` | 34 | 命令列參數、`--reset` 的備份與拒絕、埠號被占用的情況。 |
| `tests/test_http_e2e.py` | 26 | HTTP 介面、身分、靜態檔案路徑、Host 檢查、請求大小限制、匯出。 |

HTTP 測試會在測試程序內以 `vsched.server.make_server`（埠號 0，綁定 127.0.0.1）啟動伺服器，並在執行緒中服務請求。測試不會執行 `app.py`，也不會開啟瀏覽器。測試使用暫存資料夾，不會寫入 `var/`。

### 瀏覽器冒煙測試

冒煙測試用無介面 Chromium 開啟網頁，檢查志工與隊長的主要操作。它不屬於 `unittest discover`，需要另外執行。

**設定（只需一次）。** Playwright 1.64.1 只安裝在 git 忽略的 `.tmp-verify/`，不是產品的相依套件。

```powershell
npm install --prefix .tmp-verify --save-exact --no-audit --no-fund --ignore-scripts playwright@1.64.1
```

瀏覽器必須已存在於 `%LOCALAPPDATA%\ms-playwright`，且必須是 revision 1248：`chromium-1248` 與 `chromium_headless_shell-1248` 兩個資料夾都要存在。本測試只使用 Playwright 自帶的 Chromium，不使用系統安裝的 Chrome 或 Edge。另需 `node` 在 PATH 上。

**若瀏覽器缺少：** 下載瀏覽器執行檔需要使用者先同意。同意後，只能使用上面安裝的固定版本 1.64.1 的 CLI，不可使用其他版本：

```powershell
cd .tmp-verify
npx --no-install playwright install chromium
cd ..
```

`--no-install` 會拒絕下載套件，因此 `npx` 只會使用 `.tmp-verify` 內已固定的 1.64.1。完成後確認 `chromium-1248` 與 `chromium_headless_shell-1248` 兩個資料夾都存在。

**禁止：** 不可在專案根目錄執行 `npx playwright ...`，也不可執行未指定版本的 `npm install playwright`。專案根目錄沒有 `package.json` 與 `node_modules`，`npx` 會下載最新且未固定版本的 Playwright，其版本可能不在 7 天隔離期之後，下載的 Chromium 也可能不是 revision 1248。

**執行（在專案根目錄，前景執行）：**

```powershell
python -X utf8 tests/ui_smoke/run_ui_smoke.py
```

啟動程式會在同一個程序內，以暫存資料庫與 loopback 上的空閒埠號啟動伺服器，接著以前景子程序執行 `node tests/ui_smoke/run.mjs`，結束後關閉伺服器。每項檢查輸出一行 `PASS`、`FAIL` 或 `SKIP`，最後一行為 `RESULT:`。有任何 FAIL 時結束碼為 1。截圖寫入 `.tmp-verify/ui-smoke/`。

執行完成後，若不再需要 Playwright，可刪除安裝目錄：

```powershell
Remove-Item -Recurse -Force .tmp-verify\node_modules
```

前端 JavaScript 於 2026-12-08 通過 `node --check static/app.js`，並由下列檢查在無介面 Chromium 中執行。

**檢查內容**（2026-12-08 結果：6 PASS、0 FAIL、1 SKIP）：

| 編號 | 檢查內容 |
|---|---|
| 1 | 志工 V001 報名 S001，再取消，狀態與按鈕正確切換。 |
| 2 | 停權的志工 V011 報名被拒，警示列出 2026-11-04 與 2026-11-06 兩個缺席日期。 |
| 3 | 隊長：匯入前 26 班都顯示「缺 N 人」；匯入示範資料得 28 筆接受、4 筆拒絕；匯入後摘要為人手不足 19、正常 5、額滿 2；解除停權未填原因會被擋下，填寫後 V011 解除成功。 |
| 4 | 沒有非本機請求與頁面錯誤；主控台錯誤只有預期的 403（V011 報名）；1024 與 375 px 無頁面層級的水平捲軸；375 px 的總覽表格在自己的捲動區內捲動。 |
| 5 | 志工與隊長畫面在 1024 與 375 px 的四張截圖。 |
| 6a | S001 額滿時，不在該班的志工看到「● 額滿」，報名按鈕改為「排候補」。 |
| 6b | 時段衝突不可報：SKIP。示範資料中沒有兩個同日同時段的班別，因此未在瀏覽器中檢查這個標籤。 |

**此測試找到並修正的問題：**

- 總覽的班別表與另一個區域的名稱重複，造成地標名稱衝突。表格區域改名為「班別明細」。
- 375 px 下總覽表格被壓縮，文字難以閱讀。表格改為在自己的捲動區內捲動。

### 執行注意

- 冒煙測試只能在前景執行。不要在背景啟動 `app.py` 或任何伺服器。2026-12-07 驗證時，在 shell 以背景方式啟動伺服器後，端點防護軟體（Cortex XDR）發出過一次警示。
- 若端點防護軟體攔截 Node 或無介面 Chromium，請向資安單位申請允許本專案資料夾。

## 10. 未驗證項目

- **其他未驗證：** Windows 真實檔案系統上靜態路徑結尾為點號（例如 `app.js.`）的行為；`--reset` 與另一個伺服器同時執行時的行為；真實網路上的 Host 檢查（目前只有程序內測試）。
- **已知限制（安全審查的建議項目，尚未修正）：** 沒有 socket timeout；靜態路徑結尾為點號會被接受；若 `-wal` 或 `-shm` 是資料夾，`--reset` 會把它改名而不是拒絕；備份不會自動清理；資料檔的權限沿用上層資料夾的設定，在共用的 Windows 帳號上，其他本機帳號可能讀取 `var/`。

### 手動檢查清單（冒煙測試未涵蓋）

以下項目需要人工確認。建議使用剛載入示範資料的資料庫。

1. **Excel 開啟 CSV 匯出檔。** 用 Excel 開啟「匯出」頁的三個檔案，確認中文正常顯示。（未驗證。）
2. **真實區域網路與其他裝置。** 預設只接受本機連線（第 8 節）。改為非本機部署前，必須先通過安全審查，才能在其他裝置上檢查。（未驗證。）
3. **列印。** 目前的 CSS 沒有列印樣式，列印版面未驗證。
4. **螢幕閱讀器。** 以螢幕閱讀器瀏覽主要操作，確認表格、按鈕與警示訊息可被朗讀。（未驗證。）
5. **時段衝突不可報標籤。** 需要兩個同日同時段的班別。目前示範資料沒有，無法檢查。

## 11. 模組對照

- `app.py`：命令列入口。解析參數、呼叫伺服器、處理 `--reset` 與啟動失敗的訊息。
- `vsched/__init__.py`：套件說明。
- `vsched/db.py`：SQLite 連線（外鍵、WAL、忙碌等待 5 秒）、資料表定義、交易包裝 `tx`、`now_str`。
- `vsched/errors.py`：`RuleError`，業務錯誤的代碼、訊息與 HTTP 狀態。
- `vsched/seed.py`：首次載入 `data/`，記錄資料問題。
- `vsched/rules.py`：缺席計數（`absences`）、停權判斷（`SUSPEND_THRESHOLD`）、解除停權、停權訊息。
- `vsched/signups.py`：報名（`sign_up`）、取消（`cancel`）、候補遞補（`fill_open_seats`）、我的報名與班別清單。
- `vsched/reports.py`：時段時數（`parse_slot_hours`）、總覽、名單、時數報表與 CSV 格式化（`to_csv`）。
- `vsched/importer.py`：紙本 CSV 匯入（`import_paper`）與示範檔載入（`load_sample`）。
- `vsched/server.py`：HTTP 伺服器與路由、身分與 Host 檢查、靜態檔案、`--reset` 備份、`make_server`、`run`。
- `static/index.html`：頁面骨架，載入 `style.css` 與 `app.js`。
- `static/app.js`：前端邏輯。呼叫 API，並以 `textContent` 顯示資料。
- `static/style.css`：樣式。
- `tests/__init__.py`：測試套件說明。
- `tests/helpers.py`：建立測試資料庫與測試班別、志工的輔助函式。
- `tests/test_seed.py`、`test_rules.py`、`test_signups.py`、`test_reports.py`、`test_importer.py`、`test_app.py`、`test_http_e2e.py`：見第 9 節。
- `tests/ui_smoke/run_ui_smoke.py`：瀏覽器冒煙測試的啟動程式，在程序內啟動伺服器並以前景執行 `run.mjs`。
- `tests/ui_smoke/run.mjs`：以 Playwright 執行的檢查腳本。見第 9 節。
- `data/volunteers.json`、`shifts.json`、`attendance_nov.json`：示範資料（首次載入來源）。
- `data/paper_signups.csv`：紙本報名示範檔。
- `docs/tech.md`：SDK 與資料檔的研究紀錄。
- `.gitignore`：忽略執行期產物、資料庫、備份與 `.kiro` 的大型或本機檔案。
