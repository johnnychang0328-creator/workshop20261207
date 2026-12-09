# Vercel 部署分析（志工排班系統）

日期：2026-12-08　狀態：分析與提案。第 4 節（資料庫遷移）**等待確認後才執行**。
依據：Vercel 官方文件（Python 執行環境 `/docs/functions/runtimes/python`、執行環境與檔案系統 `/docs/functions/runtimes`、系統環境變數、儲存與 Marketplace，查閱日期 2026-12-08）與本專案原始碼。

## 1. 結論摘要

| 項目 | 結論 |
|---|---|
| 入口與框架 | Vercel 的 Python 執行環境接受 **任何 WSGI／ASGI 應用**，入口檔需有頂層 `app`（或 `application`）。入口放在哪裡取決於有沒有偵測到框架：**有框架預設時**，根目錄的 `app.py` 可以是入口；**沒有框架時**（本專案沒有 Flask 等依賴），只有 `api/` 內的 `.py` 檔會成為函式，因此入口必須放在 `api/index.py`，由它再從根目錄的 `app.py` 匯入 `app`。不一定要用 Flask。 |
| 建議架構 | 把現有 `http.server` 的處理邏輯改成**標準函式庫的 WSGI 應用**（零外部依賴），本機用 `wsgiref` 執行。理由見第 2 節。 |
| 本機執行 | 保留，`python app.py` 照舊，不需要安裝任何套件。 |
| 時區 | 必須明確使用 `Asia/Taipei`。現行程式用伺服器本地時間，在 Vercel（UTC）會差 8 小時。 |
| SQLite | **不能用於正式部署**：官方明講檔案系統唯讀，`/tmp` 可寫但每個實例各有一份、實例停止即消失。 |
| 資料庫遷移 | 建議 Neon Postgres（Vercel Marketplace）。**本文提案，待確認後執行**。 |
| 驗證與個資 | 現行身分是「下拉選單 + 標頭」，在公開網址上等於沒有保護。需要先決定保護方式（第 5 節）。 |

## 2. 為什麼不直接改成 Flask

- 現有伺服器已經有經過兩輪安全審查的行為：Host 檢查、靜態檔案允許清單（防 UNC 與 Windows 保留名稱）、1 MB 請求上限、錯誤不洩漏內部資訊、角色強制。改寫成 Flask 等於重寫這些，風險比較高。
- Flask 會讓「一個指令啟動、不需安裝」的本機需求失效（需要 `pip install`）。
- Vercel 對 WSGI 應用不挑框架，但入口的位置取決於有沒有框架預設（見第 1 節）。沒有框架時，標準函式庫寫成的 WSGI 可呼叫物件必須放在 `api/` 內才會被執行。第一次實際部署（2026-12-08）失敗，原因就是只把它放在根目錄的 `app.py`。
- 取捨：不使用框架就沒有現成的路由與測試工具，但本專案的路由只有 17 條（`vsched/routes.py` 的 `ROUTES`），已有自己的路由表。
- 若日後要換成 Flask，路由處理函式（接收 `_Request`、回傳 `(status, payload)`）可以原封不動掛上去。

## 3. 現況在 Vercel 上會壞掉的地方（已核對原始碼）

| # | 問題 | 位置 | 後果 | 處理 |
|---|---|---|---|---|
| 1 | 入口位置錯誤：沒有框架預設時，只有 `api/` 內的 `.py` 會成為函式 | 改造前 `app.py` 只有 `main()`；改造後根目錄 `app.py` 有頂層 `app`，但不在 `api/` 內 | 第一次部署失敗：`[unused_function]`，`functions` 的 `app.py` 不匹配任何函式 | `api/index.py` 轉接殼；`vercel.json` 的 `functions` 與 `rewrites` 指向它 |
| 2 | Host 檢查只允許 `localhost` 與 IP | `vsched/server.py` `_host_is_local` | 在 `*.vercel.app` 上**每個請求都回 403 `BAD_HOST`** | 新增環境變數 `VSCHED_ALLOWED_HOSTS`，並自動納入 `VERCEL_URL`、`VERCEL_BRANCH_URL`、`VERCEL_PROJECT_PRODUCTION_URL`；仍拒絕其他網域名稱（保留 DNS rebinding 防護） |
| 3 | 時間用伺服器本地時間 | `vsched/db.py` `now_str()`、`server.py` 備份戳記 | UTC 與台北差 8 小時：「班別已開始」判斷、報名時間排序、遞補順序全部偏移 | `now_str()` 一律以 `Asia/Taipei` 取得 |
| 4 | 資料庫預設在 `var/volunteer.db` | `app.py` `DEFAULT_DB` | 唯讀檔案系統，啟動即失敗 | 在 Vercel 上預設改用 `/tmp/volunteer.db`（僅展示用） |
| 5 | SQLite 持久化 | 全域 | 見第 4 節 | 遷移方案 |
| 6 | 啟動時讀 `data/` 的 JSON 並種子化 | `seed.py` | 需要 `data/` 隨函式一起打包 | `vercel.json` 設定 `includeFiles` |
| 7 | 靜態檔案由應用自己提供 | `server.py` `_static_response` | 需要 `static/` 隨函式打包；也可交給 CDN | 打包進函式（保留現有的路徑防護），不改動前端 |
| 8 | `--reset`、備份、`ResetRefused` | `server.py` | 在唯讀環境沒有意義 | 只在本機啟動器使用，WSGI 應用不暴露 |
| 9 | 單一行程的 `ThreadingHTTPServer` 假設 | `server.py` | WSGI 由 Vercel 管理執行緒與行程 | 每個請求一個資料庫連線（現在已是），不變 |

## 4. SQLite 在 Serverless 環境的評估與遷移提案（待確認）

### 4.1 事實
- 檔案系統唯讀，只有 `/tmp` 可寫，上限 500 MB。
- `/tmp` 的檔案屬於單一函式實例，其他實例讀不到，實例停止就消失。官方原文：「a file-based database such as SQLite can't persist your application's data in a function」。
- 實例會按流量自動增加。

### 4.2 對本系統的實際影響（不只是「資料會消失」）
1. **報名遺失**：實例回收後，所有報名、停權解除紀錄、匯入紀錄消失，並重新種子化回示範資料。
2. **容量控管失效**：兩個實例各有一份資料庫，各自以為這個班別還有空位，同一班可以被超額報名。這正是原需求要解決的問題。
3. **候補順序不一致**：不同實例看到不同的候補名單。
4. **`BEGIN IMMEDIATE` 的保證只在單一檔案內有效**：跨實例沒有任何鎖。

### 4.3 方案比較

| 方案 | 優點 | 缺點 | 評估 |
|---|---|---|---|
| A. **Neon Postgres**（Vercel Marketplace，`vercel install neon`） | 官方建議路徑；憑證自動注入環境變數；真正的交易與列鎖；免費額度足夠本系統 | 需要改寫資料庫層（SQL 方言、交易、連線）；新增一個依賴（`psycopg`） | **建議** |
| B. Turso（libSQL，相容 SQLite 語法） | SQL 幾乎不用改 | 透過 HTTP 的連線無法保證多步驟 `BEGIN IMMEDIATE` 交易；容量控管的原子性要重新設計；需要第三方客戶端 | 不建議（會動到並發保證） |
| C. Supabase Postgres | 與 A 同等能力 | 不是 Vercel 一等整合；多一個帳號與設定 | 備選 |
| D. 繼續用 `/tmp` SQLite | 不改程式 | 第 4.2 節全部問題 | **只能當展示**，不能存真實資料 |
| E. 改租用單一常駐主機（VPS／容器） | SQLite 照用，不改程式 | 不是 Vercel；要自己維運 | 若不堅持 Vercel，是最小改動的選項 |

### 4.4 建議方案 A 的設計要點（供確認）
- **資料庫層抽象**：在 `vsched/db.py` 之後建立一層薄介面，讓 SQLite 與 Postgres 兩種後端共用同一套業務程式；以環境變數選擇：`DATABASE_URL` 有值就用 Postgres，否則用 SQLite（本機照舊，零依賴）。
- **SQL 方言差異（逐一對照現有程式）**：
  - 佔位符 `?` → `%s`。
  - `INTEGER PRIMARY KEY AUTOINCREMENT` → `GENERATED ALWAYS AS IDENTITY`。
  - `INSERT OR IGNORE` → `INSERT ... ON CONFLICT DO NOTHING`。
  - `cursor.lastrowid` → `INSERT ... RETURNING id`。
  - 部分唯一索引 `WHERE status != 'cancelled'` 兩邊都支援。
  - `PRAGMA ...` 不需要。
  - `sqlite3.Row` → 以字典式資料列取代。
  - 時間欄位維持文字格式 `YYYY-MM-DD HH:MM:SS`，排序規則不變。
- **並發保證**：`BEGIN IMMEDIATE`（整個資料庫的寫入鎖）改為在交易內先 `SELECT ... FOR UPDATE` 鎖住該班別那一列（匯入時依班別編號排序逐一鎖定，避免死結）。報名容量檢查與插入在同一個交易內。
- **連線**：Serverless 每次呼叫可能是新的實例，使用 Neon 的連線池端點（pooled connection string）；每個請求開關連線，維持現在「每請求一連線」的模式。
- **種子資料**：改成一次性的指令（`python -m vsched.seed --database-url ...`），不要在每次冷啟動時檢查，避免多個實例同時種子化。
- **遷移既有資料**：目前只有示範資料，不需搬移。若本機 `var/volunteer.db` 已有真實資料，提供一次性匯出匯入指令。
- **測試**：既有測試維持對 SQLite 執行；新增同一組業務測試對 Postgres 執行（用環境變數指定的測試資料庫，CI 或手動），特別是並發與 `FOR UPDATE` 的容量測試。
- **工作量與風險**：約為這次改造的 2 至 3 倍；主要風險是並發行為與 `rebalance_shift`、紙本匯入的長交易在 Postgres 上的鎖定順序。
- **成本**：Neon 免費方案足夠示範與小規模使用（以官方當時的方案為準，部署前請再確認）。

### 4.5 需要你確認的事
1. 是否同意採用方案 A（Neon Postgres）？或你偏好其他方案（含 E）？
2. 是否要先以「展示模式」（`/tmp` SQLite，資料不保證留存）上線一個可操作的網址，再做遷移？本次改造預設會讓系統在 Vercel 上以展示模式運作，並在畫面與日誌明確標示。
3. 是否需要保留對 SQLite 的支援（本機單機使用），還是改成只用 Postgres？建議保留。

## 5. 登入驗證、角色權限與個人資料保護檢查

### 5.1 現況（已核對程式）
| 機制 | 現況 | 評估 |
|---|---|---|
| 身分 | 瀏覽器下拉選單，請求帶 `X-Role`、`X-Volunteer-Id`；沒有密碼、沒有簽章、沒有工作階段 | PM 明確要求「簡化登入」。在本機沒問題；在**公開網址上等於任何人都能當隊長** |
| 角色強制 | 每條路由在伺服器端檢查角色；志工只能操作自己的報名；隊長路由對志工回 403 | 良好（有測試） |
| 未登入 | 缺標頭回 401 | 良好 |
| `/api/identities` | 公開，列出 30 位志工的姓名與隊別 | **公開網址上等於公開名冊** |
| Host 檢查 | 防 DNS rebinding | 在 Vercel 需要調整（第 3 節 #2），調整後仍維持 |
| CORS | 無任何 CORS 標頭；自訂標頭需要預檢，預檢回 405 | 良好 |
| CSRF | 沒有 cookie，驗證用自訂標頭，瀏覽器跨站請求帶不了這些標頭 | 良好 |
| 傳輸 | HTTPS 由 Vercel 提供（本機未驗證，UNVERIFIED） | 本機是 HTTP，只限本機 |
| 個資 | 姓名、隊別、出勤、停權紀錄；目前全是虛構資料。完整名單只有隊長看得到；`/api/identities` 依設計公開列出所有人的姓名與隊別。志工取消報名時，回覆曾含被遞補者的姓名，已於 F2.1 修正（現在只含 `shift_id` 與 `status`） | 設計合理；公開網址上要靠存取控制保護 |
| 日誌 | 本機伺服器只記錄方法、路徑、狀態碼，不記錄請求內容。Vercel 上程式不寫請求日誌，平台自己的請求日誌不在程式控制內 | 良好 |
| 錯誤 | 不回傳堆疊與內部路徑 | 良好 |

### 5.2 風險與選項（待你確認，本次不實作新的登入機制）
風險：把目前的身分機制放到公開網址並放入真實名冊，是不可接受的。

| 選項 | 內容 | 工作量 | 備註 |
|---|---|---|---|
| 1 | 使用 Vercel 的 **Deployment Protection**（密碼保護或 Vercel 身分驗證），整個網站先要通過它才看得到 | 無程式改動 | 最快；方案與可用性依你的 Vercel 方案而定（部署前請在專案設定確認）；志工需要取得密碼 |
| 2 | 新增環境變數 `VSCHED_ACCESS_CODE`：所有 API 需帶存取碼（登入畫面輸入一次） | 小 | 不是真正的帳號，但能擋住隨機訪客 |
| 3 | 隊長密碼：選「隊長」身分時需輸入 `VSCHED_CAPTAIN_PASSWORD`，伺服器發簽章過的短期權杖 | 中 | 明確分隔隊長與志工，仍不能防止冒用志工 |
| 4 | 完整登入（每位志工帳號、密碼或一次性代碼、工作階段） | 大 | 超出 PM 要求；若放真實資料才需要 |

建議：**先採選項 1，再視需要加選項 3**。真實名冊上線前，至少要做到「不知道網址或密碼的人看不到名單」。選項 2、3、4 會改變使用者操作，需要你確認後另開 spec。

### 5.3 本次改造中順手處理的保護
- 在 Vercel 上以環境變數設定允許的網域（不是放寬成「任何網域」）。
- 展示模式下，隊長畫面與 README 明確標示「資料不會保存」。
- 不新增任何會把名冊暴露給志工的 API。

## 6. 時區
- 現況：`db.now_str()` 使用 `datetime.now()`（伺服器本地時間）。伺服器在 Vercel 是 UTC。
- 影響：
  - 「班別開始前才能報名與取消」以台北時間 08:30 與 13:30 判斷，會差 8 小時。
  - `created_at` 決定候補與紙本匯入的排序，會與紙本「登記時間」（台北時間）混用而排錯。
  - 畫面上的時間戳（解除停權時間、匯入時間）會顯示 UTC。
- 處理：所有「現在時間」改為以 `Asia/Taipei` 取得，格式維持 `YYYY-MM-DD HH:MM:SS`（不含時區，因為資料庫既有資料與紙本時間都是台北本地時間）。
- 實作注意：Windows 上的 `zoneinfo` 需要 `tzdata` 套件才有時區資料庫，這會變成一個依賴。台灣自 1979 年起沒有日光節約時間，所以**以 `zoneinfo.ZoneInfo("Asia/Taipei")` 為主，找不到時區資料時退回固定的 UTC+8**，兩者結果相同，且不需要額外套件。環境變數 `VSCHED_TZ` 可覆寫（預設 `Asia/Taipei`）。
- 測試：既有測試用固定時鐘，不受影響；新增時區測試（模擬 UTC 伺服器，確認得到台北時間、跨日邊界、`08:29:59`／`08:30:00`）。

## 7. 改造範圍（本次執行的部分，不含第 4 節）
1. 把 `vsched/server.py` 的處理邏輯移到 WSGI 應用 `vsched/wsgi.py`（同一組路由、驗證、Host 檢查、靜態檔案、錯誤格式、狀態碼、標頭），`vsched/server.py` 保留 `make_server`／`run`／`--reset` 等本機啟動功能，改用 `wsgiref` 執行同一個 WSGI 應用。
2. `app.py` 提供頂層 `app`，且 `import app` 不產生任何副作用（延遲初始化，避免測試與工具誤寫 `var/volunteer.db`）。
3. `vercel.json`：函式為 `api/index.py`（轉接殼，匯出根目錄 `app.py` 的 `app`），`includeFiles` 為 `{app.py,vsched/**,static/**,data/**}`，排除測試與文件，並以 rewrite 把所有路徑導向 `/api/index`；`requirements.txt`（目前無執行期依賴，檔內說明原因）；`.python-version`（3.12 以上）。
4. 環境變數：`VSCHED_DB`、`VSCHED_TZ`、`VSCHED_ALLOWED_HOSTS`、`VSCHED_DEMO_MODE`（Vercel 上自動啟用展示模式）。
5. 時區改為 `Asia/Taipei`。
6. 既有測試全部維持通過；新增 WSGI 層、時區、Host 白名單、Vercel 環境偵測的測試。
7. 執行單元測試與驗收測試（Playwright 冒煙測試）。
8. 更新 README：本機執行、Vercel 部署步驟、環境變數表、展示模式限制、資料庫遷移與驗證的待確認事項。

## 8. 不在這次範圍
- 資料庫遷移到 Postgres（第 4 節，待確認）。
- 任何新的登入機制（第 5.2 節，待確認）。
- 變更業務規則、前端介面、API 路徑。

## 9. 實作狀態（2026-12-08）

**已實作**（規格 `.kiro/specs/2026-12-08-vercel-wsgi/`，審查與修正紀錄見該資料夾）：
- WSGI 應用 `vsched/wsgi.py`。`app.py` 提供頂層 `app` 與 `application`，第一個請求才建立應用，`import app` 不讀寫資料。
- 本機啟動改用標準函式庫 `wsgiref` 服務同一個應用（`vsched/server.py`）。本機回應後關閉連線（HTTP/1.0），與舊的 `http.server` 行為不同。
- 時區：所有「現在時間」以 `Asia/Taipei` 計算（`vsched/clock.py`）；找不到時區資料時退回固定 UTC+8。
- 設定讀取 `vsched/config.py`：`VSCHED_DB`、`VSCHED_TZ`、`VSCHED_ALLOWED_HOSTS`、`VSCHED_DEMO_MODE`。`DATABASE_URL` 設定後拒絕啟動，回 500 `CONFIG`。設定錯誤時，回應只含固定訊息與原因代碼，細節寫在伺服器記錄。
- Host 白名單：`VERCEL_URL`、`VERCEL_BRANCH_URL`、`VERCEL_PROJECT_PRODUCTION_URL` 自動加入；自訂網域須列入 `VSCHED_ALLOWED_HOSTS`。仍拒絕其他網域名稱。
- 展示模式：在 Vercel 上且未設 `DATABASE_URL` 時預設開啟。畫面顯示橫幅，`/api/identities` 回傳 `demo_mode`。
- 部署檔：`vercel.json`、`requirements.txt`（只有註解，無執行期相依）、`.python-version`（3.12）、`.vercelignore`。
- 入口：`api/index.py`（轉接殼，只從根目錄 `app.py` 匯入 `app` 並設定 `application`）。`vercel.json` 的 `functions` 指向它，`rewrites` 把所有路徑導向 `/api/index`。

**第一次實際部署的結果（2026-12-08）**：第一次部署失敗，錯誤為 `Error: [unused_function] The pattern "app.py" defined in functions doesn't match any Serverless Functions inside the api directory.`。原因是沒有偵測到框架預設時，Vercel 只把 `api/` 內的 `.py` 檔當作函式（官方文件）。本專案沒有框架依賴，根目錄的 `app.py` 不是函式，設定中的 `"app.py"` 因此無法匹配。修正為新增 `api/index.py` 轉接殼，並把 `vercel.json` 的 `functions` 與 `rewrites` 改為指向它。仍未驗證：Vercel 交給函式的請求路徑、`includeFiles` 的打包結果、冷啟動。需要重新部署才能確認。細節見 `issues/2026-12-08-vercel-entrypoint-no-framework/`。
- 隱私修正（F2.1）：志工取消報名時，回覆的 `promoted` 只含 `shift_id` 與 `status`，不再含被遞補者的姓名與編號。

**等待你確認（尚未實作）**：
- 資料庫遷移（第 4 節）。提案為 Neon Postgres，尚未執行。遷移前不可存放真實資料。
- 登入或存取控制（第 5.2 節）。建議先開啟 Deployment Protection。
- 安全審查 S2：在 Vercel 上拒絕以非展示模式執行的守門機制。建議併入遷移規格。

**未驗證**（需要實際部署，或其他環境，本機無法確認）：
- Vercel 交給 `api/index.py` 的 `PATH_INFO` 是原始路徑，還是 rewrite 的目的地 `/api/index`。
- `includeFiles` 與 `excludeFiles` 對 Python 函式的實際行為，以及 `.vercelignore` 在 Git 整合建置中是否生效。
- 空的 `requirements.txt` 是否被接受。
- 平台如何組成 WSGI `environ`（`PATH_INFO`、底線標頭、重複標頭）。
- Python 3.12 執行環境：本機只有 3.14，程式以讀碼與語法檢查確認相容性。
- Linux 上的真實 `Asia/Taipei` 時區資料：本機只跑了固定 UTC+8 退路，3 個時區測試因此略過。
- 冷啟動時間、Deployment Protection 在所使用方案上的可用性。
