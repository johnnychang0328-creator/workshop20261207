# Multi-Agent 嚴格規範實施指南

## 📋 概述

本項目已實施嚴格的 multi-agent 協調系統，確保所有程式碼相關工作都通過專門的 subagent 執行，而非由 architect 直接操作。

## 🎯 核心原則

**Architect 永遠不直接寫程式碼**

- ✅ Architect 負責：研究、設計、規劃、監督
- ❌ Architect 禁止：寫代碼、修改配置、部署基礎設施

## 🔧 系統組成

### 1. Steering 文檔

**檔案**: `.kiro/steering/orchestration-rules.md`

- 優先級：100（最高）
- 總是包含在 architect 的 context 中
- 定義了完整的委派矩陣和違規檢測規則

### 2. Hook 守衛

**檔案**: `.kiro/hooks/guard-code-writes.ps1`

在每次 `fs_write` 操作前自動執行，檢查檔案類型：

#### 被禁止的檔案類型（必須委派）

| 類型 | 檔案模式 | 委派給 |
|------|---------|--------|
| **程式碼** | `*.dart`, `*.ts`, `*.js`, `*.py`, `*.go`, `*.rs`, `*.java`, `*.kt`, `*.c`, `*.cpp`, `*.rb`, `*.php`, `*.sh` | `coder` |
| **測試** | `*_test.dart`, `*.test.ts`, `test_*.py`, `*_test.go`, `test/`, `tests/`, `__tests__/` | `coder` |
| **基礎設施** | `*.tf`, `*.tfvars`, `*_stack.py`, `cdk.json`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/*.yml` | `ops` |
| **配置** | `package.json`, `pubspec.yaml`, `Cargo.toml`, `go.mod`, `pom.xml`, `requirements.txt`, `.env` | `coder`/`ops` |
| **Agent 系統** | `.kiro/agents/*`, `.kiro/hooks/*`, `.kiro/skills/*`, `.kiro/steering/*` | `maintenance` |

#### 允許的檔案類型（Architect 可直接寫入）

| 類型 | 檔案模式 |
|------|---------|
| **規格文檔** | `.kiro/specs/*/spec.md`, `.kiro/specs/*/tasks.md`, `.kiro/specs/*/decisions.md`, `.kiro/specs/*/prd/*.md` |
| **Issue 追蹤** | `issues/*/report.md`, `issues/*/summary.md` |
| **研究筆記** | `docs/tech.md`, `docs/fixes/*.md` |
| **一般文檔** | `docs/*.md` |

### 3. Agent 配置

**檔案**: `.kiro/agents/architect.json`

新增的 hook 配置：
```json
{
  "matcher": "fs_write",
  "command": ".kiro/hooks/guard-code-writes.ps1",
  "description": "Block architect from writing production code directly"
}
```

## 🚀 工作流程

### Phase 1: 研究與規劃（Architect 直接執行）

```bash
1. 研究依賴和 API
   → 工具: aws___search_documentation, query-docs, web_search
   → 輸出: docs/tech.md

2. 編寫規格
   → 工具: write
   → 輸出: .kiro/specs/YYYY-MM-DD-slug/spec.md

3. 創建任務列表
   → 工具: write
   → 輸出: .kiro/specs/YYYY-MM-DD-slug/tasks.md
   → 更新: .kiro/specs/currentspec.md
```

### Phase 2: 實作（必須使用 Subagents）

```bash
4. 委派實作任務
   → 工具: subagent
   → 角色: coder/ops
   → 每個 subagent 標記完成的任務

5. 委派審查
   → 工具: subagent
   → 角色: reviewer
   → 輸出: .kiro/specs/*/review.md

6. 委派安全審查
   → 工具: subagent
   → 角色: security-reviewer
   → 輸出: .kiro/specs/*/security-review.md

7. 委派文檔更新
   → 工具: subagent
   → 角色: docs
   → 更新: README.md, docs/
```

### Phase 3: 修復循環（必須使用 Subagents）

```bash
8. 如果審查失敗，創建修復組
   → 工具: write（更新 tasks.md）
   → 委派修復: subagent + coder/ops
```

## 📝 Subagent 範例

### 實作功能

```python
subagent(
  task="實作用戶認證功能",
  mode="blocking",
  stages=[{
    "name": "implement",
    "role": "coder",
    "prompt_template": """
實作用戶認證功能

檔案:
- lib/features/auth/services/auth_service.dart
- lib/features/auth/providers/auth_provider.dart

接受標準:
- 支援登入和登出
- 使用 Riverpod 狀態管理
- 包含錯誤處理

驗證:
- 執行: flutter test test/features/auth/

限制:
- 使用專案現有的 Riverpod 模式
- 遵循 Flutter 最佳實踐

參考: .kiro/specs/{spec_slug}/tasks.md
"""
  }]
)
```

### 代碼審查

```python
subagent(
  task="審查認證實作",
  mode="blocking",
  stages=[{
    "name": "review",
    "role": "reviewer",
    "prompt_template": """
審查檔案:
- lib/features/auth/**/*.dart

檢查項目:
- 正確性 vs 規格
- 測試覆蓋率
- 代碼品質
- 錯誤處理

輸出到: .kiro/specs/{spec_slug}/review.md
結論必須是 PASS 或 FAIL
""",
    "depends_on": ["implement"]
  }]
)
```

## ⚠️ 常見違規

### ❌ 錯誤 1: 快速修復症候群

```
用戶: "這個檔案有個錯字"
Architect: "讓我快速修復..."  # 錯誤！
```

**正確做法**:
```
Architect: "我會委派給 coder agent 修復"
[啟動 subagent]
```

### ❌ 錯誤 2: 繞過審查

```
Architect: "這是微小的改動，不需要審查"  # 錯誤！
```

**正確做法**: 所有代碼改動都必須經過審查門檻。

### ❌ 錯誤 3: 不完整的委派

```
Architect: 啟動 coder agent
Architect: 看到 coder 犯錯
Architect: 直接修復而不重新委派  # 錯誤！
```

**正確做法**: 創建修復組並重新委派。

### ❌ 錯誤 4: 平行審查違規

```python
# 錯誤！審查門檻是順序的
subagent(
  stages=[
    {"name": "impl", "role": "coder"},
    {"name": "review", "role": "reviewer", "depends_on": []},     # 錯誤！
    {"name": "security", "role": "security-reviewer", "depends_on": []},  # 錯誤！
  ]
)
```

**正確做法**: impl → review → security (順序執行)

## 🛡️ 違規檢測

### Hook 觸發時機

當 architect 嘗試寫入被禁止的檔案時：

```
❌ ORCHESTRATION VIOLATION

File: lib/features/auth/auth_service.dart
Type: production code

The architect agent is NOT allowed to write production code directly.

REQUIRED ACTION:
Delegate this work to the appropriate subagent:

- Production code → coder agent
- Test code → coder agent
- Infrastructure → ops agent
- Agent system → maintenance agent
- Configuration → coder or ops agent

Use the 'subagent' tool to spawn the appropriate agent.

See: .kiro/steering/orchestration-rules.md for full rules.
```

### 檢查清單

在完成任何涉及代碼的用戶請求前：

- [ ] 我是否直接寫了生產代碼？（應該是 NO）
- [ ] 我是否直接修改了測試檔案？（應該是 NO）
- [ ] 我是否直接更新了配置檔案？（應該是 NO）
- [ ] 我是否直接部署了基礎設施？（應該是 NO）
- [ ] 我是否使用 subagent 工具進行所有實作？（應該是 YES）
- [ ] 我是否等待審查 PASS 才繼續？（應該是 YES）
- [ ] 我是否等待安全審查 PASS 才繼續？（應該是 YES）
- [ ] 是否有文檔更新任務？（非微小改動應該是 YES）

## 📊 優點

1. **驗證**: 每個改動都經過審查門檻
2. **專業化**: 每個 agent 專注於其專長
3. **審計追蹤**: 所有改動在 spec/tasks.md 中追蹤
4. **品質**: 代碼在合併前被審查
5. **安全性**: 安全審查捕捉漏洞
6. **一致性**: 所有改動遵循相同流程
7. **上下文保護**: Architect 上下文保持乾淨（僅研究/規劃）

## 🔍 監控進度

Architect 通過以下方式監控 subagent 進度：

1. **讀取 tasks.md** - 檢查 `[x]` 完成狀態
2. **讀取 review.md** - 檢查結論（PASS/FAIL）
3. **讀取 security-review.md** - 檢查結論（PASS/FAIL）
4. **執行驗證命令** - 確認測試通過

Architect **永遠不會**修改代碼來「幫助」subagent 完成任務。

## 📚 參考文件

- **完整規範**: `.kiro/steering/orchestration-rules.md`
- **Spec 工作流程**: `.kiro/steering/spec-workflow.md`
- **Hook 守衛**: `.kiro/hooks/guard-code-writes.ps1`
- **Agent 配置**: `.kiro/agents/architect.json`

## 🎓 總結

**Architect 是規劃者和協調者，而非實作者。**

- ✅ 研究、設計、規格、規劃、監督
- ❌ 編碼、測試、審查、部署、文檔

**有疑問時：委派給 subagent。**

---

**實施日期**: 2026-08-04
**版本**: 1.0
**狀態**: ✅ 生效中
