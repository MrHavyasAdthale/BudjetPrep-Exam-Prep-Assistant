import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import AiLimitNotice from '../components/AiLimitNotice';
import Navbar from '../components/Navbar';
import TimelineAgent from '../components/TimelineAgent';

export default function YearByYearTopicTimeline() {
  const [searchParams] = useSearchParams();
  const topic = searchParams.get('topic') || 'Agriculture';

  const trackRef = useRef(null);
  const dialogRef = useRef(null);
  // Only data returned by the backend is shown: no demo timeline on errors.
  const [years, setYears] = useState([]);
  const [comparisons, setComparisons] = useState([]);
  const [aiNotice, setAiNotice] = useState(null);
  const [error, setError] = useState(null); // { code, message }
  const [reloadKey, setReloadKey] = useState(0);
  const [viewState, setViewState] = useState('loading'); // 'live' | 'loading' | 'insufficient' | 'error'
  const [activeIndex, setActiveIndex] = useState(0);
  const [modalSource, setModalSource] = useState(null);

  useEffect(() => {
    let active = true;
    setViewState('loading');
    setError(null);
    api
      .getTimeline(topic)
      .then((res) => {
        if (!active) return;
        setComparisons(res.comparisons || []);
        setAiNotice(res.ai_notice || null);
        if (res.years?.some((y) => y.covered)) {
          setYears(res.years);
          setActiveIndex(res.years.length - 1);
          setModalSource(res.years[res.years.length - 1]);
          setViewState('live');
        } else {
          setViewState('insufficient');
        }
      })
      .catch((err) => {
        if (!active) return;
        setError({ code: err.code || '', message: err.message || 'Unable to load the timeline.' });
        setViewState('error');
      });
    return () => {
      active = false;
    };
  }, [topic, reloadKey]);

  const focusedYear = years[activeIndex] || years[0] || {};
  const coveredCount = years.filter((y) => y.covered).length;
  const speechLabelOf = (speechId) => {
    const y = years.find((x) => x.speech_id === speechId);
    return y ? y.year : speechId;
  };

  const focusYear = (idx) => {
    setActiveIndex(idx);
    const el = trackRef.current?.children?.[idx];
    el?.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
  };

  const openSourceModal = (item) => {
    setModalSource(item);
    dialogRef.current?.showModal();
  };

  // Answer items from the timeline agent -> the shape the source modal expects
  const openAgentSource = (a) =>
    openSourceModal({ year: a.year, speechLabel: a.speech_type, paraNo: a.para_no, page: a.page, quote: a.quote });

  return (
    <div className="bg-warm-parchment text-charcoal font-body min-h-screen relative overflow-x-hidden">
      <Navbar />

      {/* Deep Forest Green Editorial Context Banner */}
      <section className="bg-deep-forest-green text-on-forest relative overflow-hidden border-b border-dark-outline-variant">
        <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
          <div className="absolute -top-24 right-1/4 w-96 h-96 rounded-full bg-dark-surface-container-highest/50 blur-3xl" />
          <div className="absolute bottom-0 left-1/6 w-72 h-72 rounded-full bg-muted-copper/15 blur-3xl" />
        </div>

        <div className="max-w-7xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl relative z-10 flex flex-col gap-gutter-lg">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <Link
              to="/topics"
              className="btn-3d inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-dark-surface-container text-warm-parchment border border-dark-outline-variant hover:border-muted-copper font-label text-label-lg transition-colors duration-state-change"
            >
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                arrow_back
              </span>
              Back to Topics
            </Link>


          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-end">
            <div className="lg:col-span-8 flex flex-col gap-2">
              <div className="inline-flex self-start items-center gap-2 px-3 py-1 rounded-full bg-dark-surface-container/85 border border-dark-outline-variant">
                <span className="w-2 h-2 rounded-full bg-muted-copper" aria-hidden="true" />
                <span className="font-label text-label-sm text-warm-stone">Across 10 Budget Years</span>
              </div>
              <h1 className="font-headline text-display-lg-mobile md:text-display-lg text-pure-white text-balance">
                {topic}
              </h1>
              <p className="font-body text-body-lg text-warm-stone text-pretty max-w-2xl">
                Explore how this topic has evolved across India&apos;s Budget announcements.
              </p>
            </div>

            <div className="lg:col-span-4 flex flex-wrap lg:justify-end gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-dark-surface-container border border-dark-outline-variant font-label text-label-sm text-warm-parchment tabular-nums">
                <span className="material-symbols-outlined text-label-sm text-soft-sage" aria-hidden="true">
                  verified
                </span>
                {coveredCount} Covered · {years.length - coveredCount} Not covered
              </span>
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-dark-surface-container border border-dark-outline-variant font-label text-label-sm text-warm-stone tabular-nums">
                2016–17 → 2025–26
              </span>
            </div>
          </div>
        </div>
      </section>

      <main className="max-w-7xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl flex flex-col gap-gutter-xl">
        {/* The agent works on its own searches, so it is usable while the timeline loads or if it fails */}
        <TimelineAgent topic={topic} onOpenSource={openAgentSource} />
        {viewState === 'live' && (
          <div className="flex flex-col gap-gutter-xl">
            <section className="flex flex-col gap-gutter-md">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex flex-col gap-1">
                  <h2 className="font-headline text-headline-md text-charcoal">10-Year Chronological Archive</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant">
                    Scroll horizontally or use the step controls to inspect each Budget speech.
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <span className="px-3 py-1.5 rounded-full bg-pure-white border border-warm-stone font-label text-label-sm text-deep-forest-green tabular-nums">
                    Focused: {focusedYear.year}
                  </span>
                  <button
                    type="button"
                    onClick={() => focusYear(Math.max(0, activeIndex - 1))}
                    aria-label="Previous budget year"
                    className="btn-3d inline-flex items-center justify-center w-10 h-10 rounded-md bg-pure-white text-charcoal border border-warm-stone hover:border-muted-copper transition-colors duration-state-change"
                  >
                    <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                      chevron_left
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => focusYear(Math.min(years.length - 1, activeIndex + 1))}
                    aria-label="Next budget year"
                    className="btn-3d inline-flex items-center justify-center w-10 h-10 rounded-md bg-deep-forest-green text-on-forest border border-deep-forest-green hover:bg-dark-surface-container-high transition-colors duration-state-change"
                  >
                    <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                      chevron_right
                    </span>
                  </button>
                </div>
              </div>

              <div
                ref={trackRef}
                className="w-full overflow-x-auto snap-x snap-mandatory pb-4 pt-2 flex items-stretch gap-gutter-md"
                tabIndex={0}
                aria-label="Year-by-year timeline from 2016–17 to 2025–26"
              >
                {years.map((item, idx) => {
                  const isActive = idx === activeIndex;
                  if (!item.covered) {
                    return (
                      <article
                        key={item.year}
                        onClick={() => focusYear(idx)}
                        className={`w-72 sm:w-80 shrink-0 snap-start rounded-xl bg-light-surface-container-low border p-5 flex flex-col justify-between gap-4 cursor-pointer opacity-85 ${
                          isActive ? 'border-2 border-muted-copper' : 'border-warm-stone'
                        }`}
                      >
                        <div className="flex flex-col gap-3">
                          <header className="flex items-center justify-between gap-2 pb-3 border-b border-warm-stone">
                            <div>
                              <h3 className="font-headline text-headline-md text-light-on-surface-variant tabular-nums">
                                {item.year}
                              </h3>
                              <span className="font-label text-label-sm text-light-on-surface-variant">{item.speechLabel}</span>
                            </div>
                            <span className="px-2.5 py-1 rounded-full bg-light-surface-container-high text-charcoal font-label text-label-sm">
                              Not covered
                            </span>
                          </header>
                          <p className="font-body text-body-md text-light-on-surface-variant italic">{item.summary}</p>
                        </div>
                        <span className="font-label text-label-sm text-light-on-surface-variant">
                          No verifiable chunks above threshold
                        </span>
                      </article>
                    );
                  }

                  return (
                    <article
                      key={item.year}
                      onClick={() => focusYear(idx)}
                      className={`surface-3d-light tilt-3d w-72 sm:w-80 shrink-0 snap-start rounded-xl bg-pure-white/80 backdrop-blur-md p-5 shadow-md flex flex-col justify-between gap-4 cursor-pointer ${
                        isActive ? 'border-2 border-muted-copper shadow-lg' : 'border border-warm-stone'
                      }`}
                    >
                      <div className="flex flex-col gap-3">
                        <header className="flex items-center justify-between gap-2 pb-3 border-b border-warm-stone">
                          <div>
                            <h3 className="font-headline text-headline-md text-charcoal tabular-nums">{item.year}</h3>
                            <span className="font-label text-label-sm text-copper-deep">{item.speechLabel}</span>
                          </div>
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
                            <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                              verified
                            </span>
                            Source-verified
                          </span>
                        </header>
                        <p className="font-body text-body-md text-charcoal text-pretty">{item.summary}</p>
                      </div>
                      <footer className="flex flex-col gap-3 pt-3 border-t border-warm-stone">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="px-2.5 py-1 rounded-full bg-warm-parchment text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
                            Para {item.paraNo}
                          </span>
                          <span className="px-2.5 py-1 rounded-full bg-warm-parchment text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
                            Page {item.page}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            openSourceModal(item);
                          }}
                          className="btn-3d w-full inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-md bg-warm-parchment text-charcoal border border-warm-stone hover:border-muted-copper font-label text-label-lg transition-colors duration-state-change"
                        >
                          <span className="material-symbols-outlined text-title-md" aria-hidden="true">
                            menu_book
                          </span>
                          View source
                        </button>
                      </footer>
                    </article>
                  );
                })}
              </div>
            </section>

            {/* AI Comparative Insights (from the backend, each claim cites a paragraph) */}
            <section className="flex flex-col gap-gutter-lg pt-4 border-t border-warm-stone">
              <header className="flex flex-col gap-1.5">
                <span className="inline-flex self-start items-center gap-1.5 px-3 py-1 rounded-full bg-pure-white border border-warm-stone font-label text-label-sm text-copper-deep">
                  <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                    auto_awesome
                  </span>
                  AI Comparative Insights
                </span>
                <h2 className="font-headline text-headline-lg text-charcoal">How the topic evolved</h2>
                <p className="font-body text-body-md text-light-on-surface-variant max-w-2xl">
                  Observations grounded strictly in printed Budget speeches. Each one names the paragraphs it compares.
                </p>
              </header>

              {aiNotice && (
                <AiLimitNotice
                  code={aiNotice.code}
                  message={`Some year-to-year comparisons couldn't be written. ${aiNotice.message}`}
                  onRetry={() => setReloadKey((k) => k + 1)}
                />
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-lg items-stretch">
                {comparisons
                  .filter((c) => c.status === 'ok' && c.framing_shift)
                  .map((c) => (
                    <article
                      key={`${c.year_a_speech_id}-${c.year_b_speech_id}`}
                      className="surface-3d-light rounded-xl bg-pure-white/85 border border-warm-stone p-6 shadow-md flex flex-col gap-3"
                    >
                      <span className="self-start px-2.5 py-1 rounded-full bg-deep-forest-green text-on-forest font-label text-label-sm tabular-nums">
                        {speechLabelOf(c.year_a_speech_id)} → {speechLabelOf(c.year_b_speech_id)}
                      </span>
                      <p className="font-body text-body-lg text-charcoal text-pretty">{c.framing_shift.note}</p>
                      <span className="font-label text-label-sm text-light-on-surface-variant tabular-nums">
                        Para {c.framing_shift.year_a_para_no} → Para {c.framing_shift.year_b_para_no}
                      </span>
                    </article>
                  ))}
              </div>
              {!aiNotice && !comparisons.some((c) => c.status === 'ok' && c.framing_shift) && (
                <p className="font-body text-body-md text-light-on-surface-variant">
                  No year-to-year comparison could be verified against the speech paragraphs for this topic.
                </p>
              )}
            </section>

          </div>
        )}

        {viewState === 'loading' && (
          <section className="flex flex-col gap-gutter-lg" aria-live="polite">
            <div className="surface-3d-light rounded-xl bg-pure-white/80 backdrop-blur-md border border-warm-stone p-6 flex items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <span className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-warm-parchment border border-warm-stone text-copper-deep">
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    hourglass_top
                  </span>
                </span>
                <div>
                  <h2 className="font-headline text-title-lg text-charcoal">Aligning 10-year speech citations…</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant">
                    Fetching verified paragraphs and page indices from 2016–17 to 2025–26.
                  </p>
                </div>
              </div>
            </div>
          </section>
        )}

        {viewState === 'error' && error && (
          <section className="max-w-3xl">
            {error.code ? (
              <AiLimitNotice code={error.code} message={error.message} onRetry={() => setReloadKey((k) => k + 1)} />
            ) : (
              <p role="alert" className="rounded-lg bg-light-secondary-container border border-muted-copper p-4 font-body text-body-md text-light-on-secondary-container">
                {error.message}
              </p>
            )}
          </section>
        )}

        {viewState === 'insufficient' && (
          <section className="flex flex-col gap-gutter-lg">
            <article className="surface-3d-light rounded-xl bg-sage-tint border border-soft-sage p-6 md:p-8 flex flex-col gap-4 max-w-3xl">
              <div className="flex items-start gap-4">
                <span className="inline-flex items-center justify-center w-11 h-11 rounded-md bg-pure-white border border-soft-sage text-deep-forest-green shrink-0">
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    fact_check
                  </span>
                </span>
                <div className="flex flex-col gap-2">
                  <span className="font-label text-label-sm text-deep-forest-green uppercase tracking-wider">
                    How the topic evolved · Insufficient Evidence
                  </span>
                  <h2 className="font-headline text-headline-md text-on-sage-tint">
                    Comparative insights cannot be established for this topic
                  </h2>
                  <p className="font-body text-body-lg text-on-sage-tint text-pretty">
                    Fewer than two Budget speeches in the 2016–17 to 2025–26 archive contain verifiable standalone paragraphs on this domain. BudgetPrep does not extrapolate or invent cross-year comparisons without primary-source citations.
                  </p>
                </div>
              </div>
              <div className="pt-3 border-t border-soft-sage flex flex-wrap items-center justify-between gap-3">
                <span className="font-label text-label-sm text-on-sage-tint">Return to Topics to select another domain</span>
                <Link
                  to="/topics"
                  className="btn-3d px-4 py-2 rounded-md bg-deep-forest-green text-on-forest font-label text-label-lg"
                >
                  Back to Topics
                </Link>
              </div>
            </article>
          </section>
        )}
      </main>

      {/* Reused BudgetPrep Source Viewer Modal */}
      <dialog
        ref={dialogRef}
        aria-labelledby="source-viewer-title"
        aria-describedby="source-viewer-quote"
        className="surface-3d-light w-full max-w-3xl rounded-xl bg-pure-white/95 backdrop-blur-xl text-charcoal border border-warm-stone p-6 md:p-8 shadow-2xl backdrop:bg-light-scrim/70"
      >
        <div className="flex flex-col gap-gutter-lg">
          <header className="flex items-start justify-between gap-4 pb-4 border-b border-warm-stone">
            <div className="flex flex-col gap-2">
              <span className="inline-flex self-start items-center gap-1.5 px-3 py-1 rounded-full bg-deep-forest-green text-on-forest font-label text-label-sm">
                {modalSource?.year} · {modalSource?.speechLabel}
              </span>
              <h2 id="source-viewer-title" className="font-headline text-headline-md text-charcoal">
                Official Budget Speech Source
              </h2>
            </div>
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              aria-label="Close source viewer"
              className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-warm-parchment text-charcoal border border-warm-stone hover:border-muted-copper shrink-0 transition-colors duration-state-change"
            >
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                close
              </span>
            </button>
          </header>

          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-warm-parchment text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
              Para {modalSource?.paraNo}
            </span>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-warm-parchment text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
              Page {modalSource?.page}
            </span>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
              <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                verified
              </span>
              Verbatim Official Text
            </span>
          </div>

          <div id="source-viewer-quote" className="well-3d rounded-lg bg-warm-parchment border-l-4 border-muted-copper p-5 md:p-6 flex flex-col gap-3">
            <span className="font-label text-label-sm text-copper-deep uppercase tracking-wider">Printed Speech Excerpt</span>
            <blockquote className="font-body text-body-lg text-charcoal text-pretty leading-relaxed">
              {modalSource?.quote}
            </blockquote>
          </div>

          <footer className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-warm-stone">
            <span className="font-label text-label-sm text-light-on-surface-variant">Source: Ministry of Finance · indiabudget.gov.in</span>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => dialogRef.current?.close()}
                className="btn-3d px-4 py-2.5 rounded-md bg-warm-parchment text-charcoal border border-warm-stone hover:border-muted-copper font-label text-label-lg transition-colors duration-state-change"
              >
                Back to Timeline
              </button>
              <a
                href={`https://www.indiabudget.gov.in#page=${modalSource?.page || 1}`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-3d inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-md bg-deep-forest-green text-on-forest hover:bg-dark-surface-container-high transition-colors duration-state-change"
              >
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  open_in_new
                </span>
                <span className="font-label text-label-lg">Open Official PDF (Page {modalSource?.page})</span>
              </a>
            </div>
          </footer>
        </div>
      </dialog>
    </div>
  );
}
