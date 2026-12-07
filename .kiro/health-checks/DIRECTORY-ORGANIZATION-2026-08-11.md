# 目錄組織規劃 - 2026-08-11

## 🎯 目標

清晰分離使用者專案文件與 multi-agent 系統文件，避免混淆。

---

## ✅ 完成的工作

### 1. 創建使用者專案目錄

#### `docs/` — 專案技術文檔
- ✅ 創建 `docs/README.md` — 使用指南（196 行）
- ✅ 創建 `docs/tech.md` — 技術研究筆記模板（63 行）

**用途**：
- `tech.md` — Architect 在 Phase 1 寫入驗證的 API 模式
- `requirements/` — 產品需求文檔
- `architecture/` — 系統設計文檔
- `runbooks/` — 運維手冊

#### `issues/` — Bug 報告和問題追蹤
- ✅ 創建 `issues/README.md` — 使用指南（192 行）

**用途**：
- 每個 issue 一個子目錄（`YYYY-MM-DD-slug/`）
- `report.md` — 問題描述、重現步驟
- `summary.md` — 根因、修復、預防

### 2. 創建導航文件

- ✅ 創建 `DIRECTORY-GUIDE.md` — 目錄組織快速參考（182 行）

**內容**：
- 快速決策樹（"我想放置..."）
- 目錄對比表（使用者 vs 系統）
- 工作流程中的文件流向
- 常見問題解答

### 3. 更新現有文檔

- ✅ 更新 `README.md` — 目錄結構說明
- ✅ 更新 `CONTENTS.md` — 添加使用者專案目錄區塊
- ✅ 更新 `.gitignore` — 明確 docs/ 和 issues/ 應提交到 git

---

## 📁 目錄結構總覽

```
專案根目錄/
├── docs/                   # 👤 您的專案文檔
│   ├── README.md          # 使用指南
│   ├── tech.md            # API 驗證筆記（必需）
│   ├── requirements/      # 產品需求文檔
│   ├── architecture/      # 系統設計
│   └── runbooks/          # 運維手冊
│
├── issues/                 # 👤 Bug 報告和問題追蹤
│   ├── README.md          # 使用指南
│   └── YYYY-MM-DD-slug/
│       ├── report.md      # 問題描述
│       └── summary.md     # 根因和修復
│
├── .kiro/                  # 🤖 Multi-agent 系統文件
│   ├── docs/              # 系統說明（不要修改）
│   ├── specs/             # Spec 和任務（專案特定）
│   ├── agents/            # Agent 配置
│   ├── steering/          # 工作流程規則
│   ├── skills/            # 技術模式庫
│   ├── hooks/             # 安全防護
│   ├── scripts/           # 測試和驗證
│   └── health-checks/     # 健康檢查報告
│
├── DIRECTORY-GUIDE.md      # 目錄組織快速參考
├── README.md               # 系統完整指南
└── [其他使用者文件]
```

---

## 🎨 設計原則

### 清晰分離

| 類別 | 位置 | 修改者 |
|------|------|--------|
| **專案文檔** | `docs/` | 您 + agents |
| **問題追蹤** | `issues/` | 您 + agents |
| **Spec 和任務** | `.kiro/specs/` | Architect |
| **系統說明** | `.kiro/docs/` | 不要修改 |
| **工作流程規則** | `.kiro/steering/` | 不要修改 |

### 明確用途

每個目錄都有：
- ✅ README.md 說明用途
- ✅ 範例文件或模板
- ✅ 在主 README 中有明確說明

### 易於導航

- ✅ `DIRECTORY-GUIDE.md` 提供快速決策樹
- ✅ `CONTENTS.md` 更新包含使用者目錄
- ✅ 每個目錄的 README 提供詳細指導

---

## 🔄 工作流程整合

### Phase 1: Research

```
Architect 研究依賴和 API
    ↓
寫入 docs/tech.md（驗證的模式）
    ↓
參考 docs/requirements/（如果有需求）
    ↓
創建 .kiro/specs/YYYY-MM-DD-slug/spec.md
```

### Phase 2: Implementation

```
Coder 讀取 docs/tech.md
    ↓
實現功能（參考已驗證的 API）
    ↓
Review gates
```

### Phase 3: Documentation

```
Docs agent 更新：
    - docs/architecture/（架構變更）
    - docs/runbooks/（運維流程）
    - README.md（使用者界面）
```

### Issue Tracking

```
發現 Bug
    ↓
創建 issues/YYYY-MM-DD-slug/report.md
    ↓
修復（可能創建新 spec）
    ↓
創建 issues/YYYY-MM-DD-slug/summary.md
    ↓
如果有 Lessons Learned → 知識庫更新
```

---

## 📊 關鍵區別

### `docs/` vs `.kiro/docs/`

| 方面 | `docs/` | `.kiro/docs/` |
|------|---------|---------------|
| **內容** | 您的專案技術文檔 | Multi-agent 系統說明 |
| **修改者** | 您 + agents | 不要修改 |
| **範例** | tech.md, 架構文檔 | multi-agent-guide.md |

### `issues/` vs `.kiro/specs/`

| 方面 | `issues/` | `.kiro/specs/` |
|------|----------|----------------|
| **內容** | Bug 報告和修復記錄 | 設計規格和任務計劃 |
| **觸發** | 發現問題時 | 計劃新功能時 |
| **結構** | report.md + summary.md | spec.md + tasks.md + review.md |

---

## ✅ 驗證清單

- [x] 創建 `docs/` 目錄和 README
- [x] 創建 `docs/tech.md` 模板
- [x] 創建 `issues/` 目錄和 README
- [x] 創建 `DIRECTORY-GUIDE.md`
- [x] 更新 `README.md` 目錄結構說明
- [x] 更新 `CONTENTS.md` 添加使用者目錄
- [x] 更新 `.gitignore` 明確提交規則
- [x] 文檔交叉引用正確

---

## 🎯 使用者下一步

### 新專案設置

1. **創建必需文件**：
   ```bash
   # docs/tech.md 已有模板，無需額外操作
   ```

2. **（可選）創建需求文檔**：
   ```bash
   mkdir docs/requirements
   # 添加 PRD 或功能規格
   ```

3. **開始第一個 Spec**：
   ```bash
   kiro-cli chat
   # 與 architect 對話描述任務
   ```

### 使用 Architect

當 architect 創建 spec 時：
- ✅ Phase 1 研究 → 自動寫入 `docs/tech.md`
- ✅ Implementation → Coder 參考 `docs/tech.md`
- ✅ Final Group → Docs agent 更新相關文檔

---

## 📝 相關文檔

- 完整系統指南：`README.md`
- 目錄快速參考：`DIRECTORY-GUIDE.md`
- Docs 目錄說明：`docs/README.md`
- Issues 目錄說明：`issues/README.md`
- 內容清單：`CONTENTS.md`

---

**更新日期**: 2026-08-11  
**執行者**: architect  
**狀態**: ✅ 完成
