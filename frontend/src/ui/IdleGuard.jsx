import { useCallback, useEffect, useRef, useState } from 'react'
import { lastUse, markUse, useNotSent as hasUnsentUse } from '../activity'
import { api } from '../api'
import { useAuth } from '../auth'

const WARN = 120         // seconds before the end

/** Warns before the login ends because nobody uses the website, then logs out. */
export default function IdleGuard() {
  const { user, logout } = useAuth()
  const [left, setLeft] = useState(null)
  const dialog = useRef(null)
  const limit = user.idle_seconds
  const warn = left !== null

  const check = useCallback(() => {
    const seconds = Math.ceil(limit - (Date.now() - lastUse()) / 1000)
    if (seconds <= 0) logout(`You were logged out because the website was not used for ${Math.round(limit / 60)} minutes.`)
    else setLeft(seconds <= Math.min(WARN, limit / 2) ? seconds : null)
    if (hasUnsentUse()) api.get('/auth/me/').catch(() => {})
  }, [limit, logout])

  useEffect(() => {
    const timer = setInterval(check, 1000)
    return () => clearInterval(timer)
  }, [check])

  useEffect(() => {
    if (warn) dialog.current.showModal()
  }, [warn])

  if (!warn) return null
  const stay = () => { markUse(); check() }
  return (
    <dialog ref={dialog} onClose={stay} aria-labelledby="idle">
      <form method="dialog">
        <h2 id="idle">Are you still there?</h2>
        <p>For your safety, you will be logged out in <strong>{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</strong>.</p>
        <div className="actions"><button>Stay logged in</button></div>
      </form>
    </dialog>
  )
}
