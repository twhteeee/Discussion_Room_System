import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { clock, clockSeconds, day } from '../format'
import { Empty, ErrorNote, Pager, Skeleton, Tag } from '../ui/parts'
import { useLoad } from '../useLoad'

const STATUS = { SUCCESS: ['Successful', 'good'], FAILED: ['Failed', 'bad'] }

function Health({ health }) {
  const { last_sync: sync, waiting, temperature, free_gb: free } = health
  const facts = [
    ['Last bookings download', sync ? `${day(sync)}, ${clock(sync)}` : 'Never'],
    ['Waiting to be sent', waiting],
    ['Free disk space', `${free} GB`],
    ['Temperature', temperature == null ? 'Not available' : `${temperature} °C`],
  ]
  return (
    <dl className="card health">
      {facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
  )
}

function Scans({ scans, room }) {
  return (
    <div className="table stacked" role="region" aria-label="Scans on the Pi" tabIndex={0}>
      <table>
        <thead><tr><th>Face</th><th>Person</th><th>Time</th><th>Status</th><th>Reason</th></tr></thead>
        <tbody>
          {scans.map((scan) => (
            <tr key={scan.id}>
              <td>{scan.has_photo
                ? <img className="face" src={`/api/admin/rooms/${room}/pi/photo/${scan.id}/`} alt="Scanned face" loading="lazy" />
                : <span className="face" />}</td>
              <td data-label="Person">{scan.person ?? 'Unknown'}</td>
              <td data-label="Time">{clockSeconds(scan.scanned_at)}<small>{day(scan.scanned_at)}</small></td>
              <td data-label="Status"><Tag text={STATUS[scan.status][0]} tone={STATUS[scan.status][1]} /></td>
              <td data-label="Reason">{scan.reason}{scan.confidence != null && <small>match {Math.round(scan.confidence * 100)}%</small>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The admin page of one Raspberry Pi. The website asks the Pi over MQTT, so the Pi is not open to the Internet. */
export default function PiAdmin() {
  const { room } = useParams()
  const [filters, setFilters] = useState({ date: '', status: '' })
  const [page, setPage] = useState(1)
  const { data, error, reload } = useLoad(`/admin/rooms/${room}/pi/?${new URLSearchParams({ ...filters, page })}`, 15000)
  const [last, setLast] = useState(null) // keeps the numbers on screen while another filter loads
  if (data && data !== last) setLast(data)
  const shown = data ?? (error ? null : last)
  const set = (name) => (event) => {
    const { value } = event.target
    setFilters((old) => ({ ...old, [name]: value }))
    setPage(1)
  }

  return (
    <>
      <title>Pi admin – Discussion Rooms</title>
      <Link to="/admin">Back to Admin</Link>
      <div className="booking-head">
        <h1>{last ? `Pi of ${last.room}` : 'Pi admin'}</h1>
        {(data || error) && <Tag text={error ? 'No answer' : 'Online'} tone={error ? 'bad' : 'good'} />}
      </div>
      {error && (
        <div className="stack">
          <ErrorNote>{error}</ErrorNote>
          <div className="actions"><button onClick={reload}>Try again</button></div>
        </div>
      )}
      {!shown && !error && <><p role="status">Asking the Pi…</p><Skeleton /></>}
      {shown && (
        <>
          <div className="numbers">
            <div className="card number"><strong>{shown.stats.total}</strong><span>Scans today</span></div>
            <div className="card number good"><strong>{shown.stats.success}</strong><span>Successful today</span></div>
            <div className="card number bad"><strong>{shown.stats.failed}</strong><span>Failed today</span></div>
          </div>
          <Health health={shown.health} />
          <div className="filters">
            <label>Date<input type="date" value={filters.date} onChange={set('date')} /></label>
            <label>Status<select value={filters.status} onChange={set('status')}>
              <option value="">All</option>
              {Object.entries(STATUS).map(([value, [text]]) => <option key={value} value={value}>{text}</option>)}
            </select></label>
          </div>
          {shown.scans.length > 0 ? <Scans scans={shown.scans} room={room} />
            : <Empty icon="door" title="No scans"><p>The Pi has no scans for these filters.</p></Empty>}
          <Pager data={shown} setPage={setPage} />
        </>
      )}
    </>
  )
}
