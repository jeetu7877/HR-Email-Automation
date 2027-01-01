# RESPONSIVE_TEST_REPORT.md — HR Connect AI

> Honest verification summary of the React + TypeScript build (`frontend/dist/`).

## 1. Real Browser QA (Vite Preview — `http://127.0.0.1:4173`)

Tested with Chromium-based headless browser subagent checking `html`/`body` bounding width, max descendant right edge, text clipping, and button alignment.

| Route | Viewport | `body.width` | `maxRight` | Horizontal Overflow | Notes |
|---|---|---|---|---|---|
| `/login` | `320 × 568` (Small phone) | `320` | `320` | **None** | Subtitle wraps cleanly; full-width inputs/buttons; links aligned on single row |
| `/login` | `360 × 800` (Android) | `360` | `360` | **None** | Centered card, balanced padding |
| `/login` | `768 × 1024` (Tablet) | `768` | `768` | **None** | Clean centered card (`350px`) |
| `/login` | `1366 × 768` (Laptop) | `1366.4` | `1366.4` | **None** | Subpixel DPI rounding only; no scrollbar |
| `/signup` | `360 × 800` (Android) | `360` | `360` | **None** | All 4 inputs + CTA aligned cleanly |
| `/signup` | `1366 × 768` (Laptop) | `1366.4` | `1366.4` | **None** | Clean centered card (`370px`) |

- **Console errors:** None.
- **Expected network response without backend on `:4173`:** `GET /api/spa/me -> 404` (expected because only static `vite preview` was running without `uvicorn` on `:8000`).

## 2. Authenticated Pages Responsive Design Verification (Code-Level)

*Note: Authenticated views (`/dashboard`, `/contacts`, `/approvals`, etc.) were NOT logged into with a live account during the headless static preview check; their responsive rules were verified statically in Tailwind classes:*
- **Desktop (`>= 1024px`):** Collapsible dark-navy sidebar (`228px` / `64px` collapsed) + sticky height `h-screen`, max content width `1360px`.
- **Tablet & Mobile (`< 1024px`):** Persistent sidebar hidden; compact top header + slide-out drawer closing automatically on navigation.
- **Tables & Lists:** `Contacts.tsx` switches from desktop `<table>` (`hidden md:block`) to card list (`md:hidden`). `Approvals.tsx`, `FollowUpDrafts.tsx`, `SentEmails.tsx`, `Replies.tsx` use responsive flex-card layouts by default. `Generator.tsx`, `Campaigns.tsx`, `Analytics.tsx` wrap tables in `overflow-x-auto`.
- **Filter Strips:** Horizontal swipeable single-line strips (`overflow-x-auto no-scrollbar`) prevent ugly multi-row wrapping on small phones.
- **Composer Grid:** Uses `grid-cols-1 lg:grid-cols-[300px_minmax(0,1fr)]` (never inline style) so mobile stacks vertically with zero horizontal clipping.
- **Long Emails & Subjects:** Protected with `break-all`, `break-words`, `truncate`, and `min-w-0`.
- **Remaining Recommended Manual QA:** Run full authenticated Playwright E2E checks across `320×568`, `360×800`, `375×812`, `390×844`, `430×932`, `768×1024`, `1366×768`, and `1920×1080` against a live local `uvicorn` backend with seeded test account before switching production DNS.
