import { getAccessToken } from '../lib/supabase';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

async function request(path, options = {}) {
  // Send the Supabase login token so the backend knows which student this is.
  const token = await getAccessToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // AI-limit errors arrive as detail: { code, message, retry_after_seconds }
    const detail = data.detail;
    const message =
      (detail && typeof detail === 'object' ? detail.message : detail) ||
      data.message ||
      `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    err.data = data;
    err.code = detail && typeof detail === 'object' ? detail.code : undefined;
    err.retryAfter = detail && typeof detail === 'object' ? detail.retry_after_seconds : undefined;
    throw err;
  }
  return data;
}

export const api = {
  health: () => request('/health'),
  getSpeeches: () => request('/speeches'),
  getTopics: (year, speech) =>
    request(`/topics?year=${encodeURIComponent(year)}&speech=${encodeURIComponent(speech)}`),
  getTopicCatalog: () => request('/topics/catalog'),
  postStudy: (budget_year, speech_type, topic) =>
    request('/study', {
      method: 'POST',
      body: JSON.stringify({ budget_year, speech_type, topic }),
    }),
  // history: up to 2 earlier { question, answer } turns so follow-up doubts make sense
  askDoubt: (budget_year, speech_type, topic, question, history = []) =>
    request('/ask', {
      method: 'POST',
      body: JSON.stringify({ budget_year, speech_type, topic, question, history }),
    }),
  askTimeline: (topic, question, history = []) =>
    request('/timeline/ask', {
      method: 'POST',
      body: JSON.stringify({ topic, question, history }),
    }),
  getSource: (year, speech, para) =>
    request(
      `/source?year=${encodeURIComponent(year)}&speech=${encodeURIComponent(speech)}&para=${encodeURIComponent(para)}`
    ),
  getTimeline: (topic) => request(`/timeline?topic=${encodeURIComponent(topic)}`),
  setupExam: (payload) =>
    request('/exam/setup', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  saveExamAnswer: (attemptId, question_id, option_index) =>
    request(`/exam/${encodeURIComponent(attemptId)}/answer`, {
      method: 'POST',
      body: JSON.stringify({ question_id, option_index }),
    }),
  submitExam: (attemptId, terminated_reason = null) =>
    request(`/exam/${encodeURIComponent(attemptId)}/submit`, {
      method: 'POST',
      body: JSON.stringify({ terminated_reason }),
    }),
  getExamResults: (attemptId) => request(`/exam/${encodeURIComponent(attemptId)}/results`),
  getDashboard: () => request('/dashboard'),
  getMe: () => request('/me'),
};
