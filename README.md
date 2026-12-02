# Rookie 🏀

**Fantasy basketball, explained.** Every great manager was a rookie once.

Rookie is an AI fantasy basketball coach for people who feel like outsiders to fantasy sports, whether they're brand new or want to understand the *why* behind a pick. It started as a women-first idea (HerLeague); the core problem turned out to be broader: fantasy tools assume you already speak the language.

## How it works

- **Python engine** (`engine/`) calculates fantasy points, compares players, and builds lineups. All decisions are made here, from real NBA stats.
- **Gemini** explains the engine's results in plain English and answers questions. It never invents stats or picks players on its own.
- **Data** is pulled locally from stats.nba.com (`data/fetch_players.py`) and committed as CSV, so the deployed app never depends on a live API (stats.nba.com blocks cloud hosts).
- **UI** (`app.py` + `ui/components.py`) is Streamlit: layout in one file, look-and-feel in the other.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python data/fetch_players.py   # refresh stats (optional)
streamlit run app.py
python -m pytest               # run the tests
```

_Work in progress: built in one week on a $0 budget._
