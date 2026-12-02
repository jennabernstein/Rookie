"""Visual building blocks for the Rookie app: styles, cards, charts.

Kept separate from app.py so the page file reads like a layout, and all the
look-and-feel decisions live in one place.
"""

from html import escape

import altair as alt
import pandas as pd
import streamlit as st

# One color per side, used everywhere (cards, tape, charts) so users can track
# "orange = Player 1, cyan = Player 2" without a legend.
COLOR_A = "#FF6B2C"
COLOR_B = "#2EC4F1"
MUTED = "#8A94A8"

HEADSHOT_URL = "https://cdn.nba.com/headshots/nba/latest/1040x760/{}.png"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;600;800&display=swap');

.block-container { padding-top: 4.5rem; max-width: 1200px; }
header[data-testid="stHeader"] { background: transparent; }  /* don't cover the logo */
h1, h2, h3, h4 { letter-spacing: -0.01em; }

/* Hero */
.rk-hero { display:flex; align-items:baseline; gap:1.25rem; flex-wrap:wrap;
  padding: 0 0 1rem; border-bottom: 1px solid #1F2A40; margin-bottom: 0.5rem; }
.rk-logo { font-family:'Archivo Black', Impact, sans-serif; font-size:3rem; line-height:1.15; padding-top:0.1em;
  letter-spacing:0.02em; color:#fff; }
.rk-logo span { color:#FF6B2C; }
.rk-tag { font-family:Inter, sans-serif; color:#8A94A8; font-size:1rem; }
.rk-tag b { color:#E8ECF4; font-weight:600; }

/* Section labels */
.rk-section { font-family:Inter, sans-serif; font-weight:800; font-size:0.8rem;
  letter-spacing:0.14em; text-transform:uppercase; color:#8A94A8; margin:2rem 0 0.25rem; }
.rk-sub { color:#8A94A8; font-size:0.9rem; margin-bottom:0.75rem; }

/* Verdict banner */
.rk-verdict { border-radius:16px; padding:1.25rem 1.5rem; margin:0.5rem 0 1rem;
  background: linear-gradient(100deg, var(--accent) 0%, #151E31 75%);
  display:flex; justify-content:space-between; align-items:center; gap:1rem; flex-wrap:wrap; }
.rk-verdict .lbl { font-family:Inter, sans-serif; font-weight:800; font-size:0.75rem;
  letter-spacing:0.16em; text-transform:uppercase; color:rgba(255,255,255,0.85); }
.rk-verdict .big { font-family:'Archivo Black', Impact, sans-serif; font-size:2.1rem;
  line-height:1.1; color:#fff; text-transform:uppercase; }
.rk-verdict .why { color:rgba(255,255,255,0.9); font-size:0.95rem; margin-top:0.2rem; }
.rk-chip { font-family:Inter, sans-serif; font-weight:800; font-size:0.75rem; letter-spacing:0.1em;
  text-transform:uppercase; padding:0.4rem 0.8rem; border-radius:999px;
  background:rgba(11,18,32,0.55); color:#fff; white-space:nowrap; }

/* Player cards */
.rk-card { position:relative; background:#151E31; border-radius:16px; overflow:hidden;
  border-top: 4px solid var(--accent); }
.rk-photo { height:170px; background-size: contain, cover; background-repeat:no-repeat;
  background-position: center bottom, center; }
.rk-body { padding:0.9rem 1.2rem 1.1rem; }
.rk-name { font-family:'Archivo Black', Impact, sans-serif; font-size:1.45rem; color:#fff; line-height:1.15; }
.rk-meta { color:#8A94A8; font-size:0.85rem; margin:0.15rem 0 0.8rem; }
.rk-stats { display:grid; grid-template-columns: repeat(3, 1fr); gap:0.5rem; }
.rk-num { font-family:'Archivo Black', Impact, sans-serif; font-size:1.9rem; line-height:1; color:#fff; }
.rk-num.hl { color: var(--accent); }
.rk-lbl { color:#8A94A8; font-size:0.72rem; text-transform:uppercase; letter-spacing:0.08em; margin-top:0.25rem; }
.rk-trend { display:inline-block; margin:0.9rem 0.3rem 0 0; font-size:0.8rem; font-weight:600;
  padding:0.25rem 0.6rem; border-radius:999px; background:#0B1220; }
.rk-trend.up { color:#4ADE80; } .rk-trend.down { color:#F87171; } .rk-trend.flat { color:#8A94A8; }
.rk-badge { position:absolute; top:12px; right:12px; background:var(--accent); color:#0B1220;
  font-family:Inter, sans-serif; font-weight:800; font-size:0.7rem; letter-spacing:0.14em;
  padding:0.3rem 0.65rem; border-radius:999px; }

/* Tale of the tape */
.rk-tape { background:#151E31; border-radius:16px; padding:0.4rem 1.2rem; }
.rk-row { display:grid; grid-template-columns: 1fr 1.6fr 1fr; align-items:center;
  padding:0.7rem 0; border-bottom:1px solid #1F2A40; }
.rk-row:last-child { border-bottom:none; }
.rk-row .v { font-family:'Archivo Black', Impact, sans-serif; font-size:1.25rem; color:#56607A; }
.rk-row .v.a { text-align:left; } .rk-row .v.b { text-align:right; }
.rk-row .v.win-a { color:#FF6B2C; } .rk-row .v.win-b { color:#2EC4F1; }
.rk-row .f { text-align:center; color:#C9D1E0; font-size:0.9rem; font-weight:600; }
.rk-row .f small { display:block; color:#8A94A8; font-weight:400; font-size:0.75rem; }
.rk-tape-head { display:grid; grid-template-columns: 1fr 1.6fr 1fr; padding:0.6rem 0 0.2rem;
  font-weight:800; font-size:0.75rem; letter-spacing:0.1em; text-transform:uppercase; }
.rk-tape-head .a { color:#FF6B2C; } .rk-tape-head .b { color:#2EC4F1; text-align:right; }

/* Tabs */
button[data-baseweb="tab"] p { font-weight:600; font-size:0.95rem; }
</style>
"""

# Plain-English subtitles for each comparison factor.
FACTOR_HINTS = {
    "Projected fantasy points": "our estimate for next game",
    "Season average": "fantasy points per game this season",
    "Last 10 games average": "how they're playing lately",
    "Consistency (lower swing is steadier)": "game-to-game swing; lower = steadier",
    "Floor (worst recent game)": "worst game of the last 10",
    "Ceiling (best recent game)": "best game of the last 10",
    "Projected points this week": "per-game projection × expected games",
    "Games left this week": "unplayed games on their team's schedule",
    "Expected games played": "games left × how often they actually play",
    "Value over replacement": "points above the best free agent at their position",
    "Availability (share of team games played)": "1.0 = never misses a game",
    "Minutes trend (last 10 vs season)": "more minutes lately = bigger role",
}


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def hero() -> None:
    st.markdown(
        '<div class="rk-hero"><div class="rk-logo">ROOKIE<span>.</span></div>'
        '<div class="rk-tag"><b>Fantasy basketball, explained.</b> '
        'Every great manager was a rookie once.</div></div>',
        unsafe_allow_html=True,
    )


def section(title: str, subtitle: str = "") -> None:
    sub = f'<div class="rk-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="rk-section">{escape(title)}</div>{sub}', unsafe_allow_html=True)


def verdict_banner(result: dict, color: str) -> None:
    last_name = result["pick"].split(" ", 1)[-1]
    if result["verdict"] == "clear edge":
        label, chip = "Our pick", f"+{result['margin']} {result.get('margin_unit', 'pts / game')}"
    else:
        label, chip = "Toss-up · slight lean", "too close to call"
    st.markdown(
        f'<div class="rk-verdict" style="--accent:{color}">'
        f'<div><div class="lbl">{label}</div>'
        f'<div class="big">Start {escape(last_name)}</div>'
        f'<div class="why">{escape(result["pick_reason"])}</div></div>'
        f'<div class="rk-chip">{escape(chip)}</div></div>',
        unsafe_allow_html=True,
    )


def player_card(p: dict, player_id: int, color: str, is_pick: bool, pro: bool = False) -> None:
    # Two background layers: the headshot, and a gradient underneath that shows
    # through if the headshot ever fails to load.
    photo = (f"background-image: url('{HEADSHOT_URL.format(player_id)}'), "
             f"radial-gradient(circle at 50% 120%, {color}55, #151E31 70%);")
    trend = p["trend"]
    trend_cls = "up" if p["trend_label"] == "heating up" else "down" if p["trend_label"] == "cooling off" else "flat"
    arrow = "▲" if trend > 0 else "▼" if trend < 0 else "■"
    chips = [(f"{arrow} {abs(trend)} · {p['trend_label']}", trend_cls)]

    if pro:
        stats = [(p["week_projection"], "Pts this week"), (p["games_week"], "Games left"),
                 (p["projection"], "Per game")]
        chips.insert(0, (f"📅 {p['week_dates'] or 'no games left'}", "flat"))
        if p["status"] != "Active":
            chips.insert(0, (f"⚠️ {p['status']}", "down"))
    else:
        stats = [(p["projection"], "Projected"), (p["season_fpts"], "Season avg"),
                 (p["recent_fpts"], "Last 10 avg")]

    stat_html = "".join(
        f'<div><div class="rk-num{" hl" if i == 0 else ""}">{v:g}</div><div class="rk-lbl">{lbl}</div></div>'
        for i, (v, lbl) in enumerate(stats))
    chip_html = " ".join(f'<div class="rk-trend {cls}">{escape(text)}</div>' for text, cls in chips)
    badge = '<div class="rk-badge">START</div>' if is_pick else ""
    st.markdown(
        f'<div class="rk-card" style="--accent:{color}">{badge}'
        f'<div class="rk-photo" style="{photo}"></div>'
        f'<div class="rk-body">'
        f'<div class="rk-name">{escape(p["name"])}</div>'
        f'<div class="rk-meta">{escape(p["team"])} · {escape(str(p["position"]))} · '
        f'{p["games_played"]} games · {p["minutes"]} min/game</div>'
        f'<div class="rk-stats">{stat_html}</div>'
        f'{chip_html}'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def tale_of_the_tape(result: dict, name_a: str, name_b: str) -> None:
    def fmt(v):
        return "—" if v is None else f"{v}"

    rows = []
    for f in result["factors"]:
        win_a = " win-a" if f["winner"] == name_a else ""
        win_b = " win-b" if f["winner"] == name_b else ""
        hint = FACTOR_HINTS.get(f["factor"], "")
        title = f["factor"].split(" (")[0]
        rows.append(
            f'<div class="rk-row"><div class="v a{win_a}">{fmt(f[name_a])}</div>'
            f'<div class="f">{escape(title)}<small>{escape(hint)}</small></div>'
            f'<div class="v b{win_b}">{fmt(f[name_b])}</div></div>'
        )
    st.markdown(
        f'<div class="rk-tape"><div class="rk-tape-head"><div class="a">{escape(name_a)}</div>'
        f'<div></div><div class="b">{escape(name_b)}</div></div>{"".join(rows)}</div>',
        unsafe_allow_html=True,
    )


def _axis_style(chart: alt.Chart) -> alt.Chart:
    return (chart
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor="#1F2A40", domainColor="#1F2A40")
            .configure_legend(labelColor="#E8ECF4", titleColor=MUTED, orient="top"))


def points_breakdown_chart(breakdown: pd.DataFrame, name_a: str, name_b: str) -> alt.Chart:
    """Grouped horizontal bars: fantasy points from each stat, per player."""
    long = breakdown.reset_index(names="Stat").melt("Stat", var_name="Player", value_name="Fantasy pts")
    order = list(breakdown.index)
    chart = alt.Chart(long).mark_bar(cornerRadiusEnd=4, height=14).encode(
        y=alt.Y("Stat:N", sort=order, title=None, axis=alt.Axis(labelFontSize=13, labelPadding=8)),
        yOffset=alt.YOffset("Player:N", sort=[name_a, name_b]),
        x=alt.X("Fantasy pts:Q", title="Fantasy points per game from this stat"),
        color=alt.Color("Player:N", scale=alt.Scale(domain=[name_a, name_b], range=[COLOR_A, COLOR_B]),
                        title=None),
        tooltip=["Player", "Stat", "Fantasy pts"],
    ).properties(height=330)
    return _axis_style(chart)


def recent_games_chart(recent: pd.DataFrame, name_a: str, name_b: str) -> alt.Chart:
    """Line chart of fantasy points over the last 10 games."""
    long = recent.reset_index().melt("Game", var_name="Player", value_name="Fantasy pts").dropna()
    color = alt.Color("Player:N", scale=alt.Scale(domain=[name_a, name_b], range=[COLOR_A, COLOR_B]),
                      title=None)
    base = alt.Chart(long).encode(
        x=alt.X("Game:O", title="Game (oldest → newest)", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Fantasy pts:Q", title="Fantasy points"),
        color=color,
        tooltip=["Player", "Game", "Fantasy pts"],
    )
    chart = (base.mark_line(strokeWidth=3, interpolate="monotone")
             + base.mark_circle(size=70, opacity=1)).properties(height=300)
    return _axis_style(chart)
