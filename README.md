# Blog Posts

- `index.html` has the title `Blog Posts`, lists links to each post (with creation dates), includes client-side **search**, clickable **tag filter pills**, a match counter, a **Clear** button, and a dated tree-formatted **Changelog** section.
- `posts.json` stores post metadata (`slug`, `tag`, `title`, `summary`, `url`, `created`, `updated`, `changelog`).
- `sw.js` provides offline-first app-shell caching (`roadtrip-blog-shell-v49`).
- `posts/planning-road-trip.html` is the all-in-one preplanning post (`Plan with Gemini AI: 2-Week US Road Trip`, created Dec 16, 2026) featuring:
  - **Flight, Arrival & Rental Car Preplanning:** Open-jaw vs. round-trip tips, jet-lag buffer guidance, vehicle sizing, and a **Travel Month** selector that updates seasonal daylight advice and estimated sunset times.
  - **Interactive 2-Week Route, Pace & Map:** Custom stop editing, adjustable highway pace (`#paceSpeed`) and buffer (`#paceBuffer`) controls with live drive-time estimates, driving leg estimates, automatic US time-zone & clock-change badges, high-elevation / desert-hydration / offline-map callouts, local zoom (`z=10`) on stop select, an optional **Show Food Bases** map-layer toggle (OFF by default, zero API calls), and a clean right-hand side pane with National Park/SpaceX preplanning links, practical food/grocery prep tips, and a coordinate-scoped **Search food near stop** map link.
  - **Per-Stop Lodging, Nights-at-Stop & Rollup (`#lodgingRollup`):** Log hotel/campsite name, confirmation #, cancellation/check-in cutoff, nightly rate, and number of nights (`1–30`, default `1`) per stop. The live `#lodgingRollup` bar calculates `rate × nights`, total nights, average nightly rate, and logged stop count—updating immediately on save/clear and feeding straight into the Trip Budget.
  - **Trip Budget, Fuel & Park Cost Estimator (`#budget-section`):** Live fuel calculation from active route miles (adjustable MPG & gas price), rental car, automatic per-stop lodging totals (falling back to nightly budget input when no per-stop rates are entered), National Park pass options, daily food/activities, per-person split, and offline home-currency conversion (`localStorage` + JSON backup).
  - **Plain-Text Itinerary & Lodging Export:** One-click **Copy Itinerary** button in `#lodgingRollup` and **Copy Itinerary Text** button in `.backup-bar` that format the trip summary, pace assumptions, per-stop drive legs, time-zone/sunset info, and lodging details (with multi-night math) for group chats or notes, with a `textarea` fallback if the Clipboard API is restricted.
  - **Collapsible National Park & Launch Stop Preplanning Links (`#planningSection`):** Hidden by default with a toggle button and per-stop links for weather, tickets/viewing, official park info, and hotels.
  - **Visiting Family Preplanning Checklist (`#checklist-section`):** Interactive visa/ESTA, IDP, foreign card/fuel pump, toll/eSIM, and park-pass checklist persisted in `localStorage`, plus a **Road Mode** toggle that filters to remaining unchecked items, enlarges touch targets, pins quick `911` / lodging / roadside info, and surfaces the `#lodgingWarnings` banner (unbooked stops and cancellation cutoffs).
  - **Emergency, Health & Road-Side Quick-Card (`#emergency-section`):** Quick-reference `911` / Poison Control numbers, saved roadside/insurance/lodging/consulate contacts, one-click clipboard copy, **Copy Share Link** (`#plan=...` URL-hash sharing with zero backend), print-friendly **Print / Save PDF** handouts (hiding edit/copy controls while keeping `#lodgingRollup`, `#lodgingWarnings`, and stop warning pills readable), and JSON plan export/restore.
- `scripts/sync_git_changelog.py`: Local helper script that pulls commit dates (`%ad`) and commit messages from `git log` to update `posts.json`, `index.html`, and the created-date stamp in `posts/planning-road-trip.html`.
- `scripts/commit_with_changelog.py`: Cross-platform (macOS & Windows) one-command helper that stages changes, commits with your message, runs `scripts/sync_git_changelog.py` using the active Python interpreter, and amends the commit so the changelog includes that commit's subject line.
  ```bash
  # macOS / Linux
  python3 scripts/commit_with_changelog.py "Your commit message"

  # Windows (PowerShell / CMD)
  python scripts/commit_with_changelog.py "Your commit message"
  ```
- `scripts/commit_with_changelog.ps1`: Optional PowerShell wrapper for Windows (same workflow as `commit_with_changelog.py`).
  ```powershell
  .\scripts\commit_with_changelog.ps1 "Your commit message"
  ```
- **Trip-Ready Dry Run Audit (`#dryRunPanel`):** Client-side readiness check inside `posts/planning-road-trip.html` scoring lodging bookings, confirmation codes, cancellation cutoffs, multi-night coverage, emergency contacts, checklist completion, and offline/share-link readiness, with **Jump to First Issue** and **Copy Readiness Report** (plus clipboard fallback).
- **PWA & Offline Map Polish (v49):** Added `manifest.json` (without PNG/SVG icon assets), manifest/theme links on `index.html` and `posts/planning-road-trip.html`, and `#offlineMapBox` pre-cache tracking integrated with `#dryRunPanel`.
- `requirements.txt`: Python dependencies for local browser regression testing (`playwright`).
- **Local Playwright Regression Tests (isolated `.venv`):** Create a local virtual environment (gitignored via `.gitignore`), install dependencies, fetch Chromium, serve the repo locally, and run the planner regression checks:
* **Windows (PowerShell):**
  ```powershell
  py -m venv .venv
  .venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  playwright install chromium
  py -m http.server 8000
  py tests\test_planner_regression.py
  ```
* **macOS (zsh / bash):**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  playwright install chromium
  python3 -m http.server 8000
  python3 tests/test_planner_regression.py
  ```

## Planner Regression Tests (`run_tests.py`)

The cross-platform runner `run_tests.py` manages the local `http.server` lifecycle, resolves `.venv` across Windows and macOS, runs `tests/test_planner_regression.py`, and tears down the server in a `finally` block.

### Windows (PowerShell)
```powershell
# Full regression suite
.\.venv\Scripts\python.exe .\run_tests.py

# Single test (e.g., Test 3 or Test 5)
.\.venv\Scripts\python.exe .\run_tests.py --test 3

# Stream http.server logs while debugging
.\.venv\Scripts\python.exe .\run_tests.py --test 5 --verbose

# Custom port if 8000 is occupied
.\.venv\Scripts\python.exe .\run_tests.py --port 8080
```

### Nac IS

# Full regression suite
.venv/bin/python run_tests.py

# Single test (e.g., Test 3 or Test 5)
.venv/bin/python run_tests.py --test 3

# Stream http.server logs while debugging
.venv/bin/python run_tests.py --test 5 --verbose

# Custom port if 8000 is occupied
.venv/bin/python run_tests.py --port 8080