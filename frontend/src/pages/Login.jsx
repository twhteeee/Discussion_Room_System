import { useState } from 'react'
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom'
import { api, errorText } from '../api'
import { useAuth } from '../auth'

function useSubmit(action) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await action(Object.fromEntries(new FormData(event.target)))
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setBusy(false)
    }
  }
  return { submit, busy, error: error && <p className="error" role="alert">{error}</p> }
}

export function Login() {
  const { user, setUser } = useAuth()
  const location = useLocation()
  const { submit, busy, error } = useSubmit(async (form) => {
    setUser((await api.post('/auth/login/', form)).data.user)
  })
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />
  return (
    <form className="narrow" onSubmit={submit}>
      <h1>Log in</h1>
      <label>UPM email<input name="email" type="email" autoComplete="email" required /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
      {error}
      <button disabled={busy}>Log in</button>
      <p>First time here? <Link to="/register">Create an account</Link></p>
    </form>
  )
}

export function Register() {
  const [sent, setSent] = useState(false)
  const { submit, busy, error } = useSubmit(async (form) => {
    await api.post('/auth/register/', form)
    setSent(true)
  })
  if (sent) {
    return (
      <div className="narrow">
        <h1>Check your email</h1>
        <p>We sent a link to your UPM email. Open it within 24 hours to verify your account, then log in.</p>
      </div>
    )
  }
  return (
    <form className="narrow" onSubmit={submit}>
      <h1>Create an account</h1>
      <label>Full name<input name="name" autoComplete="name" required maxLength={150} /></label>
      <label>Student ID<input name="matric_no" required maxLength={20} /></label>
      <label>UPM email<input name="email" type="email" autoComplete="email" required /></label>
      <label>Password<input name="password" type="password" autoComplete="new-password" minLength={8} required /></label>
      {error}
      <button disabled={busy}>Create account</button>
      <p>Already have an account? <Link to="/login">Log in</Link></p>
    </form>
  )
}

export function Verify() {
  const [params] = useSearchParams()
  const [done, setDone] = useState(false)
  const { submit, busy, error } = useSubmit(async () => {
    await api.post('/auth/verify/', { token: params.get('token') })
    setDone(true)
  })
  if (done) {
    return (
      <div className="narrow">
        <h1>Account verified</h1>
        <p><Link to="/login">Log in</Link> to scan your face and book a room.</p>
      </div>
    )
  }
  return (
    <form className="narrow" onSubmit={submit}>
      <h1>Verify your account</h1>
      {error}
      <button disabled={busy}>Verify my email</button>
    </form>
  )
}
