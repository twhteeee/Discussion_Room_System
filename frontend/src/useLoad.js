import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from './api'

/** Load a url from the API. `every` (ms) loads it again and again. */
export function useLoad(url, every) {
  const [state, setState] = useState({ url: null, data: null, error: '' })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let active = true
    const load = () =>
      api.get(url).then(
        (response) => active && setState({ url, data: response.data, error: '' }),
        (error) => active && setState((old) => ({ url, data: old.url === url ? old.data : null, error: errorText(error) })),
      )
    load()
    const timer = every && setInterval(load, every)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [url, every, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const current = state.url === url
  return { data: current ? state.data : null, error: current ? state.error : '', reload }
}
