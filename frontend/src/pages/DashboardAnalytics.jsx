import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import Navbar from '../components/Navbar';

export default function DashboardAnalytics() {
  // Every number here comes from the student's own saved activity (see backend/progress.py).
  const [data, setData] = useState({
    name: '',
    streakDays: 0,
    level: 1,
    levelTitle: '',
    xp: 0,
    xpTarget: 500,
    strengths: [],
    history: [],
    week: [],
    trend: [],
    totals: {},
    overallAccuracy: null,
    lastStudy: null,
  });
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    let active = true;
    api
      .getDashboard()
      .then((res) => {
        if (!active) return;
        setData({
          name: res.name || '',
          streakDays: res.streakDays ?? 0,
          level: res.level ?? 1,
          levelTitle: res.levelTitle ?? '',
          xp: res.xp ?? 0,
          xpTarget: res.xpTarget ?? 500,
          strengths: res.strengths || [],
          history: res.history || [],
          week: res.week || [],
          trend: res.trend || [],
          totals: res.totals || {},
          overallAccuracy: res.overallAccuracy ?? null,
          lastStudy: res.lastStudy || null,
        });
      })
      .catch((err) => {
        if (active) setErrorMsg(err.message || 'Unable to reach dashboard API.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const { streakDays, level, levelTitle, xp, xpTarget, strengths, history, week, trend, totals, overallAccuracy, lastStudy } =
    data;
  const levelStart = (level - 1) * 500;
  const pct = Math.max(0, Math.min(100, Math.round(((xp - levelStart) / (xpTarget - levelStart || 1)) * 100)));

  // Chart geometry for the last (up to) 6 exams: x from 58 to 526, y = 160 (0%) to 30 (100%).
  const chartX = (i) => (trend.length <= 1 ? 292 : 58 + (i * (526 - 58)) / (trend.length - 1));
  const chartY = (pctValue) => 160 - (Math.max(0, Math.min(100, pctValue)) / 100) * 130;
  const accuracyPoints = trend.map((t, i) => `${chartX(i)},${chartY(t.accuracy)}`).join(' ');

  return (
    <div className="bg-warm-parchment text-charcoal font-body min-h-screen relative overflow-x-hidden">
      <Navbar />

      {/* SIGNATURE HERO EXPERIENCE */}
      <section className="bg-deep-forest-green text-on-forest relative overflow-hidden border-b border-dark-outline-variant">
        <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
          <div className="absolute -top-32 left-1/3 w-96 h-96 rounded-full bg-dark-surface-container-highest/55 blur-3xl" />
          <div className="absolute bottom-0 right-1/6 w-80 h-80 rounded-full bg-muted-copper/15 blur-3xl" />
        </div>

        <div className="max-w-7xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl md:py-16 grid grid-cols-1 lg:grid-cols-12 gap-gutter-xl items-center relative z-10">
          <div className="lg:col-span-7 flex flex-col gap-gutter-lg">
            <div className="inline-flex self-start items-center gap-2 px-3 py-1 rounded-full bg-dark-surface-container/85 border border-dark-outline-variant">
              <span className="w-2 h-2 rounded-full bg-muted-copper" aria-hidden="true" />
              <span className="font-label text-label-sm text-warm-stone">Union Budget 2025–26 Edition · Verified Archive</span>
            </div>

            <h1 className="font-headline text-display-lg-mobile md:text-display-lg text-pure-white text-balance">
              Prepare smarter. Understand deeper. Achieve more.
            </h1>

            <p className="font-body text-body-lg text-warm-stone text-pretty max-w-2xl">
              Your structured companion for mastering India&apos;s Union Budget through verified study material and timed practice.
            </p>

            <div className="flex flex-wrap items-center gap-gutter-md pt-2">
              <Link
                to="/study"
                className="btn-3d inline-flex items-center justify-center gap-2 px-6 py-3 rounded-md bg-muted-copper text-on-copper border border-muted-copper hover:bg-dark-secondary transition-colors duration-state-change"
              >
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  menu_book
                </span>
                <span className="font-label text-label-lg">Study a Budget Speech</span>
              </Link>
              <Link
                to="/exam/setup"
                className="btn-3d inline-flex items-center justify-center gap-2 px-6 py-3 rounded-md bg-dark-surface-container/80 backdrop-blur-md text-warm-parchment border border-dark-outline-variant hover:border-muted-copper transition-colors duration-state-change"
              >
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  timer
                </span>
                <span className="font-label text-label-lg">Take Timed Exam</span>
              </Link>
            </div>
          </div>

          <div className="lg:col-span-5 flex justify-center lg:justify-end">
            <div className="relative w-full max-w-md">
              <div
                className="hidden sm:block absolute -top-4 -right-3 w-full h-full rounded-xl bg-warm-parchment/15 backdrop-blur-sm border border-warm-stone/25 transform rotate-3"
                aria-hidden="true"
              />
              <div
                className="hidden sm:block absolute -bottom-3 -left-3 w-full h-full rounded-xl bg-dark-surface-container/70 backdrop-blur-md border border-muted-copper/35 -rotate-2"
                aria-hidden="true"
              />

              <article className="relative rounded-xl bg-warm-parchment text-charcoal border border-warm-stone p-6 shadow-2xl flex flex-col gap-4">
                <div className="flex items-center justify-between gap-2 pb-3 border-b border-warm-stone">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-copper-deep" aria-hidden="true" />
                    <span className="font-label text-label-sm text-copper-deep uppercase tracking-wider">
                      Ministry of Finance · Part A
                    </span>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm tabular-nums">
                    Para 22 · p. 9
                  </span>
                </div>

                <div>
                  <h2 className="font-headline text-headline-md text-deep-forest-green">Union Budget 2025–26</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant mt-1.5">
                    &ldquo;The loan limit under the Modified Interest Subvention Scheme will be enhanced from ₹3 lakh to 5 lakh for loans taken through the KCC.&rdquo;
                  </p>
                </div>

                <div className="h-px bg-muted-copper/40" />

                <div className="grid grid-cols-3 gap-3 text-center">
                  <div className="rounded-md bg-pure-white p-2.5 border border-warm-stone">
                    <span className="font-headline text-title-lg text-deep-forest-green tabular-nums block">
                      {totals.examsCompleted ?? 0}
                    </span>
                    <span className="font-label text-label-sm text-light-on-surface-variant">Your exams</span>
                  </div>
                  <div className="rounded-md bg-pure-white p-2.5 border border-warm-stone">
                    <span className="font-headline text-title-lg text-copper-deep tabular-nums block">
                      {totals.correctAnswers ?? 0}
                    </span>
                    <span className="font-label text-label-sm text-light-on-surface-variant">Correct</span>
                  </div>
                  <div className="rounded-md bg-pure-white p-2.5 border border-warm-stone">
                    <span className="font-headline text-title-lg text-deep-forest-green tabular-nums block">
                      {overallAccuracy == null ? '–' : `${overallAccuracy}%`}
                    </span>
                    <span className="font-label text-label-sm text-light-on-surface-variant">Your accuracy</span>
                  </div>
                </div>
              </article>
            </div>
          </div>
        </div>
      </section>

      <main className="max-w-7xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl flex flex-col gap-gutter-xl">
        {errorMsg && (
          <p role="alert" className="rounded-lg bg-light-secondary-container border border-muted-copper p-4 font-body text-body-md text-light-on-secondary-container">
            Your progress couldn&apos;t be loaded: {errorMsg}
          </p>
        )}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
          {/* Sticky Learning-Progress Anchor */}
          <aside className="lg:col-span-4 lg:sticky lg:top-24 flex flex-col gap-gutter-lg">
            {/* Tile 1: Daily Learning Streak */}
            <article className="surface-3d-dark tilt-3d rounded-xl bg-deep-forest-green text-warm-parchment border border-dark-outline-variant p-6 shadow-xl flex flex-col gap-gutter-md">
              <header className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-headline text-headline-md text-pure-white">Daily Learning Streak</h2>
                  <p className="font-label text-label-sm text-warm-stone">Consecutive active study days</p>
                </div>
                <span className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-dark-surface-container-high border border-muted-copper/60 text-dark-secondary">
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    local_fire_department
                  </span>
                </span>
              </header>

              <div className="flex items-center gap-2.5">
                <span className="font-headline text-headline-lg text-pure-white tabular-nums">{streakDays}</span>
                <span className="font-label text-label-lg text-soft-sage">Days Running</span>
              </div>

              <div className="grid grid-cols-7 gap-1.5 text-center pt-2 border-t border-dark-outline-variant">
                {week.map((day) => (
                  <div key={day.date} className="flex flex-col items-center gap-1.5">
                    {day.active ? (
                      <span className="w-8 h-8 rounded-full bg-sage-container text-on-sage-container border border-soft-sage/50 inline-flex items-center justify-center">
                        <span className="material-symbols-outlined text-label-lg" aria-hidden="true">
                          check
                        </span>
                      </span>
                    ) : (
                      <span
                        className={`w-8 h-8 rounded-full bg-dark-surface-container-highest inline-flex items-center justify-center ${
                          day.today ? 'border border-muted-copper' : 'border border-dark-outline-variant'
                        }`}
                      >
                        {day.today && <span className="w-2.5 h-2.5 rounded-full bg-muted-copper" />}
                      </span>
                    )}
                    <span className={`font-label text-label-sm ${day.today ? 'text-dark-secondary' : 'text-warm-stone'}`}>
                      {day.label}
                    </span>
                  </div>
                ))}
              </div>
            </article>

            {/* Tile 2: Level & Badges */}
            <article className="surface-3d-light tilt-3d rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md flex flex-col gap-gutter-md">
              <header className="flex items-center justify-between gap-3">
                <div>
                  <span className="font-label text-label-sm text-copper-deep">
                    Level {level} · {levelTitle}
                  </span>
                  <h2 className="font-headline text-headline-md text-charcoal mt-0.5">Level &amp; Badges</h2>
                </div>
                <div className="relative w-14 h-14 shrink-0 flex items-center justify-center">
                  <svg viewBox="0 0 44 44" className="w-14 h-14 -rotate-90" aria-hidden="true">
                    <circle cx="22" cy="22" r="18" fill="none" stroke="#EAE4D6" strokeWidth="4" />
                    <circle
                      cx="22"
                      cy="22"
                      r="18"
                      fill="none"
                      stroke="#B47752"
                      strokeWidth="4"
                      strokeDasharray="113"
                      strokeDashoffset={Math.round(113 * (1 - pct / 100))}
                      strokeLinecap="round"
                    />
                  </svg>
                  <span className="absolute font-label text-label-sm text-charcoal tabular-nums">{pct}%</span>
                </div>
              </header>

              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <span className="font-label text-label-sm text-light-on-surface-variant">Progress to Level {level + 1}</span>
                  <span className="font-label text-label-sm text-deep-forest-green tabular-nums">
                    {xp.toLocaleString()} / {xpTarget.toLocaleString()} XP
                  </span>
                </div>
                <div className="w-full h-2.5 rounded-full bg-light-surface-container-low overflow-hidden border border-warm-stone">
                  <div className="h-full rounded-full bg-deep-forest-green" style={{ width: `${pct}%` }} />
                </div>
              </div>

              <div className="flex flex-wrap gap-2 pt-1">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
                  <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                    military_tech
                  </span>
                  {totals.studySessions ?? 0} summaries studied
                </span>
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-light-secondary-container text-light-on-secondary-container border border-muted-copper font-label text-label-sm">
                  <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                    bolt
                  </span>
                  {totals.doubtsAnswered ?? 0} doubts answered
                </span>
              </div>
            </article>
          </aside>

          {/* Right Progressive Bento Analytics Column */}
          <div className="lg:col-span-8 flex flex-col gap-gutter-lg">
            {/* Tile 3: Recent Scores & Performance Graph */}
            <article className="surface-3d-light tilt-3d rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md flex flex-col gap-gutter-md">
              <header className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-headline text-headline-md text-charcoal">Recent Scores &amp; Performance</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant">
                    Accuracy across your last {trend.length || 6} timed exams
                  </p>
                </div>
                <div className="flex items-center gap-4">
                  <span className="inline-flex items-center gap-1.5 font-label text-label-sm text-deep-forest-green">
                    <span className="w-2.5 h-2.5 rounded-full bg-deep-forest-green" /> Accuracy %
                  </span>

                </div>
              </header>

              <div className="w-full rounded-lg bg-warm-parchment border border-warm-stone p-4">
                {trend.length === 0 ? (
                  <p className="font-body text-body-md text-light-on-surface-variant py-10 text-center">
                    Your accuracy trend appears here after your first timed exam.
                  </p>
                ) : (
                  <svg
                    viewBox="0 0 560 195"
                    className="w-full h-52"
                    role="img"
                    aria-label={`Accuracy across your last ${trend.length} exams: ${trend.map((t) => `${t.accuracy}%`).join(', ')}`}
                  >
                    {[30, 75, 120].map((y) => (
                      <line key={y} x1="44" y1={y} x2="540" y2={y} stroke="#D8CDBB" strokeDasharray="4 4" strokeWidth="1" />
                    ))}
                    <line x1="44" y1="160" x2="540" y2="160" stroke="#D8CDBB" strokeWidth="1" />
                    <text x="8" y="34" fill="#404944" fontSize="11" fontFamily="Manrope">100%</text>
                    <text x="14" y="98" fill="#404944" fontSize="11" fontFamily="Manrope">50%</text>
                    <text x="20" y="164" fill="#404944" fontSize="11" fontFamily="Manrope">0%</text>
                    {trend.length > 1 && (
                      <polyline fill="none" stroke="#183C32" strokeWidth="2.5" points={accuracyPoints} />
                    )}
                    {trend.map((t, i) => (
                      <g key={t.id}>
                        <circle cx={chartX(i)} cy={chartY(t.accuracy)} r="4" fill="#183C32">
                          <title>{`${t.date}: ${t.accuracy}% accuracy, +${t.timeBonus} time bonus (${t.questions} MCQs)`}</title>
                        </circle>
                        <text x={chartX(i) - 14} y="180" fill="#404944" fontSize="11" fontFamily="Manrope">
                          {t.date}
                        </text>
                      </g>
                    ))}
                  </svg>
                )}
              </div>
            </article>

            {/* Asymmetric Split Row */}
            <div className="grid grid-cols-1 md:grid-cols-12 gap-gutter-lg items-stretch">
              <article className="md:col-span-7 surface-3d-light tilt-3d rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md flex flex-col justify-between gap-gutter-md">
                <header>
                  <h2 className="font-headline text-headline-md text-charcoal">Topic Strengths &amp; Weaknesses</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant">Accuracy across Union Budget domains</p>
                </header>

                <div className="flex flex-col gap-3.5">
                  {strengths.length === 0 && (
                    <p className="font-body text-body-md text-light-on-surface-variant">
                      Take a timed exam to see your accuracy by topic.
                    </p>
                  )}
                  {strengths.map((item) => (
                    <div key={item.topic}>
                      <div className="flex items-center justify-between mb-1">
                        <span className="font-body text-body-md text-charcoal">{item.topic}</span>
                        <span className={`font-label text-label-sm tabular-nums ${item.textClass}`}>
                          {item.accuracy}%
                        </span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-light-surface-container-low overflow-hidden">
                        <div className={`h-full rounded-full ${item.barClass}`} style={{ width: `${item.accuracy}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              </article>

              <article className="md:col-span-5 surface-3d-light tilt-3d rounded-xl bg-pure-white/75 backdrop-blur-md border border-warm-stone p-6 shadow-md flex flex-col justify-between gap-gutter-md">
                <header>
                  <span className="font-label text-label-sm text-copper-deep">
                    {lastStudy ? `${lastStudy.budgetYear} ${lastStudy.speechType} · ${lastStudy.date}` : 'Get started'}
                  </span>
                  <h2 className="font-headline text-headline-md text-charcoal mt-0.5">
                    {lastStudy ? 'Continue studying' : 'Start your first topic'}
                  </h2>
                </header>

                <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                  {lastStudy
                    ? `You last studied ${lastStudy.topic}. Re-read the summary or test yourself with a timed exam.`
                    : 'Pick a Budget year and topic to read a source-verified summary.'}
                </p>

                <footer className="pt-3 border-t border-warm-stone flex items-center justify-between gap-2">
                  <Link
                    to={
                      lastStudy
                        ? `/summary?year=${encodeURIComponent(lastStudy.budgetYear)}&speech=${encodeURIComponent(
                            lastStudy.speechType
                          )}&topic=${encodeURIComponent(lastStudy.topic)}`
                        : '/study'
                    }
                    className="inline-flex items-center gap-1.5 font-label text-label-lg text-deep-forest-green hover:text-copper-deep transition-colors duration-state-change"
                  >
                    {lastStudy ? `Resume ${lastStudy.topic}` : 'Choose a speech'}
                    <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                      arrow_forward
                    </span>
                  </Link>
                </footer>
              </article>
            </div>

            {/* Tile 6: Exam History Table */}
            <article className="surface-3d-light rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md flex flex-col gap-gutter-md">
              <header className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-headline text-headline-md text-charcoal">Exam History</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant">
                    Recent timed attempts with base marks, time bonus, and window status
                  </p>
                </div>
              </header>

              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-warm-stone text-light-on-surface-variant">
                      <th className="py-3 pr-4 font-label text-label-sm">Date</th>
                      <th className="py-3 px-4 font-label text-label-sm">Speech &amp; Topics</th>
                      <th className="py-3 px-4 font-label text-label-sm">Base + Bonus</th>
                      <th className="py-3 pl-4 font-label text-label-sm">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-warm-stone">
                    {history.length === 0 && (
                      <tr>
                        <td colSpan={5} className="py-4 font-body text-body-md text-light-on-surface-variant">
                          No exams yet. Your completed exams will be listed here.
                        </td>
                      </tr>
                    )}
                    {history.map((row) => (
                      <tr key={row.id}>
                        <td className="py-3.5 pr-4 font-label text-label-sm text-light-on-surface-variant tabular-nums">
                          {row.date}
                        </td>
                        <td className="py-3.5 px-4 font-body text-body-md text-charcoal">{row.label}</td>
                        <td
                          className={`py-3.5 px-4 font-label text-label-sm tabular-nums ${
                            row.terminated ? 'text-light-on-surface-variant' : 'text-deep-forest-green'
                          }`}
                        >
                          {row.score}
                        </td>
                        <td className="py-3.5 pl-4">
                          <span
                            className={`inline-flex items-center px-2.5 py-1 rounded-full border font-label text-label-sm ${
                              row.terminated
                                ? 'bg-light-secondary-container text-light-on-secondary-container border-muted-copper'
                                : 'bg-sage-tint text-on-sage-tint border-soft-sage'
                            }`}
                          >
                            {row.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </article>
          </div>
        </section>
      </main>
    </div>
  );
}
