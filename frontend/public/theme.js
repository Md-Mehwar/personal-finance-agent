try {
  const preference = localStorage.getItem('pfa-theme')
  const light = preference === 'light' || (preference === 'system' && matchMedia('(prefers-color-scheme: light)').matches)
  document.documentElement.dataset.theme = light ? 'light' : 'dark'
  if (light) document.querySelector('meta[name="theme-color"]').content = '#f4f6fb'
} catch {
  // The default theme is dark if browser storage is unavailable.
}
