// A typed client for the Rookie API. Every path, parameter and response shape comes from
// schema.d.ts, which is generated from the API itself (npm run gen:api), so if the backend
// changes a field, this app stops compiling instead of breaking at runtime.
import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

type Schemas = components['schemas']
export type Meta = Schemas['Meta']
export type PlayerRow = Schemas['PlayerRow']
export type CompareResponse = Schemas['CompareResponse']
export type Verdict = Schemas['Verdict']
export type PlayerProfile = Schemas['PlayerProfile']
export type CoachReply = Schemas['CoachReply']
export type ChatMessage = Schemas['ChatMessage']

/** The league settings every request carries. */
export interface League {
  pro: boolean
  preset: string
  week: string | null
  teams: number
}

// Empty base URL in dev: Vite proxies /api to the FastAPI server.
const api = createClient<paths>({ baseUrl: import.meta.env.VITE_API_URL ?? '' })

/** Turn an API error body into a readable message. */
function message(error: unknown): string {
  const detail = (error as { detail?: unknown })?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join('; ')
  return 'Something went wrong talking to the server.'
}

async function unwrap<T>(call: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  const { data, error } = await call
  if (error !== undefined || data === undefined) throw new Error(message(error))
  return data
}

const leagueQuery = (l: League) => ({
  pro: l.pro,
  preset: l.preset,
  teams: l.teams,
  ...(l.week ? { week: l.week } : {}),
})

export const getMeta = () => unwrap(api.GET('/api/meta'))

export const getPlayers = (league: League) =>
  unwrap(api.GET('/api/players', { params: { query: leagueQuery(league) } }))

export const compare = (league: League, playerA: string, playerB: string) =>
  unwrap(api.POST('/api/compare', { body: { ...league, player_a: playerA, player_b: playerB } }))

export const askCoach = (
  league: League,
  question: string,
  history: ChatMessage[],
  matchup: [string, string] | null,
) =>
  unwrap(
    api.POST('/api/coach', {
      body: {
        ...league,
        question,
        history,
        player_a: matchup?.[0] ?? null,
        player_b: matchup?.[1] ?? null,
      },
    }),
  )

export const headshot = (playerId: number) =>
  `https://cdn.nba.com/headshots/nba/latest/1040x760/${playerId}.png`
