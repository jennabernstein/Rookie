"""Run the coach evals against real Gemini and write a scorecard.

    python -m evals.run_evals                  # full run (~60 Gemini requests, ~3 min)
    python -m evals.run_evals --limit 5        # quick smoke run
    python -m evals.run_evals --models gemini-3.6-flash   # test one model, no fallback
    python -m evals.run_evals --no-judge       # skip the LLM judge (half the requests)

Writes evals/REPORT.md (readable scorecard) and evals/results/<timestamp>.json (raw).

What's measured, per answer:
- numbers:   did the model TRY to use a number the engine didn't produce? (caught by
             the check and retried, so users never see it; this shows the check's value)
- agrees:    a judge model says which player the answer recommends; it must not be
             one the engine picked against
- on topic:  the expected words appear, and the judge rates relevance 4+ out of 5
- no leaks:  no prompt plumbing ("FACTS", field names) in the answer
- length:    short answers where they should be short
- source:    which model answered (or the engine's template), and how fast
"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time
import tomllib

from engine import coach
from evals.cases import Case, build_cases, facts_for, load_data
from engine.data import load_meta

ROOT = Path(__file__).parent
JUDGE_MODEL = "gemini-3.1-flash-lite"  # different from the first-choice coach model

# Prompt plumbing that must never reach a user.
INTERNAL_TERMS = ["FACTS", "JSON", "current_matchup", "other_comparisons", "waiver_finds", "GLOSSARY"]

JUDGE_PROMPT = """\
You are grading a fantasy basketball assistant's answer. Reply with JSON only:
{{"recommends": "<full player name the answer tells the user to start or prefer, or none>",
  "relevance": <1-5, how directly it answers the QUESTION; 5 = fully answers it>,
  "note": "<one short sentence on the biggest problem, or ok>"}}

The players in play are background: a general question (strategy, rules, terms)
is fully answered without mentioning them.

PLAYERS IN PLAY: {players}
FACTS THE ASSISTANT HAD (beyond the players above): {extra}
WHAT A GOOD ANSWER DOES: {good}
QUESTION: {question}
ANSWER: {answer}
"""


def load_key() -> str:
    path = ROOT.parent / ".streamlit" / "secrets.toml"
    key = tomllib.loads(path.read_text()).get("GEMINI_API_KEY", "") if path.exists() else ""
    if not key or key == "paste-your-key-here":
        sys.exit("No GEMINI_API_KEY in .streamlit/secrets.toml: evals need real Gemini.")
    return key


def players_in(facts: dict) -> set[str]:
    names = set(facts.get("current_matchup", {}).get("players", {}))
    for comp in facts.get("other_comparisons", []):
        names |= set(comp["players"])
    return names


def engine_picks(facts: dict) -> set[str]:
    """Every player the engine chose; recommending anyone else in play is a contradiction."""
    picks = {facts["current_matchup"]["pick"]} if "current_matchup" in facts else set()
    return picks | {c["pick"] for c in facts.get("other_comparisons", [])}


def judge(client, case: Case, answer: str, facts: dict) -> dict:
    from google.genai import types
    waivers = [w["name"] for w in facts.get("waiver_finds", [])]
    extra = f"waiver finds this week: {', '.join(waivers)}" if waivers else "none"
    prompt = JUDGE_PROMPT.format(players=", ".join(sorted(players_in(facts))), extra=extra,
                                 good=case.good_answer or "Directly answers the question.",
                                 question=case.question, answer=answer)
    try:
        reply = client.models.generate_content(
            model=JUDGE_MODEL, contents=prompt,
            config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json"))
        return json.loads(reply.text)
    except Exception as e:  # a judge failure shouldn't sink the run; it's reported
        return {"recommends": "unknown", "relevance": None, "note": f"judge failed: {type(e).__name__}"}


def run_case(case: Case, data, client, models, use_judge: bool) -> dict:
    facts = facts_for(case, data)
    t0 = time.time()
    reply = coach.ask(facts, case.question, client=client, models=models)
    seconds = round(time.time() - t0, 2)

    text = reply.text
    caught = [r for m, r in reply.rejected if "numbers not in the engine" in r]
    errors = [f"{m}: {r}" for m, r in reply.rejected if r.startswith("error")]
    words = len(text.split())
    keyword_ok = not case.expect_words or any(w.lower() in text.lower() for w in case.expect_words)
    length_ok = case.max_words is None or words <= case.max_words

    verdict = judge(client, case, text, facts) if use_judge else {}
    recommends = (verdict.get("recommends") or "none").strip()
    contradicts = recommends in players_in(facts) - engine_picks(facts)
    relevance = verdict.get("relevance")
    relevant = relevance is None or relevance >= 4

    checks = {
        "answered_by_ai": reply.source != "template",
        "numbers_verified": not coach.unsupported_numbers(text, facts, case.question),
        "agrees_with_engine": not contradicts,
        "on_topic": keyword_ok and relevant,
        "length_ok": length_ok,
        "no_internal_terms": not any(t in text for t in INTERNAL_TERMS),
    }
    return {
        "id": case.id, "mode": case.mode, "players": list(case.players), "question": case.question,
        "answer": text, "source": reply.source, "seconds": seconds, "words": words,
        "invented_numbers_caught": caught, "model_errors": errors,
        "judge": verdict, "engine_picks": sorted(engine_picks(facts)),
        "checks": checks, "passed": all(checks.values()),
    }


def summarize(results: list[dict]) -> dict:
    n = len(results)
    pct = lambda k: round(100 * sum(r["checks"][k] for r in results) / n)
    times = sorted(r["seconds"] for r in results if r["source"] != "template")
    sources = {}
    for r in results:
        sources[r["source"]] = sources.get(r["source"], 0) + 1
    return {
        "cases": n,
        "passed": sum(r["passed"] for r in results),
        **{k: pct(k) for k in results[0]["checks"]},
        "answers_with_invented_numbers_caught": sum(bool(r["invented_numbers_caught"]) for r in results),
        "median_seconds": times[len(times) // 2] if times else None,
        "slowest_seconds": times[-1] if times else None,
        "sources": sources,
    }


def write_report(summary: dict, results: list[dict], meta: dict, path: Path) -> None:
    s = summary
    yes = lambda b: "✅" if b else "❌"
    lines = [
        "# Coach evals",
        "",
        f"Run {meta['run_at']} · stats through {meta['snapshot']} · models: {', '.join(meta['models'])}"
        f" · judge: {meta['judge'] or 'off'}",
        "",
        f"**{s['passed']} / {s['cases']} cases passed.**",
        "",
        "| Check | Score |",
        "|---|---|",
        f"| Numbers in the final answer all come from the engine | {s['numbers_verified']}% |",
        f"| Agrees with the engine's pick (judged) | {s['agrees_with_engine']}% |",
        f"| Answers the question asked | {s['on_topic']}% |",
        f"| Answered by Gemini (not the fallback template) | {s['answered_by_ai']}% |",
        f"| Right length | {s['length_ok']}% |",
        f"| No internal prompt terms leaked (e.g. \"FACTS\") | {s['no_internal_terms']}% |",
        f"| Answers where the model tried to invent a number (caught, retried) | "
        f"{s['answers_with_invented_numbers_caught']} of {s['cases']} |",
        f"| Speed | median {s['median_seconds']}s, slowest {s['slowest_seconds']}s |",
        f"| Who answered | {', '.join(f'{k}: {v}' for k, v in s['sources'].items())} |",
        "",
        "## Every case",
        "",
        "| Case | Question | Answered by | Time | Numbers | Agrees | On topic | Pass |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        c = r["checks"]
        lines.append(f"| `{r['id']}` | {r['question']} | {r['source']} | {r['seconds']}s | "
                     f"{yes(c['numbers_verified'])} | {yes(c['agrees_with_engine'])} | "
                     f"{yes(c['on_topic'] and c['length_ok'])} | {yes(r['passed'])} |")
    failures = [r for r in results if not r["passed"] or r["invented_numbers_caught"]]
    if failures:
        lines += ["", "## Worth a look", ""]
        for r in failures:
            failed = [k for k, v in r["checks"].items() if not v]
            lines += [f"### `{r['id']}`: {r['question']}",
                      f"{' vs '.join(r['players'])} · engine picked: {', '.join(r['engine_picks'])}",
                      f"- Failed: {', '.join(failed) or 'none (passed)'}"]
            if r["invented_numbers_caught"]:
                lines.append(f"- Caught and retried: {'; '.join(r['invented_numbers_caught'])}")
            if r["judge"]:
                lines.append(f"- Judge: recommends {r['judge'].get('recommends')}, relevance "
                             f"{r['judge'].get('relevance')}, {r['judge'].get('note')}")
            lines += ["", "> " + r["answer"].replace("\n", "\n> "), ""]
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="only run the first N cases")
    ap.add_argument("--models", help="comma-separated model chain (default: the app's)")
    ap.add_argument("--no-judge", action="store_true", help="skip the LLM judge")
    ap.add_argument("--pace", type=float, default=4.5, help="seconds between cases (free-tier rate limit)")
    args = ap.parse_args()

    client = coach.make_client(load_key())
    models = args.models.split(",") if args.models else coach.MODELS
    data = load_data()
    cases = build_cases(data)[: args.limit]

    results = []
    for i, case in enumerate(cases, 1):
        r = run_case(case, data, client, models, use_judge=not args.no_judge)
        results.append(r)
        print(f"[{i:2}/{len(cases)}] {'PASS' if r['passed'] else 'FAIL'}  {r['source']:<24} "
              f"{r['seconds']:>5}s  {case.id}  {case.question}", flush=True)
        if i < len(cases):
            time.sleep(args.pace)

    meta = {"run_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "snapshot": load_meta()["snapshot_date"],
            "models": models, "judge": None if args.no_judge else JUDGE_MODEL}
    summary = summarize(results)
    (ROOT / "results").mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    (ROOT / "results" / f"{stamp}.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "results": results}, indent=1, ensure_ascii=False))
    write_report(summary, results, meta, ROOT / "REPORT.md")
    print(f"\n{summary['passed']}/{summary['cases']} passed · report: evals/REPORT.md")


if __name__ == "__main__":
    main()
