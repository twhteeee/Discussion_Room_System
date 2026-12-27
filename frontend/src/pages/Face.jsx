import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorText } from '../api'
import { useAuth } from '../auth'
import { fullDate } from '../format'

const PHOTOS = 3
const STOPPED = 'The camera stopped. Open it again to continue.'
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function cameraError(error) {
  if (error.name === 'NotAllowedError') return 'Camera access was refused. Allow the camera for this site in your browser settings, then try again.'
  if (error.name === 'NotFoundError') return 'No camera was found on this device.'
  return 'The camera could not be started. Close other apps that use it and try again.'
}

export default function Face() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const video = useRef(null)
  const [consent, setConsent] = useState(false)
  const [stream, setStream] = useState(null)
  const [step, setStep] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!stream) return
    video.current.srcObject = stream
    // Happens on phones when a call comes in or the screen locks
    stream.getTracks().forEach((track) => {
      track.onended = () => { setStream(null); setError(STOPPED) }
    })
    return () => stream.getTracks().forEach((track) => track.stop())
  }, [stream])

  const openCamera = async () => {
    setError('')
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
        await wait(700)
        if (!video.current) return // the camera stopped or the student left this page
        canvas.getContext('2d').drawImage(video.current, 0, 0)
        const photo = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
        form.append('photos', photo, `${i}.jpg`)
      }
      setStep('Checking your photos…')
      const response = await api.post('/face/', form)
      setStream(null)
      setUser(response.data.user)
      navigate('/')
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setStep('')
    }
  }

  const remove = async () => {
    if (!window.confirm('Delete your face data? The doors will not open for you and you cannot book until you scan again.')) return
    try {
      setUser((await api.delete('/face/')).data.user)
      setConsent(false)
    } catch (reason) {
      setError(errorText(reason))
    }
  }

  return (
    <div className="narrow">
      <h1>{user.has_face ? 'Your face is registered' : 'Scan your face'}</h1>
      <p>The door camera recognises you and opens the room you booked. {!user.has_face && 'You only need to do this once.'}</p>
      {user.has_face && !stream && (
        <p className="note">Registered on {fullDate(user.face_registered_at)}. We store an encrypted numeric code of your
          face, not your photos.</p>
      )}
      {stream ? (
        <>
          <div className="viewfinder"><video ref={video} autoPlay playsInline muted /></div>
          <p aria-live="polite">{step || 'Fit your face in the oval. Take off your mask or cap and find good light.'}</p>
          <button onClick={scan} disabled={Boolean(step)}>Scan my face</button>
        </>
      ) : (
        <>
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
            <span>I agree that my face is used to open the rooms I book. Only a numeric code of my face is saved, not
              these photos. The door camera keeps a photo of each entry for 30 days. I can delete my face data here at any time.</span>
          </label>
          <button onClick={openCamera} disabled={!consent}>{user.has_face ? 'Scan again' : 'Open the camera'}</button>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {user.has_face && !stream && <button className="link danger" onClick={remove}>Delete my face data</button>}
    </div>
  )
}
