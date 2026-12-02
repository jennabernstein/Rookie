import { useId } from 'react'
import type { CompareResponse } from '../api/client'
import { PointsBreakdown, RecentGames } from './Charts'
import { PlayerCard } from './PlayerCard'

interface Props {
  names: string[]
  playerA: string
  playerB: string
  onChange: (a: string, b: string) => void
  data: CompareResponse | null
  error: string | null
  loading: boolean
  pro: boolean
  onExplain: () => void
}

export function ComparePage({ names, playerA, playerB, onChange, data, error, loading, pro, onExplain }: Props) {
  const r = data?.result
  const [a, b] = r ? (Object.keys(r.players) as [string, string]) : [playerA, playerB]

  return (
    <section>
      <div className="pickers">
        <PlayerInput label="🟠 Player 1" value={playerA} names={names} onPick={(v) => onChange(v, playerB)} />
        <span className="vs">vs</span>
        <PlayerInput label="🔵 Player 2" value={playerB} names={names} onPick={(v) => onChange(playerA, v)} />
      </div>

      {error && <p className="error">{error}</p>}
      {loading && !r && <p className="muted">Crunching the numbers…</p>}

      {r && data && (
        <div className={loading ? 'stale' : undefined}>
          <div className={`verdict ${r.pick === a ? 'side-a' : 'side-b'}`}>
            <div>
              <span className="eyebrow">{r.verdict === 'toss-up' ? 'Toss-up, slight lean' : 'Clear edge'}</span>
              <h2>Start {r.pick}</h2>
              <p>{r.pick_reason}</p>
            </div>
            <button className="explain" onClick={onExplain}>✨ Explain this pick</button>
          </div>

          {r.warnings.map((w) => <p className="warning" key={w}>⚠️ {w}</p>)}

          <div className="cards">
            {[a, b].map((n, i) => (
              <PlayerCard key={n} name={n} profile={r.players[n]} playerId={data.player_ids[n]}
                          side={i ? 'b' : 'a'} isPick={r.pick === n} pro={pro} />
            ))}
          </div>

          <h4 className="section">Head to head</h4>
          <div className="tape">
            <div className="tape-head"><span className="a">{a}</span><span /><span className="b">{b}</span></div>
            {r.factors.map((f) => (
              <div className="tape-row" key={f.factor}>
                <span className={`v${f.winner === a ? ' win-a' : ''}`}>{fmt(f.factor, f.values[a])}</span>
                <span className="f">{f.factor}</span>
                <span className={`v right${f.winner === b ? ' win-b' : ''}`}>{fmt(f.factor, f.values[b])}</span>
              </div>
            ))}
          </div>

          <div className="charts">
            <RecentGames series={[a, b].map((n, i) => ({ name: n, values: data.recent_games[n], side: i ? 'b' : 'a' }))} />
            <PointsBreakdown breakdown={data.points_breakdown} names={[a, b]} />
          </div>

          <details className="method">
            <summary>How Rookie decides</summary>
            <p>{r.method}</p>
          </details>
        </div>
      )}
    </section>
  )
}

function fmt(factor: string, v: number | undefined) {
  if (v == null) return '–'
  return factor.startsWith('Availability') ? `${Math.round(v * 100)}%` : v.toFixed(1)
}

function PlayerInput({ label, value, names, onPick }: { label: string; value: string; names: string[]; onPick: (v: string) => void }) {
  const id = useId()
  return (
    <label className="field grow">
      <span>{label}</span>
      {/* Commit only an exact name from the list, so half-typed names don't fire requests. */}
      <input list={id} defaultValue={value} key={value} placeholder="Type a name…"
             onChange={(e) => names.includes(e.target.value) && onPick(e.target.value)}
             onFocus={(e) => e.target.select()} />
      <datalist id={id}>{names.map((n) => <option key={n} value={n} />)}</datalist>
    </label>
  )
}
