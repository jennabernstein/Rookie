# HerLeague 🏀

**An AI fantasy basketball coach that makes fantasy sports approachable for women, from first-timers to competitors.**

> You don't have to be a sports expert to be a great fantasy manager.

## How it works

- **Python engine** calculates fantasy points, compares players, and builds lineups. All decisions are made here, from real NBA stats.
- **Gemini** explains the engine's results in plain English and answers questions. It never invents stats or picks players on its own.
- **Data** is pulled locally from stats.nba.com (`data/fetch_players.py`) and committed as CSV, so the deployed app never depends on a live API.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python data/fetch_players.py   # refresh stats (optional)
streamlit run app.py
```

_Work in progress: built in one week on a $0 budget._
