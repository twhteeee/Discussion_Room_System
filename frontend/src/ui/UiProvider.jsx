import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { UiContext } from './context'
import Icon from './Icon'

export default function UiProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const [question, setQuestion] = useState(null)
  const dialog = useRef(null)
  const nextId = useRef(0)

  const toast = useCallback((text, tone = 'good') => {
    const id = nextId.current++
    setToasts((old) => [...old, { id, text, tone }])
    setTimeout(() => setToasts((old) => old.filter((item) => item.id !== id)), 5000)
  }, [])

  const confirm = useCallback((options) => new Promise((resolve) => setQuestion({ ...options, resolve })), [])

  useEffect(() => {
    if (question) dialog.current.showModal()
  }, [question])

  // Runs for the buttons and for the Escape key
  const closed = () => {
    question?.resolve(dialog.current.returnValue === 'yes')
    dialog.current.returnValue = ''
    setQuestion(null)
  }

  const value = useMemo(() => ({ toast, confirm }), [toast, confirm])
  return (
    <UiContext value={value}>
      {children}
      <dialog ref={dialog} onClose={closed} aria-labelledby="question">
        {question && (
          <form method="dialog">
            <h2 id="question">{question.title}</h2>
            <p>{question.text}</p>
            <div className="actions">
              <button className="quiet" value="no">{question.cancel ?? 'Go back'}</button>
              <button className={question.danger ? 'danger' : ''} value="yes">{question.action}</button>
            </div>
          </form>
        )}
      </dialog>
      <div className="toasts" role="status">
        {toasts.map((item) => (
          <p key={item.id} className={`toast ${item.tone}`}>
            <Icon name={item.tone === 'good' ? 'check' : 'alert'} />{item.text}
          </p>
        ))}
      </div>
    </UiContext>
  )
}
