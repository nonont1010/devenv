# web/ agent notes

Stack: Vite + React 19 + TypeScript, shadcn-style Tailwind components (`src/components/ui/`),
lumagrid for charts/tables (`src/viz/`), UI SDK for interaction behavior.

## UI SDK (`@ui-sdk/react`, `@ui-sdk/core`)

Before any ui-sdk work (new component, tabs, combobox, menus, dialogs, popups):

1. Follow the ui-sdk skill if installed (`npx skills@latest add vercel-labs/ui --skill ui-sdk`).
2. Read `node_modules/@ui-sdk/react/docs/llms.txt`, then the page for the component you use
   (`docs/components/<name>.md`).
3. To build a new component from behaviors, search `docs/core.md` by heading and read `docs/rendering.md`.

Conventions:

- Import per component entry (`@ui-sdk/react/tabs`); there is no root import.
- Parts are unstyled. Style with Tailwind using state attributes (`data-selected`, `data-highlighted`,
  `data-open`), not generated ids. Do not import `@ui-sdk/core/web.css`; the console has its own theme.
- Compose, do not swap: keep shadcn-style chrome and lumagrid; UI SDK supplies behavior only.
- Keep `react`/`react-dom` >= 19 and `@types/react` >= 19.2.10; `vite.config.ts` dedupes react
  (lumagrid is a `file:` symlink).
