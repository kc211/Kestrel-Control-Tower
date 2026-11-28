# Kestrel Control Tower

A supply chain dashboard that shows service and cold chain performance, and answers a limited set of plain-English questions. Built with React, Tailwind, FastAPI and SQLite.

## What you can do
| Tab | What it shows |
|---|---|
| **Service** | Fill rate (cases and eaches), OTIF, on-time and late deliveries, and the worst 10 outlets, routes, warehouses or regions |
| **Cold chain** | Temperature excursions, near-expiry chilled stock and cold chain returns |
| **Ask** | Answers to supported service and cold chain questions |

## Requirements
- Git
- Python 3.11
- Node.js 20 or later
- `kestrel_ops.db` from the assignment pack (not included in this repository)

## How to run
The commands are for Windows Command Prompt.

**1. Clone the repository and open its folder**
```bat
git clone <repository-url> kestrel
cd kestrel
```

**2. Add the database**

Create the folder `backend\data` and copy `kestrel_ops.db` into it.

**3. Build the screen**
```bat
cd frontend
npm install
npm run build
```

**4. Set up the backend**
```bat
cd ..\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**5. Start the app**
```bat
python -m uvicorn app:app --port 8000
```
Wait for `Application startup complete`, then open **http://localhost:8000**.
Press `Ctrl+C` to stop.

To run it again later, open the `backend` folder, activate `.venv` and repeat step 5.

On macOS or Linux, use `/` in paths and activate with `source .venv/bin/activate`.

## Run the tests
From `backend`, with `.venv` active:
```bat
python -m unittest -v
```
The 11 tests use small made-up data.

## Questions to try
- Why did fill rate drop in the West last week?
- Which five outlets had the lowest case fill rate last month?
- What was OTIF by region for the last complete quarter?
- Which routes are more than two hours late on more than one delivery in ten?
- Temperature excursions per hundred chilled deliveries, by month

The Ask tab takes the period from the question, not the Period dropdown. A region named in the question overrides the Region dropdown.

## Good to know
- Dates are measured from the latest order in the data (30 June 2026), not today.
- To open a regional view directly, add `?region=1` to the address (use the region's ID).
- To keep the database elsewhere, run `set KESTREL_DB=C:\path\to\kestrel_ops.db` before starting.
- API documentation: http://localhost:8000/docs
- For frontend development, keep the backend running, then run `npm run dev` in `frontend`.

## Project structure
| Path | Purpose |
|---|---|
| `backend/metrics.py` | Service calculations and summary database |
| `backend/coldchain.py` | Cold chain calculations |
| `backend/ask.py` | Question handling |
| `backend/app.py` | API, and serves the built screen |
| `backend/tests/` | Tests |
| `backend/scripts/` | Data checks used during investigation (not needed to run the app) |
| `frontend/src/` | React screens |

See [DECISIONS.md](DECISIONS.md) for scope, assumptions and limitations.