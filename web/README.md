# devenv web UI

Local ops console for devenv: Vite + React 19 + TypeScript. Three layers compose; none replaces another:

| Layer | Role |
|---|---|
| shadcn-style components (Tailwind v4, `src/components/ui/`) | Visual chrome |
| [lumagrid](https://github.com/bsommers/lumagrid) | Charts and data tables (capacity bars, missing-tools chart, maturity heatmaps) |
| [UI SDK](https://ui-sdk.dev/docs) (`@ui-sdk/react` + `@ui-sdk/core`) | Interaction behavior: focus, arrow keys, typeahead, dismiss, ARIA |

UI SDK parts are unstyled and styled with our Tailwind classes via `data-*` state attributes. Used for:
section navigation (vertical `Tabs`: sidebar = tab list, pages = panels), in-page tabs
(`components/ui/tabs.tsx` wraps the SDK), and the host/target filter (`components/ui/combobox.tsx`:
input, clear, trigger, list selection). Agents: see `AGENTS.md` before touching UI SDK code.

Pages: Overview, Hosts (row opens a sheet), Targets (list + `targets.show`), Drivers (orchestrators/guests), Deploy.

## Develop

```bash
# terminal 1: API on 127.0.0.1:8787 (repo root)
uv run --extra http devenv-serve

# terminal 2
cd web
npm install
npm run dev        # http://localhost:5173, /api proxied to 127.0.0.1:8787
```

## Build

```bash
npm run build      # typecheck + vite build -> web/dist
npm run typecheck
```

`devenv-serve` serves `web/dist` automatically when it exists (same origin, no proxy needed).

## lumagrid dependency

`package.json` uses a local clone:

```json
"lumagrid": "file:../../../graphics/lumagrid"
```

The clone must have its `dist/` built (`npm run build` there). In CI or on another machine, switch to:

```bash
npm install lumagrid@github:bsommers/lumagrid
# or the published package
npm install lumagrid@0.1.1
```

`vite.config.ts` dedupes `react`/`react-dom` because a `file:` install is a symlink with its own `node_modules`.
Plugins are registered once in `src/viz/lumagrid-setup.ts`; if a lumagrid view throws, `LumaPanel`
falls back to a plain HTML table.

## API

Same-origin `/api`: `GET /api/{hosts,targets,doctor,orchestrators,guests}` and
`POST /api/command {name, args}`. Responses are `DevenvEnvelope` (`src/lib/types.ts`, mirrors
`spec/01-software-dev-environment/contracts/envelope.schema.json`). The API has no auth; keep it on localhost.
