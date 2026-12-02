import { useEffect, useMemo, useState } from 'react'
import {
  askCoach, compare, getMeta, getPlayers,
  type CompareResponse, type League, type Meta, type PlayerRow,
} from './api/client'
import { CoachPanel, type Turn } from './components/CoachPanel'
import { ComparePage } from './components/ComparePage'
import { PlayersPage } from './components/PlayersPage'

type Tab = 'compare' | 'players'

const EXPLAIN = 'Explain this pick to me in plain English.' // same question as the Streamlit button

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [bootError, setBootError] = useState<string | null>(null)

  // League settings. Rookie mode ignores everything but `pro`.
  const [pro, setPro] = useState(false)
  const [preset, setPreset] = useState('')
  const [week, setWeek] = useState<string | null>(null)
  const [teams, setTeams] = useState(12)
  const league: League = useMemo(() => ({ pro, preset: pro ? preset : '', week: pro ? week : null, teams }),
                                 [pro, preset, week, teams])

  const [tab, setTab] = useState<Tab>('compare')
  const [rows, setRows] = useState<PlayerRow[]>([])
  const [matchup, setMatchup] = useState<[string, string]>(['Luka Dončić', 'Victor Wembanyama'])
  const [result, setResult] = useState<CompareResponse | null>(null)
  const [compareError, setCompareError] = useState<string | null>(null)
  const [comparing, setComparing] = useState(false)

  const [coachOpen, setCoachOpen] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])
  const [asking, setAsking] = useState(false)
  const [remaining, setRemaining] = useState<number | null>(null)

  // Startup: weeks, presets and limits.
  useEffect(() => {
    getMeta()
      .then((m) => {
        setMeta(m)
        setPreset(Object.keys(m.scoring_presets)[0] ?? '')
        setTeams(m.default_teams)
      })
      .catch((e: Error) => setBootError(e.message))
  }, [])

  // The player list (names for the pickers, rows for the table) follows the league settings.
  useEffect(() => {
    if (!meta) return
    let live = true
    getPlayers(league).then((r) => live && setRows(r)).catch(() => {})
    return () => { live = false }
  }, [meta, league])

  // The verdict follows the matchup and the league settings. Ignore answers to stale requests.
  useEffect(() => {
    if (!meta) return
    let live = true
    setComparing(true)
    compare(league, ...matchup)
      .then((r) => { if (live) { setResult(r); setCompareError(null) } })
      .catch((e: Error) => live && setCompareError(e.message))
      .finally(() => live && setComparing(false))
    return () => { live = false }
  }, [meta, league, matchup])

  const names = useMemo(() => rows.map((r) => r.name).sort((a, b) => a.localeCompare(b)), [rows])
  const shownPair = result ? (Object.keys(result.result.players) as [string, string]) : null

  async function ask(question: string) {
    setCoachOpen(true)
    const history = turns.map(({ role, text }) => ({ role, text }))
    setTurns((t) => [...t, { role: 'user', text: question }])
    setAsking(true)
    try {
      const reply = await askCoach(league, question, history, tab === 'compare' ? shownPair : null)
      setTurns((t) => [...t, { role: 'assistant', text: reply.text, source: reply.source }])
      setRemaining(reply.remaining)
    } catch (e) {
      setTurns((t) => [...t, { role: 'assistant', text: `_${(e as Error).message}_`, source: 'error' }])
    } finally {
      setAsking(false)
    }
  }

  if (bootError) {
    return <main className="page"><p className="error">Can't reach the Rookie API: {bootError}. Is it running on port 8000?</p></main>
  }

  return (
    <div className={`layout${coachOpen ? ' with-coach' : ''}`}>
      <main className="page">
        <header className="brand">
          <h1>ROOKIE<span>.</span></h1>
          <p>Fantasy basketball, <b>explained</b>. The engine decides; the AI explains.</p>
        </header>

        <div className="mode" role="radiogroup" aria-label="Mode">
          {([['🌱 Rookie', false], ['🏆 Pro', true]] as const).map(([label, value]) => (
            <button key={label} role="radio" aria-checked={pro === value} className={pro === value ? 'on' : ''}
                    onClick={() => setPro(value)}>{label}</button>
          ))}
        </div>

        {pro && meta && (
          <div className="settings">
            <label className="field">
              <span>Scoring style</span>
              <select value={preset} onChange={(e) => setPreset(e.target.value)}>
                {Object.keys(meta.scoring_presets).map((p) => <option key={p}>{p}</option>)}
              </select>
            </label>
            <label className="field">
              <span>Week</span>
              <select value={week ?? meta.weeks[0]?.monday} onChange={(e) => setWeek(e.target.value)}>
                {meta.weeks.map((w) => (
                  <option key={w.monday} value={w.monday}>{weekLabel(w.monday, w.sunday, w.is_current)}</option>
                ))}
              </select>
            </label>
            <label className="field small">
              <span>League size</span>
              <input type="number" min={6} max={20} value={teams}
                     onChange={(e) => setTeams(Math.min(20, Math.max(6, Number(e.target.value) || 12)))} />
            </label>
          </div>
        )}

        {meta && (
          <p className="muted small">📊 NBA stats through {longDate(meta.snapshot_date)} · {rows.length} players</p>
        )}

        <nav className="tabs">
          <button className={tab === 'compare' ? 'on' : ''} onClick={() => setTab('compare')}>⚖️ Compare</button>
          <button className={tab === 'players' ? 'on' : ''} onClick={() => setTab('players')}>📋 All Players</button>
        </nav>

        {tab === 'compare' ? (
          <ComparePage names={names} playerA={matchup[0]} playerB={matchup[1]}
                       onChange={(a, b) => setMatchup([a, b])}
                       data={result} error={compareError} loading={comparing} pro={pro}
                       onExplain={() => ask(EXPLAIN)} />
        ) : (
          <PlayersPage rows={rows} pro={pro} />
        )}
      </main>

      {coachOpen ? (
        <CoachPanel turns={turns} busy={asking} remaining={remaining}
                    verdict={tab === 'compare' ? result?.result ?? null : null} pro={pro}
                    onAsk={ask} onClose={() => setCoachOpen(false)} />
      ) : (
        <button className="coach-open" onClick={() => setCoachOpen(true)}>✨ Ask the coach</button>
      )}
    </div>
  )
}

const fmt = (iso: string, opts: Intl.DateTimeFormatOptions) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', opts)
const longDate = (iso: string) => fmt(iso, { month: 'short', day: 'numeric', year: 'numeric' })
const weekLabel = (mon: string, sun: string, current: boolean) =>
  `${fmt(mon, { month: 'short', day: 'numeric' })} – ${fmt(sun, { month: 'short', day: 'numeric' })}${current ? ' (this week)' : ''}`
