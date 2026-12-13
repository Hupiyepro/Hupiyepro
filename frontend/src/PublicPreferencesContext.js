import { createContext, useContext } from 'react'

export const PublicPreferencesContext = createContext({
  language: 'en',
  theme: 'light',
  t: (text) => text,
})

export function usePublicPreferences() {
  return useContext(PublicPreferencesContext)
}
