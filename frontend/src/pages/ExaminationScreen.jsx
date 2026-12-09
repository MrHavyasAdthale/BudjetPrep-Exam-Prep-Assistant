import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import AiLimitNotice from '../components/AiLimitNotice';

const LETTERS = ['A', 'B', 'C', 'D'];

export default function ExaminationScreen({
  onAnswerSave,
  onSubmitExam,
  enableAntiCheat = true,
}) {
  const navigate = useNavigate();
  const { state } = useLocation();
  const attemptId = state?.attempt_id || null;
  // Only questions issued by the backend for this attempt are ever shown (no placeholders).
  const questions = state?.questions || [];
  const notice = state?.notice || '';
  const noticeCode = state?.notice_code || '';
  const initialTotalSeconds = state?.total_seconds || 900;

  const submitDialogRef = useRef(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answers, setAnswers] = useState({});
  const [remainingTotal, setRemainingTotal] = useState(initialTotalSeconds);
  const [questionElapsed, setQuestionElapsed] = useState(0);

  const currentQ = questions[currentIndex] || questions[0];
  const answeredCount = Object.keys(answers).length;

  useEffect(() => {
    const timer = setInterval(() => {
      setRemainingTotal((prev) => (prev > 0 ? prev - 1 : 0));
      setQuestionElapsed((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const submitToBackend = async (terminatedReason = null) => {
    if (onSubmitExam) {
      onSubmitExam({ answers, terminatedReason });
      return;
    }
    if (attemptId) {
      try {
        const results = await api.submitExam(attemptId, terminatedReason);
        navigate('/results', { state: { terminated: Boolean(terminatedReason), results } });
        return;
      } catch {
        // fallback to client state if offline
      }
    }
    navigate('/results', { state: { terminated: Boolean(terminatedReason), answers } });
  };

  useEffect(() => {
    if (!enableAntiCheat || !questions.length) return undefined;
    const terminate = () => {
      submitToBackend('left_exam_window');
    };
    const handleVisibility = () => {
      if (document.visibilityState === 'hidden') terminate();
    };
    window.addEventListener('blur', terminate);
    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      window.removeEventListener('blur', terminate);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [enableAntiCheat, attemptId, answers]);

  const handleSelectOption = (optIndex) => {
    const next = { ...answers, [currentQ.id]: optIndex };
    setAnswers(next);
    if (onAnswerSave) {
      onAnswerSave({ questionId: currentQ.id, optionIndex: optIndex });
    } else if (attemptId) {
      api.saveExamAnswer(attemptId, currentQ.id, optIndex).catch(() => {});
    }
  };

  const handleConfirmSubmit = () => {
    submitDialogRef.current?.close();
    submitToBackend(null);
  };

  if (!questions.length) {
    return (
      <div className="bg-warm-parchment text-charcoal font-body min-h-screen flex items-center justify-center p-gutter-lg">
        <div className="surface-3d-light rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md max-w-md flex flex-col gap-4">
          <h1 className="font-headline text-headline-md text-charcoal">No exam in progress</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">
            Start an exam from the setup page so questions can be generated from the speeches you choose.
          </p>
          <Link to="/exam/setup" className="btn-3d self-start px-4 py-2 rounded-md bg-deep-forest-green text-on-forest font-label text-label-lg">
            Go to exam setup
          </Link>
        </div>
      </div>
    );
  }

  const mm = String(Math.floor(remainingTotal / 60)).padStart(2, '0');
  const ss = String(remainingTotal % 60).padStart(2, '0');
  const qRem = Math.max(0, currentQ.allocatedSeconds - questionElapsed);
  const qPct = Math.round((qRem / currentQ.allocatedSeconds) * 100);

  return (
    <div className="bg-warm-parchment text-charcoal font-body min-h-screen relative overflow-x-hidden flex flex-col justify-between">
      {/* Focused Exam Top Strip */}
      <div className="bg-deep-forest-green text-warm-parchment border-b border-dark-outline-variant px-gutter-md md:px-gutter-lg py-2.5">
        <div className="max-w-4xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-title-lg text-dark-secondary" aria-hidden="true">
              account_balance
            </span>
            <span className="font-headline text-title-md text-pure-white">BudgetPrep · Timed Examination</span>
          </div>
          <span className="font-label text-label-sm text-warm-stone">
            Window-focus monitoring active · Do not switch tabs
          </span>
        </div>
      </div>

      {notice && noticeCode && (
        <div className="max-w-4xl w-full mx-auto mt-4 px-gutter-md md:px-gutter-lg">
          <AiLimitNotice code={noticeCode} message={notice} compact />
        </div>
      )}
      {notice && !noticeCode && (
        <p className="max-w-4xl w-full mx-auto mt-4 px-gutter-md md:px-gutter-lg font-body text-body-md text-copper-deep" role="note">
          {notice}
        </p>
      )}

      {/* Distraction-Free Single-Question Bento Card */}
      <main className="max-w-4xl w-full mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl flex-1 flex items-center">
        <article className="surface-3d-light w-full rounded-xl bg-pure-white border border-warm-stone p-6 md:p-8 shadow-lg flex flex-col gap-gutter-lg">
          <header className="flex flex-col gap-3 pb-4 border-b border-warm-stone">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="px-3 py-1 rounded-full bg-deep-forest-green text-on-forest font-label text-label-sm tabular-nums">
                  Question {currentIndex + 1} of {questions.length}
                </span>
                <span className="px-3 py-1 rounded-full bg-warm-parchment text-copper-deep border border-warm-stone font-label text-label-sm">
                  {currentQ.complexity}
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
                  <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
                    cloud_done
                  </span>
                  Saved
                </span>
              </div>

              <div
                aria-live="polite"
                className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-light-secondary-container text-light-on-secondary-container border border-muted-copper"
              >
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  timer
                </span>
                <span className="font-label text-title-md tabular-nums">
                  {mm}:{ss}
                </span>
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <div className="flex items-center justify-between text-light-on-surface-variant">
                <span className="font-label text-label-sm">
                  Question Time Bonus Window ({currentQ.allocatedSeconds}s allocated)
                </span>
                <span className="font-label text-label-sm tabular-nums text-copper-deep">{qRem}s remaining</span>
              </div>
              <div className="w-full h-2 rounded-full bg-light-surface-container-low overflow-hidden border border-warm-stone">
                <div className="h-full rounded-full bg-deep-forest-green" style={{ width: `${qPct}%` }} />
              </div>
            </div>
          </header>

          <section className="flex flex-col gap-2">
            <span className="font-label text-label-sm text-copper-deep">{currentQ.speech}</span>
            <h1 className="font-headline text-headline-md text-charcoal text-pretty">{currentQ.question}</h1>
          </section>

          <fieldset className="flex flex-col gap-3">
            <legend className="sr-only">Select one option</legend>
            {currentQ.options.map((opt, idx) => {
              const selected = answers[currentQ.id] === idx;
              return (
                <button
                  key={LETTERS[idx]}
                  type="button"
                  onClick={() => handleSelectOption(idx)}
                  className={`well-3d text-left w-full rounded-lg p-4 flex items-center gap-4 ${
                    selected
                      ? 'bg-sage-tint border-2 border-deep-forest-green'
                      : 'bg-warm-parchment border border-warm-stone hover:border-muted-copper'
                  }`}
                >
                  <span
                    className={`inline-flex items-center justify-center w-9 h-9 rounded-md font-label text-label-lg shrink-0 ${
                      selected
                        ? 'bg-deep-forest-green text-on-forest'
                        : 'bg-pure-white text-charcoal border border-warm-stone'
                    }`}
                  >
                    {LETTERS[idx]}
                  </span>
                  <span className="font-body text-body-lg text-charcoal">{opt}</span>
                </button>
              );
            })}
          </fieldset>

          <footer className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-warm-stone">
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={currentIndex === 0}
                onClick={() => {
                  setCurrentIndex((i) => Math.max(0, i - 1));
                  setQuestionElapsed(0);
                }}
                className="btn-3d inline-flex items-center gap-1.5 px-4 py-2.5 rounded-md bg-warm-parchment text-charcoal border border-warm-stone hover:border-muted-copper font-label text-label-lg disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  arrow_back
                </span>
                Previous
              </button>
              <button
                type="button"
                disabled={currentIndex === questions.length - 1}
                onClick={() => {
                  setCurrentIndex((i) => Math.min(questions.length - 1, i + 1));
                  setQuestionElapsed(0);
                }}
                className="btn-3d inline-flex items-center gap-1.5 px-4 py-2.5 rounded-md bg-deep-forest-green text-on-forest hover:bg-dark-surface-container-high font-label text-label-lg disabled:opacity-50"
              >
                Next
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  arrow_forward
                </span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => submitDialogRef.current?.showModal()}
              className="btn-3d inline-flex items-center gap-1.5 px-4 py-2.5 rounded-md bg-copper-deep text-on-copper-deep hover:bg-light-secondary font-label text-label-lg"
            >
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                task_alt
              </span>
              Submit Exam
            </button>
          </footer>
        </article>
      </main>

      {/* In-Page Confirmation Modal */}
      <dialog
        ref={submitDialogRef}
        role="alertdialog"
        aria-labelledby="submit-title"
        aria-describedby="submit-body"
        className="w-full max-w-md rounded-xl bg-pure-white text-charcoal border border-warm-stone p-6 shadow-2xl backdrop:bg-light-scrim/60"
      >
        <header className="mb-3">
          <h2 id="submit-title" className="font-headline text-headline-md text-charcoal">
            Submit Exam Now?
          </h2>
        </header>
        <div id="submit-body" className="mb-6">
          <p className="font-body text-body-md text-light-on-surface-variant">
            You have answered {answeredCount} of {questions.length} questions. Once submitted, your base marks and time bonus will be calculated.
          </p>
        </div>
        <footer className="flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={() => submitDialogRef.current?.close()}
            className="px-4 py-2 rounded-md bg-warm-parchment text-charcoal border border-warm-stone font-label text-label-lg"
          >
            Return to Exam
          </button>
          <button
            type="button"
            onClick={handleConfirmSubmit}
            className="px-4 py-2 rounded-md bg-deep-forest-green text-on-forest font-label text-label-lg"
          >
            Confirm Submit
          </button>
        </footer>
      </dialog>
    </div>
  );
}
