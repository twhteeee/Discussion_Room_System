import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, errorText } from '../api'
import { clock, day, money, range } from '../format'
import Icon from '../ui/Icon'
import { useUi } from '../ui/context'
import { Countdown, Empty, ErrorNote, Segments, Skeleton, Tag } from '../ui/parts'
import { useNow } from '../ui/useNow'
import { useLoad } from '../useLoad'
import { usePay } from '../usePay'

const STATUS = {
  PENDING_PAYMENT: ['Waiting for payment', 'wait'],
  CONFIRMED: ['Confirmed', 'good'],
  CHECKED_IN: ['In use', 'good'],
  COMPLETED: ['Finished', ''],
  CANCELLED: ['Cancelled', ''],
  NO_SHOW: ['Did not come', 'bad'],
  EXPIRED: ['Not paid in time', ''],
}
const ACTIVE = ['PENDING_PAYMENT', 'CONFIRMED', 'CHECKED_IN']

/** No check-in, no refund: what the student can still do about the deposit. */
function rule({ status, start_time: start, end_time: end, deposit_status: deposit, inspection_result: result }, now) {
  if (status === 'CONFIRMED') {
    return new Date(start) > now
      ? `Cancel before ${clock(start)} on ${day(start)} to get your deposit back.`
      : `Check in before ${clock(end)}, or your deposit is not refundable.`
  }
  if (status === 'NO_SHOW' && deposit === 'FORFEITED') {
    return result === 'UNSURE'
      ? 'You did not check in. The door camera was offline, so an admin is checking whether the door worked.'
      : 'You did not check in and did not cancel before the start.'
  }
  return null
}

/** Paid -> checked in -> room check -> deposit. Each step is done, current, failed or still to come. */
function timeline({ status, deposit_status: deposit, inspection_result: result }) {
  const came = ['CHECKED_IN', 'COMPLETED'].includes(status)
  const checked = ['CLEAN', 'DIRTY'].includes(result)
  const steps = [['Paid', 'done'], ['Checked in', came ? 'done' : 'next'],
    ['Room check', checked ? 'done' : 'next'], ['Deposit returned', 'next']]
  if (result === 'DIRTY') steps[2] = ['Rubbish found', 'failed']
  if (status === 'COMPLETED' && !checked) steps[2] = [result === 'UNSURE' ? 'An admin is checking' : 'Checking the room', 'current']
  if (deposit === 'REFUND_PENDING') steps[3] = ['Returning deposit', 'current']
  if (deposit === 'REFUNDED') steps[3] = ['Deposit returned', 'done']
  if (deposit === 'REFUND_FAILED') steps[3] = ['Return delayed', 'failed']
  if (deposit === 'FORFEITED') steps[3] = [status === 'NO_SHOW' ? 'Deposit not refundable' : 'Deposit kept', 'failed']
  if (status === 'NO_SHOW') return [steps[0], ['Did not come', 'failed'], steps[3]] // no room check needed
  return steps
}

function depositLine({ room, deposit_status: deposit }) {
  const amount = money(room.deposit_amount)
  if (deposit === 'REFUNDED') return `${amount} deposit returned`
  if (deposit === 'REFUND_PENDING') return `${amount} deposit is being returned`
  if (deposit === 'REFUND_FAILED') return `The ${amount} deposit could not be returned yet. An admin will contact you.`
  return null
}

const MARK = { done: 'check', failed: 'close' }

function Card({ booking, now, onPay, onCancel, busy }) {
  const [text, tone] = STATUS[booking.status]
  const waiting = booking.status === 'PENDING_PAYMENT'
  const canCancel = (waiting || booking.status === 'CONFIRMED') && new Date(booking.start_time) > now
  const hint = rule(booking, now)
  const showSteps = ['CONFIRMED', 'CHECKED_IN', 'COMPLETED', 'NO_SHOW'].includes(booking.status)
  return (
    <li className="card booking">
      <div className="booking-head">
        <div>
          <h2>{booking.room.name}</h2>
          <p>{day(booking.start_time)}, {range(booking.start_time, booking.end_time)} · {booking.room.location}</p>
        </div>
        <Tag text={text} tone={tone} />
      </div>
      {showSteps && (
        <ol className="timeline">
          {timeline(booking).map(([label, state]) => (
            <li key={label} className={state}>
              <span className="dot">{MARK[state] && <Icon name={MARK[state]} size={14} />}</span>{label}
            </li>
          ))}
        </ol>
      )}
      {(!showSteps || booking.deposit_status === 'REFUND_FAILED') && depositLine(booking) && <p>{depositLine(booking)}</p>}
      {hint && <p>{hint}</p>}
      {(waiting || canCancel) && (
        <div className="actions">
          {waiting && <button disabled={busy} onClick={() => onPay(booking)}>Pay {money(booking.room.deposit_amount)} with GrabPay</button>}
          {waiting && <p>Pay within <Countdown to={booking.pay_before} /></p>}
          {canCancel && <button className="quiet danger-text" disabled={busy} onClick={() => onCancel(booking)}><Icon name="close" size={17} />Cancel booking</button>}
        </div>
      )}
    </li>
  )
}

export default function Bookings() {
  const now = useNow(15000)
  const pay = usePay()
  const { toast, confirm } = useUi()
  const { data: bookings, error, reload } = useLoad('/bookings/', 10000)
  const [tab, setTab] = useState('upcoming')
  const [busy, setBusy] = useState(false)

  const run = async (action) => {
    setBusy(true)
    try {
      await action()
    } catch (reason) {
      toast(errorText(reason), 'bad')
    }
    setBusy(false)
    reload()
  }
  const cancel = async (booking) => {
    const paid = booking.status === 'CONFIRMED'
    const yes = await confirm({
      title: 'Cancel this booking?',
      text: `${booking.room.name}, ${day(booking.start_time)}, ${range(booking.start_time, booking.end_time)}. ${paid ? 'Your full deposit will be returned.' : 'You have not paid yet.'}`,
      action: 'Cancel booking', cancel: 'Keep it', danger: true,
    })
    if (yes) {
      run(async () => {
        await api.post(`/bookings/${booking.id}/cancel/`)
        toast(paid ? 'Booking cancelled. Your deposit is being returned.' : 'Booking cancelled.')
      })
    }
  }

  const isActive = (booking) => ACTIVE.includes(booking.status)
  const upcoming = bookings?.filter(isActive).sort((a, b) => new Date(a.start_time) - new Date(b.start_time)) ?? []
  const past = bookings?.filter((booking) => !isActive(booking)) ?? []
  const shown = tab === 'upcoming' ? upcoming : past
  return (
    <>
      <title>My bookings – Discussion Rooms</title>
      <h1>My bookings</h1>
      <Segments label="Show" value={tab} onChange={setTab}
        options={[['upcoming', `Upcoming (${upcoming.length})`], ['past', `Past (${past.length})`]]} />
      <ErrorNote>{error}</ErrorNote>
      {!bookings && !error && <Skeleton />}
      {bookings && shown.length === 0 && (tab === 'upcoming'
        ? <Empty icon="book" title="Nothing booked"><p>Your next room is a few taps away.</p><Link className="button" to="/book">Book a room</Link></Empty>
        : <Empty icon="list" title="No past bookings"><p>Finished and cancelled bookings appear here.</p></Empty>)}
      <ul className="cards">
        {shown.map((booking) => (
          <Card key={booking.id} booking={booking} now={now} busy={busy} onPay={(b) => run(() => pay(b.id))} onCancel={cancel} />
        ))}
      </ul>
    </>
  )
}
