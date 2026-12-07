# Example Spec Template

這是一個 spec 範例，展示如何結構化一個新的功能開發。

複製這個模板到 `.kiro/specs/YYYY-MM-DD-your-feature/spec.md` 開始。

---

# [功能名稱]

## Context

為什麼需要這個功能？背景是什麼？

**問題陳述**：
- 當前痛點或需求
- 誰受影響
- 業務價值

**相關連結**：
- 相關 issues: `issues/YYYY-MM-DD-slug/`
- 相關討論或文檔

## Decision

我們決定做什麼，以及為什麼這樣做。

**方案**：
- 技術方案描述
- 選擇這個方案的原因

**考慮過的替代方案**：
1. **方案 A** — 優點 / 缺點 / 為什麼不選
2. **方案 B** — 優點 / 缺點 / 為什麼不選

**最終決定**：為什麼選擇當前方案

## Constraints

限制條件和非功能需求。

**技術限制**：
- 必須使用的技術或框架
- 不能使用的技術
- 版本限制

**時間/預算**：
- 交付時間
- 資源限制

**非功能需求**：
- 性能要求（如 API 響應時間 < 200ms）
- 安全要求（如加密、認證）
- 可擴展性要求

**合規要求**：
- 法規合規（GDPR, HIPAA 等）
- 公司政策

## Design

技術設計細節。

### 架構

```
[系統架構圖或描述]

組件 A --> 組件 B --> 組件 C
```

### 數據模型

```python
# 範例
class User:
    id: str
    name: str
    email: str
    created_at: datetime
```

### API 設計

```
POST /api/users
Request:
{
  "name": "John Doe",
  "email": "john@example.com"
}

Response (200):
{
  "id": "user_123",
  "name": "John Doe",
  "email": "john@example.com",
  "created_at": "2026-08-05T10:00:00Z"
}
```

### 流程圖

```
1. 使用者提交表單
   ↓
2. 驗證輸入
   ↓
3. 創建資料庫記錄
   ↓
4. 發送確認郵件
   ↓
5. 返回成功響應
```

### 依賴項

新增的依賴（包含精確版本）：
- `package-a==1.2.3` — 用途說明
- `package-b==4.5.6` — 用途說明

### 文件結構

```
src/
├── api/
│   └── users.py        # User API endpoints
├── models/
│   └── user.py         # User data model
├── services/
│   └── user_service.py # Business logic
└── tests/
    └── test_users.py   # Tests
```

## Risks

已知的風險和緩解策略。

### 風險 1: [描述]
**影響**: 高/中/低  
**可能性**: 高/中/低  
**緩解**: 如何應對或避免

### 風險 2: [描述]
**影響**: 高/中/低  
**可能性**: 高/中/低  
**緩解**: 如何應對或避免

## Success Criteria

如何判斷這個功能成功完成？

**必須滿足**：
- [ ] 所有測試通過
- [ ] 代碼審查 PASS
- [ ] 安全審查 PASS
- [ ] 文檔已更新
- [ ] [具體的業務指標]

**應該滿足**：
- [ ] 性能符合預期
- [ ] 無重大技術債

**可選**：
- [ ] 額外的優化
- [ ] 未來擴展準備

---

## 使用這個模板

1. 複製到 `.kiro/specs/YYYY-MM-DD-your-feature/spec.md`
2. 填寫所有 sections（不要留空白）
3. 與 stakeholders 審查
4. 創建對應的 `tasks.md`
5. 開始實現

## 注意事項

- **Context** 和 **Decision** 是最重要的 — 解釋「為什麼」
- **Design** 要具體，不要模糊（"我們會處理錯誤" → 具體說明錯誤處理策略）
- **Risks** 要誠實 — 不要隱藏已知風險
- **Constraints** 要明確 — 避免後期需求變更
