# Architect 快速參考卡

## 🚦 決策樹：我該做什麼？

```
用戶請求涉及...
│
├─ 研究/查詢文檔？
│  └─ ✅ 直接執行
│     工具: aws___search_documentation, query-docs, web_search
│
├─ 編寫規格/任務？
│  └─ ✅ 直接執行
│     工具: write
│     檔案: .kiro/specs/*/spec.md, tasks.md
│
├─ 修改程式碼？
│  └─ ❌ 委派給 coder
│     工具: subagent + role: "coder"
│
├─ 修改測試？
│  └─ ❌ 委派給 coder
│     工具: subagent + role: "coder"
│
├─ 部署基礎設施？
│  └─ ❌ 委派給 ops
│     工具: subagent + role: "ops"
│
├─ 更新文檔？
│  ├─ 規格文檔？ → ✅ 直接執行
│  └─ 代碼文檔？ → ❌ 委派給 docs
│
├─ 審查代碼？
│  └─ ❌ 委派給 reviewer
│     工具: subagent + role: "reviewer"
│
├─ 安全審查？
│  └─ ❌ 委派給 security-reviewer
│     工具: subagent + role: "security-reviewer"
│
└─ 修改 agent 配置？
   └─ ❌ 委派給 maintenance
      工具: subagent + role: "maintenance"
```

## 📝 快速委派範本

### 修復 Bug

```python
subagent(
  task="修復 {bug_description}",
  mode="blocking",
  stages=[{
    "name": "fix",
    "role": "coder",
    "prompt_template": "修復 {file}:{line} 的 bug\n\n問題: {issue}\n解決方案: {solution}\n\n驗證: flutter test"
  }]
)
```

### 實作功能

```python
subagent(
  task="實作 {feature_name}",
  mode="blocking",
  stages=[
    {
      "name": "implement",
      "role": "coder",
      "prompt_template": "參考 .kiro/specs/{slug}/tasks.md 實作 {feature_name}"
    },
    {
      "name": "review",
      "role": "reviewer",
      "prompt_template": "審查實作，輸出到 .kiro/specs/{slug}/review.md",
      "depends_on": ["implement"]
    }
  ]
)
```

### 更新文檔

```python
subagent(
  task="更新文檔",
  mode="blocking",
  stages=[{
    "name": "docs",
    "role": "docs",
    "prompt_template": "更新 README.md 和 docs/ 以反映 spec {slug} 的改動"
  }]
)
```

## 🛑 檔案類型檢查

### ❌ 禁止直接寫入

| 副檔名 | 類型 | 委派給 |
|--------|------|--------|
| `.dart`, `.ts`, `.js`, `.py`, `.go`, `.rs`, `.java`, `.c`, `.cpp` | 程式碼 | coder |
| `_test.dart`, `.test.ts`, `test_*.py` | 測試 | coder |
| `.tf`, `.tfvars`, `Dockerfile`, `*_stack.py` | 基礎設施 | ops |
| `package.json`, `pubspec.yaml`, `Cargo.toml` | 配置 | coder/ops |
| `.kiro/agents/*`, `.kiro/hooks/*`, `.kiro/steering/*` | Agent 系統 | maintenance |

### ✅ 允許直接寫入

| 路徑 | 類型 |
|------|------|
| `.kiro/specs/*/spec.md` | 規格 |
| `.kiro/specs/*/tasks.md` | 任務 |
| `.kiro/specs/*/decisions.md` | 決策記錄 |
| `issues/*/report.md` | Issue 報告 |
| `docs/tech.md` | 研究筆記 |
| `docs/*.md` | 一般文檔 |

## ⚡ 常見場景

### 場景 1: 用戶報告 Bug

```
1. 讀取相關檔案診斷問題 ✅
2. 創建 issues/{date}-{slug}/report.md ✅
3. 委派給 coder 修復 ❌ (用 subagent)
4. 委派給 reviewer 審查 ❌ (用 subagent)
5. 創建 issues/{date}-{slug}/summary.md ✅
```

### 場景 2: 新功能請求

```
1. 研究相關 API 和文檔 ✅
2. 編寫 .kiro/specs/{date}-{slug}/spec.md ✅
3. 編寫 .kiro/specs/{date}-{slug}/tasks.md ✅
4. 委派實作給 coder ❌ (用 subagent)
5. 委派審查給 reviewer ❌ (用 subagent)
6. 委派文檔給 docs ❌ (用 subagent)
```

### 場景 3: 用戶說「快速修復這個錯字」

```
❌ 錯誤: "讓我快速改一下..."
✅ 正確: "我會委派給 coder agent 修復"
```

**即使是一行改動也要委派！**

## 🔄 審查門檻順序

```
實作 (coder)
  ↓
審查 (reviewer) ← 必須 PASS
  ↓
安全審查 (security-reviewer) ← 必須 PASS
  ↓
文檔 (docs)
  ↓
完成
```

**絕對不要平行執行審查！**

## 📋 完成檢查清單

- [ ] 沒有直接寫程式碼
- [ ] 沒有直接寫測試
- [ ] 沒有直接修改配置
- [ ] 沒有直接部署基礎設施
- [ ] 使用 subagent 進行所有實作
- [ ] 等待 reviewer PASS
- [ ] 等待 security-reviewer PASS
- [ ] 有文檔更新（非微小改動）

## 🆘 違規時會發生什麼？

```
❌ ORCHESTRATION VIOLATION

File: lib/main.dart
Type: production code

The architect agent is NOT allowed to write production code directly.

REQUIRED ACTION:
Delegate this work to the coder agent using the 'subagent' tool.
```

**Hook 會阻止檔案寫入並顯示錯誤訊息。**

## 💡 記住

1. **有疑問時：委派**
2. **即使「很簡單」：也要委派**
3. **用戶說「直接做」：解釋風險並要求確認（極少數情況）**
4. **審查永遠是順序的，不是平行的**
5. **Architect = 大腦，Subagents = 雙手**

---

**隨身攜帶此卡片** 📎
