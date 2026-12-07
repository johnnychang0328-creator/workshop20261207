---
name: ai-center-website-architecture
description: AI Center Website 三層資料驅動架構模式，包含 Angular 18 Standalone Components、JSON 資料層、Service 層轉換、Component 層級結構、CSS 變數系統與響應式佈局。用於新增功能頁面、案例展示或擴展網站結構時參考。
---

# AI Center Website Architecture

## Architecture Overview

本專案採用**三層資料驅動架構**，實現內容與展示層分離：

```
Data Layer (JSON)
    ↓ load & parse
Service Layer (Angular Service)
    ↓ transform & inject
Presentation Layer (Standalone Components)
```

**核心理念**：
- 新增案例/頁面 = 新增 JSON 資料，無需修改 TypeScript/HTML
- 資料驅動 UI 渲染，減少硬編碼
- Component 可重用，支援多種資料類型

**技術棧**：
- Angular 18 Standalone Components (無 NgModule)
- RxJS Observable 資料流
- CSS 變數支援 Light/Dark 主題切換

---

## Data Layer

### JSON Schema

**位置**: `src/assets/data/cases/cases.json`

```json
[
  {
    "id": "tzu-chi-app",
    "title": "慈濟智能健康管家",
    "type": "mobile-portrait",
    "department": "開發組",
    "liveBadge": "DEMO 展示",
    "developers": "王培修、張哲群",
    "collaboration": "慈濟醫院",
    "captions": ["儀表板", "功能列表", "預約掛號"],
    "images": ["tzu-chi-dashboard.png", "tzu-chi-features.png"],
    "sections": [
      {
        "title": "系統介紹",
        "content": "<p>整合醫療服務的智能健康管理平台</p>",
        "expandable": false,
        "expanded": true
      }
    ],
    "featureSection": {
      "title": "新功能介紹：同意書簽署",
      "description": "電子化同意書簽署流程",
      "images": ["feature-1.png", "feature-2.png"],
      "captions": ["步驟 1", "步驟 2"]
    }
  }
]
```

### 資料類型

| Type | 用途 | 特徵 |
|------|------|------|
| `mobile-portrait` | 手機 App 案例 | 縱向框架，5-6 張輪播圖 |
| `desktop-landscape` | 桌面系統案例 | 橫向框架，4 張輪播圖，帶網址列 |
| `text-only` | 純文字案例 | 無輪播，只有 sections |

### 可選欄位

| 欄位 | 類型 | 說明 |
|------|------|------|
| `collaboration` | `string?` | 合作單位，顯示在開發人員旁邊 |
| `images` | `string[]?` | 圖片檔名陣列（可為空） |
| `addressBase` | `string?` | 桌面框架網址基底 (如 `hlsdm.tzuchi.com.tw`) |
| `addressSuffixes` | `string[]?` | 每張圖對應的網址後綴 |
| `featureSection` | `object?` | 特殊展開區塊（次輪播） |

---

## Service Layer

### CaseDataService

**位置**: `src/app/services/case-data.service.ts`

**職責**：
1. 從 JSON 載入資料 (`HttpClient.get()`)
2. 轉換相對路徑為絕對路徑 (`transformCaseData()`)
3. 處理可選欄位（安全操作）

**核心方法**：

```typescript
@Injectable({ providedIn: 'root' })
export class CaseDataService {
  private readonly DATA_URL = '/assets/data/cases/cases.json';

  constructor(private http: HttpClient) {}

  loadAllCases(): Observable<CaseData[]> {
    return this.http.get<any[]>(this.DATA_URL).pipe(
      map(cases => cases.map(caseData => this.transformCaseData(caseData)))
    );
  }

  private transformCaseData(data: any): CaseData {
    const transformed: CaseData = {
      ...data,
      // 處理可選陣列：使用可選鏈 + 空陣列 fallback
      images: data.images?.map((img: string) => 
        `/assets/images/dept-development/${img}`
      ) || []
    };

    // 處理巢狀可選欄位
    if (data.featureSection?.images) {
      transformed.featureSection = {
        ...data.featureSection,
        images: data.featureSection.images.map((img: string) =>
          `/assets/images/dept-development/${img}`
        )
      };
    }

    return transformed;
  }
}
```

**Common Pitfall**: 直接使用 `data.images.map()` 會在 `images` 為 `undefined` 時拋出錯誤。必須使用 `data.images?.map() || []`。

---

## Presentation Layer

### Component 層級結構

```
Page Component (dept-development, dept-data)
  ├─ loads data from CaseDataService
  └─ *ngFor → Case Card Component (app-case-card)
       ├─ displays case metadata (title, developers, etc.)
       └─ Case Carousel Component (app-case-carousel)
            └─ manages slideshow (currentSlide, next/prev)
```

### 命名規範

| 類型 | 命名模式 | 範例 |
|------|----------|------|
| **Page Component** | `dept-{name}` | `dept-development`, `dept-data` |
| **Feature Component** | `{feature}-card`, `{feature}-carousel` | `case-card`, `case-carousel` |
| **Shared Component** | `{purpose}` | `navigation`, `footer` |

### Props 傳遞

**Parent → Child**:

```html
<!-- dept-development.component.html -->
<app-case-card 
  *ngFor="let caseData of cases$ | async"
  [caseData]="caseData">
</app-case-card>
```

**Child Component**:

```typescript
// case-card.component.ts
export class CaseCardComponent {
  @Input() caseData!: CaseData;  // 使用 ! 表示必傳
}
```

### 條件渲染

```html
<!-- 只在合作單位存在時顯示 -->
<div *ngIf="caseData.collaboration" class="dev-credit">
  <span class="dev-icon">◆</span>
  <span class="dev-label">合作單位</span>
  <span class="dev-name">{{ caseData.collaboration }}</span>
</div>

<!-- 只在圖片存在時顯示輪播 -->
<app-case-carousel 
  *ngIf="caseData.images.length > 0"
  [images]="caseData.images"
  [captions]="caseData.captions">
</app-case-carousel>
```

### 輪播實作模式

```typescript
export class CaseCarouselComponent {
  @Input() images: string[] = [];
  @Input() captions: string[] = [];
  
  currentSlide = 0;
  
  next(): void {
    this.currentSlide = (this.currentSlide + 1) % this.images.length;
  }
  
  prev(): void {
    const total = this.images.length;
    this.currentSlide = (this.currentSlide - 1 + total) % total;
  }
  
  goTo(index: number): void {
    this.currentSlide = index;
  }
}
```

```html
<!-- 輪播按鈕 -->
<button (click)="prev()" class="carousel-btn">←</button>
<button (click)="next()" class="carousel-btn">→</button>

<!-- 點點指示器 -->
<div class="carousel-dots">
  <button 
    *ngFor="let img of images; let i = index"
    (click)="goTo(i)"
    [class.active]="i === currentSlide">
  </button>
</div>

<!-- 圖片顯示（使用 ngFor + *ngIf） -->
<div *ngFor="let img of images; let i = index">
  <img *ngIf="i === currentSlide" [src]="img" [alt]="captions[i]">
</div>
```

---

## Styling System

### CSS 變數 (Design Tokens)

**位置**: `src/styles.scss`

**Light Mode** (預設):
```scss
:root {
  --bg: #F5F7FC;              /* 背景色 */
  --surface: #FFFFFF;         /* 卡片背景 */
  --border: #E1E7F3;          /* 邊框色 */
  --border-strong: #C7D2E8;   /* 強邊框（組織圖連線） */
  --text-primary: #101828;    /* 主文字 */
  --text-secondary: #4C5872;  /* 次文字 */
  --text-muted: #8B93AA;      /* 淡文字 */
  --signal: #194BFE;          /* 主題色（藍） */
  --signal-rgb: 25, 75, 254;  /* 主題色 RGB（透明度用） */
  --signal-dim: #EAF0FF;      /* 淡主題色 */
  --amber: #E0891E;           /* 強調色（橙） */
  --card-shadow: 0 16px 40px -20px rgba(25, 75, 254, 0.28);
}
```

**Dark Mode**:
```scss
html[data-theme="dark"] {
  --bg: #0A0E12;
  --surface: #111820;
  --border: #212D36;
  --text-primary: #EAF0F2;
  --signal: #4FD8E0;          /* 主題色改為青色 */
  --signal-rgb: 79, 216, 224;
  /* ... */
}
```

### 主題切換實作

```typescript
// app.component.ts or theme.service.ts
toggleTheme(): void {
  const html = document.documentElement;
  const currentTheme = html.getAttribute('data-theme');
  const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', newTheme);
  localStorage.setItem('theme', newTheme);
}
```

### 響應式斷點

```scss
/* Desktop first */
.feature-case-grid {
  display: grid;
  grid-template-columns: 1.15fr 0.85fr;
  gap: 32px;
}

/* Tablet (1024px 以下) */
@media (max-width: 1024px) {
  .feature-case-grid {
    grid-template-columns: 1fr;
    gap: 24px;
  }
}

/* Mobile (768px 以下) */
@media (max-width: 768px) {
  .hero h1 {
    font-size: 32px; /* 縮小標題 */
  }
}

/* Small Mobile (480px 以下) */
@media (max-width: 480px) {
  .wrap {
    padding: 0 16px; /* 縮小側邊距 */
  }
}
```

### Flexbox 響應式佈局

```scss
/* Desktop: 水平並排 */
.dev-credits {
  display: flex;
  gap: 16px;
  flex-wrap: wrap; /* 防止溢出 */
}

/* Mobile: 垂直堆疊 */
@media (max-width: 768px) {
  .dev-credits {
    flex-direction: column;
    gap: 8px;
  }
}
```

**原則**: 使用 `gap` 設定間距，不用 margin hack。

---

## Routing

### Lazy Loading 模式

```typescript
// app.routes.ts
export const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./pages/home/home.component')
      .then(m => m.HomeComponent)
  },
  {
    path: 'dept-development',
    loadComponent: () => import('./pages/dept-development/dept-development.component')
      .then(m => m.DeptDevelopmentComponent)
  },
  {
    path: 'dept-data',
    loadComponent: () => import('./pages/dept-data/dept-data.component')
      .then(m => m.DeptDataComponent)
  },
  {
    path: '**',
    redirectTo: ''  // Fallback 到首頁
  }
];
```

**好處**：
- 初始載入速度快（只載入首頁）
- 按需載入其他頁面
- 減少主 bundle 大小

### Router Link 使用

```html
<!-- Navigation component -->
<nav>
  <a routerLink="/" routerLinkActive="active" [routerLinkActiveOptions]="{exact: true}">首頁</a>
  <a routerLink="/about" routerLinkActive="active">關於我們</a>
  <a routerLink="/dept-development" routerLinkActive="active">開發組</a>
</nav>
```

```scss
a.active {
  color: var(--signal);
  font-weight: 600;
  border-bottom: 2px solid var(--signal);
}
```

---

## Common Patterns

### 1. 可選陣列的 Map 操作

**問題**: 當 `data.images` 為 `undefined` 時，`data.images.map()` 拋出 `Cannot read property 'map' of undefined`。

**解決方案**:
```typescript
// ❌ WRONG
images: data.images.map(img => `/assets/images/${img}`)

// ✅ RIGHT
images: data.images?.map(img => `/assets/images/${img}`) || []
```

**適用場景**:
- Service 層轉換資料
- Component 層處理 API 回應
- 任何可能為 `undefined` 的陣列操作

---

### 2. CSS 變數命名檢查

**問題**: 使用專案中不存在的 CSS 變數名稱（如 `--primary-color`），導致樣式失效。

**檢查方法**:
```bash
# 搜尋專案中定義的 CSS 變數
grep -r "^  --" src/styles.scss
```

**常見變數** (請實際檢查 `styles.scss`):
- 顏色: `--signal`, `--text-primary`, `--bg`, `--surface`, `--border`
- RGB: `--signal-rgb`, `--text-rgb`, `--bg-rgb` (透明度用)
- 字體: `--font-display`, `--font-body`, `--font-mono`

---

### 3. 條件顯示的值判定

**行為**:
- `*ngIf="value"` 在以下情況返回 `false`:
  - `undefined`, `null`
  - 空字串 `""`
  - `0`
  - `false`

**範例**:
```html
<!-- 只在有合作單位時顯示 -->
<div *ngIf="caseData.collaboration">
  合作單位: {{ caseData.collaboration }}
</div>

<!-- 如果需要顯示 0，使用明確比較 -->
<div *ngIf="count !== undefined">
  數量: {{ count }}
</div>
```

---

### 4. 避免重複 ID

**問題**: 多個案例卡片使用相同的 `id` 屬性，導致 DOM 查詢錯誤或 CSS 選擇器混淆。

**解決方案**:
```html
<!-- ❌ WRONG: 每個卡片都用 carousel-1 -->
<div id="carousel-1">

<!-- ✅ RIGHT: 使用資料中的唯一 ID -->
<div [id]="'carousel-' + caseData.id">
```

**適用場景**:
- 輪播 container
- 錨點連結
- 任何需要唯一識別的元素

---

### 5. Flexbox 垂直堆疊模式

```scss
.dev-credits {
  display: flex;
  flex-direction: row;  /* Desktop: 水平 */
  gap: 16px;
}

@media (max-width: 768px) {
  .dev-credits {
    flex-direction: column;  /* Mobile: 垂直 */
    gap: 8px;
  }
}
```

**原則**:
- 使用 `flex-direction` 切換方向，不要改變 HTML 結構
- 使用 `gap` 控制間距，不要用 margin
- Container 控制佈局，子元素保持簡單

---

## Common Pitfalls

### Pitfall 1: 可選欄位直接 map() 操作

**問題**: Service 層轉換資料時，直接使用 `data.images.map()` 導致 `images` 為 `undefined` 時拋出錯誤。

**症狀**: `TypeError: Cannot read property 'map' of undefined`

**檢測**: 在 Service 層處理可能為 `undefined` 的陣列時。

**解決方案**:
```typescript
// Service layer
private transformCaseData(data: any): CaseData {
  return {
    ...data,
    images: data.images?.map(img => `/assets/images/${img}`) || []
  };
}
```

**適用場景**: 所有可選陣列欄位（`images`, `captions`, `addressSuffixes` 等）。

---

### Pitfall 2: CSS 變數使用固定色碼

**問題**: 在 component SCSS 中使用固定色碼（如 `color: #194BFE`），無法跟隨主題切換。

**症狀**: Dark mode 下顏色不變，視覺突兀。

**檢測**: 檢查 SCSS 檔案中是否有 `#` 開頭的色碼。

**解決方案**:
```scss
/* ❌ WRONG */
.section-title h5 {
  color: #194BFE;
}

/* ✅ RIGHT */
.section-title h5 {
  color: var(--signal);
}

/* 需要透明度時 */
.decorative-line {
  background: rgba(var(--signal-rgb), 0.3);
}
```

---

### Pitfall 3: 重複使用 carousel ID

**問題**: 多個案例卡片使用相同的 `id="carousel-1"`，導致 DOM 查詢錯誤。

**症狀**: 輪播控制錯誤，點擊按鈕控制到錯誤的輪播。

**檢測**: 檢查是否有 `id` 屬性寫死在模板中。

**解決方案**:
```html
<!-- ❌ WRONG -->
<div id="carousel-1" class="carousel">

<!-- ✅ RIGHT -->
<div [id]="'carousel-' + caseData.id" class="carousel">
```

---

### Pitfall 4: 忘記處理 Observable 訂閱

**問題**: 直接使用 `loadAllCases().subscribe()` 而不使用 `async` pipe，導致需要手動取消訂閱。

**症狀**: Memory leak，組件銷毀後仍在接收資料。

**解決方案**:
```typescript
// ✅ PREFERRED: 使用 async pipe（自動取消訂閱）
export class DeptDevelopmentComponent {
  cases$ = this.caseDataService.loadAllCases();
  
  constructor(private caseDataService: CaseDataService) {}
}
```

```html
<app-case-card 
  *ngFor="let caseData of cases$ | async"
  [caseData]="caseData">
</app-case-card>
```

---

### Pitfall 5: Flexbox 間距使用 margin

**問題**: 使用 `margin-left`, `margin-right` 設定子元素間距，導致響應式調整複雜。

**解決方案**: 使用 `gap` 屬性。

```scss
/* ❌ WRONG */
.dev-credits > * {
  margin-right: 16px;
}
.dev-credits > *:last-child {
  margin-right: 0;
}

/* ✅ RIGHT */
.dev-credits {
  display: flex;
  gap: 16px;
}
```

---

### Pitfall 6: Tabler Icons CDN 已移除 — 使用內聯 SVG Component

**Pattern**: 從舊 spec、設計稿、或 Printer mockup 複製的 HTML 使用 `<i class="ti ti-*">` (Tabler CDN 風格)，但 CDN stylesheet 已移除，圖示無聲地消失不渲染。

**Detection**: 
- PowerShell: `Select-String -Path ai-center-website/src -Pattern "ti ti-" -Recurse` — 必須返回零結果
- Bash: `grep -rn "ti ti-" ai-center-website/src` — 必須返回零結果

**Best Practice**:
1. **使用 `<app-icon>` Component** — 所有圖示改用 `<app-icon name="icon-name">` 取代 `<i class="ti ti-icon-name">`
2. **確保圖示已註冊** — 圖示必須同時存在於：
   - `IconName` union type (`.kiro/skills/icon.service.ts` 中的 `type IconName = 'icon-name' | ...`)
   - `icons` Record (同一檔案的 `private icons: Record<IconName, string> = { 'icon-name': 'M...', ... }`)
   - TypeScript 編譯會在缺少時自動失敗
3. **添加 Component 到 imports** — Standalone component 必須在 `@Component({ ..., imports: [IconComponent, ...] })` 陣列中宣告
4. **透過 CSS 控制尺寸與顏色**:
   - **尺寸** — 在 `<app-icon>` 或其父容器設定 `font-size`（預設 1em × 1em）
   - **顏色** — 所有圖示使用 stroke=currentColor，故顏色由父級 `color` CSS 屬性或 `var(--text-primary)` 繼承
5. **CSS 選擇器同時適配 `<i>` 和 `<app-icon>`** — 如舊規則使用 `i { color: var(--signal); }`，改為 `i, app-icon { color: var(--signal); }`
6. **翻譯 spec/design 中的 `ti-*` 名稱** — 編寫 `tasks.md` Constraints 時明確列出對應的 `<app-icon name="...">` 名稱（例 `ti-search` → `name="search"`）
7. **圖示內容為裝飾** — 圖示總是配合可見文字使用，不需額外 ARIA 標籤

**Example**:
```html
<!-- ❌ WRONG: 使用已移除的 CDN -->
<button>
  <i class="ti ti-search"></i> 搜尋
</button>

<!-- ✅ RIGHT: 使用內聯 SVG Component -->
<button>
  <app-icon name="search"></app-icon> 搜尋
</button>
```

```typescript
// 確保 app-icon 已註冊且圖示已配置
import { IconComponent } from './icon/icon.component';

@Component({
  selector: 'app-search-button',
  standalone: true,
  imports: [IconComponent],  // ← 必須添加
  template: `
    <button>
      <app-icon name="search"></app-icon> 搜尋
    </button>
  `,
  styles: [`
    button {
      display: flex;
      align-items: center;
      gap: 0.5em;
      color: var(--text-primary);  /* 圖示顏色由此繼承 */
    }
    app-icon {
      font-size: 1.2em;  /* 自訂圖示大小 */
    }
  `]
})
export class SearchButtonComponent {}
```

**Icon Service 參考**:
```typescript
// src/app/services/icon.service.ts
export type IconName = 'search' | 'chevron-right' | 'check' | /* ... */;

@Injectable({ providedIn: 'root' })
export class IconService {
  private icons: Record<IconName, string> = {
    'search': 'M11 3a8 8 0 0 1 8 8v...',  // SVG path for search icon
    'chevron-right': 'M9 6l6 6-6 6',
    // TypeScript 編譯會在 IconName 中的名稱在此 Record 缺失時拋出錯誤
  };
}
```

---

## File Structure Reference

```
ai-center-website/
├── src/
│   ├── app/
│   │   ├── models/
│   │   │   └── case-data.model.ts         # TypeScript interfaces
│   │   ├── services/
│   │   │   └── case-data.service.ts       # 資料載入 & 轉換
│   │   ├── components/
│   │   │   ├── case-card/                 # 案例卡片 component
│   │   │   └── case-carousel/             # 輪播 component
│   │   ├── pages/
│   │   │   ├── dept-development/          # 開發組頁面
│   │   │   ├── dept-data/                 # 數據組頁面
│   │   │   ├── home/                      # 首頁
│   │   │   ├── about/                     # 關於我們
│   │   │   └── results/                   # 專案成果
│   │   ├── shared/
│   │   │   └── components/
│   │   │       ├── navigation/            # 導航欄
│   │   │       └── footer/                # 頁尾
│   │   ├── app.routes.ts                  # 路由定義
│   │   ├── app.config.ts                  # App 配置
│   │   └── app.ts                         # Root component
│   ├── assets/
│   │   ├── data/
│   │   │   └── cases/
│   │   │       └── cases.json             # 案例資料
│   │   └── images/
│   │       └── dept-development/          # 案例圖片
│   └── styles.scss                        # 全域樣式 & CSS 變數
├── angular.json                           # Angular 專案配置
├── package.json                           # 依賴與腳本
└── README.md                              # 專案文檔
```

---

## Verification Commands

```bash
# 編譯檢查（開發模式）
ng build --configuration development

# 檢查 JSON 格式正確性
cat src/assets/data/cases/cases.json | jq '.' > /dev/null

# 啟動開發伺服器
ng serve

# 檢查 CSS 變數定義
grep "^  --" src/styles.scss

# 檢查是否有固定色碼（應使用 CSS 變數）
grep -r "#[0-9A-Fa-f]\{6\}" src/app/**/*.scss

# 檢查是否有重複 ID
grep -r 'id="' src/app/**/*.html
```

---

## References

- **Framework**: Angular 18
- **Documentation**: https://angular.dev/
- **Project README**: D:\AI-DEV-WEB\README.md (架構更新紀錄)
- **Related Skills**: 
  - `.kiro/skills/angular-development/SKILL.md` (Angular 通用模式)
  - `.kiro/skills/ui-mockup-generation/SKILL.md` (UI 設計模式)
- **Icon System**: `ai-center-website/src/app/services/icon.service.ts` + `ai-center-website/src/app/components/icon/icon.component.ts`
- **Issue Reference**: `issues/2026-10-05-results-cdn-icon-regression/` (CDN removal & icon regression handling)
- **Date verified**: 2026-10-05
