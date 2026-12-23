// Light or dark, set before the page is drawn. Until the person chooses, it follows the device.
const device = matchMedia('(prefers-color-scheme: light)');
let theme = '';
try {
  theme = localStorage.getItem('theme') || '';
} catch {}
const isLight = () => (theme ? theme === 'light' : device.matches);
function applyTheme() {
  document.documentElement.dataset.theme = isLight() ? 'light' : 'dark';
  document.querySelector('meta[name=theme-color]').content = isLight() ? '#ffffff' : '#0e1318';
}
applyTheme();
