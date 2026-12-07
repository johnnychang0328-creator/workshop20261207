---
name: coder-pre-review
description: Pre-review checklist for code quality assurance before submitting to reviewer. Includes 10 high-frequency issue checks derived from review cycle analysis (2026-08-20). Use this skill to catch common errors before review, reduce review cycles, and ensure consistency with project standards.
---

# Coder Pre-Review Checklist

## Automated Checks (Phase 3+)

**Added**: 2026-09-11 (Phase 3 Linter Integration)

Before marking tasks `[x]` complete, run all automated linters to catch 80% of style/format issues before review:

```bash
npm run lint           # ESLint (TypeScript + HTML)
npm run lint:styles    # Stylelint (SCSS)
npm run format:check   # Prettier (格式化檢查)
```

### Workflow

1. **After completing implementation**:
   ```bash
   npm run lint 2>&1 | tee lint-output.txt
   npm run lint:styles 2>&1 | tee lint-styles-output.txt
   ```

2. **If linters fail**:
   ```bash
   # Auto-fix what can be fixed
   npm run lint:fix
   npm run format
   
   # Re-run to confirm
   npm run lint
   npm run lint:styles
   ```

3. **If still failing**:
   - Read error messages carefully
   - Fix manually (usually missing CSS variables or type annotations)
   - Document any intentional rule violations with inline comments

4. **Only after all linters pass**:
   - Proceed to manual checklist below
   - Mark task `[x]` in tasks.md

### Why Automated Checks Matter

- **Reviewer efficiency**: Reviewer focuses on logic, not formatting
- **Consistency**: Uniform code style across the project
- **Faster cycles**: Catches 80% of style issues before human review
- **CSS variable enforcement**: Prevents hardcoded colors (awards-page type issues)

**Critical**: Do NOT bypass linter errors without reviewer approval. If you believe a rule is too strict, document the case in review.md and request rule adjustment.

---

## When to Use

**Mandatory**: Before marking ANY task as `[x]` complete in `tasks.md` and before delegating to reviewer agent. This checklist reduces review cycles by catching preventable errors early.

**Use this skill when**:
- Completing implementation tasks in a spec
- Modifying existing code (refactors, bug fixes)
- Creating new components, services, or utilities
- Finishing any group before proceeding to review gate

---

## Pre-Review Checklist (Top 10 Items)

### 1. ✅ HTML Structure Validation

**Problem**: Mismatched or extra closing tags cause rendering issues and Angular compilation failures.

**Detection Method**:
```bash
# Run Angular build to catch syntax errors early
npm run build

# Manual check: Open browser console for parsing errors
# Check for "Extra closing tag" or "Unexpected token" messages
```

**Best Practice**:
- Use IDE's HTML tag pairing feature (VS Code: Ctrl+Shift+B toggles brace matching)
- Count opening and closing tags manually before submitting
- Test in dev server and check browser console for warnings

**Verification Command**:
```bash
# Must complete without errors
npm run build 2>&1 | grep -i "error\|unexpected" || echo "✓ HTML valid"
```

**Quick Fix Checklist**:
- [ ] All `<div>`, `<section>`, `<details>` have matching closing tags
- [ ] No extra `</div>` tags (common from copy-paste)
- [ ] Template tags balanced (`<template>` with `</template>`)
- [ ] Conditional blocks properly nested (`<details>`, `@if`, `*ngIf`)

---

### 2. ✅ CSS Variables Consistency

**Problem**: Mixing hardcoded colors and CSS variables breaks dark mode support and makes theme changes fragile.

**Detection Method**:
```bash
# Search for hardcoded color values in SCSS/CSS files
grep -r "color:\s*#[0-9A-Fa-f]\|background:\s*#[0-9A-Fa-f]\|border:\s*#[0-9A-Fa-f]" src/ --include="*.scss" --include="*.css"

# Should return only documented exceptions (e.g., gradient colors, brand colors)
```

**Best Practice**:
- Use `var(--signal)`, `var(--text-primary)`, `var(--border)` etc. for all colors
- Check `src/styles.scss` for available CSS variables before styling
- Document any hardcoded color with inline comment explaining why

**Verification Command**:
```bash
# Count hardcoded colors (should be 0 or very few with documented reasons)
HARDCODED=$(grep -r "color:\s*#\|background:\s*#\|border:\s*#" src/ --include="*.scss" | wc -l)
if [ "$HARDCODED" -gt 5 ]; then
  echo "⚠️  Found $HARDCODED hardcoded colors — review for CSS variable conversion"
else
  echo "✓ CSS variables mostly used"
fi
```

**Quick Fix Checklist**:
- [ ] All text colors use `var(--text-primary)` or `var(--text-secondary)`
- [ ] All signal/accent colors use `var(--signal)` or `var(--color-accent)`
- [ ] Border colors use `var(--border)` or `var(--border-strong)`
- [ ] Background colors use `var(--bg)` or `var(--surface)`

---

### 3. ✅ Data-Template Separation (No Hardcoded UI Text)

**Problem**: Duplicating display logic between Markdown data and HTML template violates Single Source of Truth (SSOT) principle.

**Detection Method**:
```bash
# Search for repeated text patterns between .md files and .html templates
# Example: If "· 成果案例" appears in both markdown AND html template, it's duplication

grep -r "· 成果案例\|成果展示\|DEMO 展示" src/assets/data/ --include="*.md"
grep -r "· 成果案例\|成果展示\|DEMO 展示" src/app/pages/ --include="*.html"
# If matches appear in both, investigate if this is intentional duplication
```

**Best Practice**:
- Store all descriptive text in Markdown frontmatter or data layer
- Template is responsible ONLY for rendering, not adding text
- Example: `department: "開發組 · 成果案例"` in .md, template displays: `{{ caseData.department }}`

**Verification Command**:
```bash
# Manual verification (no automated command for logic coupling)
# 1. Pick a hardcoded string in template (e.g., "· 成果案例")
# 2. Search in markdown: grep -r "成果案例" src/assets/data/
# 3. If found in markdown frontmatter AND template, it's likely duplication
# 4. If only in template, it's intentional UI formatting (acceptable)
```

**Quick Fix Checklist**:
- [ ] Template displays `{{ data.property }}` without appending extra text
- [ ] Extra text (badges, labels, dividers) are part of the data property or conditional rendering
- [ ] No string concatenation like `{{ property }} · ${constant}` (move to data layer)
- [ ] Component methods don't synthesize display text (that's data transformation, belongs in service)

---

### 4. ✅ Image Path & Format Consistency

**Problem**: Hardcoding image format (`.jpg` vs `.png`) with incomplete conditional logic causes 404 errors.

**Detection Method**:
```bash
# Check if captions and images arrays have matching lengths
grep -A 50 "captions:\|images:" src/assets/data/cases/*.md | grep -c "captions:\|images:"

# Verify image files exist with correct extensions
ls src/assets/images/dept-development/ | wc -l  # Expected count
grep -o "dept-development-[0-9]\+" src/assets/data/cases/*.md | sort -u | wc -l  # Used count
```

**Best Practice**:
- Use consistent image format across a case (all `.jpg` or all `.png`)
- Document image format mapping in a table (Example: images 0-6 are `.jpg`, 7-10 are `.png`)
- Use explicit conditionals for format detection, not guesswork

**Verification Command**:
```bash
# List all images that should exist for a case
# Then verify they exist:
for i in {0..10}; do
  file="src/assets/images/dept-development/dept-development-$i.jpg"
  [ -f "$file" ] && echo "✓ $file" || echo "✗ MISSING: $file"
done
```

**Quick Fix Checklist**:
- [ ] All referenced images have matching files on disk
- [ ] Image format conditions are explicit: `slide === 7 ? '.png' : '.jpg'` (not ranges)
- [ ] captions array length === images array length
- [ ] No `undefined` or `null` in image references

---

### 5. ✅ Design Elements Completeness

**Problem**: Spec requires multiple UI sections (Hero, About, Timeline, Team), but implementation misses some, causing review failure.

**Detection Method**:
```bash
# Verify all required elements exist in template
# Count occurrences of major sections
grep -c "<section\|<header\|<footer\|class=\"hero\"\|class=\"timeline\"\|class=\"team" src/app/pages/*/\*.html

# Compare with spec requirements (manually)
```

**Best Practice**:
- In `tasks.md`, create separate sub-tasks for each major UI element
- Example: "Implement hero section", "Implement timeline", "Implement team cards"
- In `review.md` checklist, explicitly mark each required element as verified

**Verification Command**:
```bash
# Manual: Open rendered page in browser, verify by visual inspection:
# ✓ Hero section visible with title, subtitle, CTA
# ✓ About section with description text
# ✓ Timeline with milestone markers
# ✓ Team cards with member info
# ✓ Footer with contact info

# Or automated (basic):
grep -c "hero\|about\|timeline\|team\|footer" src/app/pages/*/\*.html
# Should have at least 1 of each major section
```

**Quick Fix Checklist**:
- [ ] Hero section present (or explicitly marked as optional in spec)
- [ ] About/introduction section included
- [ ] Timeline or milestone visualization visible
- [ ] Team or contributors section displayed
- [ ] All sections mentioned in spec.md Design section are implemented

---

### 6. ✅ Component Style Encapsulation

**Problem**: `ViewEncapsulation.None` leaks component styles to global scope, causing CSS conflicts.

**Detection Method**:
```bash
# Search for explicit style encapsulation settings
grep -r "ViewEncapsulation.None\|encapsulation:" src/app/ --include="*.ts"

# These should rarely appear (only when intentional)
```

**Best Practice**:
- Default to `ViewEncapsulation.Emulated` (Angular default)
- Only use `ViewEncapsulation.None` with explicit documentation of why
- Use `:host` selector to style the component container itself

**Verification Command**:
```bash
# Check component decorators for encapsulation settings
grep -B 5 "ViewEncapsulation.None" src/app/**/*.component.ts && echo "⚠️  Check if None is intentional" || echo "✓ No style leakage"
```

**Quick Fix Checklist**:
- [ ] Component decorator doesn't explicitly set `encapsulation: ViewEncapsulation.None`
- [ ] Styles use standard Angular encapsulation (default Emulated)
- [ ] If styles intentionally global, use `styles.scss` instead of component CSS
- [ ] Test that component styles don't affect other pages

---

### 7. ✅ Angular 18+ Control Flow Syntax

**Problem**: Using old `*ngIf` / `*ngFor` syntax instead of Angular 18's `@if` / `@for` control flow.

**Detection Method**:
```bash
# Search for deprecated structural directives
grep -r "\*ngIf\|\*ngFor\|\*ngSwitch" src/app/pages/ --include="*.html"

# Should return minimal or 0 results for new Angular 18 code
```

**Best Practice**:
- Use `@if (condition) { ... }` instead of `*ngIf`
- Use `@for (item of items; track item.id) { ... }` instead of `*ngFor`
- Use `@switch (value) { @case ... }` instead of `*ngSwitch`

**Verification Command**:
```bash
# Count old vs new syntax
OLD=$(grep -r "\*ngIf" src/app/pages/ --include="*.html" | wc -l)
NEW=$(grep -r "@if\|@for" src/app/pages/ --include="*.html" | wc -l)
echo "Old syntax (*ngIf/*ngFor): $OLD lines"
echo "New syntax (@if/@for): $NEW lines"
# NEW should be ≥ OLD for Angular 18 code
```

**Quick Fix Checklist**:
- [ ] No `*ngIf` (use `@if` instead)
- [ ] No `*ngFor` (use `@for` instead)
- [ ] No `*ngSwitch` (use `@switch` instead)
- [ ] All control flow uses new syntax in Angular 18+ projects

---

### 8. ✅ XSS Security & `DomSanitizer` Usage

**Problem**: Using `bypassSecurityTrustHtml()` without documenting why, or missing sanitization of user input.

**Detection Method**:
```bash
# Search for security bypass without comments
grep -r "bypassSecurityTrust\|innerHTML\|\[innerHTML\]" src/app/ --include="*.ts" --include="*.html" -B 1 -A 1

# Check if there are inline comments explaining why bypass is safe
```

**Best Practice**:
- Default: sanitize HTML with `DomSanitizer.sanitize()`
- Only bypass if content is hardcoded from config (like SVG avatars)
- Always document with comments WHY bypass is safe

**Verification Command**:
```bash
# Find bypassSecurityTrustHtml usage and check for comments
grep -r "bypassSecurityTrustHtml" src/app/ --include="*.ts" -B 3
# Should see comments like "// Content is hardcoded from config, not user input"
```

**Quick Fix Checklist**:
- [ ] No `[innerHTML]` without `DomSanitizer.sanitize()` or explicit bypass
- [ ] All `bypassSecurityTrustHtml()` calls have preceding comment explaining why
- [ ] No user input passed to `innerHTML` or `bypassSecurityTrust*()` functions
- [ ] SVG content comes from hardcoded config, never from user input

---

### 9. ✅ Test Coverage (≥80% for New Code)

**Problem**: New components/services lack unit tests, causing unpredictable behavior and review failures.

**Detection Method**:
```bash
# Check test file exists for each new component
# List new components/services
git diff --name-only HEAD^ | grep "\.component\.ts\|\.service\.ts" | head -5

# Check if corresponding .spec.ts exists
for file in $(git diff --name-only HEAD^ | grep "\.component\.ts"); do
  spec_file="${file%.component.ts}.component.spec.ts"
  [ -f "$spec_file" ] && echo "✓ Tests exist for $file" || echo "✗ Missing: $spec_file"
done
```

**Best Practice**:
- Write test skeletons before implementation (red phase)
- Implement code to make tests pass (green phase)
- Aim for 80%+ line coverage on critical paths

**Verification Command**:
```bash
# Run test coverage report
npm run test -- --code-coverage 2>&1 | grep "Statements\|Lines\|Functions"
# Should show ≥80% for new components/services
```

**Quick Fix Checklist**:
- [ ] All new `.component.ts` have corresponding `.spec.ts`
- [ ] All new `.service.ts` have corresponding `.spec.ts`
- [ ] Tests verify critical business logic, not just imports
- [ ] Coverage ≥80% for new code (check `coverage/` report)

---

### 10. ✅ Responsive Design Breakpoints Consistency

**Problem**: Mixing different breakpoints (900px, 768px, 1024px) across components causes inconsistent UX on tablets/phones.

**Detection Method**:
```bash
# List all media query breakpoints used in SCSS
grep -r "@media.*max-width\|@media.*min-width" src/app/ --include="*.scss" | sed 's/.*\([0-9]\+px\).*/\1/' | sort | uniq -c

# Should see consistent breakpoints (ideally 3: 1024px, 768px, 375px)
```

**Best Practice**:
- Use global breakpoints: Desktop ≥1024px, Tablet 768-1023px, Mobile <768px
- Define breakpoints as SCSS variables and import them
- Test all major breakpoints: 1024px, 768px, 375px

**Verification Command**:
```bash
# Check for breakpoint consistency
BREAKPOINTS=$(grep -r "@media" src/app/ --include="*.scss" | grep -o "[0-9]\+px" | sort | uniq)
echo "Breakpoints used: $BREAKPOINTS"
# Should be: 375px, 768px, 1024px (or similar canonical set)
```

**Quick Fix Checklist**:
- [ ] All media queries use same breakpoints (1024px, 768px)
- [ ] Breakpoints defined in one place (e.g., `src/styles.scss` or `breakpoints.scss`)
- [ ] Mobile-first approach: base styles for mobile, then `@media (min-width: 768px)` for tablet/desktop
- [ ] Test on actual breakpoints: 375px (mobile), 768px (tablet), 1024px (desktop)

---

## Full Pre-Review Workflow

Before marking a task complete:

```bash
# 1. Build check (catches HTML syntax, imports, compilation errors)
npm run build

# 2. Coverage report (for implementation tasks with tests)
npm run test -- --code-coverage

# 3. Manual review of this checklist (10 items above)
# [ ] HTML structure valid
# [ ] CSS variables used consistently
# [ ] Data-template separation maintained
# [ ] Image paths correct
# [ ] Design elements complete
# [ ] Style encapsulation proper
# [ ] Angular 18 syntax used
# [ ] XSS safety documented
# [ ] Tests written (if applicable)
# [ ] Responsive breakpoints consistent

# 4. Open browser and visually verify
# Test on: Desktop (1024px), Tablet (768px), Mobile (375px)

# 5. If all pass, mark [x] in tasks.md and proceed to review
```

---

## Common Pitfalls

### Pitfall: "Build passes, but reviewer finds issues"
**Problem**: Build only catches syntax, not logic errors or style inconsistencies.

**Solution**: Use this checklist BEFORE submitting to reviewer. It catches the 10 most common review failures.

---

### Pitfall: "Missed a breakpoint, looks good on desktop, broken on mobile"
**Problem**: Didn't test all viewports before submitting.

**Solution**: Always test 375px, 768px, and 1024px using browser dev tools.

---

### Pitfall: "XSS security review delay"
**Problem**: Security reviewer asks "why is this using bypassSecurityTrustHtml?"

**Solution**: Document in code comment BEFORE submission.

---

## References

- **Project**: AI Center Website (Angular 18 standalone components)
- **Review cycle analysis**: `.kiro/specs/2026-08-20-multiagent-optimization-phase1/analysis-findings.md`
- **Angular documentation**: https://angular.io/
- **WCAG accessibility**: https://www.w3.org/WAI/fundamentals/accessibility-intro/
- **CSS variables**: https://developer.mozilla.org/en-US/docs/Web/CSS/--*

**Date verified**: 2026-08-20  
**Version**: 1.0 (derived from review cycle analysis 2026-08-20)
