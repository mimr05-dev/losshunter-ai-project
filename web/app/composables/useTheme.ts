export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'lh-theme'

export function useTheme() {
  // Day or night theme, stored in the browser so it is remembered on the next visit
  const theme = useState<Theme>('theme', () => 'light')

  function apply(value: Theme) {
    theme.value = value
    document.documentElement.classList.toggle('dark', value === 'dark')
    try {
      localStorage.setItem(STORAGE_KEY, value)
    }
    catch {
      // Storage can be blocked in private windows; the theme still applies for this visit
    }
  }

  function toggle() {
    apply(theme.value === 'dark' ? 'light' : 'dark')
  }

  onMounted(() => {
    theme.value = document.documentElement.classList.contains('dark') ? 'dark' : 'light'
  })

  return { theme, toggle }
}
