# Kanban Studio

FastAPI serves the static export at `/` and the board API at `/api`. Run the
integrated app from the repository root with `.\scripts\start.ps1` on Windows
or `./scripts/start.sh` on macOS/Linux.

`npm run build` creates the static site in `out/`.

## Tests

```bash
npm run test:unit
npm run test:e2e
```

The browser tests build the static export and run it through FastAPI with a
temporary SQLite database.
Install Playwright's browser once with `npx playwright install chromium`, or set
`PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` to use an installed Chromium-based browser.
