import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react'
import { Monitor, Moon, Sun } from 'lucide-react'

type Theme = 'dark' | 'light' | 'system'
const preferenceKey = 'pfa-theme'
const ThemeContext = createContext<{ theme: Theme; select: (theme: Theme) => void }>({ theme: 'dark', select: () => {} })

function storedTheme(): Theme {
  try {
    const stored = localStorage.getItem(preferenceKey)
    if (stored === 'light' || stored === 'system') return stored
  } catch { /* Browser storage can be disabled. */ }
  return 'dark'
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState(storedTheme)
  useLayoutEffect(() => {
    const system = matchMedia('(prefers-color-scheme: dark)')
    function apply() {
      document.documentElement.dataset.theme = theme === 'system' ? (system.matches ? 'dark' : 'light') : theme
      document.querySelector('meta[name="theme-color"]')?.setAttribute('content',
        document.documentElement.dataset.theme === 'dark' ? '#0b1120' : '#f4f6fb')
    }
    apply()
    if (theme === 'system') system.addEventListener('change', apply)
    return () => system.removeEventListener('change', apply)
  }, [theme])
  function select(value: Theme) {
    setTheme(value)
    try { localStorage.setItem(preferenceKey, value) } catch { /* Keep the choice for this page. */ }
  }
  return <ThemeContext.Provider value={{ theme, select }}>{children}</ThemeContext.Provider>
}

export function ThemeSelect({ label = 'Theme' }: { label?: string }) {
  const { theme, select } = useContext(ThemeContext)
  const Icon = theme === 'dark' ? Moon : theme === 'light' ? Sun : Monitor
  return <label className="theme-select"><Icon size={16} aria-hidden="true" />
    <select aria-label={label} value={theme} onChange={(event) => select(event.target.value as Theme)}>
      <option value="dark">Dark</option><option value="light">Light</option><option value="system">System</option>
    </select>
  </label>
}
