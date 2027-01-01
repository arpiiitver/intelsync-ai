import { Check } from 'lucide-react';
import { lazy, Suspense, useEffect, useRef, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { Badge, Brand } from '../components/ui';
import { EMAIL_STATUS } from '../lib/format';

const Globe = lazy(() => import('../components/Globe'));

const STEPS = [
  ['Find the website', 'Searches for the company’s own site and checks that it really is theirs.'],
  ['Read it', 'Opens the about, team and contact pages. Sites that refuse automated visits are left alone.'],
  ['Record the facts', 'Notes what the company does, its sector, how it uses AI and signs of growth. Anything without a matching quote is thrown away.'],
  ['Rank the people', 'Puts heads of international business and exports first, then business development, then the chief executive.'],
  ['Check the email', 'Looks for a work address, tests it, and says plainly how far to trust it.'],
];

const SECTORS = [
  'Healthcare', 'Education', 'Entertainment', 'Consultancy', 'Construction and engineering',
  'Distribution', 'Accounting', 'Environment', 'Transport and logistics', 'Advertising',
  'Market research', 'Printing and publishing', 'Legal', 'Tourism and hospitality', 'IT and ITES',
  'Communication', 'Finance', 'Maintenance and repair', 'Research and development',
  'Scientific and technical',
];

const sheet = 'layer absolute rounded-2xl border p-5 sm:p-6';

/** Pulls the layers apart as the section scrolls through the window. */
function useSpread() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const scene = ref.current;
    if (!scene) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    let frame = 0;
    const update = () => {
      frame = 0;
      const { top, height } = scene.getBoundingClientRect();
      const travelled = (window.innerHeight - top) / (window.innerHeight * 0.55 + height * 0.5);
      const p = Math.max(0, Math.min(1, travelled * 1.25 - 0.25));
      scene.style.setProperty('--p', (1 - (1 - p) ** 3).toFixed(4));
    };
    const onScroll = () => { frame ||= requestAnimationFrame(update); };
    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);
  return ref;
}

function Layers() {
  const ref = useSpread();
  const z = (value: number) => ({ '--z': value }) as CSSProperties;
  return (
    <div
      ref={ref}
      role="img"
      aria-label="An example company web page, the sentence quoted from it, and the contact record made from that sentence, shown as three stacked layers"
      className="layers h-[26rem] sm:h-[32rem] grid place-items-center"
    >
      <div className="layers-stage w-[19rem] sm:w-[25rem] h-[20rem] sm:h-[23rem]" aria-hidden>
        <div className={`${sheet} inset-0 bg-surface border-line-strong shadow-[var(--shadow-high)]`} style={z(0)}>
          <div className="flex gap-1.5 mb-5">
            {[0, 1, 2].map((i) => <span key={i} className="size-2 rounded-full bg-line-strong" />)}
          </div>
          <p className="text-lg font-semibold mb-4">Our leadership</p>
          {[92, 78, 0, 86, 64, 90, 40].map((width, i) =>
            width ? (
              <span key={i} className="block h-2.5 rounded bg-surface-2 mb-3" style={{ width: `${width}%` }} />
            ) : (
              <p key={i} className="quote my-4">
                Kavita Menon<br />Head of International Business
              </p>
            ),
          )}
        </div>
        <div
          className={`${sheet} left-4 right-4 top-[38%] bg-[#fdf0da] text-[#2b1a00] border-[#f2a22f]`}
          style={z(95)}
        >
          <p className="font-quote text-base sm:text-xl leading-snug whitespace-nowrap">
            Kavita Menon<br />Head of International Business
          </p>
        </div>
        <div className={`${sheet} right-[14%] sm:right-4 -bottom-28 w-[85%] bg-[#013264] text-white border-white/20`} style={z(195)}>
          <p className="text-xs text-white/70">Best contact</p>
          <p className="text-lg font-semibold">Kavita Menon</p>
          <p className="text-sm text-white/80">Head of International Business</p>
          <p className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#8ff0c1]">
            <Check size={15} /> Email verified
          </p>
        </div>
      </div>
    </div>
  );
}

export default function LandingPage() {
  return (
    <div className="overflow-x-clip">
      <header className="relative bg-night text-white min-h-[min(100dvh,56rem)] flex flex-col overflow-hidden">
        <div className="absolute inset-y-0 right-0 w-full lg:w-[68%] lg:translate-x-[8%] max-lg:top-[46%] max-lg:h-[62%] max-lg:inset-y-auto">
          <Suspense fallback={null}><Globe className="w-full h-full" /></Suspense>
        </div>
        <div className="relative w-full max-w-7xl mx-auto px-5 sm:px-8 h-20 flex items-center justify-between">
          <Brand light />
          <Link to="/login" className="btn border-white/25 text-white hover:bg-white/10">Sign in</Link>
        </div>
        <div className="relative flex-1 w-full max-w-7xl mx-auto px-5 sm:px-8 flex flex-col justify-start lg:justify-center pt-10 lg:pt-0 pb-24 pointer-events-none">
          <h1 className="rise text-[2.75rem] sm:text-6xl lg:text-7xl tracking-[-0.04em] leading-[1.02]">
            Know who<br />to call.<br />See the proof.
          </h1>
          <p className="rise mt-6 text-lg text-white/75 max-w-[42ch]" style={{ '--i': 1 } as CSSProperties}>
            IntelSync finds the right contact at companies across India’s service sectors, and shows
            the exact words every fact came from.
          </p>
          <div className="rise mt-9 flex flex-wrap gap-3 pointer-events-auto" style={{ '--i': 2 } as CSSProperties}>
            <Link to="/login" className="btn btn-saffron min-h-12 px-6 text-base">Sign in</Link>
            <a href="#proof" className="btn min-h-12 px-6 text-base border-white/25 text-white bg-night/40 hover:bg-white/10">
              See how it works
            </a>
          </div>
        </div>
      </header>

      <main>
        <section id="proof" className="max-w-7xl mx-auto px-5 sm:px-8 py-20 lg:py-28 grid lg:grid-cols-2 gap-10 lg:gap-16 items-center">
          <div>
            <h2 className="text-4xl sm:text-5xl tracking-[-0.035em] max-w-[14ch]">
              No quote, no fact.
            </h2>
            <p className="mt-6 text-lg text-muted max-w-[48ch]">
              AI tools make things up. So every answer here has to come with a passage copied from
              the source, and the software looks for that passage on the page before saving anything.
            </p>
            <p className="mt-4 text-lg text-muted max-w-[48ch]">
              Press the <span className="proof-mark not-italic" aria-hidden><span>”</span></span>{' '}
              mark beside any value to read the words and open the page.
            </p>
          </div>
          <Layers />
        </section>

        <section className="bg-surface border-y border-line">
          <div className="max-w-7xl mx-auto px-5 sm:px-8 py-20 lg:py-28 grid lg:grid-cols-[1fr_1.4fr] gap-10 lg:gap-16">
            <h2 className="text-4xl sm:text-5xl tracking-[-0.035em] max-w-[12ch] lg:sticky lg:top-16 self-start">
              From a name to a person
            </h2>
            <ol>
              {STEPS.map(([title, text], i) => (
                <li key={title} className="grid grid-cols-[2.5rem_1fr] gap-x-4 py-6 border-t border-line first:border-0 first:pt-0">
                  <span className="text-2xl font-[650] text-link tabular-nums">{i + 1}</span>
                  <div>
                    <h3 className="text-xl">{title}</h3>
                    <p className="text-muted mt-1.5 max-w-[56ch]">{text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="max-w-7xl mx-auto px-5 sm:px-8 py-20 lg:py-28">
          <h2 className="text-4xl sm:text-5xl tracking-[-0.035em] max-w-[16ch]">
            A guess is always called a guess
          </h2>
          <dl className="mt-10 grid sm:grid-cols-2 lg:grid-cols-4 gap-x-8 gap-y-8">
            {(['verified', 'published', 'risky', 'guessed'] as const).map((key) => (
              <div key={key}>
                <dt><Badge tone={EMAIL_STATUS[key].tone}>{EMAIL_STATUS[key].label}</Badge></dt>
                <dd className="mt-3 text-muted">{EMAIL_STATUS[key].help}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="bg-night text-white">
          <div className="max-w-7xl mx-auto px-5 sm:px-8 py-20 lg:py-28">
            <h2 className="text-lg font-semibold text-white/70">Built around SEPC’s service sectors</h2>
            <p className="mt-6 text-2xl sm:text-4xl leading-[1.35] tracking-[-0.025em] font-medium">
              {SECTORS.map((name, i) => (
                <span key={name}>
                  {name}
                  {i < SECTORS.length - 1 && <><span className="text-saffron" aria-hidden>{'\u00a0'}/</span>{' '}</>}
                </span>
              ))}
            </p>
            <Link to="/login" className="btn btn-saffron min-h-12 px-6 text-base mt-12">Sign in</Link>
            <p className="mt-4 text-sm text-white/60">
              Accounts are by invitation. Ask your SEPC administrator for a link.
            </p>
          </div>
        </section>
      </main>

      <footer className="bg-night text-white/60 border-t border-white/10 text-sm">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 py-8 flex flex-wrap gap-x-10 gap-y-3 justify-between">
          <p>Made for the Services Export Promotion Council by students of VIT Pune.</p>
          <p>Aanya Jain, Abhijeet Bharate, Apoorv Patil, Arpit Verma</p>
        </div>
      </footer>
    </div>
  );
}
