import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, errorText } from '../api'
import { money } from '../format'
import { useLoad } from '../useLoad'

/** The pretend Touch 'n Go page. A real gateway sends the student to its own page instead. */
export default function Pay() {
  const { reference } = useParams()
  const navigate = useNavigate()
  const url = `/payments/mock/${reference}/`
  const { data: payment, error } = useLoad(url)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const answer = async (paid) => {
    setBusy(true)
    try {
      const { status } = (await api.post(url, { paid })).data
      if (status === 'SUCCESS') navigate('/bookings', { replace: true })
      else if (status === 'FAILED') setMessage('The payment was not completed. You can try again from My bookings.')
      else setMessage('The booking expired before you paid. Your deposit will be refunded.')
    } catch (reason) {
      setMessage(errorText(reason))
    }
    setBusy(false)
  }

  return (
    <div className="narrow">
      <h1>Pay the deposit</h1>
      <p className="note">Test payment. No real money is used.</p>
      {error && <p className="error">{error}</p>}
      {message && <p role="alert">{message} <Link to="/bookings">My bookings</Link></p>}
      {payment && !message && (payment.status === 'PENDING' ? (
        <>
          <p className="amount">{money(payment.amount)}</p>
          <p>{payment.room}</p>
          <button onClick={() => answer(true)} disabled={busy}>Pay {money(payment.amount)}</button>
          <button className="link" onClick={() => answer(false)} disabled={busy}>Cancel payment</button>
        </>
      ) : <p>This payment is already closed. <Link to="/bookings">My bookings</Link></p>)}
    </div>
  )
}
