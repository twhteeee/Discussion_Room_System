import { createContext, useContext } from 'react'

export const UiContext = createContext(null)

/** toast('Saved') shows a short message. await confirm({title, text, action, danger}) asks a question. */
export const useUi = () => useContext(UiContext)
