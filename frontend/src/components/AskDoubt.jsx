import { useState } from 'react';
import { api } from '../api/client';
import AgentSteps from './AgentSteps';
import AiLimitNotice, { isAiLimitError } from './AiLimitNotice';

const MAX_LEN = 300;

/**
 * "Ask a doubt" box, answered by the BudgetPrep agent. The agent may search the
 * selected speech several times (and open paragraphs) before answering, but only
 * inside that one speech; every sentence shows the paragraph it came from.
 * Off-topic or uncovered questions get a clear "not in this speech" reply.
 * The last two answered doubts are sent along so follow-up questions work.
 */
export default function AskDoubt({ budgetYear, speechType, topic, onOpenSource }) {
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [history, setHistory] = useState([]); // newest first

  const handleSubmit = async (e) => {
    e.preventDefault();
    const q = question.trim();
    if (q.length < 5 || asking) return;
    setAsking(true);
    let entry;
    try {
      // history is newest first; send the last two answered turns, oldest first
      const prior = history
        .filter((h) => h.status === 'ok' || h.status === 'not_in_speech')
        .slice(0, 2)
        .reverse()
        .map((h) => ({ question: h.question, answer: h.answer.map((a) => a.text).join(' ') }));
      const res = await api.askDoubt(budgetYear, speechType, topic, q, prior);
      entry = {
        question: q,
        status: res.status,
        message: res.message,
        answer: res.answer || [],
        steps: res.agent_steps || [],
      };
    } catch (err) {
      entry = {
        question: q,
        status: isAiLimitError(err) ? 'limit' : 'error',
        code: err.code,
        message: err.message || 'Unable to answer right now.',
        answer: [],
      };
    }
    setHistory((h) => [entry, ...h].slice(0, 5));
    if (entry.status === 'ok') setQuestion('');
    setAsking(false);
  };

  return (
    <section
      id="ask-doubt"
      aria-labelledby="ask-doubt-heading"
      className="surface-3d-light rounded-xl bg-pure-white border border-warm-stone p-6 md:p-8 shadow-md flex flex-col gap-gutter-md"
    >
      <header>
        <h2 id="ask-doubt-heading" className="font-headline text-headline-md text-charcoal">
          Ask a doubt · AI agent
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant">
          An AI agent searches only the {budgetYear} {speechType} Budget speech, as many times as it needs, then
          answers. Each sentence links to the paragraph it comes from. You can ask follow-up questions.
        </p>
      </header>

      <form onSubmit={handleSubmit} className="flex flex-col gap-2">
        <label htmlFor="ask-doubt-input" className="font-label text-label-sm text-light-on-surface-variant">
          Your question
        </label>
        <textarea
          id="ask-doubt-input"
          value={question}
          onChange={(e) => setQuestion(e.target.value.slice(0, MAX_LEN))}
          rows={2}
          placeholder={`e.g. What does this speech say about ${topic.toLowerCase()}?`}
          className="w-full rounded-md border border-warm-stone bg-warm-parchment p-3 font-body text-body-md text-charcoal focus:border-muted-copper focus:ring-muted-copper"
        />
        <div className="flex items-center justify-between gap-3">
          <span className="font-label text-label-sm text-light-on-surface-variant tabular-nums">
            {question.length}/{MAX_LEN}
          </span>
          <button
            type="submit"
            disabled={asking || question.trim().length < 5}
            className={`btn-3d inline-flex items-center gap-1.5 px-4 py-2 rounded-md font-label text-label-lg transition-colors duration-state-change ${
              asking || question.trim().length < 5
                ? 'bg-light-surface-container-high text-light-on-surface-variant cursor-not-allowed'
                : 'bg-deep-forest-green text-on-forest hover:bg-dark-surface-container-high'
            }`}
          >
            <span className="material-symbols-outlined text-title-md" aria-hidden="true">
              help
            </span>
            {asking ? 'Agent is searching the speech…' : 'Ask'}
          </button>
        </div>
      </form>

      <ul className="flex flex-col gap-gutter-md" aria-live="polite">
        {history.map((item, i) => (
          <li key={`${i}-${item.question}`} className="well-3d rounded-lg bg-warm-parchment p-5 flex flex-col gap-3 border border-warm-stone">
            <p className="font-label text-label-lg text-charcoal">Q: {item.question}</p>
            {item.status === 'ok' ? (
              <>
                <div className="flex flex-col gap-2">
                  {item.answer.map((a, j) => (
                    <p key={j} className="font-body text-body-lg text-charcoal text-pretty">
                      {a.text}{' '}
                      <button
                        type="button"
                        onClick={() => onOpenSource(a)}
                        className="inline-flex items-center px-2 py-0.5 rounded-full bg-pure-white text-copper-deep border border-warm-stone hover:border-muted-copper font-label text-label-sm tabular-nums"
                      >
                        Para {a.para_no} · Page {a.page}
                      </button>
                    </p>
                  ))}
                </div>
                <span className="inline-flex self-start items-center gap-1 px-2.5 py-1 rounded-full bg-sage-tint text-on-sage-tint border border-soft-sage font-label text-label-sm">
                  Source-verified
                </span>
                <AgentSteps steps={item.steps} />
              </>
            ) : item.status === 'limit' ? (
              <AiLimitNotice code={item.code} message={item.message} compact />
            ) : (
              <>
                <p
                  role="alert"
                  className={`font-body text-body-md ${
                    item.status === 'not_in_speech' ? 'text-on-sage-tint' : 'text-light-on-secondary-container'
                  }`}
                >
                  {item.message}
                </p>
                <AgentSteps steps={item.steps} />
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
