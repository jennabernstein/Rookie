// Two small hand-rolled SVG charts. No chart library: they're simple, and it keeps the bundle small.

const W = 640
const H = 220
const PAD = { top: 16, right: 16, bottom: 28, left: 36 }

interface Series {
  name: string
  values: number[]
  side: 'a' | 'b'
}

/** Fantasy points in each recent game, one line per player. */
export function RecentGames({ series }: { series: Series[] }) {
  const all = series.flatMap((s) => s.values)
  if (!all.length) return null
  const max = Math.ceil(Math.max(...all) / 10) * 10 || 10
  const n = Math.max(...series.map((s) => s.values.length))
  const x = (i: number) => PAD.left + (n > 1 ? (i / (n - 1)) * (W - PAD.left - PAD.right) : 0)
  const y = (v: number) => PAD.top + (1 - v / max) * (H - PAD.top - PAD.bottom)
  const ticks = [0, max / 2, max]

  return (
    <figure className="chart">
      <figcaption>Fantasy points, game by game (oldest → newest)</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Fantasy points per recent game for both players">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="grid" />
            <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" className="tick">{t}</text>
          </g>
        ))}
        {series.map((s) => {
          // Align each player's games to the right, so "most recent" lines up.
          const offset = n - s.values.length
          const pts = s.values.map((v, i) => `${x(i + offset)},${y(v)}`).join(' ')
          return (
            <g key={s.name} className={`series side-${s.side}`}>
              <polyline points={pts} />
              {s.values.map((v, i) => (
                <circle key={i} cx={x(i + offset)} cy={y(v)} r={3}>
                  <title>{`${s.name}: ${v} pts`}</title>
                </circle>
              ))}
            </g>
          )
        })}
      </svg>
      <Legend series={series} />
    </figure>
  )
}

/** Where each player's fantasy points per game come from, stat by stat. */
export function PointsBreakdown({ breakdown, names }: { breakdown: Record<string, Record<string, number>>; names: [string, string] }) {
  const stats = Object.keys(breakdown[names[0]] ?? {}).filter((s) => names.some((n) => breakdown[n][s] !== 0))
  const max = Math.max(1, ...stats.flatMap((s) => names.map((n) => Math.abs(breakdown[n][s]))))
  return (
    <figure className="chart">
      <figcaption>Where the points come from (per game)</figcaption>
      <div className="bars">
        {stats.map((stat) => (
          <div className="bar-row" key={stat}>
            <span className="bar-label">{stat}</span>
            <div className="bar-pair">
              {names.map((n, i) => {
                const v = breakdown[n][stat]
                return (
                  <div key={n} className={`bar side-${i ? 'b' : 'a'}${v < 0 ? ' neg' : ''}`}
                       style={{ width: `${(Math.abs(v) / max) * 100}%` }} title={`${n}: ${v}`}>
                    <span>{v}</span>
                  </div>
                )
              })}
            </div>
          </div>
        ))}
      </div>
      <Legend series={names.map((name, i) => ({ name, side: i ? 'b' : 'a', values: [] }))} />
    </figure>
  )
}

function Legend({ series }: { series: Series[] }) {
  return (
    <div className="legend">
      {series.map((s) => <span key={s.name} className={`side-${s.side}`}>● {s.name}</span>)}
    </div>
  )
}
