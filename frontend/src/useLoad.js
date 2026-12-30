import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from './api'

/** Load a url from the API. `every` (ms) keeps it up to date while the page is visible. */
export function useLoad(url, every) {
  const [state, setState] = useState({ url: null, data: null, error: '', loadedAt: 0 })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let active = true
    const load = () =>
      api.get(url).then(
        (response) => active && setState({ url, data: response.data, error: '', loadedAt: Date.now() }),
        (error) => active && setState((old) => ({ ...old, url, data: old.url === url ? old.data : null, error: errorText(error) })),
      )
    const refresh = () => document.visibilityState === 'visible' && load()
    load()
    const timer = every && setInterval(refresh, every)
    if (every) document.addEventListener('visibilitychange', refresh)
    return () => {
      active = false
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [url, every, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const current = state.url === url
  return { data: current ? state.data : null, error: current ? state.error : '', loadedAt: state.loadedAt, reload }
}
