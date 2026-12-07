---
name: angular-development
description: Angular 18+ development patterns including standalone components, routing, migration from static HTML, and common pitfalls. Use when building Angular applications, migrating from HTML/CSS, or troubleshooting Angular-specific issues.
---

# Angular Development

## Setup/Installation

### Project Initialization (Non-Interactive)

Always use `npx` with all options specified — avoid interactive prompts:

```bash
# Create new Angular project (all flags provided)
npx --yes @angular/cli@latest new my-app \
  --routing=true \
  --style=scss \
  --ssr=false \
  --skip-git=false \
  --package-manager=npm

# Alternative: skip tests if not needed immediately
npx --yes @angular/cli@latest new my-app \
  --routing=true \
  --style=scss \
  --ssr=false \
  --skip-tests=true \
  --package-manager=npm
```

**Pitfall**: `ng new` without flags triggers interactive prompts — always use `npx --yes` with explicit options.

### Development Server

```bash
# Start dev server (default: http://localhost:4200)
npm start
# or
ng serve

# With custom port
ng serve --port 4300

# With host binding (for network access)
ng serve --host 0.0.0.0
```

### Angular CLI Commands

```bash
# Generate standalone component
ng generate component features/home --standalone

# Generate service
ng generate service core/services/data

# Generate guard
ng generate guard core/guards/auth

# Build for production
ng build --configuration production

# Run tests
ng test

# Run linter
ng lint
```

---

## Core Patterns

> The examples in this section and in Pitfalls 1–9 are generic. Names such as `HomeComponent`, `features/home/` and `app.component.ts` are illustrative and do not refer to files in ai-center-website. Pitfalls 10–15 and the Best Practices names are checked against the repo.

### Standalone Components (Angular 14+)

**Default pattern** — no NgModule required:

```typescript
// src/app/features/home/home.component.ts
import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './home.component.html',
  styleUrls: ['./home.component.scss']
})
export class HomeComponent {
  title = 'Welcome';
  items = ['Item 1', 'Item 2', 'Item 3'];

  onButtonClick(): void {
    console.log('Button clicked');
  }
}
```

**Template**:
```html
<!-- home.component.html -->
<div class="home-container">
  <h1>{{ title }}</h1>
  <ul>
    <li *ngFor="let item of items">{{ item }}</li>
  </ul>
  <button (click)="onButtonClick()">Click Me</button>
  <a routerLink="/about">Go to About</a>
</div>
```

### App Configuration (Standalone Bootstrap)

```typescript
// src/app/app.config.ts
import { ApplicationConfig, provideZoneChangeDetection } from '@angular/core';
import { provideRouter } from '@angular/router';
import { provideHttpClient } from '@angular/common/http';
import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideZoneChangeDetection({ eventCoalescing: true }),
    provideRouter(routes),
    provideHttpClient()
  ]
};
```

```typescript
// src/main.ts
import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { AppComponent } from './app/app.component';

bootstrapApplication(AppComponent, appConfig)
  .catch((err) => console.error(err));
```

### Routing Configuration

```typescript
// src/app/app.routes.ts
import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: '/home', pathMatch: 'full' },
  { 
    path: 'home', 
    loadComponent: () => import('./features/home/home.component').then(m => m.HomeComponent)
  },
  { 
    path: 'about', 
    loadComponent: () => import('./features/about/about.component').then(m => m.AboutComponent)
  },
  { path: '**', redirectTo: '/home' } // Fallback route
];
```

**App Component (Routing Outlet)**:
```typescript
// src/app/app.component.ts
import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet],
  template: '<router-outlet></router-outlet>'
})
export class AppComponent {}
```

### Component Structure (Best Practice)

```
src/app/
├── core/                    # Singleton services, guards, interceptors
│   ├── services/
│   │   └── api.service.ts
│   └── guards/
│       └── auth.guard.ts
├── features/                # Feature modules (standalone components)
│   ├── home/
│   │   ├── home.component.ts
│   │   ├── home.component.html
│   │   └── home.component.scss
│   └── about/
│       ├── about.component.ts
│       ├── about.component.html
│       └── about.component.scss
├── shared/                  # Reusable components, pipes, directives
│   ├── components/
│   │   └── header/
│   │       ├── header.component.ts
│   │       ├── header.component.html
│   │       └── header.component.scss
│   └── pipes/
│       └── custom.pipe.ts
├── app.component.ts
├── app.config.ts
└── app.routes.ts
```

### Data Binding Patterns

```typescript
// Component
export class ExampleComponent {
  // Property binding
  imageUrl = 'assets/logo.png';
  isDisabled = false;

  // Two-way binding (requires FormsModule)
  username = '';

  // Event binding
  handleClick(): void {
    console.log('Clicked');
  }

  // Input from parent
  @Input() title!: string;

  // Output to parent
  @Output() itemSelected = new EventEmitter<string>();

  selectItem(item: string): void {
    this.itemSelected.emit(item);
  }
}
```

```html
<!-- Template -->
<!-- Property binding -->
<img [src]="imageUrl" alt="Logo">
<button [disabled]="isDisabled">Submit</button>

<!-- Event binding -->
<button (click)="handleClick()">Click</button>

<!-- Two-way binding (requires FormsModule import) -->
<input [(ngModel)]="username" placeholder="Enter name">

<!-- Structural directives -->
<div *ngIf="isDisabled">Content hidden when disabled is false</div>
<ul>
  <li *ngFor="let item of items; let i = index">
    {{ i }}: {{ item }}
  </li>
</ul>
```

### Services (Dependency Injection)

```typescript
// src/app/core/services/data.service.ts
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root' // Singleton, available app-wide
})
export class DataService {
  private apiUrl = 'https://api.example.com';

  constructor(private http: HttpClient) {}

  getData(): Observable<any> {
    return this.http.get(`${this.apiUrl}/data`);
  }

  postData(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/data`, payload);
  }
}
```

**Using the service**:
```typescript
import { Component, OnInit } from '@angular/core';
import { DataService } from '../../core/services/data.service';

@Component({
  selector: 'app-example',
  standalone: true,
  templateUrl: './example.component.html'
})
export class ExampleComponent implements OnInit {
  data: any[] = [];

  constructor(private dataService: DataService) {}

  ngOnInit(): void {
    this.dataService.getData().subscribe({
      next: (response) => {
        this.data = response;
      },
      error: (err) => {
        console.error('Error fetching data:', err);
      }
    });
  }
}
```

---

## HTML to Angular Migration Patterns

### Migration Strategy

When migrating from static HTML (e.g., ai-center-website official site) to Angular:

#### Step 1: Component Breakdown

**Original HTML structure**:
```html
<!-- index.html -->
<header>
  <nav>...</nav>
</header>
<main>
  <section id="hero">...</section>
  <section id="services">...</section>
  <section id="team">...</section>
</main>
<footer>...</footer>
```

**Angular structure**:
```
src/app/
├── shared/components/
│   ├── header/
│   ├── footer/
│   └── navigation/
└── features/
    ├── home/
    │   ├── hero-section/
    │   ├── services-section/
    │   └── team-section/
    └── about/
```

#### Step 2: Extract CSS to Component Styles

**Before (global CSS)**:
```css
/* styles.css */
.hero {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  padding: 80px 20px;
}

.hero h1 {
  font-size: 48px;
  color: white;
}
```

**After (component-scoped SCSS)**:
```scss
// hero-section.component.scss
:host {
  display: block;
}

.hero {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  padding: 80px 20px;

  h1 {
    font-size: 48px;
    color: white;
  }
}
```

#### Step 3: Convert Static Content to Dynamic Data

**Before (static HTML)**:
```html
<div class="services">
  <div class="service-card">
    <h3>AI 研發</h3>
    <p>深度學習與機器學習</p>
  </div>
  <div class="service-card">
    <h3>數據分析</h3>
    <p>大數據處理與可視化</p>
  </div>
</div>
```

**After (Angular component)**:
```typescript
// services-section.component.ts
export class ServicesSectionComponent {
  services = [
    { title: 'AI 研發', description: '深度學習與機器學習' },
    { title: '數據分析', description: '大數據處理與可視化' }
  ];
}
```

```html
<!-- services-section.component.html -->
<div class="services">
  <div class="service-card" *ngFor="let service of services">
    <h3>{{ service.title }}</h3>
    <p>{{ service.description }}</p>
  </div>
</div>
```

#### Step 4: Replace Inline JavaScript with Component Logic

**Before (inline script)**:
```html
<button onclick="toggleTheme()">切換主題</button>
<script>
  function toggleTheme() {
    document.body.classList.toggle('dark-mode');
  }
</script>
```

**After (Angular component)**:
```typescript
// header.component.ts
export class HeaderComponent {
  isDarkMode = false;

  toggleTheme(): void {
    this.isDarkMode = !this.isDarkMode;
    document.body.classList.toggle('dark-mode', this.isDarkMode);
  }
}
```

```html
<!-- header.component.html -->
<button (click)="toggleTheme()">切換主題</button>
```

#### Step 5: Migrate Navigation to Angular Router

**Before (anchor links)**:
```html
<nav>
  <a href="#home">首頁</a>
  <a href="#about">關於我們</a>
  <a href="#contact">聯繫我們</a>
</nav>
```

**After (Angular routing)**:
```typescript
// app.routes.ts
export const routes: Routes = [
  { path: '', redirectTo: '/home', pathMatch: 'full' },
  { path: 'home', loadComponent: () => import('./features/home/home.component').then(m => m.HomeComponent) },
  { path: 'about', loadComponent: () => import('./features/about/about.component').then(m => m.AboutComponent) },
  { path: 'contact', loadComponent: () => import('./features/contact/contact.component').then(m => m.ContactComponent) }
];
```

```html
<!-- navigation.component.html -->
<nav>
  <a routerLink="/home" routerLinkActive="active">首頁</a>
  <a routerLink="/about" routerLinkActive="active">關於我們</a>
  <a routerLink="/contact" routerLinkActive="active">聯繫我們</a>
</nav>
```

```scss
// navigation.component.scss
a.active {
  color: var(--color-primary);
  font-weight: 600;
  border-bottom: 2px solid var(--color-primary);
}
```

#### Step 6: Move Assets to Angular Assets Folder

```
src/assets/
├── images/
│   ├── logo.png
│   └── hero-bg.jpg
├── icons/
│   └── favicon.ico
└── data/
    └── services.json
```

**Referencing assets**:
```html
<img src="assets/images/logo.png" alt="Logo">
```

```typescript
// Load JSON data
this.http.get<any>('assets/data/services.json').subscribe(data => {
  this.services = data;
});
```

---

## Common Pitfalls

### Pitfall 1: Forgetting to Import Required Modules in Standalone Components

**Problem**: Using directives like `*ngIf`, `*ngFor`, or `[(ngModel)]` without importing the necessary modules.

**Symptom**: Template errors like `Can't bind to 'ngIf' since it isn't a known property` or `Can't bind to 'ngModel'`.

**Detection**: Check browser console for template parsing errors during development.

**Solution**: Import `CommonModule` for structural directives, `FormsModule` for `ngModel`:

```typescript
import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

@Component({
  selector: 'app-example',
  standalone: true,
  imports: [CommonModule, FormsModule], // Must import here
  templateUrl: './example.component.html'
})
export class ExampleComponent {
  items = [1, 2, 3];
  username = '';
}
```

---

### Pitfall 2: Using `ng new` Without Flags (Interactive Prompts)

**Problem**: Running `ng new my-app` triggers interactive prompts (routing? stylesheet format? SSR?), blocking automation.

**Symptom**: CLI hangs waiting for user input in non-interactive environments (CI/CD, agent execution).

**Detection**: Script execution stalls with no output after `ng new`.

**Solution**: Always use `npx --yes @angular/cli@latest new` with all flags:

```bash
# WRONG — interactive prompts
ng new my-app

# RIGHT — all options specified
npx --yes @angular/cli@latest new my-app \
  --routing=true \
  --style=scss \
  --ssr=false \
  --skip-git=false \
  --package-manager=npm
```

See `.kiro/steering/non-interactive.md` for additional context.

---

### Pitfall 3: Not Unsubscribing from Observables

**Problem**: Subscribing to Observables in components without unsubscribing causes memory leaks.

**Symptom**: Application slows down over time, especially in single-page apps with frequent navigation.

**Detection**: Use Chrome DevTools Memory Profiler to detect growing heap size.

**Solution**: Use `async` pipe (preferred) or manually unsubscribe in `ngOnDestroy`:

```typescript
// PREFERRED: Use async pipe (auto-unsubscribes)
export class ExampleComponent {
  data$ = this.dataService.getData();
}
```

```html
<div *ngFor="let item of data$ | async">{{ item }}</div>
```

```typescript
// MANUAL: Unsubscribe in ngOnDestroy
import { Component, OnDestroy, OnInit } from '@angular/core';
import { Subscription } from 'rxjs';

export class ExampleComponent implements OnInit, OnDestroy {
  private subscription = new Subscription();

  ngOnInit(): void {
    this.subscription.add(
      this.dataService.getData().subscribe(data => {
        console.log(data);
      })
    );
  }

  ngOnDestroy(): void {
    this.subscription.unsubscribe();
  }
}
```

---

### Pitfall 4: Incorrect Route Path Matching

**Problem**: Using `path: ''` without `pathMatch: 'full'` causes unexpected route matching.

**Symptom**: Default route always matches, even when navigating to other routes.

**Detection**: Routes behave incorrectly — every navigation redirects to the default route.

**Solution**: Always use `pathMatch: 'full'` for empty path redirects:

```typescript
// WRONG — matches all routes
export const routes: Routes = [
  { path: '', redirectTo: '/home' },
  { path: 'home', component: HomeComponent }
];

// RIGHT — only matches exact empty path
export const routes: Routes = [
  { path: '', redirectTo: '/home', pathMatch: 'full' },
  { path: 'home', component: HomeComponent }
];
```

---

### Pitfall 5: Mixing Global CSS with Component Styles

**Problem**: Applying global styles in `styles.scss` that conflict with component-scoped styles.

**Symptom**: Component styles don't apply as expected, or styles leak across components.

**Detection**: Inspect element in browser DevTools — see conflicting styles from global and component stylesheets.

**Solution**: Use component-scoped styles for component-specific UI, global styles only for resets and design tokens:

```scss
// src/styles.scss (GLOBAL — design tokens only)
:root {
  --color-primary: #0066CC;
  --color-secondary: #333333;
  --font-family: 'Segoe UI', sans-serif;
}

* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}
```

```scss
// hero.component.scss (COMPONENT-SCOPED)
:host {
  display: block;
}

.hero {
  background: var(--color-primary); // Use global design token
  padding: 80px 20px;

  h1 {
    font-size: 48px; // Component-specific styling
    color: white;
  }
}
```

---

### Pitfall 6: Not Handling HTTP Errors

**Problem**: HTTP requests fail silently without error handling.

**Symptom**: User sees no feedback when API calls fail; application appears broken.

**Detection**: Check browser Network tab for failed requests with no console errors.

**Solution**: Always handle errors in `.subscribe()` or use RxJS operators:

```typescript
// WRONG — no error handling
this.dataService.getData().subscribe(data => {
  this.items = data;
});

// RIGHT — error handling in subscribe
this.dataService.getData().subscribe({
  next: (data) => {
    this.items = data;
  },
  error: (err) => {
    console.error('Failed to fetch data:', err);
    this.errorMessage = 'Unable to load data. Please try again.';
  }
});

// ALTERNATIVE — RxJS catchError operator
import { catchError, of } from 'rxjs';

this.dataService.getData()
  .pipe(
    catchError(err => {
      console.error('Error:', err);
      return of([]); // Return empty array as fallback
    })
  )
  .subscribe(data => {
    this.items = data;
  });
```

---

### Pitfall 7: Using `@Input()` Without Initialization

**Problem**: Using `@Input()` properties without initializing them, causing undefined errors before parent passes data.

**Symptom**: Template errors like `Cannot read property 'X' of undefined` on first render.

**Detection**: Console errors during component initialization.

**Solution**: Use the `!` non-null assertion operator or provide default values:

```typescript
// OPTION 1: Non-null assertion (strict mode)
export class ChildComponent {
  @Input() title!: string; // ! tells TS this will be set by parent
  @Input() items!: string[];
}

// OPTION 2: Default value
export class ChildComponent {
  @Input() title = 'Default Title';
  @Input() items: string[] = [];
}

// OPTION 3: Use optional chaining in template
```

```html
<!-- Template with optional chaining -->
<h1>{{ title }}</h1>
<div *ngIf="items?.length > 0">
  <ul>
    <li *ngFor="let item of items">{{ item }}</li>
  </ul>
</div>
```

---

### Pitfall 8: Forgetting `HttpClient` Provider

**Problem**: Using `HttpClient` in a service without providing it in app config.

**Symptom**: Runtime error `NullInjectorError: No provider for HttpClient!`

**Detection**: Application crashes on first HTTP call.

**Solution**: Add `provideHttpClient()` to `app.config.ts`:

```typescript
// app.config.ts
import { ApplicationConfig } from '@angular/core';
import { provideHttpClient } from '@angular/common/http';

export const appConfig: ApplicationConfig = {
  providers: [
    provideHttpClient() // Required for HttpClient
  ]
};
```

---

### Pitfall 9: Optional Array Property Without Safe Navigation

**Problem**: Using `.map()` on optional array properties without checking for undefined.

**Symptom**: Runtime error `Cannot read properties of undefined (reading 'map')`.

**Detection**: Console error during data transformation, especially in services processing optional fields.

**Solution**: Use optional chaining with fallback to empty array:

```typescript
// WRONG — assumes array exists
private normalizeCase(data: any): CaseData {
  return {
    ...data,
    images: data.images.map(img => `/path/${img}`)
  };
}

// RIGHT — handles optional array
private normalizeCase(data: any): CaseData {
  return {
    ...data,
    images: data.images?.map(img => `/path/${img}`) || []
  };
}
```

**When this occurs**:
- Processing data with optional array fields
- Mapping over arrays that may not exist in all data variants
- Service layer transforming API responses with optional collections

---

Pitfalls 10–15 come from the `2026-11-20-font-scale-slider` spec (Angular CLI 22.1.8, verified in Chrome 157 and Firefox 157). They cover a standalone font-size control built from a ring and a native range slider.

### Pitfall 10: Binding Order on `<input type="range">`

**Problem**: `[value]` is written before `[min]`, `[max]`, or `[step]`. Angular applies DOM property bindings in template order, so the browser clamps `value` against the default range (0–100, step 1) before the real bounds exist.

**Symptom**: The thumb sits at the far left after first render or page reload, although the signal holds the correct value. It looks correct after the user drags.

**Detection**: Unit tests in jsdom only check the signal and pass. Assert the element's `value`, `min`, `max`, and `step` after the first render, and measure the thumb's on-screen position in a real browser (see `playwright-visual-verification` pattern 7).

**Solution**: Put the bounds before `[value]`. Binding order matters more than `[attr.min]` versus `[min]`.

```html
<input type="range" [min]="sliderMin" [max]="sliderMax" [step]="sliderStep" [value]="scaleSignal()" (input)="onSlide($event)" />
```

---

### Pitfall 11: Vendor Pseudo-Elements in One Selector List

**Problem**: `.s::-webkit-slider-thumb, .s::-moz-range-thumb { … }` is one rule. A browser that does not recognise one selector in the list drops the whole rule. Chrome does not know `::-moz-range-thumb`, so the Chrome thumb rule disappears too.

**Symptom**: With `appearance: none`, the range thumb is invisible in Chrome.

**Detection**: Only a real-browser screenshot shows this. jsdom does not render pseudo-elements.

**Solution**: Write one rule per engine. A SCSS `@mixin` keeps the shared styles in one place. Set `box-sizing: border-box` on the Firefox thumb. Firefox draws `::-moz-range-thumb` as `content-box`, so a 16px thumb with a 2px border grows to 20px.

```scss
// Real styles in font-scale-button.component.scss (shortened)
@mixin slider-thumb {
  width: 16px;
  height: 16px;
  background: var(--blue);
  border: 2px solid var(--surface);
  border-radius: 50%;
  cursor: pointer;
}

.slider {
  appearance: none;
}

.slider::-webkit-slider-thumb {
  @include slider-thumb;
  appearance: none;
}

.slider::-moz-range-thumb {
  @include slider-thumb;
  box-sizing: border-box; // Firefox defaults to content-box, so the 2px border would add 4px
}
```

---

### Pitfall 12: Layout and Animation Changes Need Real-Browser Checks

**Problem**: jsdom has no layout engine, no vendor pseudo-elements, and no CSS transitions. Unit tests cannot see geometry or motion.

**Symptom**: 326 passing unit tests did not catch two defects in this spec: an invisible range thumb (Pitfall 11), and a dial that jumped to the left while its container width transitioned. A `display: flex` container defaults to `justify-content: flex-start`, so the dial stayed at the left edge as the container shrank.

**Detection**: Sample the element's bounding box every animation frame during the transition in a real browser (see `playwright-visual-verification` pattern 9).

**Solution**: When the container width animates with a fixed right edge, pin the content to the right.

```scss
.font-scale {
  display: flex;
  justify-content: flex-end; // Keep the button on the fixed right edge while width animates
  width: 48px;
  height: 48px;
  border-radius: 24px;
  transition: width 200ms ease-out;

  &.is-expanded {
    width: 260px;
  }
}
```

---

### Pitfall 13: Focus Ring Clipped by a Rounded `overflow: hidden` Container

**Problem**: An ancestor with `overflow: hidden` clips a descendant's `outline`. An element's own overflow does not clip its own outline. A square button's outline also shows clipped corners inside a rounded container.

**Symptom**: The focus ring disappears on the edges of the control, or the corners of the ring are cut off.

**Detection**: Tab to the control in a real browser and take a clip screenshot at `deviceScaleFactor` 4. Measure contrast from the pixels (median over several angles around the ring), not by eye.

**Solution**: Make the button round (`border-radius: 50%`) and draw the ring inside the element with a negative `outline-offset`. Pick a ring colour that does not match an adjacent state indicator. One colour cannot reach 3:1 against both a dark-blue arc and a white background. Put the ring in a neutral band, so that both neighbours are white and one colour reaches 3:1 against them.

```scss
.font-scale-btn {
  border-radius: 50%;          // Round outline, so corners are not clipped

  &:focus-visible {
    outline: 2px solid var(--ink); // Design token: the ring stays at 3:1 or higher against the white band
    outline-offset: -9px;          // Draw the ring inside the 48px button, in the white band between the discs
  }
}
```

---

### Pitfall 14: Focus Ring Missing After Escape

**Problem**: After a mouse interaction, a programmatic `button.focus()` does not match `:focus-visible` in Firefox, so no ring appears.

**Symptom**: After pressing Escape to close the control, focus returns to the trigger button, but the focus ring is absent in Firefox.

**Detection**: Drive the flow with real input (`page.keyboard`, `page.mouse`). Do not use `element.click()`. Check `:focus-visible` in Chrome and Firefox.

**Solution**: Pass `KEYBOARD_FOCUS_OPTIONS` to `focus()` on the keyboard path only. TypeScript's DOM lib does not include the option, so the constant's type extends `FocusOptions`. Do not use `any`. Mouse paths keep the default `focus()`.

```typescript
// font-scale-button.component.ts (module level, shortened)
const KEYBOARD_FOCUS_OPTIONS: FocusOptions & { focusVisible?: boolean } = { focusVisible: true };

private readonly buttonRef = viewChild<ElementRef<HTMLButtonElement>>('toggleBtn');

collapse(returnFocus = false): void {
  if (!this.expanded()) return;
  this.expanded.set(false);
  if (returnFocus) {
    // Keyboard path only: onEscape() (@HostListener 'document:keydown.escape') calls collapse(true)
    queueMicrotask(() => this.buttonRef()?.nativeElement.focus(KEYBOARD_FOCUS_OPTIONS));
  }
}
```

---

### Pitfall 15: Controls Anchored to a Layout the Control Changes

**Problem**: A fixed element positioned from the nav's bottom edge moves under the pointer when the control changes the nav's height (here, font scale).

**Symptom**: While the user drags the slider, the dial moves away from the pointer, and the drag jumps.

**Detection**: Sample the dial's position during a real drag (see `playwright-visual-verification` pattern 9). A dial that tracks the nav height shows a per-frame drift.

**Solution**: Freeze the anchor from pointerdown until the interaction ends. Raise the z-index above the nav while the interaction runs. Release the anchor on `pointerup`, `pointercancel`, or window `blur`. Firefox sends none of these when the pointer is released outside the window. A `pointermove` with `buttons === 0` signals the release. Remove every one-shot listener, including on destroy, and guard against double registration.

```typescript
// Template (real component): (pointerdown)="onSliderPointerDown()" on the range input;
// [class.is-dragging]="dragging()" and [style.--font-scale-frozen-top]="frozenTopCss()" on the pill.
private readonly document = inject(DOCUMENT);
private readonly destroyRef = inject(DestroyRef);
private readonly pillRef = viewChild<ElementRef<HTMLElement>>('pill');
private readonly frozenTop = signal<number | null>(null);
readonly dragging = signal(false);
private endDragListeners: (() => void) | null = null;

constructor() {
  // Removes the listeners even if a drag is still open when the component is destroyed
  this.destroyRef.onDestroy(() => this.removeDragListeners());
}

onSliderPointerDown(): void {
  if (this.endDragListeners) return;                     // Guard against double registration
  const pill = this.pillRef()?.nativeElement;
  if (!pill) return;
  this.frozenTop.set(pill.getBoundingClientRect().top);  // Freeze the pill top from pointerdown
  this.dragging.set(true);                               // is-dragging raises z-index above the nav

  const view = this.document.defaultView;
  const end = (): void => this.endDrag();
  const endIfReleased = (event: Event): void => {
    if ((event as PointerEvent).buttons === 0) end();    // Firefox: release outside the window sends no pointerup
  };
  this.document.addEventListener('pointerup', end);
  this.document.addEventListener('pointercancel', end);
  this.document.addEventListener('pointermove', endIfReleased);
  view?.addEventListener('blur', end);

  this.endDragListeners = (): void => {
    this.document.removeEventListener('pointerup', end);
    this.document.removeEventListener('pointercancel', end);
    this.document.removeEventListener('pointermove', endIfReleased);
    view?.removeEventListener('blur', end);
  };
}

private endDrag(): void {
  this.removeDragListeners();
  this.dragging.set(false);
  this.frozenTop.set(null);                              // The pill goes back to following the nav bottom
}

private removeDragListeners(): void {
  this.endDragListeners?.();
  this.endDragListeners = null;
}
```

---

## Best Practices

### Flexbox Responsive Layout

**Pattern**: Horizontal layout on desktop, vertical stack on mobile.

```scss
// Container with Flexbox
.dev-credit-group {
  display: flex;
  gap: 16px;
  flex-wrap: wrap; // Fallback for narrow viewports
}

// Mobile: vertical stack
@media (max-width: 768px) {
  .dev-credit-group {
    flex-direction: column;
  }
}
```

**Key points**:
- Use `gap` for spacing (no margin hacks)
- Set `flex-wrap: wrap` as safety net
- Use container to control layout, not child margins

---

### CSS Variables for Theme Support

**Pattern**: Use CSS variables instead of hard-coded colors to support theme switching.

```scss
// WRONG — hard-coded color
.section-title {
  color: #194BFE;
}

// RIGHT — CSS variable
.section-title {
  color: var(--signal);
}

// For opacity/transparency
.dev-credit {
  background: rgba(var(--signal-rgb), 0.3);
}
```

**Common variable names** (project-specific, check `styles.scss`):
- `--signal` — primary accent color
- `--text-primary` — main text color
- `--text-secondary` — secondary text color
- `--bg` — background color
- `--border` — border color
- `--signal-rgb` — RGB values for transparency

**Benefits**:
- Automatic theme switching (light/dark mode)
- Centralized color management
- Consistent styling across components

---

### Conditional Rendering with Optional Fields

**Pattern**: Use `*ngIf` to conditionally render elements based on optional data.

```html
<!-- Only show if value exists and is not empty string -->
<span *ngIf="caseData.liveBadge" class="live-badge">
  {{ caseData.liveBadge }}
</span>

<div *ngIf="caseData.collaboration" class="dev-credit">
  <span class="dev-icon">◆</span>
  <span class="dev-label">合作單位</span>
  <span class="dev-name">{{ caseData.collaboration }}</span>
</div>
```

**Behavior**:
- `*ngIf="value"` returns `false` for:
  - `undefined`
  - `null`
  - Empty string `""`
  - `0`
  - `false`
- Use `*ngIf="value !== undefined"` if you need to show `0` or empty strings

---

## Verification Commands

```bash
# Check if Angular CLI is available (no global install needed with npx)
npx --yes @angular/cli@latest version

# Verify project structure after generation
test -f angular.json && echo "Angular project detected"

# Build project (checks for compilation errors)
ng build --configuration production

# Run tests
ng test --watch=false --browsers=ChromeHeadless

# Lint check
ng lint

# Check for unused dependencies
npm prune

# Verify standalone component imports (TypeScript compilation)
npx tsc --noEmit

# Serve and verify (manual — check http://localhost:4200)
ng serve
```

On Windows with `core.autocrlf=true`, `npm run format:check` (Prettier) reports every file, because the working tree uses CRLF line endings. Run `npx prettier --check --end-of-line auto <files>` instead. CI on Linux is not affected.

---

## References

- **Framework**: Angular 18+
- **Documentation**: https://angular.dev/ (new official docs site)
- **Angular CLI**: https://angular.dev/tools/cli
- **Standalone Components Guide**: https://angular.dev/guide/components/importing
- **Routing Guide**: https://angular.dev/guide/routing
- **Migration from HTML**: Based on ai-center-website project experience
- **Date verified**: 2026-11-23
