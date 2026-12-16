# Blog Posts

- `index.html` has the title `Blog Posts` and lists links to each post.
- `posts/planning-road-trip.html` is the all-in-one preplanning post (`Plan with Gemini AI: 2-Week US Road Trip`) featuring:
  - **Flight, Arrival & Rental Car Preplanning:** Open-jaw vs. round-trip tips, jet-lag buffer guidance, vehicle sizing, and a **Travel Month** selector that updates seasonal daylight advice and estimated sunset times.
  - **Interactive 2-Week Route & Map:** Custom stop editing, driving leg estimates, automatic US time-zone & clock-change badges, high-elevation / desert-hydration / offline-map callouts, local zoom (`z=10`) on stop select, an optional **Show Food Bases** map-layer toggle (OFF by default, zero API calls), and a clean right-hand side pane with National Park/SpaceX preplanning links, practical food/grocery prep tips, and a coordinate-scoped **Search food near stop** map link.
  - **Trip Budget, Fuel & Park Cost Estimator (`#budget-section`):** Live fuel calculation from active route miles (adjustable MPG & gas price), rental car, nightly lodging, National Park pass options, daily food/activities, per-person split, and offline home-currency conversion (`localStorage` + JSON backup).
  - **Collapsible National Park & Launch Stop Preplanning Links (`#planningSection`):** Hidden by default with a toggle button and per-stop links for weather, tickets/viewing, official park info, and hotels.
  - **Visiting Family Preplanning Checklist (`#checklist-section`):** Interactive visa/ESTA, IDP, foreign card/fuel pump, toll/eSIM, and park-pass checklist persisted in `localStorage`.
  - **Emergency, Health & Road-Side Quick-Card (`#emergency-section`):** Quick-reference `911` / Poison Control numbers, saved roadside/insurance/lodging/consulate contacts, one-click clipboard copy, **Print / Save PDF**, and JSON plan export/restore.
