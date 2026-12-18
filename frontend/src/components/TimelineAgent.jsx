import { useState } from 'react';
import { api } from '../api/client';
import AgentSteps from './AgentSteps';
import AiLimitNotice, { isAiLimitError } from './AiLimitNotice';

const MAX_LEN = 300;

/**
 * "Ask the timeline" agent. The agent searches the Budget speeches year by year
 * for the student's question about this topic, then answers with one cited
 * sentence per year, in chronological order. Every sentence is checked against
 * the paragraph it cites before it is shown (see backend/agent.py).
 */
export default function TimelineAgent({ topic, onOpenSource }) {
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
      const prior = history
        .filter((h) => h.status === 'ok' || h.status === 'not_in_speech')
        .slice(0, 2)
        .reverse()
        .map((h) => ({ question: h.question, answer: h.answer.map((a) => `${a.year}: ${a.text}`).join(' ') }));
      const res = await api.askTimeline(topic, q, prior);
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
        steps: [],
      };
    }
    setHistory((h) => [entry, ...h].slice(0, 5));
    if (entry.status === 'ok') setQuestion('');
    setAsking(false);
  };

  return (
    <section
      aria-labelledby="timeline-agent-heading"
      className="surface-3d-light rounded-xl bg-pure-white border border-warm-stone p-6 md:p-8 shadow-md flex flex-col gap-gutter-md"
    >
      <header className="flex flex-col gap-1.5">
        <span className="inline-flex self-start items-center gap-1.5 px-3 py-1 rounded-full bg-warm-parchment border border-warm-stone font-label text-label-sm text-copper-deep">
          <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
            smart_toy
          </span>
          Timeline agent
        </span>
        <h2 id="timeline-agent-heading" className="font-headline text-headline-md text-charcoal">
          Ask how {topic} changed over the years
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant max-w-2xl">
          The agent searches the Budget speeches from 2016–17 to 2025–26 one by one and answers year by year. Each
          sentence cites the paragraph of the year it describes; years with nothing relevant are left out.
        </p>
      </header>

      <form onSubmit={handleSubmit} className="flex flex-col gap-2">
        <label htmlFor="timeline-agent-input" className="font-label text-label-sm text-light-on-surface-variant">
          Your question
        </label>
        <textarea
          id="timeline-agent-input"
          value={question}
          onChange={(e) => setQuestion(e.target.value.slice(0, MAX_LEN))}
          rows={2}
          placeholder={`e.g. How did announcements on ${topic.toLowerCase()} change from 2019–20 to 2025–26?`}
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
              travel_explore
            </span>
            {asking ? 'Agent is searching the speeches…' : 'Ask the agent'}
          </button>
        </div>
      </form>

      <ul className="flex flex-col gap-gutter-md" aria-live="polite">
        {history.map((item, i) => (
          <li
            key={`${i}-${item.question}`}
            className="well-3d rounded-lg bg-warm-parchment p-5 flex flex-col gap-3 border border-warm-stone"
          >
            <p className="font-label text-label-lg text-charcoal">Q: {item.question}</p>
            {item.status === 'ok' ? (
              <>
                <ol className="flex flex-col gap-3 border-l-2 border-muted-copper pl-4">
                  {item.answer.map((a, j) => (
                    <li key={j} className="flex flex-col gap-1">
                      <span className="font-label text-label-sm text-copper-deep tabular-nums">
                        {a.year} · {a.speech_type}
                      </span>
                      <p className="font-body text-body-lg text-charcoal text-pretty">
                        {a.text}{' '}
                        <button
                          type="button"
                          onClick={() => onOpenSource(a)}
                          className="inline-flex items-center px-2 py-0.5 rounded-full bg-pure-white text-copper-deep border border-warm-stone hover:border-muted-copper font-label text-label-sm tabular-nums"
                        >
                          Para {a.para_no} · Page {a.page}
                        </button>
                      </p>
                    </li>
                  ))}
                </ol>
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
