# ForgeBox Stage 6

## Title

Stage 6 is **Tailwind Frontend Polish**.

## What Stage 6 Changes

Stage 6 keeps the Stage 0 to Stage 5 behavior intact and improves only the frontend presentation layer.

The main changes are:

- Tailwind CSS is configured for the existing Next.js app.
- The web app now uses a consistent dashboard shell with navigation for:
  - Dashboard
  - Nodes
  - Agents
  - Jobs
  - Deployments
- Shared UI components now provide consistent cards, badges, buttons, data tables, empty states, error states, JSON display blocks, and status badges.
- Existing list and detail pages now share a coherent visual language and responsive layout.
- Frontend tests were updated and expanded to cover the new shell and reusable UI components.

## What Stage 6 Does Not Change

Stage 6 does not add product functionality.

It intentionally does not change:

- backend endpoints
- API response shapes
- database models or migrations
- agent behavior
- runtime adapter behavior
- deployment behavior
- infrastructure services
- authentication or authorization
- realtime updates or WebSocket behavior

## Frontend Component Structure

Key Stage 6 components:

```txt
apps/web/components/layout/AppShell.tsx
apps/web/components/layout/PageHeader.tsx
apps/web/components/ui/Card.tsx
apps/web/components/ui/Button.tsx
apps/web/components/ui/Badge.tsx
apps/web/components/ui/DataTable.tsx
apps/web/components/ui/EmptyState.tsx
apps/web/components/ui/ErrorState.tsx
apps/web/components/ui/JsonBlock.tsx
apps/web/components/status/StatusBadge.tsx
```

These components are intentionally simple. They standardize layout and presentation without adding a heavyweight UI framework.

## Tailwind Setup

Stage 6 uses:

```txt
apps/web/tailwind.config.ts
apps/web/postcss.config.js
apps/web/app/globals.css
```

The global stylesheet imports Tailwind layers and applies the shared dashboard baseline:

- dark neutral background
- light foreground text
- subtle borders
- consistent spacing
- readable focus states

The web Docker build also copies the Tailwind and PostCSS config files so frontend container builds continue to work.

## Visual Design Direction

The Stage 6 UI is meant to feel like a calm developer infrastructure dashboard:

- dark slate background
- restrained blue and cyan accents
- readable status badges
- structured page headers
- card-based detail sections
- responsive spacing for mobile, tablet, and desktop

The goal is not a marketing site. The goal is a clearer operational UI.

## Running Frontend Tests

From `apps/web`:

```bash
npm test
npm run build
```

## Running the Full Stack

From the repository root:

```bash
docker compose up
```

Useful follow-up checks:

```bash
docker compose ps
```

## Full Verification Commands

Frontend:

```bash
cd apps/web
npm test
npm run build
```

Backend:

```bash
cd apps/api
python -m pytest tests
```

Agent:

```bash
cd apps/agent
python -m pytest tests
```

Compose:

```bash
docker compose config
docker compose up -d
docker compose ps
```

## Known Limitations

- Stage 6 improves presentation, not system capability.
- Tables remain simple wrappers rather than a full interactive grid framework.
- There are no new charts, realtime updates, or live log streaming features.
- Runtime actions and deployment behavior still follow the Stage 5 constraints.

## Likely Next Stage

The next likely stage should build on this polished shell rather than replace it.

Reasonable future directions include:

- richer operational workflows using existing backend concepts
- stronger filtering and search on list pages
- safer multi-environment support
- deeper deployment management after explicit backend/runtime planning
