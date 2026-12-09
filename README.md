# 志工排班系統

醫院志工隊的離線排班網頁。志工可以在網頁上報名與取消班別。隊長可以看人手缺口、匯入紙本報名、處理缺席停權、計算服務時數並匯出 CSV。系統只使用 Python 標準函式庫與 SQLite，不需要安裝套件，也不連接外部網路。

設計決策與需求見 `.kiro/specs/2026-12-07-volunteer-scheduling/spec.md` 與 `decisions.md`。PM 第一輪回覆後的規則調整（報名截止時間、未知志工、時數欄位）見 `.kiro/specs/2026-12-08-pm-feedback-round1/spec.md` 與 `decisions.md`。

## 1. 功能與畫面

**志工畫面**：依日期列出班別，顯示已報人數、名額與我的狀態。可以報名、取消，也能看「我的報名」。名額滿時自動排候補，並顯示候補順位。報名與取消只能在班別開始前進行。班別開始後，該班別顯示為「已結束」，沒有任何操作按鈕（見第 4 節）。

未報名、有空位且沒有時段衝突的班別只顯示「報名」按鈕，沒有狀態標籤。額滿時按鈕為「排候補」。規格文字中的「可報名」僅指描述用語，畫面上沒有這個標籤。

**隊長畫面**（五個頁籤）：

| 功能 | 頁籤 | 說明 |
|---|---|---|
| 志工報名、取消與候補 | 志工畫面 | 名額滿時排候補。已確認的報名被取消時，依候補順序遞補。 |
| 人手不足的班別 | 總覽 | 每班顯示「缺 N 人」，可勾選「只看人手不足」。 |
| 紙本報名匯入 | 紙本匯入 | 上傳 CSV，或按「匯入示範資料」。每列套用報名規則，被拒絕的列會列出原因。匯入後，同班的紙本與線上報名會依登記時間重新排序，被擠到候補的志工列在結果頁（見第 5 節）。 |
| 缺席停權與解除 | 志工與停權 | 缺席達 2 次即停權。隊長填寫原因後可解除，解除紀錄會保留。 |
| 服務時數報表 | 時數報表 | 每位志工的出席次數、缺席次數與服務時數，可依月份篩選。名冊外的志工編號列在合計之後，標為「未知志工」。 |
| CSV 匯出 | 匯出 | 下載「總覽」、「報名名單」與「時數報表」三個檔案。 |

隊長也可以替志工報名（代為報名，表單在「總覽」頁）。代為報名使用同一套規則，來源記為「隊長代報」。隊長代報與代取消不受班別開始時間限制（見第 4 節）。

## 2. 快速開始

需要 Python 3.11 以上。本專案在 Python 3.14.6 上測試過。不需要 `pip install`。根目錄的 `requirements.txt` 只有註解，沒有執行期相依套件。Vercel 部署見第 13 節。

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

### 環境變數

所有環境變數都是選用的。`python app.py --help` 會列出它們。Vercel 上的設定方式與錯誤處理見第 13 節第 4 點。

| 變數 | 預設 | 說明 |
|---|---|---|
| `VSCHED_DB` | `var/volunteer.db`（Vercel 上為 `/tmp/volunteer.db`） | 資料庫路徑。`--db` 未指定時使用。 |
| `VSCHED_TZ` | `Asia/Taipei` | 時區。 |
| `VSCHED_ALLOWED_HOSTS` | 空 | 額外允許的 Host 網域，逗號分隔，不含 `*`。 |
| `VSCHED_DEMO_MODE` | 關（在 Vercel 上且未設 `DATABASE_URL` 時為開） | 展示模式：`1/0`、`true/false`、`yes/no`、`on/off`。 |
| `DATABASE_URL` | 未設定 | 保留給未來的資料庫。設定後程式拒絕啟動。 |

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
- 1 筆未知志工出勤：A108（V031，2026-11-18，缺席）同時存入 `attendance_unknown` 表，並列於時數報表的「未知志工」。

資料庫只在第一次建立時寫入示範資料。之後每次啟動，程式都會讀取 `data/volunteers.json` 與 `data/attendance_nov.json`，並補上缺少的未知志工出勤紀錄。既有資料庫不需要 `--reset`。若這兩個檔案缺少或格式錯誤，啟動會失敗並以非零結束碼結束，不會寫入任何資料。`data/paper_signups.csv` 不會自動匯入，需要隊長按「匯入示範資料」。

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
3. 班別已開始（只限志工身分）：`SHIFT_STARTED`（409）。見下一節。
4. 志工被停權：`SUSPENDED`（403）。錯誤訊息會列出缺席日期，例如「……因缺席紀錄過多已被停權，無法報名。缺席日期：2026-11-04 下午 13:30–17:00、2026-11-06 下午 13:30–17:00」。
5. 已報名此班別：`DUPLICATE_SIGNUP`（409）。
6. 同一日期與時段已報名其他班別：`SLOT_CONFLICT`（409）。
7. 名額未滿則確認，否則排候補。

### 報名與取消的截止時間

志工只能在班別開始時間之前報名與取消。班別的開始時間取自班別時段字串（上午為 08:30，下午為 13:30），以台北時間（`Asia/Taipei`，見第 13 節第 9 點）判斷。正好在開始時間那一刻，班別已結束。

- 報名或取消已開始的班別，回傳 409 `SHIFT_STARTED`，訊息為「班別已開始，無法報名」或「班別已開始，無法取消」。
- 取消時，先檢查報名是否存在、是否已取消、是否為本人，再檢查班別是否已開始。
- 志工畫面對已結束的班別顯示「已結束」，並隱藏報名、取消與排候補按鈕。志工自己的狀態（已報名、候補第 N 位）仍會顯示。「我的報名」列表本身沒有取消按鈕，取消只能在班別卡片上進行。
- `/api/shifts` 與 `/api/my/signups` 的每一筆資料都有 `ended` 欄位，`true` 表示已結束。
- 限制只適用於 `volunteer` 身分，並在伺服器執行。隱藏按鈕只是介面的便利，不是規則本身。
- 下列操作不受開始時間限制（PM 假設 A1、A2，尚待 PM 確認）：
  - 隊長代志工報名與代志工取消。
  - 紙本匯入（來源為 `paper`）。
  - 候補遞補，包括隊長取消已確認的報名後的遞補，以及解除停權後的遞補。

### 缺席停權與去重

同一位志工的缺席事件達到 `SUSPEND_THRESHOLD`（值為 2）即停權。事件以「日期、時段、志工」為單位計算。同一位志工在同一日期、同一時段的重複紀錄只算一次，因為同一個人不會在同一時段缺席兩次。

`data/attendance_nov.json` 的實際情況如下：

| 志工 | 紀錄 | 結果 |
|---|---|---|
| V011 | 2026-11-04 下午與 2026-11-06 下午各缺席一次 | 停權。報名會被拒絕。 |
| V010 | A005 與 A105 為相同的 2026-11-03 上午缺席紀錄 | 計為 1 次，不停權。第 10 列（S003）可以報名。 |
| V031 | A108 的志工不在名冊 | 排除於計數之外，並記入資料問題。 |

**去重發生在載入資料時，不在計數函式裡。** `vsched/seed.py` 第 92–96 行只保留每組（日期、時段、志工）的第一筆紀錄，其餘寫入 `data_issues`。`vsched/db.py` 第 46 行的 `UNIQUE(date, slot, volunteer_id)` 也會拒絕重複資料。`vsched/rules.py` 的 `absences()`（第 13 行）則計算資料庫中的每一列。

#### 改為原始計數（不去重）

要改成直接計算每一筆缺席紀錄，請做以下三步：

1. `vsched/seed.py`：刪除 `if key in kept_by_key:` 區塊（第 92 行起，包含寫入 `data_issues` 的那一段），並刪除 `kept_by_key[key] = rid`（第 96 行）。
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

- 候補順序依 `created_at`，相同時再依 `id`。`created_at` 是台北時間，精確到秒。紙本匯入則使用「登記時間」，並會在匯入後與同班的線上報名一起重新排序（見第 5 節）。
- 已確認的報名被取消時，系統會找出候補中第一位未被停權的志工，改為已確認，並寫入 `promoted_at`。
- 被停權的候補者會被跳過，保留候補狀態。
- 班別已開始後，隊長取消已確認的報名，仍會遞補候補第一位（見上節，A2）。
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

### 重新排序規則

紙本匯入後，只要某班別有一列紙本報名被接受，該班別就會重新排序。系統自 2026-12-08 起採用這項規則（PM 決定，對應 PM-F1 選項 a）。

- 同一班別的所有有效報名（已確認與候補，包括線上報名）依「登記時間」排序。登記時間相同（到秒）時，先寫入的報名在前。匯入前已存在的線上報名一定先寫入。
- 前 N 位（N 為班別容量）為已確認，其餘為候補。已確認的線上報名可能因此被移到候補。
- 系統不會自動通知任何人。志工下次開啟頁面時，會看到新的狀態（例如「候補第1位」）。
- 隊長的匯入結果頁會顯示「被擠到候補的志工」表（班別、志工、新的候補順位），並提醒要聯絡這些志工。
- 班別已開始（以台北時間判斷）時，不重新排序，該班別列在結果頁的「已開始的班別未重新排序」。隊長的操作不受開始時間限制，但重新排序仍不套用於已開始的班別。
- 重新匯入同一個檔案不會改變任何狀態。已接受的列都會變成 `DUPLICATE_SIGNUP`，因此沒有班別需要重新排序。
- 整批匯入仍在同一個交易中完成。
- 匯入結果保留在「紙本匯入」頁，切換頁籤後仍會顯示，直到下一次匯入或更換身分。重新整理頁面後會消失。

匯入結果的報告欄位如下。報告存於 `paper_imports.report_json`。

| 欄位 | 內容 |
|---|---|
| `confirmed`、`waitlist` | 本次匯入接受的紙本列，依重新排序後的最終狀態計算。 |
| `demoted` | 重新排序把已確認改為候補的每一筆報名，包含本次匯入的紙本列。每筆有班別、志工與新的候補順位（`position`）。 |
| `moved_up` | 只含匯入前就已存在的報名，由候補升為已確認。本次匯入的紙本列不列入，因為它們已計入 `confirmed`。 |
| `not_rebalanced` | 因班別已開始而未重新排序的班別編號。 |
| `demoted_count` | `demoted` 的筆數。匯入歷史列表的「被擠到候補」欄顯示此數字；舊的匯入紀錄沒有此欄位，顯示 0。 |

「被擠到候補」名單只在匯入結果頁顯示，並存於資料庫中。沒有 API 能在之後取回完整名單（見第 8 節）。

### 匯入規則

- 系統依「登記時間」、再依「列號」排序後逐列處理，不是依檔案順序。
- 每列都經過與網頁相同的報名規則（`signups.sign_up`，來源為 `paper`），但不受班別開始時間限制（PM 假設 A1，尚待確認）。
- 被拒絕的列不會寫入資料庫。拒絕訊息會附上原始列號。
- 整個檔案在同一個交易中完成。發生非預期錯誤時，整批回復，不會留下部分資料。
- 欄位為空白或登記時間格式錯誤時，代碼為 `INVALID_ROW`，該列被拒絕。
- 標題缺少欄位、檔案不是 UTF-8、資料列超過 5,000 列（`MAX_DATA_ROWS`），都會回傳 `BAD_CSV`（400），且不寫入任何資料。
- 整個請求內容上限為 1 MB。超過時回傳 413 `PAYLOAD_TOO_LARGE`。

### 示範檔的結果

在剛載入示範資料的資料庫上匯入 `data/paper_signups.csv`（32 列）：

- 接受 28 筆：已確認 24、候補 4。
- 在剛載入示範資料的資料庫上，重新排序不改變任何狀態，`demoted` 與 `moved_up` 皆為空。（報名規則已依登記時間順序套用每一列，因此排序結果與原本相同。）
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
- 名冊外的志工編號會另列在報表的「未知志工」，附說明「以下志工編號不在名冊中，請確認」。目前只有 V031 一筆（出席 0、缺席 1、0 小時）。未知志工不計入合計列，合計只含名冊內的志工（PM 假設 A3，尚待確認）。
- 時數報表可用 `month=YYYY-MM` 篩選。格式錯誤時回傳 400。

### CSV 匯出

| 檔名 | 內容 |
|---|---|
| `overview.csv` | 每個班別的確認人數、候補、缺額與狀態 |
| `signups.csv` | 有效報名名單，含候補順位與來源 |
| `hours.csv` | 每位名冊志工的出席次數、缺席次數與服務時數，接著是「合計」列（只含名冊內志工），最後是未知志工列（姓名為「未知志工（不在名冊）」，隊伍空白） |

`hours.csv` 的標題列為 `編號, 姓名, 隊伍, 出席次數, 缺席次數, 服務時數`。舊版為 `志工編號, 姓名, 隊別, 出席次數, 缺席次數, 服務時數`。若有試算表或程式依賴舊標題，需要一併更新。「缺席次數」是 PM 未列出的額外欄位，保留它是為了讓只有缺席紀錄的志工（例如 V031）不會顯示成 0 次 0 小時（PM 假設 A4）。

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
| GET | `/api/identities` | 不需要 | 回傳 `volunteers`（姓名與隊別）、`roles` 與 `demo_mode`（展示模式時為 `true`）。公開，見第 8 節。 |
| GET | `/api/shifts` | 任一 | 所有班別與人數，每筆含 `ended`。志工身分會附上 `my`。 |
| POST | `/api/signups` | 任一 | 內容 `{"volunteer_id", "shift_id"}`。志工只能替自己報名，且只能在班別開始前（見第 4 節）。隊長可替任何志工報名。 |
| POST | `/api/signups/{id}/cancel` | 任一 | 取消報名。本人或隊長可取消；本人取消須在班別開始前。回傳 `{cancelled, promoted}`。志工身分時，`promoted` 只含 `shift_id` 與 `status`，不含被遞補者的姓名與編號；隊長身分時為完整內容。 |
| GET | `/api/my/signups` | 志工 | 我的有效報名與候補順位，每筆含 `ended`。 |
| GET | `/api/captain/overview?only_short=1` | 隊長 | 班別總覽、摘要與 `suspended_signups`。 |
| GET | `/api/captain/shifts/{id}/roster` | 隊長 | 班別的已確認與候補名單。 |
| GET | `/api/captain/volunteers` | 隊長 | 志工名冊、停權狀態與解除紀錄。 |
| POST | `/api/captain/suspensions/{vid}/lift` | 隊長 | 內容 `{"reason": "……"}`。回傳 `{lift, promoted}`。 |
| GET | `/api/captain/hours?month=2026-11` | 隊長 | 時數報表。回傳 `rows`（名冊內志工）、`totals`（合計，只含名冊內志工）、`skipped_slots`，以及 `unknown`（未知志工列表，每筆含 `volunteer_id`、`name`、`team`、`attended`、`absent`、`hours`）。 |
| POST | `/api/captain/import/paper` | 隊長 | 請求內容為原始 CSV 文字。伺服器不檢查 Content-Type。回傳匯入報告，含 `demoted`、`moved_up`、`not_rebalanced`、`demoted_count`。 |
| POST | `/api/captain/import/paper/sample` | 隊長 | 匯入 `data/paper_signups.csv`，回傳內容同上。 |
| GET | `/api/captain/import/history` | 隊長 | 匯入紀錄，每筆含 `demoted_count`，不含完整報告。 |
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

其他錯誤代碼：`BAD_HOST`（403，Host 不在允許清單，見第 8 節與第 13 節）、`NOT_FOUND`（404）、`METHOD_NOT_ALLOWED`（405）、`PAYLOAD_TOO_LARGE`（413）、`SHIFT_STARTED`（409，班別已開始）、`BUSY`（503，資料庫忙碌超過 5 秒）、`INTERNAL`（500，只回傳固定訊息「系統發生錯誤」，詳細錯誤寫在伺服器記錄：本機為 stderr，Vercel 為 Runtime Logs）、`CONFIG`（500，伺服器設定錯誤，`detail.reason` 為原因代碼，見第 13 節第 4 點）。

## 8. 安全與部署

以下內容請在部署前閱讀。

1. **「目前身分」下拉選單不是登入。** 沒有任何人會被驗證。能連到這個埠號的人，都可以選「隊長」並執行隊長的所有操作。
2. **不要把 `--host` 改成非本機位址（例如 `0.0.0.0`）。** 同一網路上的每台裝置都會取得隊長權限，可以讀取、匯出、取消任何報名、解除停權與匯入資料，而且沒有密碼。不要用在醫院、共用或訪客網路。
3. **`/api/identities` 是公開的。** 不需要任何標頭，就會回傳整份名冊（姓名與隊別）給能連到伺服器的人。在 Vercel 上，這代表整個網際網路。
4. **Host 標頭檢查。** 伺服器只接受 `localhost`、IP 位址（IPv4 或 IPv6），以及 `VSCHED_ALLOWED_HOSTS` 列出的網域與 Vercel 的系統網址作為 Host。其他名稱（例如 `mypc.local`）會回傳 403 `BAD_HOST`。本機請使用 `http://localhost:8000/` 或 `http://127.0.0.1:8000/`。這項檢查用來防止 DNS rebinding。因為身分只靠標頭判斷，攻擊者網站若能把自己的網域指向 127.0.0.1，就能假冒本機請求。在 Vercel 這個公開網址上，這項檢查只是衛生措施，不是存取控制（見下節）。
5. **個人資料不可進入 git。** `var/` 與 `*.bak-*` 備份已列入 `.gitignore`。`data/` 內目前的志工姓名是虛構資料，而 `data/` 不在忽略清單中，會被 git 追蹤。每次啟動都會讀取 `data/` 內的 `volunteers.json` 與 `attendance_nov.json`，沒有命令列參數可以改變來源。要使用真實名冊，必須替換 `data/` 內的檔案，因此請勿把真實名冊提交到 git。
6. **`--reset` 只能在沒有其他伺服器使用同一資料庫時執行。** 見第 3 節。
7. **輸入限制。** 請求內容上限 1 MB。每次匯入上限 5,000 列。
8. **本機伺服器沒有 socket timeout。** 慢速或閒置的連線會一直佔用執行緒與連線。因此本機伺服器只適合單機使用，不可對區域網路或網際網路開放。Vercel 上的部署由平台管理連線與逾時（`vercel.json` 的 `maxDuration` 為 30 秒），不是這個本機伺服器。

### 公開部署的安全聲明（Vercel）

部署到 Vercel 會讓網站變成公開網址。以下 14 點在部署前必須知道。

1. **展示用，資料是虛構的。** 請勿輸入或放入真實個資：真實姓名、聯絡方式、真實名冊、真實出勤或停權紀錄。這包括報名頁、解除停權原因、紙本 CSV 匯入，以及 `data/` 資料夾。
2. **「目前身分」下拉選單不是登入。** 網站在網際網路上時，任何知道網址的人都可以當隊長：看名冊與三種匯出檔、替任何人報名或取消、解除停權、匯入 CSV。「開始後不能報名或取消」的規則只約束一般使用者，擋不住直接送出 `X-Role: captain` 的人。
3. **`/api/identities` 是公開的。** 會列出全部志工的姓名與隊別。
4. **分享網址之前，先開啟 Deployment Protection。** 在 Vercel 專案設定中開啟，Production 與 Preview 都要。用無痕視窗確認看到的是 Vercel 的登入或密碼頁，不是系統。每個預覽網址與分支網址（`VERCEL_URL`、`VERCEL_BRANCH_URL`）都是獨立的公開網址。是否可用取決於你的方案（未驗證）。
5. **展示模式的資料放在 `/tmp`。** 每個實例各有一份，實例回收就消失。不同訪客可能連到不同實例，名額與候補順序因此不可靠。同一實例上，一位訪客輸入的內容會被其他訪客在隊長畫面看到。不要把結果當成真實名冊。
6. **不要在 Vercel 上設定 `VSCHED_DEMO_MODE=0`，也不要安裝資料庫整合**（例如 Neon）。整合會設定 `DATABASE_URL`，程式依設計拒絕啟動，所有請求回 500 `CONFIG`。
7. **網域。** `*.vercel.app` 的系統網址會自動允許。自訂網域要在 `VSCHED_ALLOWED_HOSTS` 逐一列出：只寫網域名稱，逗號分隔，不含 `https://`，不可用 `*`，`www.` 也要各列一筆。否則該網域回 403 `BAD_HOST`。該回應的訊息提到 localhost，與此情況無關。
8. **Git 儲存庫要設為私有。** 裡面有交付文件（`pm回覆.txt`、`產出驗收文件.txt`、`signups.csv`、`acceptance/` 的 PDF、`.kiro/`）。`.vercelignore` 與 `excludeFiles` 只是不讓它們進入函式，不會把它們從儲存庫移除。Vercel 的 Output Directory 與 Root Directory 保持預設，不要新增 `public/`。`data/` 與 `static/` 會被打包，`data/volunteers.json` 的內容會出現在 `/api/identities`。真實名冊絕不可放進 `data/`。
9. **本機使用不變，且只適合一台受信任的電腦。** 不要在共用或訪客網路用 `--host 0.0.0.0`。內建的 `wsgiref` 伺服器不是給網際網路用的。
10. **所有時間用 Asia/Taipei。** 資料庫存不含時區的本地時間字串。找不到時區資料時退回固定 UTC+8（台灣沒有日光節約時間）。
11. **日誌。** 程式在 Vercel 上不寫請求日誌。設定錯誤與例外的詳細內容在 Runtime Logs。Vercel 平台自己有請求日誌（路徑、狀態、來源位址），不在程式控制內。程式不記錄請求內容。
12. **沒有流量限制。** 公開網址可能被大量呼叫，用掉函式時間與 `/tmp` 空間。可用 Vercel Firewall 規則與花費上限（依方案，未驗證）。
13. **真實資料上線前的順序。** 先 Deployment Protection，再存取碼，再隊長密碼，必要時才做真實帳號（見 `docs/vercel-deployment-analysis.md` 第 5.2 節）。並且要先完成資料庫遷移（同文件第 4 節）。兩者都需要使用者確認並另開 spec。目前都**尚未實作**。
14. **無法在本機驗證（UNVERIFIED）。** Vercel 把 rewrite 之後的請求原始路徑交給 `api/index.py` 的方式（rewrite 目的地為 `/api/index`）、`includeFiles` 是否打包 `app.py`、`vsched/`、`static/` 與 `data/`、`.vercelignore` 是否適用於 Git 部署、空的 `requirements.txt` 是否被接受、`PATH_INFO` 與 `Host` 的實際內容、拒絕請求後的連線處理、冷啟動時間、HTTPS 與 HSTS 由平台提供。

### 報名截止規則的限制

以下限制是第 4 節截止規則的已知範圍，請在使用前閱讀：

1. 截止規則的可信度與身分標頭相同。伺服器只看 `X-Role` 標頭，能連到埠號的人可以送出 `X-Role: captain`，繞過開始時間的限制，與其他隊長操作一樣。截止規則不是登入或權限控制。
2. 隊長代報與代取消、紙本匯入、以及各種遞補（隊長取消後的遞補與解除停權後的遞補）刻意不受開始時間限制（PM 假設 A1、A2，尚待確認）。志工身分無法觸發這些操作。
3. 截止時間以伺服器的時鐘為準，時區為 `VSCHED_TZ`（預設 `Asia/Taipei`）。程式不與時間伺服器同步。時鐘錯誤會讓班別提早或延後結束。正式執行時一律使用真實時鐘；只有測試與冒煙測試會在程序內注入固定時間，任何網路請求都無法改變時鐘。
4. 時段字串無法解析出 `HH:MM` 開始時間時，該班別視為未結束，報名與取消不會被截止規則擋下。班別只在第一次建立資料庫時由 `data/shifts.json` 載入。修改資料檔時要特別小心。
5. 每次啟動都會讀取 `data/volunteers.json` 與 `data/attendance_nov.json`，即使資料庫已存在。檔案缺少或格式錯誤時，啟動失敗，不改變任何資料。未知志工紀錄以 `INSERT OR IGNORE` 寫入，重複啟動不會新增資料。它使用 JSON 檔中的名冊，而不是資料庫 `volunteers` 表中的名冊；若兩者不一致，同一位志工可能同時出現在名冊列與未知志工列。
6. 未知志工的編號、出勤日期與班別是個人資料，存放於 `var/volunteer.db` 的 `attendance_unknown` 表。只有隊長在時數報表與時數 CSV 中看得到，志工看不到。

### 紙本匯入的殘餘風險

以下風險是紙本匯入重新排序的設計或已接受的限制。安全審查（2026-12-08）已評為 PASS，這些項目不阻擋上線，但隊長必須知道。

1. **隊長可以依設計把志工擠到候補，系統不通知志工。** 隊長要查看匯入結果頁的「被擠到候補的志工」表，並自行聯絡這些志工。
2. **排序依據是紙本上手寫的登記時間。** 系統只檢查格式，不檢查範圍。錯誤的年份（例如 0001 年）會改變班別的順序，一次匯入可能擠掉多個班別的志工。要還原時，取消錯誤的紙本報名，之後的候補會依時間順序遞補。
3. **被擠到候補的名單只在匯入結果頁與資料庫（`paper_imports.report_json`）中。** 沒有 API 能在之後取回完整名單，匯入歷史只顯示人數。離開頁面前請先抄下名單。`imported_by` 記錄的是角色標籤 `captain`，不是操作者本人（本節開頭第 1 點的身分說明）。
4. **匯入時會占用資料庫寫入鎖。** 整批匯入（最多 5,000 列）在同一個交易中執行，其他寫入最多等待 5 秒，之後可能得到 503 `BUSY`。
5. **匯入歷史列表會讀取每一筆已存的報告。** 報告包含完整的拒絕列表，匯入次數多時歷史列表會變慢。

建議：匯入前先檢查「登記時間」欄，確認年份與格式正確。匯入時不要讓志工同時報名。

其他實作上的保護：

- 所有 SQL 都使用 `?` 參數，不拼接使用者輸入。
- 前端以 `textContent` 顯示資料，不使用 `innerHTML`。
- 靜態檔案只提供副檔名在允許清單（`.html`、`.js`、`.css`、`.svg`、`.ico`、`.png`、`.txt`）內的檔案。路徑每段必須以英文字母或數字開頭，只能包含英文字母、數字、`.`、`_`、`-`，且不得是 Windows 保留名稱（`CON`、`PRN`、`AUX`、`NUL`、`COM0`–`COM9`、`LPT0`–`LPT9`，不分大小寫）。目前 `static/` 有 `index.html`、`ui.js`、`app.js` 與 `style.css`。
- 伺服器的 stderr 每個請求只記錄方法、路徑與狀態碼，不記錄請求內容（Vercel 上程式不寫請求日誌）。發生非預期錯誤時，traceback 也會寫到伺服器記錄，但不會回傳給用戶端。
- 伺服器不設定 CORS 標頭。
- 停權解除紀錄的 `lifted_by` 固定為 `captain`。因為所有隊長共用同一個身分，系統無法分辨是哪一位隊長操作。

## 9. 測試

```powershell
python -X utf8 -m unittest discover -s tests -t .
```

目前結果為 `Ran 572 tests`，最後一行為 `OK (skipped=3)`。3 項跳過都是時區測試：兩項需要 IANA 時區資料，一項需要 `tzset`（Windows 沒有）。各模組測試數如下。`acceptance/facts.json` 仍記錄 Vercel 改造之前的 296 項，見第 12 節。

| 測試檔 | 測試數 | 涵蓋範圍 |
|---|---|---|
| `tests/test_seed.py` | 26 | 首次載入的數量、去重、資料問題、重複載入不變、未知志工出勤的補寫。 |
| `tests/test_rules.py` | 15 | 缺席計數、停權判斷、解除停權。 |
| `tests/test_signups.py` | 50 | 報名規則、開始時間邊界（開始前一秒可報名，開始時刻即已結束）、候補、取消、遞補、並行報名的名額上限、`ended` 欄位。 |
| `tests/test_rebalance.py` | 11 | `rebalance_shift`：依登記時間重新排序、已排好的班別不變、同秒先寫入者優先、停權者保留名額且不被遞補、取消的報名不計、`created_at` 不變、候補順位與 `_waitlist_rank` 一致。 |
| `tests/test_reports.py` | 24 | 時段時數、總覽、時數報表（含未知志工）、CSV 格式。 |
| `tests/test_importer.py` | 25 | 紙本匯入的 28、24、4、4 結果、重複匯入、原子性、BAD_CSV；重新排序後的 `demoted`、`moved_up`、`not_rebalanced` 與 `demoted_count`。 |
| `tests/test_app.py` | 40 | 命令列參數、`--reset` 的備份與拒絕、埠號被占用的情況。 |
| `tests/test_app_entry.py` | 29 | `app.py` 的頂層 `app`、匯入時沒有檔案或資料庫存取、延遲建立、設定錯誤不洩漏設定值（`ConfigErrorLeakTests`）、透過真實伺服器的早期拒絕。 |
| `tests/test_clock.py` | 21 | UTC 轉台北時間、跨日邊界、`VSCHED_TZ` 的選擇與預設、資料缺漏時的固定 UTC+8 退路、無效或其他缺漏時區的設定錯誤。 |
| `tests/test_config.py` | 52 | 環境變數解析、Host 允許清單的正規化與拒絕規則、展示模式的預設與覆寫、`DATABASE_URL` 守門、原因代碼。 |
| `tests/test_deploy_files.py` | 24 | `vercel.json` 的鍵名與值（`functions` 指向 `api/index.py`、`includeFiles` 含 `app.py`、`vsched/`、`static/`、`data/`、rewrite 指向 `/api/index`）、`requirements.txt`、`.python-version`、`.vercelignore` 的內容與必要條目；打包範圍與忽略規則是否互相衝突，逐一檢查實際的檔案樹。 |
| `tests/test_api_entry.py` | 12 | `api/index.py` 轉接殼：從其他工作目錄匯入、只匯出 `app` 與 `application`、匯入沒有副作用、`api/` 內只有一個 `.py` 檔、經由轉接殼的端對端請求。 |
| `tests/test_privacy.py` | 15 | 志工取消報名的回覆不含被遞補者的姓名與編號，各志工可達路由的回應不含其他志工的識別資料。 |
| `tests/test_routes_host.py` | 16 | Host 判斷：`localhost` 與 IP 位址、允許清單、大小寫、埠號、結尾的點，以及沒有萬用字元或後綴比對。 |
| `tests/test_wsgi.py` | 47 | WSGI 應用：角色矩陣（401、403）、Host 先於身分檢查、請求大小限制、錯誤格式、根路徑。 |
| `tests/test_wsgi_paths.py` | 27 | 路徑解碼只做一次、靜態檔案允許清單、惡意路徑、空路徑即根路徑。 |
| `tests/test_wsgi_runtime.py` | 13 | 錯誤映射（500、503 `BUSY`）、每個請求的資料庫連線會關閉、延遲初始化與失敗後重試、多執行緒：八個首次請求只種子化一次，十二個執行緒恰好填滿三個名額。 |
| `tests/test_wsgi_wsgiref.py` | 14 | 透過真實 `wsgiref` 處理器執行應用；回應中沒有 hop-by-hop 標頭。 |
| `tests/test_http_e2e.py` | 39 | HTTP 介面、身分、開始時間（409 `SHIFT_STARTED`）、`ended` 欄位、未知志工的時數 JSON 與 CSV、靜態檔案路徑、Host 檢查、請求大小限制、匯出。 |
| `tests/test_acceptance_builder.py` | 55 | 驗收資料包的建置器：程式碼擷取與符號解析、路徑防護、HTML 跳脫、圖號與缺圖註記、欄寬計算、`--check` 結束碼。 |
| `tests/test_facts_guard.py` | 17 | `facts.json` 新鮮度檢查（測試總數、各模組數、狀態與缺檔）與擷取流程只在測試通過時寫入。 |
| 合計 | 572 | 與套件輸出相同（`Ran 572 tests`）。 |

HTTP 測試會在測試程序內以 `vsched.server.make_server`（埠號 0，綁定 127.0.0.1）啟動伺服器，並在執行緒中服務請求。測試不會執行 `app.py`，也不會開啟瀏覽器。測試使用暫存資料夾，不會寫入 `var/`。

測試的伺服器與領域函式都使用固定時鐘，由 `tests/helpers.py` 的 `fixed_clock()` 提供，固定時間為 `2026-12-08 10:00:00`。示範班別日期在 2026-12-14 之後，若測試使用真實時鐘，會在該日之後因班別已開始而失敗。使用固定時鐘後，測試結果不依賴今天的日期。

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

啟動程式會在同一個程序內，以暫存資料庫與 loopback 上的空閒埠號啟動伺服器，並注入固定時鐘 `2026-12-14 09:00:00`。此時鐘只用於冒煙測試，讓結果不依賴執行當天的日期。正式執行 `python app.py` 一律使用真實時鐘。啟動程式接著以前景子程序執行 `node tests/ui_smoke/run.mjs`，結束後關閉伺服器。每項檢查輸出一行 `PASS`、`FAIL` 或 `SKIP`，最後一行為 `RESULT:`。有任何 FAIL 時結束碼為 1。截圖寫入 `.tmp-verify/ui-smoke/`。

執行完成後，若不再需要 Playwright，可刪除安裝目錄：

```powershell
Remove-Item -Recurse -Force .tmp-verify\node_modules
```

**檢查內容**（最近一次記錄的結果，`.tmp-verify/ui-smoke/report.txt`：10 PASS、0 FAIL、1 SKIP，SKIP 為 6b）：

| 編號 | 檢查內容 |
|---|---|
| 1 | 志工 V001 報名 S002（2026-12-14 下午，開放中）後顯示已報名，取消後狀態標籤消失，報名鈕恢復。 |
| 2 | 停權的志工 V011 報名 S002 時，警示區列出兩個缺席日期 2026-11-04 與 2026-11-06。 |
| 3 | 隊長：匯入前 26 班都顯示「缺 N 人」；匯入示範資料得 28 筆接受、4 筆拒絕；匯入後摘要為人手不足 19、正常 5、額滿 2；解除停權未填原因會被擋下，填寫後 V011 解除成功。 |
| 4 | 沒有非本機請求與頁面錯誤；非預期的 HTTP 錯誤列表精確等於 `POST /api/signups 403` 與 `POST /api/signups 409`（後者為檢查 7 的刻意請求）；1024 與 375 px 無頁面層級的水平捲軸；375 px 的總覽表格在自己的捲動區內捲動。 |
| 5 | 志工與隊長畫面在 1024 與 375 px 的四張截圖。 |
| 6a | S003（2026-12-15 上午，開放中）額滿：顯示「● 額滿」，報名按鈕改為「排候補」。 |
| 6b | 時段衝突不可報：SKIP。示範資料中沒有兩個同日同時段的班別，因此未在瀏覽器中檢查這個標籤。 |
| 7 | S001（2026-12-14 上午，已結束）對志工 V001：顯示「已結束」與已報名狀態，沒有任何操作按鈕；頁面以 `fetch` 直接 POST 報名，回傳 409 `SHIFT_STARTED`。 |
| 8 | 隊長的時數報表列出 V031 未知志工列（出席 0、缺席 1），並顯示「以下志工編號不在名冊中，請確認」。 |
| 9 | 紙本匯入後的重新排序。V003 在匯入前已線上報名 S003，當時班別還有空位，V003 得到確認席位。示範檔中 S003 的 4 位紙本志工（V009、V010、V012、V013）登記時間都較早，因此匯入後 V003 被擠到候補第 1 位。隊長的「被擠到候補的志工」表列出 V003（班別 S003、新的候補順位第 1 位），並顯示不通知的提醒；V003 的頁面顯示「候補第1位」。 |
| 10 | 展示模式伺服器顯示橫幅（`role="status"`、文字與頁首位置正確、字級 18 px 以上、對比 4.5:1 以上、1024 與 375 px 無水平捲軸）；一般伺服器沒有橫幅。需要以展示模式啟動的第二個伺服器，`run_ui_smoke.py` 會自動啟動。 |

**此測試找到並修正的問題：**

- 總覽的班別表與另一個區域的名稱重複，造成地標名稱衝突。表格區域改名為「班別明細」。
- 375 px 下總覽表格被壓縮，文字難以閱讀。表格改為在自己的捲動區內捲動。

### 執行注意

- 冒煙測試只能在前景執行。不要在背景啟動 `app.py` 或任何伺服器。2026-12-07 驗證時，在 shell 以背景方式啟動伺服器後，端點防護軟體（Cortex XDR）發出過一次警示。
- 若端點防護軟體攔截 Node 或無介面 Chromium，請向資安單位申請允許本專案資料夾。

## 10. 未驗證項目

目前尚未驗證的項目如下：

- **6b 時段衝突不可報標籤**：示範資料沒有同日同時段的班別，瀏覽器中未檢查。
- **Excel 開啟匯出檔**：CSV 的 BOM 與中文顯示未用 Excel 實測。
- **其他裝置與真實區域網路**：目前只測試本機連線。
- **PM-F1 已答覆（2026-12-08，選項 a）**：紙本登記依登記時間與線上報名一起排序，已確認的線上報名可能被移到候補（見第 5 節）。這個規則已實作。詳見 `.kiro/specs/2026-12-07-volunteer-scheduling/prd/pm-open-questions.md`。
- **假設 A6 至 A10 尚未經 PM 確認**：同一志工同一班紙本與線上都有報名時仍拒絕為重複報名；已開始的班別不重新排序；停權志工保留既有名額且不被遞補；同一秒先寫入者優先；只有紙本匯入會重新排序。PM-F2（登記時間的合理性檢查與大量擠出時的確認）也尚未決定。
- **Vercel 部署**：本機無法驗證 Vercel 的路由、打包、環境變數、Deployment Protection 與冷啟動。完整清單見第 13 節第 12 點。
- **時區資料**：本機只跑了固定 UTC+8 退路，3 項時區測試因此略過。建議在 Linux 或 CI 上執行。
- **Python 3.12**：Vercel 使用 3.12，本機只有 3.14.6。程式的相容性以讀碼與語法檢查確認，未在 3.12 實際執行。

其他未驗證：Windows 真實檔案系統上靜態路徑結尾為點號（例如 `app.js.`）的行為；`--reset` 與另一個伺服器同時執行時的行為；真實網路上的 Host 檢查（目前只有程序內測試）。

- **已知限制（安全審查的建議項目，尚未修正）：** 沒有 socket timeout；靜態路徑結尾為點號會被接受；若 `-wal` 或 `-shm` 是資料夾，`--reset` 會把它改名而不是拒絕；備份不會自動清理；資料檔的權限沿用上層資料夾的設定，在共用的 Windows 帳號上，其他本機帳號可能讀取 `var/`。

### 手動檢查清單（冒煙測試未涵蓋）

以下項目需要人工確認。建議使用剛載入示範資料的資料庫。

1. **Excel 開啟 CSV 匯出檔。** 用 Excel 開啟「匯出」頁的三個檔案，確認中文正常顯示。（未驗證。）
2. **真實區域網路與其他裝置。** 預設只接受本機連線（第 8 節）。改為非本機部署前，必須先通過安全審查，才能在其他裝置上檢查。（未驗證。）
3. **列印。** 目前的 CSS 沒有列印樣式，列印版面未驗證。
4. **螢幕閱讀器。** 以螢幕閱讀器瀏覽主要操作，確認表格、按鈕與警示訊息可被朗讀。（未驗證。）
5. **時段衝突不可報標籤。** 需要兩個同日同時段的班別。目前示範資料沒有，無法檢查。

## 11. 模組對照

- `app.py`：命令列入口與 WSGI 入口。頂層 `app`（同 `application`）是延遲初始化的 WSGI 可呼叫物件：第一個請求時從環境變數建立應用，失敗的建立不快取。命令列負責解析參數、檢查設定、呼叫伺服器、處理 `--reset` 與啟動失敗的訊息。在 Vercel 上，函式是 `api/index.py`，它再匯入這裡的 `app`。
- `vsched/__init__.py`：套件說明。
- `vsched/db.py`：SQLite 連線（外鍵、WAL、忙碌等待 5 秒）、資料表定義（含 `attendance_unknown`，存放名冊外志工的出勤）、交易包裝 `tx`、`now_str`（委派給 `vsched/clock.py`）。
- `vsched/errors.py`：`RuleError`，業務錯誤的代碼、訊息與 HTTP 狀態。
- `vsched/wsgi.py`：WSGI 應用（`create_app`）。請求管線：Host 檢查、`Transfer-Encoding` 與 `Content-Length`、1 MB 上限、路由、身分、錯誤回應與安全標頭、靜態檔案。
- `vsched/routes.py`：路由表 `ROUTES`（17 條）與各路由處理函式，包括角色檢查、志工取消回覆的過濾（`_volunteer_view_of_cancel`）、Host 判斷（`_host_is_local`）與靜態路徑規則。
- `vsched/config.py`：環境變數設定（`config_from_environ`）、Host 允許清單、`DATABASE_URL` 守門（`ensure_supported`）與 `ConfigError` 原因代碼。
- `vsched/clock.py`：台北時間（`now`、`now_str`）。`VSCHED_TZ` 可覆寫；找不到 `Asia/Taipei` 時區資料時退回固定 UTC+8。
- `vsched/seed.py`：首次載入 `data/`，記錄資料問題；每次啟動補寫未知志工出勤（`ensure_unknown_attendance`）。
- `vsched/rules.py`：缺席計數（`absences`）、停權判斷（`SUSPEND_THRESHOLD`）、解除停權、停權訊息。
- `vsched/signups.py`：報名（`sign_up`）、取消（`cancel`）、開始時間判斷（`SHIFT_STARTED`、`ended`）、候補遞補（`fill_open_seats`）、依登記時間重新排序一個班別（`rebalance_shift`）、我的報名與班別清單。
- `vsched/reports.py`：時段時數（`parse_slot_hours`）、總覽、名單、時數報表（含未知志工 `unknown`）與 CSV 格式化（`to_csv`）。
- `vsched/importer.py`：紙本 CSV 匯入（`import_paper`，匯入後依登記時間重新排序受影響的班別，並寫入報告）與示範檔載入（`load_sample`）。
- `vsched/server.py`：本機啟動器。以 `wsgiref` 在執行緒中服務 `vsched/wsgi.py` 的應用、綁定埠號、`--reset` 備份、`make_server`（固定時鐘注入）、`run`。已不再有 `http.server` 的處理器。
- `static/index.html`：頁面骨架，依序載入 `style.css`、`ui.js`、`app.js`。
- `static/ui.js`：共用的 DOM 輔助函式與顯示用的標籤函式（例如 `h`、`table`、`endedChip`、`demotedSection`），以 `textContent` 建立元素。`demotedSection` 產生匯入結果中的「被擠到候補的志工」表與「已開始的班別未重新排序」說明。必須在 `app.js` 之前載入。
- `static/app.js`：前端邏輯。呼叫 API，並以 `textContent` 顯示資料。
- `static/style.css`：樣式。
- `tests/__init__.py`：測試套件說明。
- `tests/helpers.py`：建立測試資料庫與測試班別、志工的輔助函式，以及固定時鐘 `fixed_clock()`（`FIXED_NOW = 2026-12-08 10:00:00`）。
- `tests/test_seed.py`、`test_rules.py`、`test_signups.py`、`test_rebalance.py`、`test_reports.py`、`test_importer.py`、`test_app.py`、`test_http_e2e.py`、`test_acceptance_builder.py`、`test_facts_guard.py`、`test_app_entry.py`、`test_api_entry.py`、`test_clock.py`、`test_config.py`、`test_deploy_files.py`、`test_privacy.py`、`test_routes_host.py`、`test_wsgi.py`、`test_wsgi_paths.py`、`test_wsgi_runtime.py`、`test_wsgi_wsgiref.py`：見第 9 節。
- `tests/ui_smoke/run_ui_smoke.py`：瀏覽器冒煙測試的啟動程式，在程序內啟動伺服器（注入固定時鐘 `2026-12-14 09:00:00`），並以前景執行 `run.mjs`。
- `tests/ui_smoke/run.mjs`：以 Playwright 執行的檢查腳本。見第 9 節。
- `data/volunteers.json`、`shifts.json`、`attendance_nov.json`：示範資料（首次載入來源；每次啟動都會讀取前兩者與 `attendance_nov.json`）。
- `data/paper_signups.csv`：紙本報名示範檔。
- `docs/tech.md`：SDK 與資料檔的研究紀錄。
- `docs/vercel-deployment-analysis.md`：Vercel 部署分析（平台事實、SQLite 評估與遷移提案、身分與個資檢查，第 9 節為實作狀態）。
- `api/index.py`：Vercel 的函式入口，`api/` 內唯一的 `.py` 檔。它從根目錄的 `app.py` 匯入 `app` 並設定 `application = app`，沒有其他邏輯。`api/` 內不可再放 `.py` 檔，否則每個檔都會變成一個函式。
- `vercel.json`：Vercel 函式設定。`functions` 的鍵為 `api/index.py`，`includeFiles` 為 `{app.py,vsched/**,static/**,data/**}`，`excludeFiles` 排除測試、文件與私有資料，`maxDuration` 為 30；`rewrites` 把所有路徑（`/(.*)`）導向 `/api/index`。
- `.vercelignore`：部署時排除的私有與交付檔案（`tests/`、`docs/`、`acceptance/`、`signups.csv` 等）。
- `requirements.txt`：只有註解，沒有執行期相依套件。
- `.python-version`：`3.12`。
- `.gitignore`：忽略執行期產物、資料庫、備份與 `.kiro` 的大型或本機檔案。
- `acceptance/`：驗收資料包（PDF、內容片段、截圖與 `facts.json`）。見第 12 節。
- `tools/acceptance/`：驗收資料包的產生器。`run_capture.py`（啟動伺服器、執行截圖與測試、寫入 `facts.json`）、`capture.mjs`（截圖）、`build_pdfs.py`（組裝 HTML，含 `--check`）、`source_symbols.py`（程式碼擷取）、`layout.py`（表格欄寬）、`facts_guard.py`（`facts.json` 新鮮度檢查）、`print.mjs`（列印 PDF、預覽與版面稽核）、`audit.mjs` 與 `audit_selftest.mjs`（版面稽核與其自我測試）、`pdf_check.py`（孤立標題檢查）、`style.css`。

## 12. 驗收資料包

`acceptance/` 是交付驗收用的文件包，含 7 份 A4 PDF，內容為繁體中文：

- `00-整體說明.pdf`：專案目的、啟動方式、架構與資料模型、六項 US 對照表、測試證據、PM 決策與待確認事項、已知限制與安全說明、交付檔案清單。
- `US-1-班表與報名.pdf`、`US-2-取消與候補.pdf`、`US-3-隊長總覽與匯出.pdf`、`US-4-紙本報名匯入.pdf`、`US-5-出勤與停權.pdf`、`US-6-服務時數報表.pdf`：每份包含 1 使用者故事與驗收條件、2 操作流程與截圖、3 運作說明、4 程式碼、5 測試證據、6 已知限制與待 PM 確認事項。

PDF 的來源如下：

- `acceptance/content/*.html`：手寫的正文片段，以佔位符嵌入截圖、程式碼與測試數字。
- `acceptance/shots/`：26 張截圖、`manifest.json`（圖說與缺漏清單）、3 份 CSV 文字擷取（`*.csv.txt`）與匯入回應。
- `acceptance/facts.json`：測試總數、各模組測試數、commit、產生時間與示範匯入的數字。
- `tools/acceptance/`：產生器。

Git 追蹤 PDF、內容片段、截圖與 `facts.json`。`acceptance/html/`（建置中的 HTML）與 `acceptance/preview/`（預覽 PNG 與切片）由 `.gitignore` 忽略。`.tmp-verify/` 也被忽略。截圖與文件中的資料都是虛構的（志工標示為「志工NN（虛構）」）。

### 重新產出

前置需求：

- Python 3.11 以上。
- Playwright 1.64.1，安裝在 git 忽略的 `.tmp-verify/`：

  ```powershell
  npm install --prefix .tmp-verify --save-exact --no-audit --no-fund --ignore-scripts playwright@1.64.1
  ```

- Playwright 自帶的 Chromium（revision 1248）已存在於 `%LOCALAPPDATA%\ms-playwright`。
- `pdf_check.py` 需要 Git for Windows 的 `pdftotext`，預設路徑為 `C:\Program Files\Git\mingw64\bin\pdftotext.exe`，可用環境變數 `PDFTOTEXT` 改指定。

依序執行（皆為前景執行）：

```powershell
python -X utf8 tools/acceptance/run_capture.py
python -X utf8 tools/acceptance/build_pdfs.py
node tools/acceptance/print.mjs acceptance/html acceptance acceptance/preview
python -X utf8 tools/acceptance/pdf_check.py
node tools/acceptance/audit_selftest.mjs
```

1. `run_capture.py`：在程序內啟動兩個伺服器（同一個暫存資料庫，固定時鐘分別為 `2026-12-10 10:00:00` 與 `2026-12-14 09:00:00`），以前景子程序執行 `capture.mjs` 擷取 26 張截圖與 CSV 文字，最後執行完整單元測試。測試通過後才寫入 `acceptance/facts.json`；測試失敗時刪除舊的 `facts.json`，結束碼為 1。不使用 `var/volunteer.db`。
2. `build_pdfs.py`：組裝 7 份 HTML 到 `acceptance/html/`。`--check` 只驗證片段，不寫入任何檔案。若 `facts.json` 的測試數與目前的測試數量不符、測試狀態不是 OK，或檔案缺少，建置會拒絕執行。
3. `print.mjs`：以 Playwright 內建的 Chromium 列印 7 份 PDF 到 `acceptance/`，寫入預覽與切片到 `acceptance/preview/`，並執行版面稽核。稽核有發現時結束碼非零。
4. `pdf_check.py`：以 `pdftotext` 檢查每頁結尾的孤立標題，只讀取 PDF，不寫入儲存庫。
5. `audit_selftest.mjs`：版面稽核的自我測試，在暫存資料夾執行，結束後刪除該資料夾。

執行規則：

- 只能前景執行，不要用背景或分離程序，也不要用 `Start-Process` 或 `cmd /c`。2026-12-07 在背景啟動伺服器時，端點防護軟體（Cortex XDR）曾發出警示。
- 瀏覽器只用 Playwright 內建的 Chromium，無頭模式，不指定 `channel`，也不使用已安裝的 Chrome 或 Edge。不要執行 `npx playwright install`。
- 若 PDF 仍在檢視器中開啟，列印時無法覆寫該檔案，會因檔案被占用而失敗（EBUSY）。請先關閉檢視器再重新列印。

### 安全注意事項

以下內容取自 `.kiro/specs/2026-12-08-acceptance-pack/security-review.md` 的殘餘風險：

1. 資料全為虛構。若 `data/` 換成真實名冊後重新產生，截圖、CSV 文字與 PDF 會含真實姓名。這類產物不可提交到 git。
2. 建置器只檢查 `http(s)://` 是否出現在輸出中。`//主機名`、`file:`、`<script>` 等外部資源不會被擋下，列印時也不攔截網路請求。文字片段是經審查的可信內容，不可加入外部連結或腳本，也不可用來源不明的片段建置。
3. `--root` 會執行指定目錄 `tests/` 中的 Python 測試模組。只能用於可信的目錄。
4. 程式碼擷取採用目錄排除清單與副檔名白名單，不是機密掃描。不要把含有憑證的檔案設為 `data-src` 的來源。
5. PDF 與截圖是提交的快照，封面含 commit、產生時間與 PDF 建立時間，PDF 的 Producer 為 `Skia/PDF`、Creator 為 `Chromium`。`facts.json` 的檢查只比對測試數，程式碼變更若不改變測試數，不會被偵測。程式碼變更後請重新產生。
6. 截圖只連到本次啟動的兩個 `127.0.0.1` 伺服器，不設定密碼或其他密鑰。畫面上的身分只是請求標頭，不是驗證（見第 8 節）。
7. `acceptance/html/` 與 `acceptance/preview/` 是產生物，不要提交。

### 未涵蓋的項目

- 「時段衝突不可報」標籤未在瀏覽器中檢查。示範資料沒有同日同時段的班別，冒煙測試的 6b 為 SKIP。
- 未用 Excel 開啟 CSV 匯出檔驗證中文顯示。
- PDF 只用 Chromium 產生，並以 `pdftotext` 檢查，未在其他 PDF 閱讀器中開啟。
- 文件封面記錄的是產生時的 commit（`09e31d7`）與時間（`acceptance/facts.json` 的 `generated_at`）。之後的程式碼變更不會自動反映在文件中。

### 版本狀態（Vercel 改造之後）

交付的 PDF 是 commit `09e31d7` 的快照，當時的測試總數為 296（Vercel 改造之前）。目前的測試總數為 572。`python -X utf8 tools/acceptance/build_pdfs.py` 會拒絕建置，直到 `python -X utf8 tools/acceptance/run_capture.py` 重新產生 `acceptance/facts.json`。只有需要讓交付文件反映新版本時才重新產生。本次改造沒有重新產生。

## 13. 部署到 Vercel

### 13.1 這次改了什麼、為什麼

- 第一次實際部署失敗，錯誤為 `Error: [unused_function] The pattern "app.py" defined in functions doesn't match any Serverless Functions inside the api directory.`。
- 原因：Vercel 的 Python 執行環境有兩種入口方式。偵測到框架（例如 Flask）時，入口是根目錄的 `app.py`。沒有偵測到框架時，只有 `api/` 內的每個 `.py` 檔會成為一個函式（官方文件：「Without a detected Python framework preset, each `.py` file inside `/api` becomes a separate Vercel Function.」）。本專案沒有框架依賴，所以根目錄的 `app.py` 不會成為函式。
- 目前的結構：
  - `api/index.py`：18 行的轉接殼，只從根目錄的 `app.py` 匯入 `app`（同 `application`）。它是唯一的函式，負責所有請求。
  - `vercel.json`：`functions` 設定 `api/index.py` 的打包範圍；`rewrites` 把所有路徑（`/(.*)`）導向 `/api/index`。
  - `app.py`：本機入口（`python app.py`），也保存真正的程式。WSGI 應用本身在 `vsched/wsgi.py`。
- 把原本 `http.server` 的請求處理改寫成標準函式庫的 WSGI 應用（`vsched/wsgi.py`），是為了部署。這個改寫與框架無關。
- 不使用 Flask。原因有兩個：(1) 不重寫已通過兩輪安全審查的請求處理（Host 檢查、靜態檔案允許清單、1 MB 上限、錯誤不洩漏內部資訊、角色強制）；(2) 本機仍然不需安裝套件，一個指令就能啟動。
- 前端、API 路徑與業務規則不變。對外可見的差異如下：
  - `/api/identities` 多了 `demo_mode` 欄位。展示模式時，畫面頂端顯示橫幅。
  - 志工取消報名時，回覆的 `promoted` 只含 `shift_id` 與 `status`。這是回應內容的變更，不只是新增欄位（見第 13.8 節）。
  - 所有時間以 `Asia/Taipei` 計算（第 13.9 節）。
  - 本機伺服器改用 `wsgiref`，每次回應後關閉連線（HTTP/1.0），不再保持連線。
  - Vercel 上可用 `VSCHED_ALLOWED_HOSTS` 增加允許的網域。本機的 Host 規則不變。

### 13.2 部署前須知（先讀）

- **目前的部署是展示模式。** 資料存在 `/tmp`，每個函式實例各一份，實例停止就消失。多個實例互相看不到資料，名額控管不可靠，候補順序也可能不一致。
- **不要放入真實個資。** 這包括報名、解除停權的原因、紙本 CSV 匯入，以及 `data/` 資料夾。
- **網站在 Vercel 上是公開網址。** 任何人都能選「隊長」身分，讀取名單與匯出檔、替任何人報名或取消、解除停權、匯入 CSV。「目前身分」下拉選單不是登入。
- **建議啟用 Vercel 的 Deployment Protection**（密碼或 Vercel 驗證）。可用的選項與方案，請在 Vercel 專案設定確認，不要假設。
- `/api/identities` 公開列出全部志工的姓名與隊別。
- repo 內的 `data/` 是虛構的範例資料。
- **Git 儲存庫必須是私有的。** `signups.csv`、`pm回覆.txt`、驗收文件等個人機器上的檔案在 git 歷史中。`.vercelignore` 只擋部署，不擋儲存庫的可見性。
- 完整的 14 點安全聲明見第 8 節「公開部署的安全聲明（Vercel）」。

### 13.3 步驟

1. **準備 repo。** 把專案推到 GitHub、GitLab 或 Bitbucket 的私有儲存庫。確認根目錄有 `vercel.json`、`requirements.txt`、`.python-version`、`.vercelignore`，以及 `api/index.py`。
2. **在 Vercel 匯入專案。** 儀表板選 Add New → Project，匯入該 repo。Framework Preset 選 **Other**，不要選 Flask、FastAPI 或其他框架：`api/index.py` 與 `vercel.json` 的 rewrite 是為「沒有框架」設計的。函式是 `api/index.py`，不是根目錄的 `app.py`。Root Directory 為專案根目錄。Build Command 與 Output Directory 留空。不要新增 `public/` 資料夾。
3. **設定環境變數並部署。** 依第 13.4 節設定變數（Project Settings → Environment Variables），然後按 Deploy。
4. **部署後檢查清單（第一項必做）：**
   - **第一項，診斷。** 開啟 `https://<你的網址>/api/identities`。預期 HTTP 200 的 JSON，內容含 `"demo_mode": true` 與 30 位志工。若結果不符，依第 13.5 節的診斷表處理，之後的項目先不要檢查。
   - 開啟網址，看到志工畫面與展示模式橫幅（文字為「⚠ 展示模式：資料不會長期保存，請勿輸入真實個資」）。
   - 在身分選單選「隊長」，總覽可以載入。
   - 以志工 V001 報名一個開放中的班別，報名成功。
   - 時間為台北時間：班別的「已結束」狀態要與台北時間的 08:30（上午）與 13:30（下午）一致。
5. **命令列部署（由你自己執行，未驗證）。** 以下指令是使用者自行執行的。本專案的開發過程沒有執行過 Vercel CLI。
   ```powershell
   npm i -g vercel
   vercel
   vercel --prod
   ```
   `npm i -g vercel` 安裝的是部署工具，不是專案的相依套件。
6. **Git 整合。** 若已把 repo 連結到 Vercel，之後每次 push 到連結的分支，Vercel 會自動建置與部署（細節未驗證）。

### 13.4 環境變數

在 Vercel 專案的 **Settings → Environment Variables** 設定。可分別套用到 Production、Preview、Development。

| 名稱 | 必填 | 預設 | 說明 | 範例 |
|---|---|---|---|---|
| `VSCHED_ALLOWED_HOSTS` | 使用自訂網域時必填 | 空 | 逗號分隔的主機名稱。只寫網域，不含 `https://`、路徑與 `*`；`www.` 要另外列。`VERCEL_URL`、`VERCEL_BRANCH_URL`、`VERCEL_PROJECT_PRODUCTION_URL` 會自動加入，不需要列。沒列入的網域回 403 `BAD_HOST`。 | `shop.example.org,www.shop.example.org` |
| `VSCHED_TZ` | 否 | `Asia/Taipei` | IANA 時區名稱。 | `Asia/Taipei` |
| `VSCHED_DEMO_MODE` | 否 | Vercel 上且未設 `DATABASE_URL` 時為開 | 接受 `1/0`、`true/false`、`yes/no`、`on/off`（不分大小寫）。**不要在 Vercel 上設為 `0`**（第 8 節第 6 點）。 | `1` |
| `VSCHED_DB` | 否 | 本機 `var/volunteer.db`；Vercel 上 `/tmp/volunteer.db` | SQLite 檔案路徑。相對路徑以專案根目錄為準。展示模式的資料在這個檔案中，實例回收即消失。 | `/tmp/volunteer.db` |
| `DATABASE_URL` | **不要設定** | 未設定 | 目前不支援。設定後程式拒絕啟動，所有請求回 500 `CONFIG`，原因為 `database_url_unsupported`。保留給日後的資料庫遷移（第 13.7 節）。Marketplace 的 Neon 整合會自動注入此變數（依分析文件，未驗證），遷移完成前不要安裝該整合。 | — |

Vercel 系統變數 `VERCEL`、`VERCEL_URL`、`VERCEL_BRANCH_URL`、`VERCEL_PROJECT_PRODUCTION_URL` 由平台提供，不需要手動設定。`VERCEL` 存在時，程式視為在 Vercel 上執行。

**設定錯誤時的行為。** 程式回 500 `CONFIG`。回應內容只有固定訊息與原因代碼：

```json
{"error": {"code": "CONFIG", "message": "伺服器設定錯誤，請檢查環境變數設定", "detail": {"reason": "database_url_unsupported"}}}
```

| `detail.reason` | 原因 |
|---|---|
| `invalid_allowed_hosts` | `VSCHED_ALLOWED_HOSTS` 的項目無效 |
| `invalid_timezone` | `VSCHED_TZ` 無效，或找不到時區資料 |
| `invalid_demo_mode` | `VSCHED_DEMO_MODE` 的值無效 |
| `database_url_unsupported` | 設定了 `DATABASE_URL` |
| `invalid_config` | 其他設定錯誤 |

細節（包含出錯的值）只寫在 Runtime Logs，不回傳給訪客。

### 13.5 部署後失敗或打不開時

先做以下診斷。每一步只需要開啟瀏覽器或看 Vercel 的日誌。依順序檢查，一次部署就能判斷問題在哪一層。

1. **開啟 `https://<你的網址>/api/identities`。** 預期 HTTP 200 的 JSON，內容含 `"demo_mode": true` 與 30 位志工。這代表函式已執行、載入了 `app.py` 與 `vsched/`，並且收到原始路徑。之後開啟 `/` 即可。
2. **回應是 404，內容是應用的 JSON `{"error": {"code": "NOT_FOUND", ...}}`。** 代表函式有執行，但轉接層把 rewrite 的目的地 `/api/index` 當成請求路徑傳給應用，而應用不認得 `/api/index`。這是第 13.12 節第 1 點的未驗證項目。這需要修改程式碼，不是設定問題，請把結果告訴維護者。**不要隨意修改 `vercel.json` 試錯。**
3. **回應是 Vercel 的 404 HTML 頁面（不是 JSON）。** 代表 rewrite 或函式沒有部署成功。檢查三件事：(a) Build Logs 是否出現 `unused_function` 錯誤（第一次部署就是這個錯誤，見第 13.1 節）；(b) 儲存庫中是否有 `api/index.py`，且沒有被 `.gitignore` 或 `.vercelignore` 忽略；(c) Framework Preset 是否為 **Other**。
4. **回應是 500，且 Runtime Logs 有 `ModuleNotFoundError: No module named 'app'`（或 `vsched`）。** 代表打包結果沒有包含根目錄的程式（未驗證）。`vercel.json` 的 `includeFiles` 應為 `{app.py,vsched/**,static/**,data/**}`。把該段日誌寄給維護者。
5. **回應是 500 JSON `{"error": {"code": "CONFIG", ...}}`。** 看 `detail.reason`，依第 13.4 節處理。
6. **回應是 403 `BAD_HOST`。** 網域沒有列在 `VSCHED_ALLOWED_HOSTS`，見第 13.4 節。這個回應的訊息提到 localhost，對 Vercel 上的自訂網域並不準確。
7. **頁面打得開，但沒有樣式，或出現找不到檔案的錯誤。** `static/` 或 `data/` 沒有被打包（未驗證）。檢查 `includeFiles` 是否含 `static/**` 與 `data/**`。

**遇到失敗時，請提供以下紀錄：**

- **Build Logs 的開頭幾行**，從 `Cloning` 或 `Running build` 那一段開始。出錯的行的格式與第一次部署相同，以 `Error:` 開頭。
- **Runtime Logs 中該次請求的錯誤行**，包括 traceback 的最後幾行（例如 `ModuleNotFoundError`，或 `INTERNAL` 的 traceback）。
- 你開啟的網址、HTTP 狀態碼，以及回應是 JSON 還是 HTML。

其他狀況：

- **500 `INTERNAL`（系統發生錯誤）。** Runtime Logs 有 traceback。

### 13.6 展示模式的限制

- 資料只在 `/tmp`，每個實例一份，實例回收即消失。
- 多個實例的名額與候補順序不一致，不能作為正式排班的依據。
- 同一實例上，一位訪客的輸入（例如解除停權的原因、紙本匯入的被拒絕列）會被其他訪客在隊長畫面看到。
- 不要把展示模式的結果當成真實名冊。

### 13.7 資料庫遷移計畫（未實作，尚未執行，待確認）

摘要自 `docs/vercel-deployment-analysis.md` 第 4 節。**目前沒有任何遷移程式碼，也沒有執行過任何遷移。**

- **為什麼 SQLite 不能用於正式部署。** 分析文件引用 Vercel 官方文件的原文：「a file-based database such as SQLite can't persist your application's data in a function」。Vercel 的檔案系統唯讀，只有 `/tmp` 可寫，而且每個實例各有一份。
- **建議方案。** Neon Postgres（經由 Vercel Marketplace 安裝）。其他選項（Turso、Supabase、單機主機）的比較見分析文件 4.3。
- **需要改的部分。** 資料庫層的抽象、SQL 方言差異（佔位符、自動遞增欄位、`INSERT OR IGNORE`、`lastrowid`）、並發保證（整個資料庫的寫入鎖改為列鎖）、連線、種子資料改為一次性指令，以及測試。詳見分析文件 4.4。
- **需要你確認的三個問題：**
  1. 是否採用 Neon Postgres，或其他方案？
  2. 是否先以展示模式上線可操作的網址，再做遷移？
  3. 是否保留 SQLite 支援（本機單機使用）？建議保留。
- 遷移規格必須包含一道守門：在 Vercel 上，非展示模式的設定要被拒絕（安全審查 S2）。

### 13.8 登入驗證與個資（現況與建議，未實作新登入）

**現況。** 身分來自請求標頭 `X-Role` 與 `X-Volunteer-Id`，沒有密碼、簽章或工作階段。在公開網址上，任何人都能送出 `X-Role: captain` 而成為隊長。

**選項（尚未實作）：**

| 選項 | 內容 | 工作量 |
|---|---|---|
| 1 | Deployment Protection：網站前先通過 Vercel 的密碼或驗證。無程式改動，可用性依方案而定（未驗證）。 | 無 |
| 2 | 存取碼（提案名稱 `VSCHED_ACCESS_CODE`）：所有 API 需要帶存取碼。不是帳號，但能擋住隨機訪客。 | 小 |
| 3 | 隊長密碼（提案名稱 `VSCHED_CAPTAIN_PASSWORD`）：選隊長身分時需要密碼，伺服器發出簽章過的短期權杖。 | 中 |
| 4 | 每位志工一個帳號，含密碼或一次性代碼與工作階段。 | 大 |

**建議順序：先採選項 1，再視需要加入選項 3。** 真實名冊上線前，至少要做到「不知道網址或密碼的人看不到名單」。選項 2 至 4 會改變使用者的操作，需要你確認後另開 spec。

**已修正：** 志工取消報名時，回覆的 `promoted` 只含 `shift_id` 與 `status`。修正前，回覆含被遞補者的姓名與編號（F2.1）。`/api/identities` 仍然公開，這是設計如此。

### 13.9 時區

- 所有時間都是 `Asia/Taipei`（`VSCHED_TZ` 可改，但不建議）。
- 資料以不含時區的本地時間字串儲存，格式為 `YYYY-MM-DD HH:MM:SS`。
- 找不到 IANA 時區資料時（例如某些 Windows 環境），退回固定 UTC+08:00。台灣自 1979 年起沒有日光節約時間，兩者結果相同。
- Vercel 的伺服器使用 UTC，所以必須明確指定時區。程式不依賴伺服器的時區設定。

### 13.10 本機執行不變

- `python app.py`、`--host`、`--port`、`--db`、`--open`、`--reset` 的用法與之前相同（見第 2、3 節）。本機不需要安裝套件。
- 沒有 `VERCEL` 環境變數時，命令列不會自動開啟展示模式。要本機展示模式，設定 `VSCHED_DEMO_MODE=1`。
- 在本機模擬 Vercel 的設定（未實際執行，UNVERIFIED）：

  ```powershell
  $env:VERCEL = "1"
  $env:VSCHED_DB = "D:\vsched-test\volunteer.db"
  python app.py --port 8001
  Remove-Item Env:VERCEL
  Remove-Item Env:VSCHED_DB
  ```

  `VSCHED_DB` 要指向測試用的資料夾，不可指向 `var\volunteer.db`。`VERCEL` 存在時，展示模式自動開啟。命令列在啟動時就建立資料庫；Vercel 的 WSGI 入口則在第一個請求時才建立。

### 13.11 測試

```powershell
python -X utf8 -m unittest discover -s tests -t .
```

- 結果：`Ran 572 tests`，`OK (skipped=3)`。3 項跳過都是時區測試：兩項需要 IANA 時區資料，一項需要 `tzset`。
- 瀏覽器驗收測試（冒煙測試）：11 個檢查項目（含 6a、6b），10 項通過、0 項失敗、6b 略過。執行方式見第 9 節。
- 各模組的測試數見第 9 節。

### 13.12 未驗證項目（逐項）

以下項目在本機無法確認，需要實際部署或其他環境：

1. 平台如何把請求交給 `api/index.py`。`vercel.json` 的 rewrite 之後，應用收到的 `PATH_INFO` 是原始路徑（例如 `/api/identities`），還是 rewrite 的目的地（`/api/index`）。文件沒有說明。若是後者，每個頁面都會回 404（見第 13.5 節第 2 點）。
2. `includeFiles` 與 `excludeFiles` 對 Python 函式的實際行為。文件以通用方式定義這兩個鍵。本專案的 `includeFiles` 列出 `app.py`、`vsched/**`、`static/**`、`data/**`，`excludeFiles` 排除測試、文件與私有資料。
3. `api/index.py` 從根目錄匯入 `app.py` 與 `vsched/` 在打包後是否可行。匯入路徑由轉接殼把根目錄加入 `sys.path` 來決定。失敗時會出現 `ModuleNotFoundError`（見第 13.5 節第 4 點）。
4. 函式的工作目錄。文件說明為專案根目錄，程式以相對路徑開啟 `static/` 與 `data/`，尚未在 Vercel 上確認。
5. `.vercelignore` 在 Git 整合建置中是否生效。
6. 平台組成 WSGI `environ` 的方式：`GET /` 的 `PATH_INFO` 是 `/` 還是空字串（程式兩者都當作根目錄）；底線標頭（`X_Role` 與 `X-Role` 在 `environ` 中是同一個鍵）；重複標頭。
7. 拒絕請求（403、413、400）後未讀取的請求內容，平台是否重用連線。
8. 只有註解的 `requirements.txt` 是否被接受。
9. Python 3.12 執行環境。本機只有 3.14.6，程式以讀碼與語法檢查確認相容性，未在 3.12 實際執行。
10. 真實 `Asia/Taipei` 時區資料。本機只跑了固定 UTC+8 退路，3 項時區測試因此略過。建議在 Linux 或 CI 上執行。
11. 冷啟動時間。
12. Deployment Protection 在你的方案上的可用性。
13. HTTPS 與 HSTS 由平台提供。本機未驗證。
14. 平台的請求日誌、請求大小限制，以及 `maxDuration`（30 秒）的實際行為。
15. `VERCEL_PROJECT_PRODUCTION_URL` 是否就是你的自訂網域。
16. 命令列部署（13.3 節第 5 點）與本機模擬（13.10 節）都未執行過。
