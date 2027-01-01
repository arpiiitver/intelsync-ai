import { BellRing, Quote, UserRoundSearch } from 'lucide-react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';

const POINTS = [
  {
    icon: UserRoundSearch,
    title: 'Find the right person',
    text: 'Look up companies by service sector and see who to contact there.',
  },
  {
    icon: Quote,
    title: 'See the proof',
    text: 'Each researched fact keeps its source page, the exact quote and the date it was read.',
  },
  {
    icon: BellRing,
    title: 'Know when it changes',
    text: 'Records are checked again over time, and changes in leadership raise an alert.',
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-page">
      <Navbar />
      <header
        className="pt-36 pb-24"
        style={{ background: 'linear-gradient(160deg, #011E3E 0%, #013264 55%, #02438A 100%)' }}
      >
        <div className="max-w-6xl mx-auto px-5 sm:px-8">
          <p className="text-sm font-bold mb-4" style={{ color: '#F2A22F' }}>
            Services Export Promotion Council
          </p>
          <h1
            className="text-4xl sm:text-5xl leading-tight max-w-2xl mb-6"
            style={{ color: '#fff' }}
          >
            Verified contacts for India&apos;s service exports
          </h1>
          <p className="text-lg max-w-xl mb-10" style={{ color: 'rgba(255,255,255,0.75)' }}>
            IntelSync AI helps SEPC staff find companies across its service sectors, reach the right
            person, and trust what the record says.
          </p>
          <Link to="/login" className="btn-accent">Sign in</Link>
        </div>
      </header>
      <main className="max-w-6xl mx-auto px-5 sm:px-8 py-16 grid md:grid-cols-3 gap-10">
        {POINTS.map(({ icon: Icon, title, text }) => (
          <section key={title}>
            <Icon size={24} className="text-primary mb-4" aria-hidden />
            <h2 className="text-lg mb-2">{title}</h2>
            <p className="text-sm text-muted">{text}</p>
          </section>
        ))}
      </main>
    </div>
  );
}
