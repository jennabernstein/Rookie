# Rookie 🏀

**Fantasy basketball, explained.** Every great manager was a rookie once.

Rookie is an AI fantasy basketball coach for people who feel like outsiders to fantasy sports, whether they're brand new or want to understand the *why* behind a pick. It started as a women-first idea (HerLeague); the core problem turned out to be broader: fantasy tools assume you already speak the language.

## What it does

- **Compare two players.** You get a start/sit verdict, the reasons behind it, a head-to-head "tale of the tape", where each player's fantasy points come from, and their last 10 games.
- **Two modes:**
  - **🌱 Rookie** decides per game, in plain language.
  - **🏆 Pro** decides by the week. It looks at games left on the real NBA schedule, back-to-backs, likely injuries (inferred from missed games), minutes trends, value over replacement, your league's scoring settings, and waiver-wire pickups.
- **All Players.** Every player ranked and searchable. In Pro mode, this tab also shows the week's best waiver pickups.
- **Learn.** Nine short lessons with an interactive scoring calculator, a games-per-week simulator, a glossary and a quiz.
- **Ask the coach.** A chat panel docked beside the page. It can see the matchup on screen and answers questions about any player, term or strategy.

## The core idea: the engine decides, the AI explains

An LLM is good at explaining things and bad at being trusted with numbers. Rookie splits those two jobs:

```
NBA stats ─▶ engine (Python) ─▶ verdict + facts ─▶ Gemini ─▶ number check ─▶ answer
              decides                                explains    rejects any
              everything                                         number the
                                                                 engine didn't produce
```

1. **The engine makes every decision** (`engine/`). Fantasy points, projections, the pick, the weekly math and waiver pickups are all ordinary, tested Python.
2. **Gemini only explains.** It receives the engine's result as structured facts, plus a glossary so its definitions match the app's.
3. **Other players are looked up, not recalled.** Ask "Should I start LeBron instead?" and Rookie finds the player, runs the engine's comparison against the current pick, and gives Gemini *that* result.
4. **Every answer is checked before you see it.** Any number in the reply that isn't in the facts (or in your own question) gets the answer rejected, and the next model is asked.
5. **It never goes down.** Models are tried fastest first:
   - `gemini-3.5-flash-lite`
   - `gemini-3.1-flash-lite`
   - `gemini-3.6-flash`
   - `gemini-3.5-flash`
   - the engine's own written summary, if every model fails or there's no API key.

   Each answer is labeled with where it came from.

Answers are cached per matchup and question, which keeps the app well inside Gemini's free tier.

## How it's built

| Part | Where | Notes |
|---|---|---|
| Scoring, comparison | `engine/scoring.py`, `engine/compare.py` | Projection = 60% season + 40% last 10 games |
| Weekly / Pro logic | `engine/advanced.py` | Schedule, back-to-backs, availability, value over replacement, waiver finds |
| AI coach | `engine/coach.py` | Facts, player lookup, prompt, number check, model fallback. No Streamlit, so it's testable on its own |
| UI | `app.py`, `ui/` | Streamlit. `app.py` is layout only; `ui/` holds styles, the coach panel and the Learn tab |
| Data | `data/` | Pulled locally from stats.nba.com (`data/fetch_players.py`) and committed as CSV, because stats.nba.com blocks cloud hosts |

Hosted on Streamlit Community Cloud. Total cost: $0.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Optional:

```bash
# Turn on the AI coach (without a key it shows the engine's summaries)
mkdir -p .streamlit && echo 'GEMINI_API_KEY = "your-key"' > .streamlit/secrets.toml
python scripts/check_gemini.py   # which Gemini models respond right now

python data/fetch_players.py     # refresh the NBA stats snapshot
python -m pytest                 # 61 tests, offline (Gemini is faked)
```

`.streamlit/secrets.toml` is git-ignored. On Streamlit Cloud the key goes in **App settings → Secrets**.

## Known limitations

- **Injuries are inferred,** not official. A player who missed 3+ straight team games is treated as likely out.
- **Unscheduled games aren't counted.** Games still marked TBD, like NBA Cup knockouts, are left out until they're scheduled.
- **Waiver pickups are estimated.** Rookie assumes the top (teams × 13) players are already on rosters.
- **Points leagues only.** Category leagues (9-cat) aren't supported yet.
- **Stats are a snapshot.** Run `data/fetch_players.py` to refresh them.
- **Player lookup in chat is conservative.** Names that several players share (like "Jalen"), or that are everyday words, need the full name.

_Built in one week on a $0 budget._
