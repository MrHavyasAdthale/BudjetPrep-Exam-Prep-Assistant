/**
 * Plain, specific message shown when an AI feature can't run because a limit was hit.
 * code: 'budget_exhausted' | 'quota_exhausted' | 'rate_limited' | 'service_error'
 * The message text (including when to retry) comes from the backend.
 */
const TITLES = {
  budget_exhausted: "Today's AI limit for BudgetPrep is used up",
  quota_exhausted: "The AI provider's daily quota is used up",
  rate_limited: 'Too many AI requests right now',
  service_error: 'The AI service is not responding',
};

const ICONS = {
  budget_exhausted: 'hourglass_disabled',
  quota_exhausted: 'battery_alert',
  rate_limited: 'speed',
  service_error: 'cloud_off',
};

export const AI_LIMIT_CODES = Object.keys(TITLES);

export function isAiLimitError(err) {
  return Boolean(err && AI_LIMIT_CODES.includes(err.code));
}

export default function AiLimitNotice({ code, message, onRetry, compact = false }) {
  const title = TITLES[code] || TITLES.service_error;
  return (
    <div
      role="alert"
      className={`rounded-lg bg-light-secondary-container border border-muted-copper flex flex-col sm:flex-row sm:items-start gap-3 ${
        compact ? 'p-3' : 'p-4'
      }`}
    >
      <span className="material-symbols-outlined text-light-on-secondary-container text-title-lg" aria-hidden="true">
        {ICONS[code] || ICONS.service_error}
      </span>
      <div className="flex-1">
        <h3 className="font-headline text-title-md text-light-on-secondary-container">{title}</h3>
        <p className="font-body text-body-md text-light-on-secondary-container">{message}</p>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="btn-3d self-start px-4 py-2 rounded-md bg-deep-forest-green text-on-forest font-label text-label-lg"
        >
          Try again
        </button>
      )}
    </div>
  );
}
