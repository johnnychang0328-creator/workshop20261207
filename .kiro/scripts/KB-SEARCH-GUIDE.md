# Knowledge Base Search Tool

快速搜索 multi-agent 系統的知識庫（steering docs、skills、內部文檔）。

## 使用方法

### Linux/Mac

```bash
# 基本搜索
./.kiro/scripts/kb-search.sh "dependency"

# 多詞搜索（使用引號）
./.kiro/scripts/kb-search.sh "review gate"

# 搜索特定概念
./.kiro/scripts/kb-search.sh "IAM policy"
./.kiro/scripts/kb-search.sh "skill freshness"
./.kiro/scripts/kb-search.sh "rate limiting"
```

### Windows

```powershell
# 基本搜索
.\.kiro\scripts\kb-search.ps1 "dependency"

# 多詞搜索（使用引號）
.\.kiro\scripts\kb-search.ps1 "review gate"

# 搜索特定概念
.\.kiro\scripts\kb-search.ps1 "IAM policy"
```

## 搜索範圍

工具會搜索以下目錄：

1. **📚 Steering Docs** (`.kiro/steering/`) — 工作流程規則和最佳實踐
2. **💡 Skills** (`.kiro/skills/`) — 技術模式和代碼範例
3. **📖 Internal Docs** (`.kiro/docs/`) — 系統文檔和指南
4. **🤖 Agent Configs** (`.kiro/agents/*.md`) — Agent 系統提示

## 搜索示例

### 查找依賴版本規則

```bash
$ ./kb-search.sh "dependency versions"

📚 Steering Docs:
.kiro/steering/dependency-versions.md:5: ## New Dependencies
.kiro/steering/dependency-versions.md:7: When adding a new dependency, use the latest stable/LTS version...
.kiro/steering/dependency-versions.md:13: ## Pinning
```

### 查找審查關卡

```bash
$ ./kb-search.sh "review gate"

📚 Steering Docs:
.kiro/steering/spec-workflow.md:156: ### Mandatory Review Gate
.kiro/steering/orchestration-rules.md:312: ## Review Gates (mandatory)
```

### 查找 IAM 相關

```bash
$ ./kb-search.sh "IAM"

💡 Skills:
.kiro/skills/agentcore-patterns/SKILL.md:89: ## Bedrock IAM for Cross-Region Inference Profiles
.kiro/skills/agentcore-patterns/SKILL.md:94: # 1. Inference profile (includes account ID)
```

### 查找 hooks 資訊

```bash
$ ./kb-search.sh "hooks"

📚 Steering Docs:
.kiro/steering/orchestration-rules.md:45: - **Hook Profile**: Full protection (implementation agent)
.kiro/hooks/README.md:1: # Hooks Documentation
```

## 提示與技巧

### 使用精確詞彙

- ✅ `"review gate"` — 精確匹配
- ❌ `"review"` — 太廣泛，結果過多

### 搜索特定檔案類型

```bash
# 只搜索 skills
./.kiro/scripts/kb-search.sh "docker" | grep -A5 "💡 Skills:"

# 只搜索 steering docs
./.kiro/scripts/kb-search.sh "workflow" | grep -A10 "📚 Steering"
```

### 組合 grep 進行過濾

```bash
# 查找與 "Phase 1" 相關的所有規則
./.kiro/scripts/kb-search.sh "Phase 1" | grep -i "must\|required"
```

## 性能優化

### 安裝 ripgrep（推薦）

Ripgrep 比 grep 快 10-100 倍：

```bash
# macOS
brew install ripgrep

# Ubuntu/Debian
apt-get install ripgrep

# Windows (Chocolatey)
choco install ripgrep
```

腳本會自動檢測並使用 ripgrep。

## 常見搜索場景

| 我想找... | 搜索詞 |
|----------|--------|
| 依賴版本規則 | `"dependency versions"` |
| 審查流程 | `"review gate"` |
| Issue 文檔規則 | `"issue tracking"` |
| Skill 更新機制 | `"skill freshness"` |
| API 速率限制 | `"rate limiting"` |
| 部署驗證 | `"post-deploy"` |
| 測試要求 | `"testing"` |
| 非互動式執行 | `"non-interactive"` |
| Git 工作流程 | `"git workflow"` |
| Docker 最佳實踐 | `"docker"` |
| AWS CLI 用法 | `"aws cli"` |
| Agent 委派規則 | `"delegation"` |

## 限制

- 不搜索專案代碼（只搜索知識庫）
- 不支持正則表達式（使用字面字串匹配）
- 預設顯示前 20-30 個結果

## 進階用法（未來）

未來版本可能包含：
- 互動式搜索（使用 `fzf`）
- 按文件類型過濾
- 按日期過濾（查找最近更新）
- 搜索歷史記錄

## 疑難排解

### 找不到結果

1. 確認搜索詞拼寫正確
2. 嘗試搜索更短或更一般的詞
3. 使用單詞而非片語

### 結果過多

1. 使用更具體的搜索詞
2. 使用多詞片語（加引號）
3. 結合 `grep` 或 `head` 過濾

### 腳本無法執行

```bash
# Linux/Mac: 設置執行權限
chmod +x .kiro/scripts/kb-search.sh

# Windows: 檢查 PowerShell 執行策略
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

**快速查找，高效開發！** 🔍
