import { useEffect, useState, type ReactNode } from 'react';
import { ThemeContext } from './theme';

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(() => localStorage.getItem('intelsync_theme') === 'dark');

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('intelsync_theme', dark ? 'dark' : 'light');
  }, [dark]);

  return (
    <ThemeContext value={{ dark, toggle: () => setDark((value) => !value) }}>
      {children}
    </ThemeContext>
  );
}
