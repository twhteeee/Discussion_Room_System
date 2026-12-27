import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, errorText } from '../api'
import { day, money, range } from '../format'
import { useLoad } from '../useLoad'

const STATUS = {
  PENDING_PAYMENT: ['Waiting for payment', 'wait'],
  CONFIRMED: ['Confirmed', 'good'],
  CHECKED_IN: ['In use', 'good'],
  COMPLETED: ['Finished', ''],
  CANCELLED: ['Cancelled', ''],
  NO_SHOW: ['Did not come', 'bad'],
  EXPIRED: ['Not paid in time', ''],
}

function depositText({ status, deposit_status: deposit, inspection_result: result }) {
  if (deposit === 'REFUNDED') return 'returned'
  if (deposit === 'REFUND_PENDING') return 'being returned'
  if (deposit === 'FORFEITED') return result === 'DIRTY' ? 'kept, rubbish was found' : 'kept'
  if (deposit !== 'SUCCESS') return 'not paid'
  if (result === 'UNSURE') return 'paid, an admin is checking the room'
  return status === 'COMPLETED' ? 'paid, the room is being checked' : 'paid'
}

export default function Bookings() {
  const navigate = useNavigate()
  const { data: bookings, error, reload } = useLoad('/bookings/', 15000)
  const [problem, setProblem] = useState('')
  const [openedAt] = useState(Date.now)

  const pay = async (booking) => {
    try {
      const { url } = (await api.post(`/bookings/${booking.id}/pay/`)).data
      if (url.startsWith('/')) navigate(url)
      else window.location.assign(url)
    } catch (reason) {
      setProblem(errorText(reason))
      reload()
    }
  }
  const cancel = async (booking) => {
    if (!window.confirm(`Cancel ${booking.room.name} on ${day(booking.start_time)}?`)) return
    setProblem('')
    try {
      await api.post(`/bookings/${booking.id}/cancel/`)
    } catch (reason) {
      setProblem(errorText(reason))
    }
    reload()
  }

  return (
    <>
      <h1>My bookings</h1>
      {(problem || error) && <p className="error" role="alert">{problem || error}</p>}
      {bookings?.length === 0 && <p>You have no bookings yet. <Link to="/">Book a room</Link></p>}
      <ul className="bookings">
        {bookings?.map((booking) => {
          const [text, tone] = STATUS[booking.status]
          const waiting = booking.status === 'PENDING_PAYMENT'
          const canCancel = (waiting || booking.status === 'CONFIRMED') && new Date(booking.start_time) > openedAt
          return (
            <li key={booking.id}>
              <div>
                <strong>{day(booking.start_time)}, {range(booking.start_time, booking.end_time)}</strong>
                <p>{booking.room.name}, {booking.room.location}</p>
                <p>{money(booking.room.deposit_amount)} deposit {depositText(booking)}</p>
              </div>
              <div className="actions">
                <span className={`tag ${tone}`}>{text}</span>
                {waiting && <button onClick={() => pay(booking)}>Pay now</button>}
                {canCancel && <button className="link danger" onClick={() => cancel(booking)}>Cancel booking</button>}
              </div>
            </li>
          )
        })}
      </ul>
    </>
  )
}
