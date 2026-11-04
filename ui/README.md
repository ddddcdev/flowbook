# flowbook UI (React, prototype)

Minimal web UI over the flowbook API. Candidate replacement for the Streamlit UI
(`flowbook/extensions/ui`); not packaged with the Python wheel.

- **Run**: paste or load a plan JSON, attach files for the plan's external inputs (`@name`),
  run it via `POST /run`, see status, exit code, validation issues, and each step's outputs
  (tables as grids, downloads, tables as Excel).
- **Artifacts**: list artifacts by prefix and preview them.
- **Steps**: list steps and show each step's spec.

## Run locally

```sh
# API (in-memory store; set FLOWBOOK_DATABASE_URL for Postgres)
uv run uvicorn flowbook.extensions.api.app:app --port 8000

# UI
cd ui
npm install
npm run dev        # http://localhost:5173, /api is proxied to :8000 (FLOWBOOK_API_URL to change)
```

`npm run build` writes static files to `ui/dist`.
