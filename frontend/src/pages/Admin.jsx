import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, errorText } from '../api'
import { clock, clockSeconds, day, money, range } from '../format'
import { useUi } from '../ui/context'
import { Empty, ErrorNote, Pager, Segments, Skeleton, Tag } from '../ui/parts'
import { useLoad } from '../useLoad'

const DOOR = { OPENED: ['Opened', 'good'], FAILED: ['Lock failed', 'bad'], NOT_OPENED: ['Not opened', ''] }
const RESULT = { PENDING: ['Waiting', ''], CLEAN: ['Clean', 'good'], DIRTY: ['Rubbish', 'bad'], UNSURE: ['Needs review', 'wait'] }

function Scans({ rooms }) {
  const [filters, setFilters] = useState({ room: '', camera: '', door: '', date: '' })
  const [page, setPage] = useState(1)
  const { data, error, loadedAt } = useLoad(`/admin/access-logs/?${new URLSearchParams({ ...filters, page })}`, 5000)
  const set = (name) => (event) => {
    const value = event.target.value
    setFilters((old) => ({ ...old, [name]: value, ...(name === 'room' && { camera: '' }) }))
    setPage(1)
  }
  const cameras = (rooms ?? []).filter((room) => !filters.room || String(room.id) === filters.room)
    .flatMap((room) => room.cameras.filter((camera) => camera.kind === 'DOOR')
      .map((camera) => ({ ...camera, label: `${room.code} ${camera.name}` })))

  return (
    <>
      <div className="filters">
        <label>Room<select value={filters.room} onChange={set('room')}>
          <option value="">All rooms</option>
          {rooms?.map((room) => <option key={room.id} value={room.id}>{room.name}</option>)}
        </select></label>
        <label>Camera<select value={filters.camera} onChange={set('camera')}>
          <option value="">All cameras</option>
          {cameras.map((camera) => <option key={camera.id} value={camera.id}>{camera.label}</option>)}
        </select></label>
        <label>Door<select value={filters.door} onChange={set('door')}>
          <option value="">All</option>
          {Object.entries(DOOR).map(([value, [text]]) => <option key={value} value={value}>{text}</option>)}
        </select></label>
        <label>Date<input type="date" value={filters.date} onChange={set('date')} /></label>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {!data && !error && <Skeleton />}
      {data?.results.length === 0 && <Empty icon="door" title="No scans"><p>No door scans match these filters. New scans appear here by themselves.</p></Empty>}
      {data?.results.length > 0 && <div className="table stacked" role="region" aria-label="Table" tabIndex={0}>
        <table>
          <thead><tr><th>Face</th><th>Name</th><th>Student ID</th><th>Room and camera</th><th>Time</th><th>Door</th><th>Reason</th></tr></thead>
          <tbody>
            {data?.results.map((scan) => (
              <tr key={scan.id} className={loadedAt - new Date(scan.scanned_at) < 20000 ? 'fresh' : ''}>
                <td>{scan.has_photo
                  ? <img className="face" src={`/api/admin/access-logs/${scan.id}/photo/`} alt="Scanned face" loading="lazy" />
                  : <span className="face" />}</td>
                <td data-label="Name">{scan.person?.name ?? 'Unknown'}</td>
                <td data-label="Student ID">{scan.person?.matric_no || '–'}</td>
                <td data-label="Room">{scan.room}<small>{scan.camera ?? 'Unknown camera'}</small></td>
                <td data-label="Time">{clockSeconds(scan.scanned_at)}<small>{day(scan.scanned_at)}</small></td>
                <td data-label="Door"><Tag text={DOOR[scan.door][0]} tone={DOOR[scan.door][1]} /></td>
                <td data-label="Reason">{scan.reason}{scan.confidence != null && <small>match {Math.round(scan.confidence * 100)}%</small>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      <Pager data={data} setPage={setPage} />
    </>
  )
}

// A student who did not come while the Pi was offline: the question is the door, not rubbish
const NO_SHOW = { CLEAN: 'Deposit returned', DIRTY: 'Deposit kept' }
const noShow = (item) => item.booking.status === 'NO_SHOW'

function Checks() {
  const [result, setResult] = useState('UNSURE')
  const [page, setPage] = useState(1)
  const { toast, confirm } = useUi()
  const { data, error, reload } = useLoad(`/admin/inspections/?${new URLSearchParams({ result, page })}`, 15000)

  const review = async (item, clean) => {
    const yes = await confirm(clean
      ? { title: 'Return the deposit?', text: `${item.person.name} gets the deposit back. This cannot be undone.`, action: 'Return deposit' }
      : { title: 'Keep the deposit?', text: `${item.person.name} does not get the deposit back. You can still return it later.`, action: 'Keep deposit', danger: true })
    if (!yes) return
    try {
      await api.post(`/admin/inspections/${item.id}/review/`, { clean })
      toast(clean ? 'The deposit is being returned.' : 'The deposit is kept.')
    } catch (reason) {
      toast(errorText(reason), 'bad')
    }
    reload()
  }

  return (
    <>
      <div className="filters">
        <label>Result<select value={result} onChange={(event) => { setResult(event.target.value); setPage(1) }}>
          <option value="">All</option>
          {Object.entries(RESULT).map(([value, [text]]) => <option key={value} value={value}>{text}</option>)}
        </select></label>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {!data && !error && <Skeleton />}
      {data?.results.length === 0 && (result === 'UNSURE'
        ? <Empty icon="check" title="All done"><p>No room is waiting for your check.</p></Empty>
        : <Empty icon="camera" title="No room checks"><p>Checks appear here after a booking ends.</p></Empty>)}
      {data?.results.map((item) => (
        <section key={item.id} className="card inspection">
          <div className="photos">
            {['before', 'after'].map((moment) => (
              <figure key={moment}>
                {item[`has_${moment}`]
                  ? <img src={`/api/admin/inspections/${item.id}/photo/${moment}/`} alt={`Room ${moment} the session`} loading="lazy" />
                  : <div className="missing">No photo</div>}
                <figcaption>{moment === 'before' ? 'Before' : 'After'}</figcaption>
              </figure>
            ))}
          </div>
          <div>
            <Tag text={(noShow(item) && NO_SHOW[item.result]) || RESULT[item.result][0]} tone={RESULT[item.result][1]} />
            <h2>{item.booking.room.name}, {day(item.booking.start_time)}, {range(item.booking.start_time, item.booking.end_time)}</h2>
            <p>{item.person.name} ({item.person.matric_no || 'no student ID'})</p>
            <p>{item.note}{item.reviewed_by && ` Decided by ${item.reviewed_by}.`}</p>
            {item.can_review && (
              <div className="actions">
                <button onClick={() => review(item, true)}>{noShow(item) ? 'Return deposit' : 'Clean, return deposit'}</button>
                {(item.booking.deposit_status !== 'FORFEITED' || item.result === 'UNSURE') &&
                  <button className="quiet danger-text" onClick={() => review(item, false)}>{noShow(item) ? 'Keep deposit' : 'Rubbish, keep deposit'}</button>}
              </div>
            )}
          </div>
        </section>
      ))}
      <Pager data={data} setPage={setPage} />
    </>
  )
}

function RoomStatus({ rooms }) {
  const [now] = useState(Date.now)
  return (
    <div className="table stacked" role="region" aria-label="Table" tabIndex={0}>
      <table>
        <thead><tr><th>Room</th><th>Code</th><th>Cameras</th><th>Raspberry Pi</th><th>Admin page</th></tr></thead>
        <tbody>
          {rooms?.map((room) => {
            const online = room.last_seen && now - new Date(room.last_seen) < 3 * 60 * 1000
            return (
              <tr key={room.id}>
                <td data-label="Room">{room.name}</td>
                <td data-label="Code">{room.code}</td>
                <td data-label="Cameras">{room.cameras.map((camera) => camera.name).join(', ') || 'None'}</td>
                <td data-label="Raspberry Pi"><Tag text={online ? 'Online' : 'Offline'} tone={online ? 'good' : 'bad'} />
                  <small>{room.last_seen ? `last seen ${day(room.last_seen)}, ${clock(room.last_seen)}` : 'never connected'}</small></td>
                <td data-label="Admin page">{room.has_pi ? <Link to={`/admin/pi/${room.id}`}>Open Pi admin</Link> : 'No Pi registered'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/** Today's numbers. They change by themselves while the page is open. */
function Summary({ onReview }) {
  const { data, error } = useLoad('/admin/summary/', 5000)
  const numbers = [['Scans today', data?.scans], ['Doors opened', data?.opened, 'good'], ['Refused', data?.not_opened]]
  if (data?.failed) numbers.push(['Lock failed', data.failed, 'bad'])
  return (
    <>
      <ErrorNote>{error}</ErrorNote>
      {data?.failed_refunds.map((refund) => (
        <ErrorNote key={refund.id}>
          {`Payment ${refund.id}: GrabPay could not return ${money(refund.amount)} to ${refund.person.name} (${refund.room}, ${day(refund.start_time)}). Return it another way, then set the payment to Refunded in Django admin.`}
        </ErrorNote>
      ))}
      <div className="numbers">
        {numbers.map(([label, value, tone]) => (
          <div key={label} className={`card number ${tone ?? ''}`}><strong key={value}>{value ?? '–'}</strong><span>{label}</span></div>
        ))}
        <button type="button" className={data?.to_review ? 'card number wait' : 'card number'} onClick={onReview}>
          <strong key={data?.to_review}>{data?.to_review ?? '–'}</strong><span>Rooms to check</span>
        </button>
      </div>
    </>
  )
}

export default function Admin() {
  const [tab, setTab] = useState('scans')
  const { data: rooms, error } = useLoad('/admin/rooms/', 30000)
  return (
    <>
      <title>Admin – Discussion Rooms</title>
      <h1>Admin</h1>
      <Summary onReview={() => setTab('checks')} />
      <Segments label="Section" value={tab} onChange={setTab}
        options={[['scans', 'Door scans'], ['checks', 'Room checks'], ['rooms', 'Rooms']]} />
      <ErrorNote>{error}</ErrorNote>
      {tab === 'scans' && <Scans rooms={rooms} />}
      {tab === 'checks' && <Checks />}
      {tab === 'rooms' && <RoomStatus key={rooms?.map((r) => r.last_seen).join()} rooms={rooms} />}
    </>
  )
}
