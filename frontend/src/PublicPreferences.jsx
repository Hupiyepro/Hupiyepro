import { useMemo } from 'react'
import { PublicPreferencesContext } from './PublicPreferencesContext.js'
import { translatePublicText } from './publicTranslations.js'

export function PublicPreferencesProvider({ children, language, theme }) {
  const preferences = useMemo(
    () => ({
      language,
      theme,
      t: (text) => translatePublicText(language, text),
    }),
    [language, theme],
  )

  return (
    <PublicPreferencesContext.Provider value={preferences}>
      {children}
    </PublicPreferencesContext.Provider>
  )
}
