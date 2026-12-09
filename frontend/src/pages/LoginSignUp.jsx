import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';

export default function LoginSignUp({ onAuthSubmit }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { configured, session, signIn, signUp, resetPassword } = useAuth();
  const returnTo = location.state?.from || '/dashboard';
  const [authMode, setAuthMode] = useState('signin');
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [infoMsg, setInfoMsg] = useState('');
  const [fullName, setFullName] = useState('');
  const [examTrack, setExamTrack] = useState('upsc');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const isSignup = authMode === 'signup';

  // Already signed in (or just confirmed the email link): go straight in.
  useEffect(() => {
    if (session) navigate(returnTo, { replace: true });
  }, [session, navigate, returnTo]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (onAuthSubmit) {
      onAuthSubmit({ mode: authMode, fullName, examTrack, email, password });
      return;
    }
    if (!configured) {
      setErrorMsg('Sign-in is not set up yet (missing Supabase settings on the website).');
      return;
    }
    setBusy(true);
    setErrorMsg('');
    setInfoMsg('');
    try {
      if (isSignup) {
        if (password.length < 8) throw new Error('Use a password of at least 8 characters.');
        const { needsConfirmation } = await signUp({ email, password, fullName: fullName.trim(), examTarget: examTrack });
        if (needsConfirmation) {
          setInfoMsg(`Account created. We sent a confirmation link to ${email}. Open it, then sign in here.`);
          setAuthMode('signin');
        }
      } else {
        await signIn(email, password);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Something went wrong. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setInfoMsg('');
    if (!email) {
      setErrorMsg('Type your email address first, then click "Forgot password?".');
      return;
    }
    try {
      await resetPassword(email);
      setInfoMsg(`If an account exists for ${email}, a password reset link is on its way.`);
    } catch (err) {
      setErrorMsg(err.message || 'Could not send the reset email.');
    }
  };

  return (
    <div className="bg-warm-parchment text-charcoal font-body min-h-screen relative overflow-x-hidden flex items-stretch">
      <main className="w-full min-h-screen grid grid-cols-1 lg:grid-cols-12">
        {/* Left Editorial Brand Column (Deep Forest Green) */}
        <section className="lg:col-span-6 bg-deep-forest-green text-on-forest relative overflow-hidden px-gutter-lg py-gutter-xl md:p-12 lg:p-16 flex flex-col justify-between gap-gutter-xl">
          <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
            <div className="absolute -top-24 -left-24 w-96 h-96 rounded-full bg-dark-surface-container-highest/50 blur-3xl" />
            <div className="absolute bottom-0 right-0 w-80 h-80 rounded-full bg-muted-copper/15 blur-3xl" />
          </div>

          <div className="relative z-10 flex items-center gap-3 animate-enter">
            <span className="surface-3d-dark inline-flex items-center justify-center w-11 h-11 rounded-md bg-dark-surface-container-high border border-muted-copper/50 text-warm-parchment shadow-md">
              <span className="material-symbols-outlined text-headline-md" aria-hidden="true">
                account_balance
              </span>
            </span>
            <div>
              <span className="font-headline text-headline-md text-pure-white block leading-none">BudgetPrep</span>
              <span className="font-label text-label-sm text-soft-sage">Union Budget Intelligence</span>
            </div>
          </div>

          <div className="relative z-10 flex flex-col gap-gutter-lg max-w-xl animate-enter-delay">
            <span className="inline-flex self-start items-center gap-2 px-3 py-1 rounded-full bg-dark-surface-container/80 border border-dark-outline-variant text-warm-stone font-label text-label-sm">
              <span className="w-2 h-2 rounded-full bg-muted-copper" aria-hidden="true" />
              UPSC · IBPS / SBI / RBI · SSC
            </span>

            <h1 className="font-headline text-display-lg-mobile md:text-display-lg text-pure-white text-balance">
              Master India’s Union Budget with primary-source precision.
            </h1>

            <p className="font-body text-body-lg text-warm-stone text-pretty">
              Every summary bullet and exam question traces directly to printed Union Budget speeches from 2016–17 through 2025–26.
            </p>

            <div className="flex flex-wrap gap-2.5 pt-2">
              <span className="inline-flex items-center gap-2 px-3.5 py-2 rounded-full bg-dark-surface-container/75 backdrop-blur-md border border-dark-outline-variant text-warm-parchment font-label text-label-sm">
                <span className="material-symbols-outlined text-title-md text-dark-secondary" aria-hidden="true">
                  menu_book
                </span>
                Official Budget Speeches
              </span>
              <span className="inline-flex items-center gap-2 px-3.5 py-2 rounded-full bg-dark-surface-container/75 backdrop-blur-md border border-dark-outline-variant text-warm-parchment font-label text-label-sm">
                <span className="material-symbols-outlined text-title-md text-soft-sage" aria-hidden="true">
                  verified
                </span>
                Paragraph-Cited MCQs
              </span>
              <span className="inline-flex items-center gap-2 px-3.5 py-2 rounded-full bg-dark-surface-container/75 backdrop-blur-md border border-dark-outline-variant text-warm-parchment font-label text-label-sm">
                <span className="material-symbols-outlined text-title-md text-dark-secondary" aria-hidden="true">
                  timer
                </span>
                Timed Exam Mode
              </span>
            </div>
          </div>

          <footer className="relative z-10 pt-6 border-t border-dark-outline-variant/60 flex flex-wrap items-center justify-between gap-2 text-warm-stone">
            <span className="font-label text-label-sm tabular-nums">Archive: 2016–17 to 2025–26</span>
            <span className="font-label text-label-sm text-soft-sage">indiabudget.gov.in verified</span>
          </footer>
        </section>

        {/* Right Auth Column (Warm Parchment + Frosted-Glass Card) */}
        <section className="lg:col-span-6 bg-warm-parchment relative flex flex-col justify-center items-center px-gutter-md py-gutter-xl md:p-12">
          <div className="w-full max-w-md animate-enter-delay">
            <article className="surface-3d-light tilt-3d rounded-xl bg-pure-white/85 backdrop-blur-xl border border-warm-stone p-6 md:p-8 shadow-xl flex flex-col gap-gutter-lg">
              <div>
                <h2 className="font-headline text-headline-md text-charcoal">Aspirant Access</h2>
                <p className="font-body text-body-md text-light-on-surface-variant mt-1">
                  Sign in to resume your study streak or create a new aspirant profile.
                </p>
              </div>

              <div
                className="grid grid-cols-2 gap-gutter-xs p-1 rounded-md bg-light-surface-container-low border border-warm-stone"
                role="tablist"
                aria-label="Authentication mode"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={!isSignup}
                  onClick={() => setAuthMode('signin')}
                  className={`py-2 px-3 rounded-sm font-label text-label-lg transition-colors duration-state-change ease-state-change ${
                    !isSignup
                      ? 'bg-deep-forest-green text-on-forest'
                      : 'text-light-on-surface-variant hover:text-charcoal'
                  }`}
                >
                  <span>Sign In</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={isSignup}
                  onClick={() => setAuthMode('signup')}
                  className={`py-2 px-3 rounded-sm font-label text-label-lg transition-colors duration-state-change ease-state-change ${
                    isSignup
                      ? 'bg-deep-forest-green text-on-forest'
                      : 'text-light-on-surface-variant hover:text-charcoal'
                  }`}
                >
                  <span>Sign Up</span>
                </button>
              </div>

              <form className="flex flex-col gap-gutter-md" onSubmit={handleSubmit}>
                {isSignup && (
                  <>
                    <div className="flex flex-col gap-gutter-xs">
                      <label htmlFor="full-name" className="font-label text-label-lg text-charcoal">
                        Full Name
                      </label>
                      <input
                        id="full-name"
                        type="text"
                        placeholder="Your name"
                        required
                        autoComplete="name"
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        className="w-full rounded-md bg-pure-white border border-warm-stone px-3.5 py-2.5 font-body text-body-md text-charcoal placeholder:text-light-outline focus:border-deep-forest-green focus:ring-1 focus:ring-deep-forest-green"
                      />
                    </div>

                    <div className="flex flex-col gap-gutter-xs">
                      <label htmlFor="exam-track" className="font-label text-label-lg text-charcoal">
                        Target Exam
                      </label>
                      <select
                        id="exam-track"
                        value={examTrack}
                        onChange={(e) => setExamTrack(e.target.value)}
                        className="w-full rounded-md bg-pure-white border border-warm-stone px-3.5 py-2.5 font-body text-body-md text-charcoal focus:border-deep-forest-green focus:ring-1 focus:ring-deep-forest-green"
                      >
                        <option value="upsc">UPSC Civil Services (CSE)</option>
                        <option value="banking">Banking (IBPS / SBI / RBI Grade B)</option>
                        <option value="ssc">SSC CGL / CHSL</option>
                      </select>
                    </div>
                  </>
                )}

                <div className="flex flex-col gap-gutter-xs">
                  <label htmlFor="email" className="font-label text-label-lg text-charcoal">
                    Email Address
                  </label>
                  <input
                    id="email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    className="w-full rounded-md bg-pure-white border border-warm-stone px-3.5 py-2.5 font-body text-body-md text-charcoal placeholder:text-light-outline focus:border-deep-forest-green focus:ring-1 focus:ring-deep-forest-green"
                  />
                </div>

                <div className="flex flex-col gap-gutter-xs">
                  <div className="flex items-center justify-between gap-2">
                    <label htmlFor="password" className="font-label text-label-lg text-charcoal">
                      Password
                    </label>
                    <a href="#reset" onClick={handleReset} className="font-label text-label-sm text-copper-deep hover:underline">
                      Forgot password?
                    </a>
                  </div>
                  <div className="relative">
                    <input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete={isSignup ? 'new-password' : 'current-password'}
                      minLength={isSignup ? 8 : undefined}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                      className="w-full rounded-md bg-pure-white border border-warm-stone px-3.5 py-2.5 pr-11 font-body text-body-md text-charcoal focus:border-deep-forest-green focus:ring-1 focus:ring-deep-forest-green"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label="Toggle password visibility"
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-light-on-surface-variant hover:text-charcoal p-1"
                    >
                      <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                        {showPassword ? 'visibility_off' : 'visibility'}
                      </span>
                    </button>
                  </div>
                </div>

                {errorMsg && (
                  <p role="alert" className="rounded-md bg-light-secondary-container border border-muted-copper p-3 font-body text-body-md text-light-on-secondary-container">
                    {errorMsg}
                  </p>
                )}
                {infoMsg && (
                  <p role="status" className="rounded-md bg-sage-tint border border-soft-sage p-3 font-body text-body-md text-on-sage-tint">
                    {infoMsg}
                  </p>
                )}
                <button
                  type="submit"
                  disabled={busy}
                  className="btn-3d w-full mt-2 inline-flex items-center justify-center gap-2 px-5 py-3 rounded-md bg-deep-forest-green text-on-forest border border-deep-forest-green hover:bg-dark-surface-container-high focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-muted-copper transition-colors duration-state-change ease-state-change"
                >
                  <span className="font-label text-label-lg">
                    {busy ? 'Please wait…' : isSignup ? 'Create Aspirant Account' : 'Sign In to BudgetPrep'}
                  </span>
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    arrow_forward
                  </span>
                </button>
              </form>
            </article>
          </div>
        </section>
      </main>
    </div>
  );
}
