import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import AiLimitNotice, { isAiLimitError } from '../components/AiLimitNotice';
import AskDoubt from '../components/AskDoubt';
import Navbar from '../components/Navbar';

export default function StudySummaryView({ onViewSource }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const budgetYear = searchParams.get('year') || '2025–26';
  const speechType = searchParams.get('speech') || 'Full';
  const topic = searchParams.get('topic') || 'Agriculture';

  const [summaryPoints, setSummaryPoints] = useState([]);
  const [status, setStatus] = useState('waking'); // 'waking' | 'ok' | 'insufficient' | 'unavailable'
  const [statusMessage, setStatusMessage] = useState('');
  const [mcqMessage, setMcqMessage] = useState('');
  const [limitCode, setLimitCode] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setStatus('waking');
    setStatusMessage('');
    setMcqMessage('');
    setLimitCode('');
    setSummaryPoints([]);
    api
      .postStudy(budgetYear, speechType, topic)
      .then((res) => {
        if (!active) return;
        if (res.status === 'ok' && res.summary_points?.length) {
          setSummaryPoints(res.summary_points);
          setMcqMessage(res.mcq_status && res.mcq_status !== 'ok' ? res.mcq_message : '');
          setStatus('ok');
        } else if (res.status === 'insufficient_source_material') {
          setStatusMessage(res.message);
          setStatus('insufficient');
        } else {
          setStatusMessage(res.message || 'Service temporarily unavailable.');
          setStatus('unavailable');
        }
      })
      .catch((err) => {
        if (!active) return;
        // Never show placeholder content: only verified summary points are displayed.
        setStatusMessage(err.message || 'Unable to load summary.');
        if (isAiLimitError(err)) {
          setLimitCode(err.code);
          setStatus('limit');
        } else {
          setStatus('unavailable');
        }
      });
    return () => {
      active = false;
    };
  }, [budgetYear, speechType, topic, reloadKey]);

  const quizLink = `/exam/setup?year=${encodeURIComponent(budgetYear)}&speech=${encodeURIComponent(
    speechType
  )}&topic=${encodeURIComponent(topic)}`;

  const handleOpenSource = (point) => {
    if (onViewSource) {
      onViewSource(point);
    } else {
      navigate(
        `/source?year=${encodeURIComponent(budgetYear)}&speech=${encodeURIComponent(speechType)}&para=${point.para_no}&page=${point.page}`
      );
    }
  };

  return (
    <div className="bg-warm-parchment text-charcoal font-body min-h-screen relative overflow-x-hidden">
      <Navbar />

      <section className="bg-deep-forest-green text-on-forest border-b border-dark-outline-variant">
        <div className="max-w-5xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex flex-col gap-1.5">
            <span className="font-label text-label-sm text-dark-secondary">
              {budgetYear} {speechType} · Study Summary
            </span>
            <h1 className="font-headline text-display-lg-mobile md:text-display-lg text-pure-white text-balance">
              {topic}
            </h1>
          </div>
          <div className="flex flex-wrap gap-3 self-start md:self-auto">
          <a
            href="#ask-doubt"
            className="btn-3d inline-flex items-center justify-center gap-2 px-5 py-3 rounded-md bg-dark-surface-container text-warm-parchment border border-muted-copper/60 hover:border-muted-copper transition-colors duration-state-change"
          >
            <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
              smart_toy
            </span>
            <span className="font-label text-label-lg">Ask the AI agent</span>
          </a>
          <Link
            to={quizLink}
            className="btn-3d inline-flex items-center justify-center gap-2 px-5 py-3 rounded-md bg-muted-copper text-on-copper hover:bg-dark-secondary self-start md:self-auto transition-colors duration-state-change"
          >
            <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
              quiz
            </span>
            <span className="font-label text-label-lg">Start Topic Quiz</span>
          </Link>
          </div>
        </div>
      </section>

      <main className="max-w-5xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl flex flex-col gap-gutter-lg">
        {status === 'ok' && (
          <article className="surface-3d-light rounded-xl bg-pure-white border border-warm-stone p-6 md:p-8 shadow-md flex flex-col gap-gutter-lg">
            <header className="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-warm-stone">
              <div>
                <h2 className="font-headline text-headline-md text-charcoal">Topic Summary Points</h2>
                <p className="font-body text-body-md text-light-on-surface-variant">
                  Every bullet is grounded directly in the official printed Union Budget speech.
                </p>
              </div>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
                <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                  verified
                </span>
                Source-verified
              </span>
            </header>

            <ul className="flex flex-col gap-gutter-md">
              {summaryPoints.map((pt) => (
                <li
                  key={pt.id}
                  className={`well-3d rounded-lg bg-warm-parchment p-5 flex flex-col gap-3 ${
                    pt.featured ? 'border-l-4 border-muted-copper' : 'border border-warm-stone'
                  }`}
                >
                  <p className="font-body text-body-lg text-charcoal text-pretty">{pt.text}</p>
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-warm-stone">
                    <div className="flex flex-wrap items-center gap-2">
                      {pt.featured ? (
                        <>
                          <span className="px-2.5 py-1 rounded-full bg-pure-white text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
                            Para {pt.para_no}
                          </span>
                          <span className="px-2.5 py-1 rounded-full bg-pure-white text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
                            Page {pt.page}
                          </span>
                          <span className="px-2.5 py-1 rounded-full bg-pure-white text-light-on-surface-variant border border-warm-stone font-label text-label-sm">
                            {pt.speechLabel}
                          </span>
                        </>
                      ) : (
                        <span className="px-2.5 py-1 rounded-full bg-pure-white text-charcoal border border-warm-stone font-label text-label-sm tabular-nums">
                          Para {pt.para_no} · Page {pt.page}
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
                        Source-verified
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {pt.featured && (
                        <a
                          href={pt.officialUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-copper-deep hover:underline font-label text-label-sm"
                        >
                          indiabudget.gov.in
                          <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                            open_in_new
                          </span>
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => handleOpenSource(pt)}
                        className={`btn-3d inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md font-label text-label-lg transition-colors duration-state-change ${
                          pt.featured
                            ? 'bg-deep-forest-green text-on-forest hover:bg-dark-surface-container-high'
                            : 'bg-pure-white text-charcoal border border-warm-stone hover:border-muted-copper'
                        }`}
                      >
                        View source
                      </button>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </article>
        )}

        {status === 'ok' && mcqMessage && (
          <p className="rounded-lg bg-sage-tint border border-soft-sage p-4 font-body text-body-md text-on-sage-tint" role="note">
            {mcqMessage} The summary above is still fully source-verified.
          </p>
        )}

        {status === 'waking' && (
          <div role="status" className="surface-3d-light rounded-lg bg-pure-white/80 backdrop-blur-md border border-warm-stone p-4 flex items-start gap-3">
            <span className="material-symbols-outlined text-deep-forest-green text-title-lg animate-spin" aria-hidden="true">
              hourglass_top
            </span>
            <div>
              <h3 className="font-headline text-title-md text-charcoal">Preparing your summary…</h3>
              <p className="font-body text-body-md text-light-on-surface-variant">
                Retrieving paragraphs from the {budgetYear} {speechType} speech and verifying every point. If the server
                was asleep this can take up to a minute.
              </p>
            </div>
          </div>
        )}

        {status === 'insufficient' && (
          <div role="alert" className="surface-3d-light rounded-lg bg-sage-tint border border-soft-sage p-4 flex items-start gap-3">
            <span className="material-symbols-outlined text-on-sage-tint text-title-lg" aria-hidden="true">
              info
            </span>
            <div>
              <h3 className="font-headline text-title-md text-on-sage-tint">Insufficient source material</h3>
              <p className="font-body text-body-md text-on-sage-tint">
                The {budgetYear} {speechType} speech does not contain enough verifiable text on “{topic}”, so no summary
                is shown. {statusMessage}
              </p>
            </div>
          </div>
        )}

        {status === 'limit' && (
          <AiLimitNotice code={limitCode} message={statusMessage} onRetry={() => setReloadKey((k) => k + 1)} />
        )}

        {status === 'unavailable' && (
          <div role="alert" className="surface-3d-light rounded-lg bg-light-secondary-container border border-muted-copper p-4 flex flex-col sm:flex-row sm:items-start gap-3">
            <span className="material-symbols-outlined text-light-on-secondary-container text-title-lg" aria-hidden="true">
              cloud_off
            </span>
            <div className="flex-1">
              <h3 className="font-headline text-title-md text-light-on-secondary-container">Summary could not be generated</h3>
              <p className="font-body text-body-md text-light-on-secondary-container">{statusMessage}</p>
            </div>
            <button
              type="button"
              onClick={() => setReloadKey((k) => k + 1)}
              className="btn-3d self-start px-4 py-2 rounded-md bg-deep-forest-green text-on-forest font-label text-label-lg"
            >
              Try again
            </button>
          </div>
        )}
        {status !== 'waking' && (
          <AskDoubt budgetYear={budgetYear} speechType={speechType} topic={topic} onOpenSource={handleOpenSource} />
        )}
      </main>
    </div>
  );
}
