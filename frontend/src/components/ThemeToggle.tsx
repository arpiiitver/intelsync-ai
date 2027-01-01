import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../context/theme';

export default function ThemeToggle() {
  const { dark, toggle } = useTheme();
  const label = dark ? 'Switch to light mode' : 'Switch to dark mode';
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className="p-2 rounded-lg hover:bg-[var(--surface-hover)]"
    >
      {dark ? (
        <Sun size={18} style={{ color: 'var(--orange)' }} />
      ) : (
        <Moon size={18} style={{ color: 'var(--muted)' }} />
      )}
    </button>
  );
}
