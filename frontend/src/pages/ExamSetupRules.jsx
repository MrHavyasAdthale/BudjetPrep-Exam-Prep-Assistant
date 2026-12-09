import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import AiLimitNotice from '../components/AiLimitNotice';
import Navbar from '../components/Navbar';

const COUNT_OPTIONS = [
  { count: 5, duration: '07 min 30s' },
  { count: 10, duration: '15 min 00s' },
  { count: 15, duration: '22 min 30s' },
  { count: 20, duration: '30 min 00s' },
];

export default function ExamSetupRules({ onStartExam }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const prefillYear = searchParams.get('year');
  const prefillSpeech = searchParams.get('speech') || 'Full';
  const prefillTopic = searchParams.get('topic');

  const [speechOptions, setSpeechOptions] = useState([]);
  const [topicOptions, setTopicOptions] = useState([]);
  const [selectedSpeeches, setSelectedSpeeches] = useState(
    prefillYear ? [`${prefillYear.replace('-', '–')} ${prefillSpeech}`] : []
  );
  const [selectedTopics, setSelectedTopics] = useState(prefillTopic ? [prefillTopic] : []);
  const [questionCount, setQuestionCount] = useState(10);
  const [rulesAccepted, setRulesAccepted] = useState(false);
  const [starting, setStarting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [errorCode, setErrorCode] = useState('');

  // Speech and topic choices come from the backend, so they always match what is indexed.
  useEffect(() => {
    let active = true;
    api
      .getSpeeches()
      .then((res) => {
        if (!active) return;
        const labels = [];
        (res.years || [])
          .filter((y) => !y.pending)
          .forEach((y) => {
            labels.push(`${y.year} Full`);
            if (y.hasInterim) labels.push(`${y.year} Interim`);
          });
        setSpeechOptions(labels);
        setSelectedSpeeches((cur) => (cur.length ? cur : labels.slice(0, 1)));
      })
      .catch((err) => active && setErrorMsg(err.message || 'Unable to load speeches.'));
    api
      .getTopicCatalog()
      .then((res) => {
        if (!active) return;
        const names = (res.topics || []).map((t) => t.name);
        setTopicOptions(names);
        setSelectedTopics((cur) => (cur.length ? cur : names.slice(0, 1)));
      })
      .catch((err) => active && setErrorMsg(err.message || 'Unable to load topics.'));
    return () => {
      active = false;
    };
  }, []);

  const toggleItem = (item, list, setter) => {
    setter(list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  };

  const currentDuration = COUNT_OPTIONS.find((c) => c.count === questionCount)?.duration || '15 min 00s';

  const handleStart = async () => {
    if (!rulesAccepted || starting) return;
    if (!selectedSpeeches.length || !selectedTopics.length) {
      setErrorMsg('Select at least one speech and one topic.');
      return;
    }
    const config = {
      speeches: selectedSpeeches,
      topics: selectedTopics,
      question_count: questionCount,
      rules_accepted: true,
    };
    if (onStartExam) {
      onStartExam(config);
      return;
    }
    setStarting(true);
    setErrorMsg('');
    setErrorCode('');
    try {
      // Questions are generated from the selected speech paragraphs and verified server-side,
      // so this can take a little while the first time.
      const data = await api.setupExam(config);
      navigate('/exam', { state: data });
    } catch (err) {
      // Never fall back to placeholder questions: show the reason instead.
      setErrorMsg(err.message || 'Unable to start exam.');
      setErrorCode(err.code || '');
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="bg-warm-parchment text-charcoal font-body min-h-screen relative overflow-x-hidden">
      <Navbar />

      <section className="bg-deep-forest-green text-on-forest border-b border-dark-outline-variant">
        <div className="max-w-5xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl">
          <span className="font-label text-label-sm text-dark-secondary">Validated Question Bank · Timed Assessment</span>
          <h1 className="font-headline text-display-lg-mobile md:text-display-lg text-pure-white mt-1">
            Configure Timed Exam
          </h1>
        </div>
      </section>

      <main className="max-w-5xl mx-auto px-gutter-md md:px-gutter-lg py-gutter-xl">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg items-start">
          {/* Left: Selectors */}
          <section className="lg:col-span-7 flex flex-col gap-gutter-lg">
            <article className="surface-3d-light tilt-3d rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md flex flex-col gap-gutter-md">
              <h2 className="font-headline text-headline-md text-charcoal">1. Select Speech(es) &amp; Topic(s)</h2>

              <div className="flex flex-col gap-2">
                <span className="font-label text-label-sm text-light-on-surface-variant">Budget Speeches</span>
                <div className="flex flex-wrap gap-2">
                  {speechOptions.map((sp) => {
                    const active = selectedSpeeches.includes(sp);
                    return (
                      <button
                        key={sp}
                        type="button"
                        onClick={() => toggleItem(sp, selectedSpeeches, setSelectedSpeeches)}
                        className={`px-3.5 py-2 rounded-md border font-label text-label-lg transition-colors duration-state-change ${
                          active
                            ? 'bg-deep-forest-green text-on-forest border-deep-forest-green'
                            : 'bg-warm-parchment text-charcoal border-warm-stone hover:border-muted-copper'
                        }`}
                      >
                        {sp}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-col gap-2 pt-2">
                <span className="font-label text-label-sm text-light-on-surface-variant">Topics Included</span>
                <div className="flex flex-wrap gap-2">
                  {topicOptions.map((tp) => {
                    const active = selectedTopics.includes(tp);
                    return (
                      <button
                        key={tp}
                        type="button"
                        onClick={() => toggleItem(tp, selectedTopics, setSelectedTopics)}
                        className={`px-3 py-1.5 rounded-full border font-label text-label-sm transition-colors duration-state-change ${
                          active
                            ? 'bg-sage-tint text-on-sage-tint border-soft-sage'
                            : 'bg-warm-parchment text-light-on-surface-variant border-warm-stone'
                        }`}
                      >
                        {tp}
                      </button>
                    );
                  })}
                </div>
              </div>
            </article>

            <article className="surface-3d-light tilt-3d rounded-xl bg-pure-white border border-warm-stone p-6 shadow-md flex flex-col gap-gutter-md">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-headline text-headline-md text-charcoal">2. Question Count &amp; Duration</h2>
                <span className="px-3 py-1 rounded-full bg-warm-parchment text-copper-deep border border-warm-stone font-label text-label-sm tabular-nums">
                  Fixed Duration: {currentDuration}
                </span>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {COUNT_OPTIONS.map((opt) => {
                  const active = questionCount === opt.count;
                  return (
                    <button
                      key={opt.count}
                      type="button"
                      onClick={() => setQuestionCount(opt.count)}
                      className={`btn-3d py-3 px-4 rounded-md font-headline text-title-lg tabular-nums ${
                        active
                          ? 'bg-deep-forest-green text-on-forest border-2 border-muted-copper'
                          : 'bg-warm-parchment text-charcoal border border-warm-stone hover:border-muted-copper'
                      }`}
                    >
                      {opt.count} MCQs
                    </button>
                  );
                })}
              </div>
            </article>
          </section>

          {/* Right: Mandatory Pre-Exam Rules Warning Card */}
          <aside className="lg:col-span-5">
            <article className="surface-3d-dark tilt-3d rounded-xl bg-deep-forest-green text-warm-parchment border-2 border-muted-copper p-6 shadow-xl flex flex-col gap-gutter-md">
              <header className="flex items-start gap-3">
                <span className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-dark-surface-container-high text-dark-secondary border border-muted-copper/60 shrink-0">
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    gavel
                  </span>
                </span>
                <div>
                  <h2 className="font-headline text-headline-md text-pure-white">Mandatory Pre-Exam Rules</h2>
                  <p className="font-label text-label-sm text-dark-secondary">Read before starting the timer</p>
                </div>
              </header>

              <ul className="flex flex-col gap-3 font-body text-body-md text-warm-stone">
                <li className="flex items-start gap-2.5">
                  <span className="material-symbols-outlined text-dark-secondary text-title-md mt-0.5 shrink-0" aria-hidden="true">
                    tab_unselected
                  </span>
                  <span>
                    Switching browser tabs, clicking the address bar, or minimising the window immediately ends the exam and auto-submits saved answers.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <span className="material-symbols-outlined text-soft-sage text-title-md mt-0.5 shrink-0" aria-hidden="true">
                    calculate
                  </span>
                  <span>
                    Scoring: <strong className="text-pure-white">+1</strong> base mark per correct answer,{' '}
                    <strong className="text-pure-white">0</strong> for wrong/unanswered, plus a time bonus (
                    <strong className="text-pure-white">0.5 × unused share</strong> of the question&apos;s allocated time) for correct answers only.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <span className="material-symbols-outlined text-warm-parchment text-title-md mt-0.5 shrink-0" aria-hidden="true">
                    visibility
                  </span>
                  <span>Browser monitoring covers leaving the exam window only.</span>
                </li>
              </ul>

              <label className="flex items-center gap-3 p-3.5 rounded-md bg-dark-surface-container border border-dark-outline-variant cursor-pointer">
                <input
                  type="checkbox"
                  checked={rulesAccepted}
                  onChange={(e) => setRulesAccepted(e.target.checked)}
                  className="rounded-sm bg-dark-surface-container-lowest border-soft-sage text-muted-copper focus:ring-muted-copper"
                />
                <span className="font-label text-label-lg text-pure-white">
                  I understand the window-focus and scoring rules.
                </span>
              </label>

              <button
                type="button"
                disabled={!rulesAccepted || starting}
                onClick={handleStart}
                className={`btn-3d w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-md border transition-colors duration-state-change ${
                  rulesAccepted && !starting
                    ? 'bg-muted-copper text-on-copper border-muted-copper hover:bg-dark-secondary cursor-pointer'
                    : 'bg-dark-surface-container-highest text-warm-stone border-dark-outline-variant cursor-not-allowed'
                }`}
              >
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                  play_arrow
                </span>
                <span className="font-label text-label-lg">
                  {starting ? 'Preparing verified questions…' : 'I understand & Start Exam'}
                </span>
              </button>
              {starting && (
                <p className="font-body text-body-md text-warm-stone" role="status">
                  Generating questions from the selected speech paragraphs and checking each one against its source.
                  This can take up to a minute.
                </p>
              )}
              {errorMsg && errorCode && <AiLimitNotice code={errorCode} message={errorMsg} compact />}
              {errorMsg && !errorCode && (
                <p className="rounded-md bg-light-secondary-container border border-muted-copper p-3 font-body text-body-md text-light-on-secondary-container" role="alert">
                  {errorMsg}
                </p>
              )}
            </article>
          </aside>
        </div>
      </main>
    </div>
  );
}
