# Kestrel Control Tower

Supply chain dashboard: React + Tailwind UI, FastAPI backend, SQLite.

## Prerequisites
- Python 3.11
- Node.js 20 or later
- `kestrel_ops.db` from the assignment pack (not committed)

## Cold start
Copy the database to `backend/data/kestrel_ops.db`.

From the repository root:

```bat
cd frontend
npm install
npm run build
cd ../backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app:app --port 8000
```

On macOS or Linux, activate with `source .venv/bin/activate`.

Open http://localhost:8000. API docs are at http://localhost:8000/docs.

Later runs: from `backend`, activate `.venv` and run the last command.

To keep the database elsewhere, set `KESTREL_DB` to its full path before starting
(CMD: `set KESTREL_DB=C:\path\to\kestrel_ops.db`).

## Tests
From `backend`, with `.venv` active: `python -m unittest -v`

## Frontend development
Keep the backend running. In `frontend`, run `npm run dev` and open the address it prints.

## What is available
| Area | Screen | API |
|---|---|---|
| Service: fill rate, OTIF, worst performers, region filter | Yes | `/api/service` |
| Cold chain: excursions, near-expiry stock, cold chain returns | No | `/api/coldchain` |

A regional view can be bookmarked with `?region=<id>`.

## Layout
- `backend/metrics.py`: service definitions and summary database build
- `backend/coldchain.py`: cold chain definitions
- `backend/app.py`: HTTP endpoints; serves the built UI
- `backend/scripts/`: read-only data audits (not needed to run the app)
- `backend/build/`: generated at startup; the source database is opened read-only