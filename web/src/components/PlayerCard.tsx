import { headshot, type PlayerProfile } from '../api/client'

interface Props {
  name: string
  profile: PlayerProfile
  playerId: number
  side: 'a' | 'b'
  isPick: boolean
  pro: boolean
}

const TREND = { 'heating up': 'up', 'cooling off': 'down', steady: 'flat' } as const
const ARROW = { up: '▲', down: '▼', flat: '●' } as const

export function PlayerCard({ name, profile: p, playerId, side, isPick, pro }: Props) {
  const trend = TREND[p.trend_label]
  return (
    <article className={`card side-${side}${isPick ? ' pick' : ''}`}>
      <div className="card-photo">
        <img src={headshot(playerId)} alt="" onError={(e) => (e.currentTarget.style.visibility = 'hidden')} />
        {isPick && <span className="badge">Start</span>}
      </div>
      <div className="card-body">
        <h3>{name}</h3>
        <p className="meta">
          {p.team} · {p.position} · {p.games_played} games
          {pro && p.status && p.status !== 'Active' ? <span className="status"> · {p.status}</span> : null}
        </p>
        <div className="big">
          {pro && p.week_projection != null ? (
            <>
              {p.week_projection.toFixed(1)}
              <small>pts this week · {p.games_week} games</small>
            </>
          ) : (
            <>
              {p.projection.toFixed(1)}
              <small>projected pts / game</small>
            </>
          )}
        </div>
        <span className={`trend ${trend}`}>
          {ARROW[trend]} {p.trend_label} · last {p.recent_games}: {p.recent_fpts.toFixed(1)}
        </span>
        {p.floor != null && p.ceiling != null && (
          <p className="range">
            Usually {p.floor.toFixed(0)}–{p.ceiling.toFixed(0)} pts
          </p>
        )}
      </div>
    </article>
  )
}
