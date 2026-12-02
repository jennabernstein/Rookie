# Rookie web (v2 frontend)

React + Vite + TypeScript. Talks to the FastAPI backend in `../api`; it has no fantasy logic of its own.

```bash
# terminal 1, repo root: the API
uvicorn api.main:app --reload            # http://localhost:8000

# terminal 2, here: the app
npm install
npm run dev                              # http://localhost:5173  (/api is proxied to :8000)
```

- `npm run gen:api` regenerates `src/api/schema.d.ts` from the API's OpenAPI schema. Run it after changing `api/models.py`; any mismatch then shows up as a type error.
- `npm run build` type-checks and builds to `dist/`.
- In production, set `VITE_API_URL` to the API's address, and add this site's address to the API's `ALLOWED_ORIGINS`.
