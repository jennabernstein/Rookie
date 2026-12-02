import { useMemo, useState } from 'react'
import type { PlayerRow } from '../api/client'

const SHOWN = 100

export function PlayersPage({ rows, pro }: { rows: PlayerRow[]; pro: boolean }) {
  const [query, setQuery] = useState('')
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return q ? rows.filter((r) => r.name.toLowerCase().includes(q) || r.team.toLowerCase().includes(q)) : rows
  }, [rows, query])

  return (
    <section>
      <label className="field">
        <span>Search by name or team</span>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. Wembanyama or LAL" />
      </label>
      <p className="muted">
        {pro ? 'Ranked by projected points this week.' : 'Ranked by fantasy points per game.'}{' '}
        {filtered.length > SHOWN ? `Showing the top ${SHOWN} of ${filtered.length}.` : `${filtered.length} players.`}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>Player</th><th>Team</th><th>Pos</th>
              {pro && <><th>This week</th><th>Games</th><th>VOR</th><th>Status</th></>}
              <th>FPTS</th><th>PTS</th><th>REB</th><th>AST</th><th>STL</th><th>BLK</th><th>TOV</th><th>MIN</th>
            </tr>
          </thead>
          <tbody>
            {filtered.slice(0, SHOWN).map((r, i) => (
              <tr key={r.player_id}>
                <td className="muted">{i + 1}</td>
                <td className="name">{r.name}</td>
                <td>{r.team}</td>
                <td>{r.position}</td>
                {pro && (
                  <>
                    <td className="strong">{n(r.week_projection)}</td>
                    <td>{r.games_week}</td>
                    <td>{n(r.vor)}</td>
                    <td className={r.status && r.status !== 'Active' ? 'warn' : 'muted'}>{r.status}</td>
                  </>
                )}
                <td className="strong">{n(r.fpts)}</td>
                <td>{n(r.pts)}</td><td>{n(r.reb)}</td><td>{n(r.ast)}</td>
                <td>{n(r.stl)}</td><td>{n(r.blk)}</td><td>{n(r.tov)}</td><td>{n(r.minutes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

const n = (v: number | null | undefined) => (v == null ? '–' : v.toFixed(1))
