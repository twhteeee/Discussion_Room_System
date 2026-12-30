import Icon from './Icon'
import { useNow } from './useNow'

const TONE_ICON = { good: 'check', wait: 'clock', bad: 'alert' }

/** A status label. The icon and the words carry the meaning, not only the colour. */
export function Tag({ text, tone = '' }) {
  return <span className={`tag ${tone}`}>{TONE_ICON[tone] && <Icon name={TONE_ICON[tone]} size={15} />}{text}</span>
}

export function ErrorNote({ children }) {
  return children ? <p className="error" role="alert"><Icon name="alert" />{children}</p> : null
}

export function Skeleton({ rows = 3 }) {
  return (
    <div className="skeletons" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton" />)}
    </div>
  )
}

export function Empty({ icon, title, children }) {
  return (
    <div className="empty">
      <Icon name={icon} size={36} />
      <h2>{title}</h2>
      {children}
    </div>
  )
}

/** Time left: "2 days 3 h", "2 h 05 min" or "09:41". */
export function Countdown({ to }) {
  const left = Math.max(Math.ceil((new Date(to) - useNow()) / 1000), 0)
  const [d, h, m, s] = [Math.floor(left / 86400), Math.floor(left / 3600) % 24, Math.floor(left / 60) % 60, left % 60]
  const two = (n) => String(n).padStart(2, '0')
  if (d) return <span className="count">{d} {d === 1 ? 'day' : 'days'} {h} h</span>
  if (h) return <span className="count">{h} h {two(m)} min</span>
  return <span className="count" role="timer">{two(m)}:{two(s)}</span>
}

export function Segments({ label, value, options, onChange }) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>
      ))}
    </div>
  )
}

/** The door of the room: it swings open when the student can go in. */
export function Door({ open = false }) {
  return (
    <div className={open ? 'door open' : 'door'} aria-hidden="true">
      <div className="door-light" />
      <div className="door-leaf"><span className="door-window" /><span className="door-knob" /></div>
    </div>
  )
}

export function Pager({ data, setPage }) {
  if (!data || data.pages < 2) return null
  return (
    <div className="pager">
      <button disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>Newer</button>
      <span>Page {data.page} of {data.pages}</span>
      <button disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Older</button>
    </div>
  )
}
