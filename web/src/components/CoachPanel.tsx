import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { ChatMessage, Verdict } from '../api/client'
import { Markdown } from './Markdown'

export interface Turn extends ChatMessage {
  source?: string
}

interface Props {
  turns: Turn[]
  busy: boolean
  remaining: number | null
  verdict: Verdict | null
  pro: boolean
  onAsk: (question: string) => void
  onClose: () => void
}

/** Starter questions that fit the mode and name the current pick. */
function starters(verdict: Verdict | null, pro: boolean): string[] {
  if (!verdict) {
    return ['How does fantasy scoring work?', 'What makes a good fantasy player?',
            'What is the waiver wire?', 'How do I set a good lineup?']
  }
  const pick = verdict.pick.split(' ').slice(1).join(' ') || verdict.pick
  return pro
    ? [`Why start ${pick} this week?`, 'Do back-to-backs matter here?',
       'Who are good waiver pickups this week?', 'What is value over replacement?']
    : [`Why start ${pick}?`, 'Which one is the safer start?',
       'What do floor and ceiling mean?', 'How does fantasy scoring work?']
}

const norm = (q: string) => q.toLowerCase().replace(/[?!.\s]+$/, '').trim()

export function CoachPanel({ turns, busy, remaining, verdict, pro, onAsk, onClose }: Props) {
  const [draft, setDraft] = useState('')
  const scroller = useRef<HTMLDivElement>(null)
  const asked = new Set(turns.filter((t) => t.role === 'user').map((t) => norm(t.text)))
  const suggestions = starters(verdict, pro).filter((q) => !asked.has(norm(q)))

  // After each new question or answer, bring the newest question to the top of the
  // message area, so a long answer reads from its start.
  useEffect(() => {
    const box = scroller.current
    const questions = box?.querySelectorAll<HTMLElement>('.msg.user')
    const last = questions?.[questions.length - 1]
    if (box && last) box.scrollTo({ top: last.offsetTop - 8, behavior: 'smooth' })
  }, [turns.length])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const q = draft.trim()
    if (!q || busy) return
    setDraft('')
    onAsk(q)
  }

  return (
    <aside className="coach" aria-label="Ask the coach">
      <header>
        <h2>✨ Ask the coach</h2>
        <button className="icon" onClick={onClose} aria-label="Close the coach">✕</button>
      </header>
      <p className="muted small">
        Rookie's engine picks; the coach explains it in plain English, using only Rookie's numbers.
      </p>

      <div className="msgs" ref={scroller}>
        {turns.map((t, i) => (
          <div key={i} className={`msg ${t.role}`}>
            {t.role === 'assistant' ? <Markdown text={t.text} /> : t.text}
            {t.source === 'template' && <span className="src">Rookie's built-in summary (AI unavailable)</span>}
          </div>
        ))}
        {busy && <div className="msg assistant thinking">Thinking…</div>}
      </div>

      {suggestions.length > 0 && (
        <div className="chips">
          {suggestions.map((q) => (
            <button key={q} className="chip" disabled={busy} onClick={() => onAsk(q)}>{q}</button>
          ))}
        </div>
      )}

      <form onSubmit={submit}>
        <input value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={500} disabled={busy}
               placeholder={turns.length ? 'Ask a follow-up…' : 'Ask anything, e.g. "Should I start LeBron?"'} />
        <button type="submit" disabled={busy || !draft.trim()}>Ask</button>
      </form>
      {remaining != null && remaining <= 5 && (
        <p className="muted small">{remaining} AI answers left today</p>
      )}
    </aside>
  )
}
