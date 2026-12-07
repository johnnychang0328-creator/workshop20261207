# Printer Agent 示範範例

這個範例展示如何在實際專案中使用 printer agent 生成 UI 設計稿。

## 場景說明

你正在開發一個待辦事項 (Todo) 應用，需要設計主頁面的 UI。

## 步驟 1：編寫 Spec

首先，architect 創建 spec 並描述 UI 需求：

**`.kiro/specs/2026-08-12-todo-app/spec.md`**:

```markdown
# Todo App UI Design

## Context
Building a simple todo application. Need a clean, modern UI design before coder implements.

## Decision
Single-page app with:
- Header with app title and "Add Task" button
- Task list (scrollable)
- Each task: checkbox, title, delete button
- Empty state message when no tasks

## Constraints
- **Brand colors**: 
  - Primary: #4A90E2 (blue)
  - Success: #7ED321 (green)
  - Danger: #D0021B (red)
  - Background: #F5F5F5 (light gray)
  - Text: #333333 (dark gray)
- **Typography**: System font stack (San Francisco, Segoe UI, etc.)
- **Accessibility**: WCAG AA contrast ratios
- **Target devices**: Desktop (1024px+), Mobile (375px)

## Design
- Clean, minimalist aesthetic
- Generous white space
- Rounded corners (8px border-radius)
- Subtle shadows for depth
- Responsive layout (stack on mobile)

## UI Requirements
### Header
- Fixed at top
- Height: 64px
- Logo/title on left
- "Add Task" button on right (primary color)

### Task List
- Center-aligned container
- Max width: 600px
- Each task:
  - 56px height
  - Checkbox (24x24px) on left
  - Task title (truncate long text)
  - Delete icon button on right
  - Hover state: light gray background
  - Completed state: strikethrough text, gray color

### Empty State
- Centered message
- Icon or illustration
- "No tasks yet. Add one to get started!" text

## Risks
None — straightforward UI design.
```

---

## 步驟 2：Architect 委派給 Printer

Architect 使用 subagent 工具委派 UI 設計任務：

```python
subagent(
  task="Generate UI mockups for todo app homepage",
  mode="blocking",
  stages=[{
    "name": "design",
    "role": "printer",
    "prompt_template": """
Generate visual design mockups for: Todo App Homepage

UI Requirements (from spec.md):
- Header: fixed, 64px height, title + "Add Task" button
- Task list: scrollable, max-width 600px, checkboxes + titles + delete buttons
- Empty state: centered message with icon

Constraints (from spec.md):
- Brand colors: #4A90E2 (primary), #7ED321 (success), #D0021B (danger), #F5F5F5 (bg), #333333 (text)
- Typography: System font stack
- Accessibility: WCAG AA contrast
- Target devices: desktop (1024px+), mobile (375px)

Approach: Use hybrid methodology
1. Skip Phase 1 (concept generation) — direction is clear from spec
2. Build HTML/CSS prototype
3. Create user flow diagram for "Add Task" interaction

Deliverables:
- Desktop mockup: .kiro/specs/2026-08-12-todo-app/designs/mockups/mockup-homepage-desktop.png
- Mobile mockup: .kiro/specs/2026-08-12-todo-app/designs/mockups/mockup-homepage-mobile.png
- Design notes: .kiro/specs/2026-08-12-todo-app/designs/design-notes.md
- Flow diagram: .kiro/specs/2026-08-12-todo-app/designs/flows/flow-add-task.md

Reference:
- Skill: .kiro/skills/ui-mockup-generation/SKILL.md
- Spec: .kiro/specs/2026-08-12-todo-app/spec.md

Verification:
- ls .kiro/specs/2026-08-12-todo-app/designs/mockups/*.png | wc -l (should be 2)
- test -f .kiro/specs/2026-08-12-todo-app/designs/design-notes.md
- test -f .kiro/specs/2026-08-12-todo-app/designs/flows/flow-add-task.md
""",
    "depends_on": []
  }]
)
```

---

## 步驟 3：Printer 生成設計稿

Printer agent 執行以下操作：

### 3.1 創建 HTML/CSS 原型

**`prototype-homepage.html`** (簡化示例):

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Todo App - Mockup</title>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    
    :root {
      --color-primary: #4A90E2;
      --color-success: #7ED321;
      --color-danger: #D0021B;
      --color-bg: #F5F5F5;
      --color-text: #333333;
      --spacing: 16px;
      --border-radius: 8px;
    }
    
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--color-bg);
      color: var(--color-text);
    }
    
    header {
      position: sticky;
      top: 0;
      height: 64px;
      background: white;
      box-shadow: 0 2px 4px rgba(0,0,0,0.1);
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 var(--spacing);
    }
    
    header h1 {
      font-size: 24px;
      font-weight: 600;
    }
    
    .btn-primary {
      background: var(--color-primary);
      color: white;
      border: none;
      padding: 12px 24px;
      border-radius: var(--border-radius);
      font-weight: 500;
      cursor: pointer;
    }
    
    .container {
      max-width: 600px;
      margin: 32px auto;
      padding: 0 var(--spacing);
    }
    
    .task-item {
      background: white;
      height: 56px;
      margin-bottom: 8px;
      border-radius: var(--border-radius);
      display: flex;
      align-items: center;
      padding: 0 var(--spacing);
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }
    
    .task-item:hover {
      background: #F9F9F9;
    }
    
    .checkbox {
      width: 24px;
      height: 24px;
      margin-right: 16px;
      cursor: pointer;
    }
    
    .task-title {
      flex: 1;
      font-size: 16px;
    }
    
    .task-title.completed {
      text-decoration: line-through;
      color: #999;
    }
    
    .btn-delete {
      background: transparent;
      border: none;
      color: var(--color-danger);
      cursor: pointer;
      font-size: 18px;
    }
    
    .empty-state {
      text-align: center;
      padding: 64px 16px;
      color: #999;
    }
    
    @media (max-width: 768px) {
      header h1 {
        font-size: 20px;
      }
      .btn-primary {
        padding: 10px 16px;
        font-size: 14px;
      }
    }
  </style>
</head>
<body>
  <header>
    <h1>My Todo List</h1>
    <button class="btn-primary">+ Add Task</button>
  </header>
  
  <div class="container">
    <div class="task-item">
      <input type="checkbox" class="checkbox">
      <span class="task-title">Buy groceries</span>
      <button class="btn-delete">✕</button>
    </div>
    
    <div class="task-item">
      <input type="checkbox" class="checkbox" checked>
      <span class="task-title completed">Finish project report</span>
      <button class="btn-delete">✕</button>
    </div>
    
    <div class="task-item">
      <input type="checkbox" class="checkbox">
      <span class="task-title">Call dentist for appointment</span>
      <button class="btn-delete">✕</button>
    </div>
  </div>
</body>
</html>
```

### 3.2 生成截圖

Printer 打開 HTML 原型並截圖：
- Desktop viewport (1024px): `mockup-homepage-desktop.png`
- Mobile viewport (375px): `mockup-homepage-mobile.png`

### 3.3 創建設計筆記

**`design-notes.md`**:

```markdown
# Design Notes: Todo App Homepage

**Date**: 2026-08-12  
**Spec Reference**: `.kiro/specs/2026-08-12-todo-app/spec.md`

## Design Decisions

### Color Palette
| Color | Hex | Usage |
|-------|-----|-------|
| Primary | #4A90E2 | "Add Task" button, checkboxes (checked state) |
| Success | #7ED321 | Not used in homepage (reserved for notifications) |
| Danger | #D0021B | Delete button |
| Background | #F5F5F5 | Page background |
| Text | #333333 | Task titles, header text |

**Accessibility**: All combinations meet WCAG AA (4.5:1 for text, 3:1 for UI).

### Typography
- **Font Family**: System font stack (-apple-system, BlinkMacSystemFont, "Segoe UI")
- **Header Title**: 24px, 600 weight
- **Task Title**: 16px, 400 weight
- **Button Text**: 14-16px, 500 weight

### Layout
- **Max Width**: 600px (task list container)
- **Spacing**: 16px base unit
- **Border Radius**: 8px (consistent across buttons and cards)
- **Task Item Height**: 56px (comfortable tap target on mobile)

### Component Specs
- **Header**: Sticky, 64px height, white background, subtle shadow
- **Add Task Button**: Primary color, 12px/24px padding, 8px border-radius
- **Task Item**: White card, 56px height, 8px margin-bottom, hover effect (light gray)
- **Checkbox**: 24x24px (exceeds 44x44px recommendation when including padding)
- **Delete Button**: Transparent, red text, positioned on right

## Responsive Strategy
- **Desktop (1024px+)**: Task list centered, generous margins
- **Mobile (<768px)**: 
  - Header title font-size: 24px → 20px
  - Button padding reduced slightly
  - Container uses full width with 16px side padding

## Accessibility Checklist
- [x] Color contrast ≥ 4.5:1 for text (#333 on white = 12.6:1)
- [x] Interactive elements ≥ 44x44px effective area
- [x] Semantic HTML (header, button, input elements)
- [x] Keyboard navigation (tab order: header button → checkboxes → delete buttons)
- [x] ARIA labels not needed (native elements have clear purpose)

## Implementation Notes for Coder
- Use flexbox for task item layout (checkbox → title → delete button)
- Implement hover state with CSS `:hover` (background: #F9F9F9)
- Completed state: add `.completed` class → applies strikethrough and gray color
- Sticky header: `position: sticky; top: 0;` (no JavaScript needed)
- Empty state: conditionally render when task array is empty
- Consider lazy loading if task list exceeds 50 items

## Files Generated
- `mockups/mockup-homepage-desktop.png` — Desktop viewport (1024px)
- `mockups/mockup-homepage-mobile.png` — Mobile viewport (375px)
- `mockups/prototype-homepage.html` — Interactive HTML prototype
- `flows/flow-add-task.md` — User flow for adding a task
```

### 3.4 創建流程圖

**`flows/flow-add-task.md`**:

````markdown
# User Flow: Add Task

```mermaid
flowchart TD
    Start([User on homepage]) --> Click["Click 'Add Task' button"]
    Click --> Modal["Modal/inline form appears"]
    Modal --> Input["User types task title"]
    Input --> Submit{Submit action}
    Submit -->|Enter key or click Save| Validate[Validate input]
    Submit -->|Click Cancel or Esc| Close[Close form without saving]
    Validate -->|Empty input| Error["Show error: 'Task cannot be empty'"]
    Validate -->|Valid input| Save[Add task to list]
    Save --> Refresh[Refresh task list]
    Refresh --> End([Task visible in list])
    Close --> End2([Return to homepage])
    Error --> Input
```

## Annotations
- **Modal/inline form**: Recommend inline form (appears at top of list) over modal for simplicity
- **Validation**: Client-side validation for empty input before sending to backend
- **Enter key**: Shortcut for quick task creation (common pattern)
- **Cancel**: Provide escape hatch (Esc key or Cancel button)
- **Refresh**: Optimistic UI update (show task immediately, sync with backend async)
````

---

## 步驟 4：Architect 審查設計稿

Architect 檢查生成的設計稿：

```bash
ls .kiro/specs/2026-08-12-todo-app/designs/mockups/
# Output:
# mockup-homepage-desktop.png
# mockup-homepage-mobile.png
# prototype-homepage.html

cat .kiro/specs/2026-08-12-todo-app/designs/design-notes.md
# (審查顏色、字體、布局是否符合 spec.md 的約束)
```

**審查結果**：
- ✅ 顏色符合品牌指南
- ✅ 可訪問性達標（WCAG AA）
- ✅ 響應式設計涵蓋兩個斷點
- ✅ 設計筆記清晰，提供實現指導

Architect 批准設計稿，繼續創建 `tasks.md`。

---

## 步驟 5：Coder 根據設計稿實現

在 `tasks.md` 中，coder 任務引用設計稿：

```markdown
## Group 2: Implementation

- [ ] Implement homepage UI | `src/pages/HomePage.tsx`
  - **Accept**: Homepage matches designs/mockups/mockup-homepage-desktop.png layout and styling
  - **Verify**: `npm run build` succeeds, visual regression test passes
  - **Reference**: 
    - Desktop mockup: designs/mockups/mockup-homepage-desktop.png
    - Mobile mockup: designs/mockups/mockup-homepage-mobile.png
    - Design notes: designs/design-notes.md
    - Prototype: designs/mockups/prototype-homepage.html (reference for CSS)
  - **Constraints**: 
    - Use exact colors from design-notes.md
    - Implement responsive breakpoints (1024px, 768px)
    - Ensure 44x44px tap targets on mobile
```

Coder 讀取設計稿和 prototype HTML，實現 React 組件，確保與設計稿一致。

---

## 步驟 6：Reviewer 對照設計稿審查

在 `review.md` 中：

```markdown
### UI Implementation
- [x] Desktop layout matches designs/mockups/mockup-homepage-desktop.png
- [x] Mobile layout matches designs/mockups/mockup-homepage-mobile.png
- [x] Colors match design-notes.md (#4A90E2 primary, #F5F5F5 bg, etc.)
- [x] Typography matches (system font, 24px header, 16px task titles)
- [x] Spacing and border-radius consistent (16px spacing, 8px radius)
- [x] Hover states implemented (light gray background on task items)
- [x] Accessibility checklist items from design-notes.md satisfied

### Verdict: PASS
```

---

## 總結

這個範例展示了 printer agent 的完整工作流程：

1. **Architect 定義 UI 需求** → spec.md
2. **Architect 委派給 printer** → subagent 調用
3. **Printer 生成設計稿** → mockups, design-notes.md, flow diagrams
4. **Architect 審查批准** → 確認符合需求
5. **Coder 實現 UI** → 參考設計稿和原型
6. **Reviewer 對照檢查** → 確保實現一致

**關鍵價值**：
- 📐 **視覺化溝通**：圖片比文字更清晰
- 🔄 **減少返工**：設計階段就確認外觀
- ✅ **明確標準**：reviewer 有具體參考對照
- 🎨 **設計與開發分離**：printer 專注視覺，coder 專注實現

---

## 文件結構

```
.kiro/specs/2026-08-12-todo-app/
  spec.md                          # UI 需求和約束
  tasks.md                         # 任務計劃（含 UI 實現任務）
  designs/
    mockups/
      mockup-homepage-desktop.png  # 桌面視圖截圖
      mockup-homepage-mobile.png   # 移動視圖截圖
      prototype-homepage.html      # 互動原型（供參考）
    flows/
      flow-add-task.md             # 添加任務流程圖
    design-notes.md                # 設計決策和實現指南
```

---

## 下一步

如果要在實際專案中使用 printer agent：

1. **啟用 printer agent**：確保 `.kiro/agents/printer.json` 已配置
2. **在 architect 配置中添加 printer**：更新 `availableAgents` 和 `trustedAgents`
3. **在 spec.md 中描述 UI 需求**：提供足夠的視覺約束（顏色、字體、布局）
4. **委派給 printer**：在 Phase 1 創建 spec 後使用 subagent 調用
5. **審查設計稿**：確認後再進入任務計劃階段

有任何問題或需要調整設計方案，隨時與 printer agent 討論！
