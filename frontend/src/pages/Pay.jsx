import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, errorText } from '../api'
import { money } from '../format'
import Icon from '../ui/Icon'
import { useUi } from '../ui/context'
import { Countdown, ErrorNote, Skeleton } from '../ui/parts'
import { useLoad } from '../useLoad'

/** The pretend payment page (PAYMENT_GATEWAY=mock). GrabPay uses Stripe's page and PayCheck instead. */
export default function Pay() {
  const { reference } = useParams()
  const navigate = useNavigate()
  const { toast } = useUi()
  const url = `/payments/mock/${reference}/`
  const { data: payment, error } = useLoad(url)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const answer = async (paid) => {
    setBusy(true)
    setProblem('')
    try {
      const { status } = (await api.post(url, { paid })).data
      if (status === 'SUCCESS') {
        toast('Paid. Your room is booked.')
        navigate('/', { replace: true })
        return
      }
      setMessage(status === 'FAILED'
        ? 'You did not pay. The room is still kept for you for a few minutes.'
        : 'The booking expired before you paid. Your deposit will be returned.')
    } catch (reason) {
      setProblem(errorText(reason))
    }
    setBusy(false)
  }

  const open = payment?.status === 'PENDING' && !message
  return (
    <div className="card stack narrow">
      <title>Pay the deposit – Discussion Rooms</title>
      <h1>Pay the deposit</h1>
      <p className="note"><Icon name="info" />This is a test payment. No real money is used.</p>
      <ErrorNote>{error || problem}</ErrorNote>
      {!payment && !error && <Skeleton rows={2} />}
      {open && (
        <>
          <p className="amount">{money(payment.amount)}</p>
          <p>{payment.room}. You get this back if you leave the room clean.</p>
          {payment.pay_before && <p>Pay within <Countdown to={payment.pay_before} /></p>}
          <button onClick={() => answer(true)} disabled={busy}>{busy ? 'Paying…' : `Pay ${money(payment.amount)}`}</button>
          <button className="quiet" onClick={() => answer(false)} disabled={busy}>Do not pay</button>
        </>
      )}
      {payment && !open && (
        <>
          <p role="status">{message || 'This payment is already closed.'}</p>
          <Link className="button" to="/bookings">Go to my bookings</Link>
        </>
      )}
    </div>
  )
}
