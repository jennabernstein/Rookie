# Rookie 🏀

**Fantasy basketball, explained.** Every great manager was a rookie once.

Rookie is an AI fantasy basketball coach for people who feel like outsiders to fantasy sports, whether they're brand new or want to understand the *why* behind a pick. Most fantasy tools assume you already speak the language. Rookie teaches it.

**▶ Live site: [rookie-7cv3.onrender.com](https://rookie-7cv3.onrender.com)**: the production-style version, with its own frontend, backend and database ([`v2` branch](https://github.com/jennabernstein/Rookie/tree/v2), [details below](#v2-a-production-style-rebuild)).

![Compare two players, with the coach answering a question about a player who isn't on screen](docs/screenshots/compare-and-coach.png)

## What it does

- **Compare two players.** You get a start/sit verdict, the reasons behind it, a head-to-head "tale of the tape", where each player's fantasy points come from, and their last 10 games.
- **Two modes:**
  - **🌱 Rookie** decides per game, in plain language.
  - **🏆 Pro** decides by the week. It looks at games left on the real NBA schedule, back-to-backs, likely injuries (inferred from missed games), minutes trends, value over replacement, your league's scoring settings, and waiver-wire pickups.
- **All Players.** Every player ranked and searchable. In Pro mode, this tab also shows the week's best waiver pickups.
- **Learn.** Nine short lessons with an interactive scoring calculator, a games-per-week simulator, a glossary and a quiz.
- **Ask the coach.** A chat panel docked beside the page. It can see the matchup on screen and answers questions about any player, term or strategy.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/pro-mode.png" alt="Pro mode: weekly verdict, injury warning, and the coach naming waiver pickups"><br><sub><b>Pro mode:</b> decides by the week, flags injuries, and the coach names real waiver pickups.</sub></td>
<td width="50%"><img src="docs/screenshots/charts.png" alt="Tale of the tape and where the fantasy points come from"><br><sub><b>The why:</b> head-to-head on every factor, and which stats the fantasy points come from.</sub></td>
</tr>
<tr>
<td colspan="2"><img src="docs/screenshots/learn.png" alt="Learn tab with nine plain-English lessons"><br><sub><b>Learn:</b> nine short lessons, calculators and a quiz, with the coach still on hand.</sub></td>
</tr>
</table>

## The core idea: the engine decides, the AI explains

An LLM is good at explaining things and bad at being trusted with numbers. Rookie splits those two jobs:

```mermaid
flowchart LR
    stats[("NBA stats")] --> engine["<b>Engine</b> (Python)<br/>decides everything"]
    engine --> facts["Verdict + facts"]
    facts --> gemini["<b>Gemini</b><br/>explains"]
    gemini --> check{"<b>Number check</b><br/>every number from<br/>the engine?"}
    check -- "yes" --> answer(["Answer"])
    check -- "no: ask the next model" --> gemini
    check -. "every model fails" .-> summary(["Engine's own summary"])

    classDef engine fill:#FF6B2C,stroke:#FF6B2C,color:#0B0F17
    classDef ai fill:#2EC4F1,stroke:#2EC4F1,color:#0B0F17
    classDef guard fill:#121826,stroke:#FF6B2C,color:#ffffff
    class engine,facts engine
    class gemini ai
    class check guard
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

### Staying inside the free tier

Rookie is a personal project built on a $0 budget, so the live app runs on one free-tier Gemini key that every visitor shares. The caps below keep the coach available to everyone, instead of letting a few heavy sessions use up the day's quota. Three things protect it:

- **Caching:** the same matchup and the same question reuse the earlier answer, with no new request.
- **Per-visitor cap:** 15 AI answers per session. A counter appears when 5 are left. After that, the coach answers with the engine's built-in summary, so everything still works. A page refresh starts a new session, so this cap stops casual overuse, not a determined user.
- **Daily cap:** 400 AI answers per day across all visitors. That's the real backstop. It leaves headroom under the free limit and resets at midnight Pacific, when Gemini's quota does.

## Evals: measuring the coach, not just trusting it

`evals/` asks the coach 20 questions with real Gemini, the same way the app does. The questions cover four kinds of matchup, chosen from the current data so they stay valid when stats refresh:
- a clear edge
- a toss-up
- a Pro-mode schedule flip, where the worse player starts because he plays more games
- an injured player

They also cover term questions, strategy questions and off-topic questions. Each answer is scored on:

- **Numbers:** every number comes from the engine. It also counts how often a model *tried* to invent a number and the check caught it.
- **Agreement:** a second Gemini model, acting as a judge, reads the answer and says who it recommends. That must never be a player the engine picked against.
- **Relevance:** it answers the question asked, according to expected keywords plus the judge's rating.
- **Leaks:** no prompt plumbing reaches the user, for example the word "FACTS".
- **Length, speed, and which model answered.**

```bash
python -m evals.run_evals            # ~40 Gemini requests, a few minutes on the free tier
python -m evals.run_evals --limit 5  # quick check
```

The latest scorecard is in [`evals/REPORT.md`](evals/REPORT.md). Running the evals has already caught real problems that unit tests couldn't:
- The coach bolded the player the engine picked *against*, in a "who's the safer start?" answer.
- It wouldn't say plainly that it can't predict a championship.
- It leaked the internal word "FACTS" into an answer.

Each one was fixed in the prompt and confirmed on the next run.

## How it's built

| Part | Where | Notes |
|---|---|---|
| Scoring, comparison | `engine/scoring.py`, `engine/compare.py` | Projection = 60% season + 40% last 10 games |
| Weekly / Pro logic | `engine/advanced.py` | Schedule, back-to-backs, availability, value over replacement, waiver finds |
| AI coach | `engine/coach.py` | Facts, player lookup, prompt, number check, model fallback. No Streamlit, so it's testable on its own |
| Evals | `evals/` | Real-Gemini scorecard with an LLM judge (see above) |
| UI | `app.py`, `ui/` | Streamlit. `app.py` is layout only; `ui/` holds styles, the coach panel and the Learn tab |
| Data | `data/` | Pulled locally from stats.nba.com (`data/fetch_players.py`) and committed as CSV, because stats.nba.com blocks cloud hosts |

Hosted on Streamlit Community Cloud. Total cost: $0.

## v2: a production-style rebuild

The Streamlit app is one Python program: the same code builds the page and runs the engine. That makes it quick to build and to demo. The [`v2` branch](https://github.com/jennabernstein/Rookie/tree/v2) splits it into the pieces a real product would have, and it's deployed at **[rookie-7cv3.onrender.com](https://rookie-7cv3.onrender.com)**.

```mermaid
flowchart LR
    B["Browser<br/>React + TypeScript"] -->|"JSON over HTTP"| A["FastAPI<br/>api/"]
    A --> E["Engine<br/>engine/ (unchanged)"]
    A --> G["Gemini<br/>the coach"]
    A --> P[("Neon Postgres<br/>caps + answer log")]
```

| Layer | What | Why |
|---|---|---|
| **Frontend** | React 19 + Vite + TypeScript (`web/`) | Updates only what changed, instead of re-running the whole script on every click. Same pages as the Streamlit app: Compare, All Players, Rookie/Pro modes and the coach panel |
| **Backend** | FastAPI (`api/`) | Typed endpoints: `/api/compare`, `/api/players`, `/api/coach` and more, with interactive docs at [`/docs`](https://rookie-7cv3.onrender.com/docs). Still thin glue: every number comes from the same `engine/` |
| **Contract** | OpenAPI → generated TypeScript types | `npm run gen:api` builds the frontend's types from the API itself. If the backend renames a field, the frontend stops compiling instead of breaking for users |
| **Database** | Neon Postgres (free tier), psycopg 3 | The coach's caps live here, so a refresh or server restart doesn't reset them. Every answer is logged for spotting bad ones and writing new evals. Visitor IPs are stored only as a keyed hash. Schema changes are versioned migrations (`api/migrations/`) |
| **Deploy** | One Docker container on Render's free tier | The container builds the frontend and serves it beside the API: one URL, no CORS. Every push to `v2` redeploys automatically, migrations run on start, and secrets live only in Render's settings |
| **Tests** | 81 pytest tests | Adds API tests, plus database tests that run against a throwaway Neon branch |

**Trade-offs.** Three things to run and deploy instead of one. The free server sleeps after 15 idle minutes, so the first visit can take up to a minute. The Learn tab hasn't been ported yet. Total cost is still $0.

Run v2 locally: `uvicorn api.main:app --reload` in the repo root, then `npm install && npm run dev` in `web/` (see [`web/README.md`](https://github.com/jennabernstein/Rookie/blob/v2/web/README.md)).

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
python -m pytest                 # 62 tests, offline (Gemini is faked)
```

`.streamlit/secrets.toml` is git-ignored. On Streamlit Cloud the key goes in **App settings → Secrets**.

## What's next

**Coming soon**
- **My Team:** enter your roster and get the best weekly lineup, warnings, weak spots by position, and add/drop suggestions.

**Bring in your real league**
- **Import from Sleeper:** its read API is free and public.
- **Import from Yahoo:** this needs Yahoo's sign-in (OAuth).
- **Import from ESPN:** private leagues need browser cookies, so this one is fragile.
- **Real waiver wire:** an imported league replaces today's estimate with the actual list of available players.

**More sports.** The engine isn't basketball-specific underneath. It's scoring rules applied to stats, plus a schedule, so adding a sport mostly means a new data source:
- **WNBA:** a fast-growing league whose fans are underserved by fantasy tools. It reuses the same engine.
- **Football, baseball and hockey:** the same "engine decides, AI explains" approach, with a scoring preset and schedule logic for each sport.

**Smarter decisions**
- **Category leagues (9-cat):** a very common NBA format. It needs a new scoring model (z-scores per category, punt strategies).
- **Trade analyzer:** "is this trade fair for me?", built on value over replacement and weekly projections.
- **Official injury feed:** either a paid API or parsing the NBA's daily injury report, instead of inferring injuries from missed games.

**Keeping it fresh**
- **Nightly data refresh:** run from GitHub Actions instead of a manual script.
- **Push alerts:** "your starter is out tonight." This needs accounts and notifications.

## Known limitations

- **Injuries are inferred,** not official. A player who missed 3+ straight team games is treated as likely out.
- **Unscheduled games aren't counted.** Games still marked TBD, like NBA Cup knockouts, are left out until they're scheduled.
- **Waiver pickups are estimated.** Rookie assumes the top (teams × 13) players are already on rosters.
- **Points leagues only.** Category leagues (9-cat) aren't supported yet.
- **Stats are a snapshot.** Run `data/fetch_players.py` to refresh them.
- **Player lookup in chat is conservative.** Names that several players share (like "Jalen"), or that are everyday words, need the full name.

_Built in one week on a $0 budget._
