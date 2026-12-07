---
name: ui-mockup-generation
description: Generate visual UI mockups with HTML/CSS prototypes and Mermaid diagrams. Use for printer design tasks.
---

# UI Mockup Generation Skill

Verified patterns for generating visual design mockups using a hybrid approach: AI image generation, HTML/CSS prototyping, and Mermaid diagrams. Use when printer agent needs to create UI designs from textual requirements.

## When to Use

- Spec includes UI/UX requirements that need visual representation
- Coder needs precise design reference before implementation
- Stakeholders need to review visual direction before coding begins
- Complex user flows require diagramming
- Responsive design needs to show multiple viewport sizes

## Three-Phase Hybrid Approach

### Phase 1: Concept Exploration (HTML/CSS Prototyping)

**?? Current System Limitation**: AI image generation tools are not yet integrated. Concept exploration uses HTML/CSS prototypes directly.

**Purpose**: Quickly explore visual directions with precise layout control.

**When to use**:
- Early design exploration (2-3 concepts)
- Aesthetic direction uncertain
- Multiple stakeholder options needed

**Tools**:
- HTML/CSS in temporary files (self-contained with inline styles)
- Manual screenshot capture (or future Playwright MCP Server automation)

**Output**: 
- `concepts/concept-a-{name}.html`, `concepts/concept-b-{name}.html`, `concepts/concept-c-{name}.html`
- `mockups/concept-{a/b/c}-{desktop/mobile}.png` (screenshots)

**Workflow**:
1. **Printer generates 3 HTML prototypes** with embedded CSS to `examples/designs/{category}/{date}/`
2. **Architect captures screenshots manually** (2 minutes):
   - Open each HTML in browser
   - Desktop: Resize window to 1024px width, screenshot
   - Mobile: Use DevTools Device Mode (375px width), screenshot
   - Save to `examples/designs/{category}/{date}/mockups/` with naming: `concept-{a/b/c}-{desktop/mobile}.png`
3. **User reviews** screenshots or HTML files directly
4. **User selects** preferred concept direction

**Future Enhancement**: After Playwright MCP Server integration, step 2 can be fully automated (printer generates HTML ??MCP captures screenshots ??printer returns complete package).

**HTML Template Pattern**:
```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Concept A - {Screen Name}</title>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/2.47.0/iconfont/tabler-icons.min.css">
  <style>
    /* Design tokens from spec.md */
    :root {
      --color-primary: #0066CC;
      --color-text: #333333;
      /* ... other tokens */
    }
    /* Component styles */
  </style>
</head>
<body>
  <!-- Concept layout with realistic content -->
</body>
</html>
```

---

### Phase 2: Precision Refinement (HTML/CSS Enhancement)

**Purpose**: Create pixel-perfect mockups with exact measurements and responsive behavior.

**When to use**:
- Final design handoff to coder
- Need precise spacing, typography, colors
- Responsive breakpoints required
- Interactive behavior needs demonstration

**Tools**:
- HTML/CSS in temporary files
- Screenshot capture (manual or automated)

**Output**: 
- `mockups/prototype-{screen}.html` (interactive)
- `mockups/mockup-{screen}-{viewport}.png` (screenshots)

**HTML Template**:
```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{Screen} Mockup</title>
  <!-- Tabler Icons CDN -->
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/2.47.0/iconfont/tabler-icons.min.css">
  <style>
    /* CSS Reset */
    *, *::before, *::after {
      margin: 0;
      padding: 0;
      box-sizing: border-box;
    }

    /* Design Tokens (from spec.md) */
    :root {
      --color-primary: #0066CC;
      --color-secondary: #333333;
      --color-accent: #00CC66;
      --color-bg: #FFFFFF;
      --font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      --spacing-xs: 8px;
      --spacing-sm: 16px;
      --spacing-md: 24px;
      --spacing-lg: 32px;
      --spacing-xl: 48px;
      --border-radius: 8px;
    }

    /* Base Styles */
    body {
      font-family: var(--font-family);
      color: var(--color-secondary);
      line-height: 1.6;
      background: var(--color-bg);
    }

    /* Component: Navigation */
    nav {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: var(--spacing-sm) var(--spacing-lg);
      background: var(--color-primary);
      color: white;
      position: sticky;
      top: 0;
      z-index: 100;
    }

    nav a {
      color: white;
      text-decoration: none;
      margin-left: var(--spacing-md);
      font-weight: 500;
    }

    /* Component: Hero Section */
    .hero {
      text-align: center;
      padding: var(--spacing-xl) var(--spacing-md);
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
    }

    .hero h1 {
      font-size: 48px;
      font-weight: 700;
      margin-bottom: var(--spacing-md);
    }

    .hero button {
      padding: var(--spacing-sm) var(--spacing-lg);
      font-size: 18px;
      background: var(--color-accent);
      color: white;
      border: none;
      border-radius: var(--border-radius);
      cursor: pointer;
      font-weight: 600;
    }

    /* Component: Feature Grid */
    .features {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: var(--spacing-lg);
      padding: var(--spacing-xl) var(--spacing-md);
      max-width: 1200px;
      margin: 0 auto;
    }

    .feature-card {
      padding: var(--spacing-lg);
      border: 1px solid #e0e0e0;
      border-radius: var(--border-radius);
      text-align: center;
    }

    .feature-card h3 {
      margin-bottom: var(--spacing-sm);
      color: var(--color-primary);
    }

    /* Responsive Breakpoints */
    @media (max-width: 768px) {
      .hero h1 {
        font-size: 32px;
      }

      nav {
        flex-direction: column;
        gap: var(--spacing-sm);
      }

      .features {
        grid-template-columns: 1fr;
      }
    }
  </style>
</head>
<body>
  <nav>
    <div class="logo">MyApp</div>
    <div>
      <a href="#home">Home</a>
      <a href="#features">Features</a>
      <a href="#pricing">Pricing</a>
      <a href="#contact">Contact</a>
    </div>
  </nav>

  <section class="hero">
    <h1>Welcome to MyApp</h1>
    <p>The best solution for your workflow</p>
    <button>Get Started</button>
  </section>

  <section class="features">
    <div class="feature-card">
      <h3>Fast</h3>
      <p>Lightning-quick performance</p>
    </div>
    <div class="feature-card">
      <h3>Secure</h3>
      <p>Enterprise-grade security</p>
    </div>
    <div class="feature-card">
      <h3>Simple</h3>
      <p>Intuitive user interface</p>
    </div>
  </section>
</body>
</html>
```

**Capturing Screenshots**:

Option A ??Manual (open in browser, use built-in screenshot):
1. Save HTML to file
2. Open in browser
3. Use browser dev tools ??Device toolbar ??Select viewport (1024px, 768px, 375px)
4. Take screenshot (browser built-in or OS screenshot tool)

Option B ??Automated (if tools available):
```bash
# Using Playwright (if installed)
# Create a capture script or use shell commands to automate
```

**Common Pitfall**: Do NOT use placeholder text like "Lorem ipsum" ??use realistic content that represents actual data.

---

### Tabler Icons 使用??

**Purpose**: Provide consistent, semantic iconography using the Tabler Icons library verified in production.

**CDN 引入**:
```html
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/2.47.0/iconfont/tabler-icons.min.css">
```

**HTML 使用模?**:
```html
<i class="ti ti-{icon-name}"></i>
```

---

#### 常用 Icons (?於官網實?使用)

**?? / ?能?* (24-28px, 主???:
- `ti-building-hospital` ??AI中? / ???? / ?院??
- `ti-chart-dots` ?????? / 專???展示
- `ti-trophy` ???? / 競賽?就 / 認?
- `ti-shield-check` ??安全 / 治? / ??
- `ti-bell` ???知 / ?????- `ti-send` ???交 / ???? / ??
**?用亮??* (32px, 主???:
- `ti-scan` ???腦視覺 / ??影?AI
- `ti-stethoscope` ????決?輔助 / ??診斷
- `ti-devices` ??跨??/ 行?????- `ti-database` ?????/ 資?治?

**導航 / 互??* (18-20px, ????主???:
- `ti-chevron-left` / `ti-chevron-right` ??輪播箭頭 / 導航??
- `ti-chevron-down` ??展?/???示 (with rotation animation)
- `ti-point-filled` ??裝飾?/ ?表標? (10px)
- `ti-sparkles` ???????/ 亮?標?

**主????* (20px, 帶?轉???:
- `ti-sun` ??亮模式??- `ti-moon` ???模式??
**??常用**:
- `ti-certificate` ??認? / 證書
- `ti-target` ???? / 定?
- `ti-bulb` ???? / ??
- `ti-trending-up` ???長 / 趨勢

---

#### Icon ??模?

**???? Icon** (24px):
```css
.service-card i {
  font-size: 24px;
  color: var(--color-signal);
  display: block;
  margin-bottom: 12px;
}
```

**?用亮? Icon** (32px):
```css
.app-highlight i {
  font-size: 32px;
  color: var(--color-signal);
  margin-bottom: 16px;
}
```

**??類? Icon** (28px):
```css
.result-type i {
  font-size: 28px;
  color: var(--color-signal);
  flex-shrink: 0;
  margin-right: 12px;
}
```

**輪播?制 Icon** (18-20px):
```css
.carousel-button i {
  font-size: 20px;
  color: var(--text-primary);
  transition: transform 0.3s ease;
}

.carousel-button:hover i {
  transform: scale(1.1);
}
```

**展?/?? Icon** (18px, 帶?轉???:
```css
.expand-trigger i {
  font-size: 18px;
  color: var(--text-secondary);
  transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

/* Expanded state */
.expanded .expand-trigger i,
details[open] .expand-trigger i {
  transform: rotate(180deg);
}
```

**主??? Icon** (20px, 帶淡?淡????):
```css
.theme-toggle i {
  font-size: 20px;
  transition: opacity 0.3s ease, transform 0.3s ease;
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
}

/* Light mode: show sun, hide moon */
html[data-theme='light'] .ti-sun {
  opacity: 1;
  transform: translate(-50%, -50%) rotate(0deg);
}

html[data-theme='light'] .ti-moon {
  opacity: 0;
  transform: translate(-50%, -50%) rotate(90deg);
}

/* Dark mode: hide sun, show moon */
html[data-theme='dark'] .ti-sun {
  opacity: 0;
  transform: translate(-50%, -50%) rotate(-90deg);
}

html[data-theme='dark'] .ti-moon {
  opacity: 1;
  transform: translate(-50%, -50%) rotate(0deg);
}
```

**裝飾?Icon** (10px):
```css
.eyebrow i {
  font-size: 10px;
  color: var(--color-signal);
  margin-right: 4px;
  vertical-align: middle;
}
```

---

#### Icon 使用??

1. **語??選??* ??Icon 必??內容??相??(不使?無??icon 作為裝飾)
2. **大?一??* ???? icon 使用統?尺寸 (???? 24px, ?用亮? 32px)
3. **?彩跟隨變數** ??使用 CSS 變數設?顏色，支?主題???4. **互???** ??????icon 添? hover ???(scale, color change)
5. **?訪??* ??Icon-only ??必?添? `aria-label` 屬?6. **?畫流暢** ??使用 `cubic-bezier(0.4, 0, 0.2, 1)` 緩??數

---

#### 完整範?：帶 Icon ???卡??
```html
<div class="service-card">
  <i class="ti ti-building-hospital"></i>
  <h3>AI中?介紹</h3>
  <p>了解?們?????術?使命</p>
  <a href="/about" class="card-link">了解?? <i class="ti ti-chevron-right"></i></a>
</div>

<style>
.service-card {
  padding: 24px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface);
  transition: all 0.3s ease;
}

.service-card:hover {
  border-color: var(--signal);
  transform: translateY(-2px);
  box-shadow: 0 8px 20px rgba(25, 75, 254, 0.12);
}

.service-card > i {
  font-size: 24px;
  color: var(--signal);
  display: block;
  margin-bottom: 12px;
}

.service-card h3 {
  font-size: 18px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 8px;
}

.service-card p {
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.5;
  margin-bottom: 16px;
}

.card-link {
  font-size: 14px;
  font-weight: 500;
  color: var(--signal);
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.card-link i {
  font-size: 16px;
  transition: transform 0.3s ease;
}

.card-link:hover i {
  transform: translateX(4px);
}
</style>
```

---

### Phase 3: Flow Documentation (Mermaid Diagrams)

**Purpose**: Document user journeys, interaction patterns, and state transitions.

**When to use**:
- Multi-step user flows (onboarding, checkout, etc.)
- Complex navigation paths
- State management visualization
- Component hierarchy documentation

**Tools**:
- Mermaid syntax in Markdown files
- No external rendering needed (GitHub/VS Code render natively)

**Output**: `flows/flow-{name}.md`

**Mermaid Flowchart Pattern**:
````markdown
# {Flow Name}

```mermaid
flowchart TD
    Start([User entry point]) --> Decision{Condition?}
    Decision -->|Yes| ActionA[Action or Screen A]
    Decision -->|No| ActionB[Action or Screen B]
    ActionA --> End([Outcome])
    ActionB --> End
```

## Annotations
- **{Step name}**: Detailed explanation of what happens here
- **{Decision point}**: Criteria for branching
````

**Mermaid State Diagram Pattern**:
````markdown
# Component State Machine

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Loading: User clicks button
    Loading --> Success: Data received
    Loading --> Error: Request failed
    Success --> Idle: Reset
    Error --> Idle: Retry
    Success --> [*]
    Error --> [*]
```

## States
- **Idle**: Default state, button enabled
- **Loading**: Spinner visible, button disabled
- **Success**: Green checkmark, data displayed
- **Error**: Red message, retry button shown
````

**Mermaid User Journey Pattern**:
````markdown
# User Onboarding Journey

```mermaid
journey
    title New User Onboarding
    section Sign Up
      Visit homepage: 5: User
      Fill form: 3: User
      Submit: 4: User
    section Verification
      Check email: 3: User
      Click link: 5: User
    section Setup
      Complete profile: 4: User
      Add preferences: 5: User
    section Active
      First action: 5: User
```

## Journey Notes
- Numbers represent satisfaction level (1=frustrated, 5=delighted)
- "Check email" often has friction (users miss the email)
- "Add preferences" is optional but improves experience
````

**Common Pitfall**: Don't create overly complex diagrams ??split into multiple files if needed. Each flow should fit on one screen.

---

## Design Notes Template

Every design deliverable MUST include `design-notes.md`:

```markdown
# Design Notes: {Feature Name}

**Date**: {YYYY-MM-DD}  
**Spec Reference**: `.kiro/specs/{slug}/spec.md`

## Design Decisions

### Visual Direction
- **Chosen concept**: {Concept v1/v2/v3 or description}
- **Rationale**: {Why this direction best meets requirements}

### Color Palette
| Color | Hex | Usage |
|-------|-----|-------|
| Primary | #0066CC | CTAs, links, primary actions |
| Secondary | #333333 | Body text, headings |
| Accent | #00CC66 | Success states, highlights |
| Background | #FFFFFF | Main canvas |
| Border | #E0E0E0 | Dividers, card outlines |

**Accessibility**: All color combinations meet WCAG AA contrast requirements (4.5:1 for text, 3:1 for UI components).

### Typography
- **Font Family**: {Primary font}, fallback to system fonts
- **Heading Scale**: H1 (48px/700), H2 (32px/700), H3 (24px/600)
- **Body Text**: 16px, 400 weight, 1.6 line-height
- **Small Text**: 14px (captions, labels)

### Layout System
- **Grid**: {12-column / flexbox / CSS Grid}
- **Spacing Scale**: 8px base unit (8, 16, 24, 32, 48, 64)
- **Max Width**: {1200px content container}
- **Breakpoints**:
  - Desktop: 1024px+
  - Tablet: 768px-1023px
  - Mobile: <768px

### Component Patterns
List each major component with specs:
- **Navigation Bar**: Sticky, 64px height, {color} background
- **Hero Section**: Full-width, {height}, {background treatment}
- **CTA Button**: {dimensions}, {border-radius}, {hover state}

## Responsive Strategy
Describe how layout adapts across breakpoints:
- Desktop: 3-column grid for features
- Tablet: 2-column grid, navigation collapses
- Mobile: 1-column stack, larger touch targets (44px min)

## Accessibility Checklist
- [x] Color contrast ??4.5:1 for text
- [x] Interactive elements ??44x44px
- [x] Semantic HTML (headings, landmarks)
- [x] Keyboard navigation (visible focus states)
- [x] ARIA labels for icon-only buttons
- [ ] Screen reader testing (note if not yet done)

## Implementation Notes
Specific guidance for coder:
- Use CSS Grid for {layout}, not flexbox (better browser support)
- Lazy-load hero background image to improve LCP
- Add `loading="lazy"` to all images below fold
- Implement smooth scroll for anchor navigation
- Test hover states on Safari (webkit-specific prefixes may be needed)

## Files Generated
- `concepts/concept-v1.png` ??Initial visual exploration
- `mockups/mockup-homepage-desktop.png` ??Desktop viewport (1024px)
- `mockups/mockup-homepage-mobile.png` ??Mobile viewport (375px)
- `mockups/prototype-homepage.html` ??Interactive HTML prototype
- `flows/flow-user-onboarding.md` ??User journey diagram
```

---

## Common Pitfalls

### Pitfall 1: Skipping Concept Phase for Complex Designs
**Problem**: Jumping straight to HTML/CSS without exploring visual direction leads to rework.

**Solution**: Use AI image generation for 2-3 concept variants when design direction is uncertain. Get approval before building HTML prototype.

---

### Pitfall 2: Using Placeholder Content
**Problem**: "Lorem ipsum" text doesn't reveal real layout issues (text overflow, wrapping, varying lengths).

**Solution**: Always use realistic content:
- Real product names, not "Product A"
- Actual length headlines, not "Title Here"
- Representative data volumes (20 items, not 3)

---

### Pitfall 3: Ignoring Accessibility
**Problem**: Designs look good but fail WCAG compliance (low contrast, small touch targets).

**Detection**: Use browser dev tools ??Lighthouse ??Accessibility audit.

**Prevention**: 
- Check color contrast ratios during design (use contrast checker tools)
- Ensure interactive elements ??44x44px
- Use semantic HTML (not `<div>` for everything)

---

### Pitfall 4: Overcomplicating Mermaid Diagrams
**Problem**: Cramming entire app flow into one diagram ??unreadable.

**Solution**: Split into multiple focused diagrams:
- `flow-user-registration.md` (one flow)
- `flow-checkout.md` (separate flow)
- `state-form-validation.md` (component-level state)

---

### Pitfall 5: Not Documenting Design Decisions
**Problem**: Coder asks "why this color?" ??designer unavailable ??guesswork.

**Solution**: Always create `design-notes.md` with rationale for every decision. If spec.md says "blue theme," explain *which* blue and *why*.

---

### Pitfall 6: Icon Size Inconsistency
**Problem**: Using different icon sizes for the same component type across pages (e.g., service cards use 24px on one page, 28px on another).

**Detection**: Compare rendered mockups side-by-side ??icon visual weight feels inconsistent.

**Solution**: Document icon size conventions in `design-notes.md`:
- Service cards: 24px
- Application highlights: 32px
- Navigation/interactive: 18-20px
- Decorative: 10-12px

---

### Pitfall 7: Icon Colors Not Using CSS Variables
**Problem**: Hard-coding icon colors (e.g., `color: #194BFE`) breaks dark mode and makes global theme changes difficult.

**Detection**: Dark mode toggle reveals icons that don't adapt to theme.

**Solution**: Always use CSS variables for icon colors:
```css
/* WRONG */
.service-icon i { color: #194BFE; }

/* RIGHT */
.service-icon i { color: var(--color-signal); }
```

---

### Pitfall 8: Using Outdated Icon Library Version
**Problem**: Using an old Tabler Icons CDN version (e.g., 1.x) when newer versions have bug fixes and additional icons.

**Detection**: Specific icons don't render or have visual glitches.

**Solution**: Pin to verified stable version in CDN link:
```html
<!-- WRONG: using unpinned 'latest' -->
<link href="https://cdn.jsdelivr.net/npm/@tabler/icons-webfont@latest/tabler-icons.min.css">

<!-- RIGHT: pinned verified version -->
<link href="https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/2.47.0/iconfont/tabler-icons.min.css">
```

Check release date: version should be ?? days old (see `.kiro/steering/dependency-versions.md`).

---

## Verification Commands

Before marking design task complete:

```bash
# Check all required files exist
ls examples/designs/{category}/{date}/mockups/*.png | wc -l  # Should be ??2 (desktop + mobile)
test -f examples/designs/{category}/{date}/design-notes.md   # Must exist
grep -c "Accessibility Checklist" examples/designs/{category}/{date}/design-notes.md  # Should be 1

# Verify HTML prototype is valid
# (Manual check: open in browser, test responsive behavior)
```

---

## Integration with Workflow

### In `tasks.md`

Architect includes a design task in **Group 1** (before implementation):

```markdown
## Group 1: Research and Design

- [ ] Generate UI mockups for homepage | `examples/designs/homepage/2026-08-12/`
  - **Accept**: designs/ folder contains desktop and mobile mockups, design-notes.md, and user flow diagram
  - **Verify**: `ls examples/designs/homepage/2026-08-12/mockups/*.png | wc -l` returns ??2
  - **Constraints**: 
    - Use brand colors from spec.md (#0066CC primary, #333333 text)
    - Ensure WCAG AA contrast ratios (4.5:1 minimum)
    - Responsive breakpoints: 1024px (desktop), 375px (mobile)
    - No placeholder text ??use realistic content
```

### Coder References Designs

In implementation tasks:

```markdown
## Group 2: Implementation

- [ ] Implement homepage UI | `src/pages/HomePage.tsx`
  - **Accept**: Homepage matches examples/designs/{category}/{date}/mockups/mockup-homepage-desktop.png layout and styling
  - **Verify**: `npm run build` succeeds, visual regression test passes
  - **Reference**: 
    - Desktop mockup: examples/designs/{category}/{date}/mockups/mockup-homepage-desktop.png
    - Mobile mockup: examples/designs/{category}/{date}/mockups/mockup-homepage-mobile.png
    - Design notes: designs/design-notes.md
  - **Constraints**: Implement responsive behavior per design-notes.md breakpoints
```

### Reviewer Checks Against Designs

In `review.md`:

```markdown
### UI Implementation
- [ ] Desktop layout matches examples/designs/{category}/{date}/mockups/mockup-homepage-desktop.png
- [ ] Mobile layout matches examples/designs/{category}/{date}/mockups/mockup-homepage-mobile.png
- [ ] Colors, typography, spacing match design-notes.md specifications
- [ ] Accessibility checklist items from design-notes.md are implemented
```

---

## References

- **HTML/CSS Best Practices**: MDN Web Docs
- **Mermaid Syntax**: https://mermaid.js.org/
- **WCAG Contrast Checker**: https://webaim.org/resources/contrastchecker/
- **Responsive Design Patterns**: https://developers.google.com/web/fundamentals/design-and-ux/responsive

**Date verified**: 2026-08-13
