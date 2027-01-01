import { Link } from 'react-router-dom';
import ThemeToggle from './ThemeToggle';
import { Brand } from './ui';

export default function Navbar() {
  return (
    <nav className="fixed top-0 left-0 right-0 z-50 glass">
      <div className="max-w-6xl mx-auto px-5 sm:px-8 h-16 flex items-center justify-between">
        <Link to="/"><Brand /></Link>
        <div className="flex items-center gap-3">
          <ThemeToggle />
          <Link to="/login" className="btn-primary">Sign in</Link>
        </div>
      </div>
    </nav>
  );
}
