/**
 * Shows what the BudgetPrep agent did (its tool calls), so a student can see
 * which speeches and paragraphs it searched before answering.
 */
const yearOf = (speechId = '') => {
  const [year, type] = speechId.split('_');
  if (!year) return '';
  return `${year.replace('-', '–')} ${type ? type.charAt(0).toUpperCase() + type.slice(1) : ''}`.trim();
};

function describe(step) {
  if (step.tool === 'search_speech') {
    const where = yearOf(step.speech_id);
    if (step.note === 'outside scope') return `Blocked a search outside the allowed speeches (${where || step.speech_id})`;
    return `Searched ${where} for “${step.query}” · ${step.found} paragraph${step.found === 1 ? '' : 's'} found`;
  }
  if (step.tool === 'read_paragraph') {
    return `Read para ${step.para_no} of ${yearOf(step.speech_id)}${step.found ? '' : ' · not found'}`;
  }
  if (step.tool === 'submit_answer') return 'Wrote the answer, then every sentence was checked against its paragraph';
  return step.tool;
}

export default function AgentSteps({ steps }) {
  if (!steps || steps.length === 0) return null;
  return (
    <details className="group rounded-md border border-warm-stone bg-pure-white/70 px-3 py-2">
      <summary className="cursor-pointer select-none font-label text-label-sm text-copper-deep inline-flex items-center gap-1">
        <span className="material-symbols-outlined text-label-sm" aria-hidden="true">
          smart_toy
        </span>
        Agent steps ({steps.length})
      </summary>
      <ol className="mt-2 flex flex-col gap-1 list-decimal pl-5">
        {steps.map((s, i) => (
          <li key={i} className="font-body text-body-md text-light-on-surface-variant">
            {describe(s)}
          </li>
        ))}
      </ol>
    </details>
  );
}
