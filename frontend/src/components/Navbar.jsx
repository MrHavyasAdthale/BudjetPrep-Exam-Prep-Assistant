import { useRef } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';

const TARGET_LABELS = { upsc: 'UPSC CSE', banking: 'Banking', ssc: 'SSC' };

export default function Navbar({ userLabel }) {
  const drawerRef = useRef(null);
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { user, signOut } = useAuth();
  const meta = user?.user_metadata || {};
  const label =
    userLabel ||
    [meta.full_name || user?.email, TARGET_LABELS[meta.exam_target]].filter(Boolean).join(' · ') ||
    'Sign in';
  const handleSignOut = async () => {
    await signOut();
    navigate('/login', { replace: true });
  };

  const isStudy =
    pathname.startsWith('/study') ||
    pathname.startsWith('/topics') ||
    pathname.startsWith('/summary') ||
    pathname.startsWith('/source') ||
    pathname.startsWith('/timeline');
  const isExam = pathname.startsWith('/exam') || pathname.startsWith('/results');
  const isDashboard = pathname === '/dashboard';

  const navLinkClass = (active) =>
    active
      ? 'px-3.5 py-2 rounded-md bg-dark-surface-container-high text-warm-parchment border border-muted-copper/60 font-label text-label-lg'
      : 'px-3.5 py-2 rounded-md text-warm-stone hover:text-pure-white hover:bg-dark-surface-container font-label text-label-lg transition-colors duration-state-change';

  const drawerLinkClass = (active) =>
    active
      ? 'px-3.5 py-2.5 rounded-md bg-dark-surface-container-high text-warm-parchment font-label text-label-lg'
      : 'px-3.5 py-2.5 rounded-md text-warm-stone font-label text-label-lg';

  return (
    <>
      <header className="sticky top-0 z-30 bg-deep-forest-green/95 backdrop-blur-md border-b border-dark-outline-variant">
        <div className="max-w-7xl mx-auto px-gutter-md md:px-gutter-lg h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-gutter-lg">
            <Link to="/dashboard" className="flex items-center gap-2.5 text-pure-white">
              <span className="inline-flex items-center justify-center w-9 h-9 rounded-md bg-dark-surface-container-high border border-muted-copper/50 text-warm-parchment">
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  account_balance
                </span>
              </span>
              <span className="font-headline text-title-lg text-pure-white">BudgetPrep</span>
            </Link>

            <nav className="hidden md:flex items-center gap-gutter-xs" aria-label="Primary navigation">
              <Link to="/dashboard" aria-current={isDashboard ? 'page' : undefined} className={navLinkClass(isDashboard)}>
                Dashboard
              </Link>
              <Link to="/study" aria-current={isStudy ? 'page' : undefined} className={navLinkClass(isStudy)}>
                Study
              </Link>
              <Link to="/exam/setup" aria-current={isExam ? 'page' : undefined} className={navLinkClass(isExam)}>
                Timed Exam
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-gutter-sm">
            <span className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-dark-surface-container border border-dark-outline-variant">
              <span className="w-2 h-2 rounded-full bg-soft-sage" aria-hidden="true" />
              <span className="font-label text-label-sm text-warm-parchment">{label}</span>
            </span>
            {user && (
              <button
                type="button"
                onClick={handleSignOut}
                className="hidden sm:inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-warm-stone hover:text-pure-white hover:bg-dark-surface-container font-label text-label-sm transition-colors"
              >
                <span className="material-symbols-outlined text-title-md" aria-hidden="true">
                  logout
                </span>
                Sign out
              </button>
            )}
            <button
              type="button"
              onClick={() => drawerRef.current?.showModal()}
              aria-label="Open navigation menu"
              className="md:hidden inline-flex items-center justify-center w-10 h-10 rounded-md bg-dark-surface-container text-warm-parchment border border-dark-outline-variant"
            >
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                menu
              </span>
            </button>
          </div>
        </div>
      </header>

      <dialog
        ref={drawerRef}
        aria-labelledby="drawer-title"
        className="w-72 rounded-r-xl bg-deep-forest-green text-warm-parchment border-r border-dark-outline-variant p-6 shadow-2xl backdrop:bg-light-scrim/60"
      >
        <header className="flex items-center justify-between pb-4 border-b border-dark-outline-variant">
          <h2 id="drawer-title" className="font-headline text-title-lg text-pure-white">
            BudgetPrep
          </h2>
          <button
            type="button"
            onClick={() => drawerRef.current?.close()}
            aria-label="Close navigation"
            className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-dark-surface-container text-warm-parchment border border-dark-outline-variant"
          >
            <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
              close
            </span>
          </button>
        </header>
        <nav className="mt-4 flex flex-col gap-2">
          <Link to="/dashboard" onClick={() => drawerRef.current?.close()} className={drawerLinkClass(isDashboard)}>
            Dashboard
          </Link>
          <Link to="/study" onClick={() => drawerRef.current?.close()} className={drawerLinkClass(isStudy)}>
            Study
          </Link>
          <Link to="/exam/setup" onClick={() => drawerRef.current?.close()} className={drawerLinkClass(isExam)}>
            Timed Exam
          </Link>
          <Link to="/timeline" onClick={() => drawerRef.current?.close()} className={drawerLinkClass(pathname === '/timeline')}>
            Topic Timeline
          </Link>
          {user && (
            <button type="button" onClick={handleSignOut} className="text-left px-3.5 py-2.5 rounded-md text-warm-stone font-label text-label-lg">
              Sign out ({label})
            </button>
          )}
        </nav>
      </dialog>
    </>
  );
}
