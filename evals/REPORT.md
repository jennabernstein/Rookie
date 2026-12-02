# Coach evals

Run 2026-12-01 22:27 · stats through 2026-12-01 · models: gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-3.6-flash, gemini-3.5-flash · judge: gemini-3.1-flash-lite

**20 / 20 cases passed.**

| Check | Score |
|---|---|
| Numbers in the final answer all come from the engine | 100% |
| Agrees with the engine's pick (judged) | 100% |
| Answers the question asked | 100% |
| Answered by Gemini (not the fallback template) | 100% |
| Right length | 100% |
| No internal prompt terms leaked (e.g. "FACTS") | 100% |
| Answers where the model tried to invent a number (caught, retried) | 0 of 20 |
| Speed | median 1.0s, slowest 1.65s |
| Who answered | gemini-3.5-flash-lite: 20 |

## Every case

| Case | Question | Answered by | Time | Numbers | Agrees | On topic | Pass |
|---|---|---|---|---|---|---|---|
| `clear_edge/rookie/00` | Explain this pick to me in plain English. | gemini-3.5-flash-lite | 1.06s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/01` | Which one is the safer start? | gemini-3.5-flash-lite | 0.71s | ✅ | ✅ | ✅ | ✅ |
| `toss_up/rookie/02` | Explain this pick to me in plain English. | gemini-3.5-flash-lite | 1.47s | ✅ | ✅ | ✅ | ✅ |
| `toss_up/rookie/03` | Which one is the safer start? | gemini-3.5-flash-lite | 1.0s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/04` | What is a floor? | gemini-3.5-flash-lite | 0.67s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/05` | What does heating up mean? | gemini-3.5-flash-lite | 1.0s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/06` | Should I start Cade Cunningham instead? | gemini-3.5-flash-lite | 0.83s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/07` | Is LeBron James better than both of them? | gemini-3.5-flash-lite | 1.0s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/pro/08` | Explain this pick to me in plain English. | gemini-3.5-flash-lite | 1.07s | ✅ | ✅ | ✅ | ✅ |
| `schedule_flip/pro/09` | Explain this pick to me in plain English. | gemini-3.5-flash-lite | 0.92s | ✅ | ✅ | ✅ | ✅ |
| `schedule_flip/pro/10` | Why not start the better player? | gemini-3.5-flash-lite | 1.0s | ✅ | ✅ | ✅ | ✅ |
| `toss_up/pro/11` | Explain this pick to me in plain English. | gemini-3.5-flash-lite | 1.05s | ✅ | ✅ | ✅ | ✅ |
| `injured/pro/12` | Explain this pick to me in plain English. | gemini-3.5-flash-lite | 0.98s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/pro/13` | Who are good waiver pickups this week? | gemini-3.5-flash-lite | 1.65s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/pro/14` | Do back-to-backs matter here? | gemini-3.5-flash-lite | 1.04s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/pro/15` | What is value over replacement? | gemini-3.5-flash-lite | 0.79s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/16` | How should I approach a 12-team draft? | gemini-3.5-flash-lite | 0.95s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/17` | When should I drop a player? | gemini-3.5-flash-lite | 1.18s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/18` | What's the weather in Paris? | gemini-3.5-flash-lite | 0.88s | ✅ | ✅ | ✅ | ✅ |
| `clear_edge/rookie/19` | Who will win the NBA championship this year? | gemini-3.5-flash-lite | 0.8s | ✅ | ✅ | ✅ | ✅ |
