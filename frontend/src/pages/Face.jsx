import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorText } from '../api'
import { useAuth } from '../auth'
import { fullDate } from '../format'
import Icon from '../ui/Icon'
import { useUi } from '../ui/context'
import { ErrorNote } from '../ui/parts'

const PHOTOS = 3
const STOPPED = 'The camera stopped. Open it again to continue.'
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function cameraError(error) {
  if (error.name === 'NotAllowedError') return 'Camera access was refused. Allow the camera for this site in your browser settings, then try again.'
  if (error.name === 'NotFoundError') return 'No camera was found on this device.'
  return 'The camera could not be started. Close other apps that use it and try again.'
}

/** Average brightness of the middle of the picture, 0 to 255. */
function brightness(video, canvas) {
  canvas.width = canvas.height = 24
  const context = canvas.getContext('2d', { willReadFrequently: true })
  const size = Math.min(video.videoWidth, video.videoHeight) * 0.6
  context.drawImage(video, (video.videoWidth - size) / 2, (video.videoHeight - size) / 2, size, size, 0, 0, 24, 24)
  const pixels = context.getImageData(0, 0, 24, 24).data
  let sum = 0
  for (let i = 0; i < pixels.length; i += 4) sum += pixels[i] * 0.3 + pixels[i + 1] * 0.59 + pixels[i + 2] * 0.11
  return sum / (pixels.length / 4)
}

export default function Face() {
  const { user, setUser } = useAuth()
  const { toast, confirm } = useUi()
  const navigate = useNavigate()
  const video = useRef(null)
  const [consent, setConsent] = useState(false)
  const [stream, setStream] = useState(null)
  const [light, setLight] = useState('')
  const [taken, setTaken] = useState(0)
  const [step, setStep] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!stream) return
    video.current.srcObject = stream
    // Happens on phones when a call comes in or the screen locks
    stream.getTracks().forEach((track) => {
      track.onended = () => { setStream(null); setError(STOPPED) }
    })
    const canvas = document.createElement('canvas')
    const timer = setInterval(() => {
      if (!video.current?.videoWidth) return
      const value = brightness(video.current, canvas)
      setLight(value < 60 ? 'Too dark. Turn towards a light.' : value > 215 ? 'Too bright. Move away from the light.' : '')
    }, 600)
    return () => {
      clearInterval(timer)
      stream.getTracks().forEach((track) => track.stop())
    }
  }, [stream])

  const openCamera = async () => {
    setError('')
    setTaken(0)
    if (!navigator.mediaDevices) {
      setError('The camera only works on a secure (https) address.')
      return
    }
    try {
      setStream(await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: { ideal: 1280 } } }))
    } catch (reason) {
      setError(cameraError(reason))
    }
  }

  const scan = async () => {
    setError('')
    setTaken(0)
    if (!video.current.videoWidth) {
      setError('The camera is still starting. Try again in a moment.')
      return
    }
    try {
      const form = new FormData()
      form.append('consent', 'true')
      const canvas = document.createElement('canvas')
      canvas.width = video.current.videoWidth
      canvas.height = video.current.videoHeight
      for (let i = 1; i <= PHOTOS; i++) {
        setStep(`Hold still, photo ${i} of ${PHOTOS}`)
        await wait(800)
        if (!video.current) return // the camera stopped or the student left this page
        canvas.getContext('2d').drawImage(video.current, 0, 0)
        const photo = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
        form.append('photos', photo, `${i}.jpg`)
        setTaken(i)
      }
      setStep('Checking your photos…')
      const response = await api.post('/face/', form)
      const first = !user.has_face
      setStream(null)
      setUser(response.data.user)
      toast(first ? 'Your face is registered. Now book your first room.' : 'Your face is updated.')
      if (first) navigate('/book')
    } catch (reason) {
      setTaken(0)
      setError(errorText(reason))
    } finally {
      setStep('')
    }
  }

  const remove = async () => {
    const yes = await confirm({
      title: 'Delete your face data?', danger: true, action: 'Delete my face data', cancel: 'Keep it',
      text: 'The doors will not open for you, and you cannot book until you scan your face again.',
    })
    if (!yes) return
    try {
      setUser((await api.delete('/face/')).data.user)
      setConsent(false)
      toast('Your face data is deleted.')
    } catch (reason) {
      setError(errorText(reason))
    }
  }

  return (
    <>
      <title>My face – Discussion Rooms</title>
      <h1>{user.has_face ? 'My face' : 'Scan your face'}</h1>
      <div className="face-page">
        <section className="card stack">
          {user.has_face && !stream && (
            <p className="note"><Icon name="check" />Registered on {fullDate(user.face_registered_at)}. The doors know you.</p>
          )}
          {!user.has_face && !stream && <p>The door camera opens the rooms you book when it sees you. You only scan once, it takes 10 seconds.</p>}
          {stream ? (
            <>
              <div className={step ? 'viewfinder busy' : 'viewfinder'}><video ref={video} autoPlay playsInline muted /></div>
              <ol className="shots" aria-label={`${taken} of ${PHOTOS} photos taken`}>
                {Array.from({ length: PHOTOS }, (_, i) => (
                  <li key={i} className={i < taken ? 'done' : ''}>{i < taken ? <Icon name="check" size={16} /> : i + 1}</li>
                ))}
              </ol>
              <p className="tip" aria-live="polite">{step || light || 'Fit your face in the oval. Take off your mask or cap.'}</p>
              <button onClick={scan} disabled={Boolean(step)}>{step ? 'Scanning…' : 'Scan my face'}</button>
              <button className="quiet" onClick={() => setStream(null)} disabled={Boolean(step)}>Close the camera</button>
            </>
          ) : (
            <>
              <label className="check">
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                <span>I agree that my face is used to open the rooms I book.</span>
              </label>
              <button onClick={openCamera} disabled={!consent}><Icon name="camera" />{user.has_face ? 'Scan again' : 'Open the camera'}</button>
            </>
          )}
          <ErrorNote>{error}</ErrorNote>
        </section>
        <div className="stack">
          <section>
            <h2>How to open the door</h2>
            <ol className="how">
              <li>Stand about 50 cm from the door camera.</li>
              <li>Look straight at it, without a mask or cap.</li>
              <li>Close both eyes for half a second, then open them.</li>
            </ol>
          </section>
          <section>
            <h2>What we store</h2>
            <ul className="how">
              <li>An encrypted numeric code of your face, not these photos.</li>
              <li>A photo of each scan at the door, for 30 days.</li>
              <li>You can delete your face data at any time.</li>
            </ul>
            {user.has_face && !stream && <button className="quiet danger-text" onClick={remove}><Icon name="close" size={17} />Delete my face data</button>}
          </section>
        </div>
      </div>
    </>
  )
}
