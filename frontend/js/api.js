/**
 * api.js - thin fetch wrapper around the FastAPI backend.
 *
 * Centralises the base URL, JSON/form handling, error extraction and toasts so
 * the feature modules never touch `fetch` directly.
 */

const API = (() => {
  // Served from the same origin in production; override for a split dev setup.
  const BASE = window.ARM_API_BASE || '/api';

  /* ---------------------------------------------------------------- toast */

  const ICONS = { success: '✓', error: '✕', info: 'ℹ' };

  function toast(message, type = 'info', ttl = 4600) {
    const container = document.getElementById('toastContainer');
    if (!container) {
      console.log(`[${type}] ${message}`);
      return;
    }

    const node = document.createElement('div');
    node.className = `toast ${type}`;
    node.setAttribute('role', type === 'error' ? 'alert' : 'status');
    node.innerHTML = `<span aria-hidden="true">${ICONS[type] || ICONS.info}</span><span></span>`;
    node.lastElementChild.textContent = message;

    container.appendChild(node);

    setTimeout(() => {
      node.classList.add('removing');
      setTimeout(() => node.remove(), 240);
    }, ttl);
  }

  /* --------------------------------------------------------------- errors */

  class ApiError extends Error {
    constructor(message, status, body) {
      super(message);
      this.name = 'ApiError';
      this.status = status;
      this.body = body;
    }
  }

  /** Extract a human-readable message from a FastAPI error payload. */
  async function extractError(response) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body && body.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
        if (body.hint) detail += ` (${body.hint})`;
      }
    } catch {
      if (response.status === 404) detail = 'Endpoint not found. Is the backend running?';
    }
    return detail;
  }

  /* -------------------------------------------------------------- requests */

  async function request(path, options = {}) {
    const url = `${BASE}${path}`;
    const config = { ...options };

    // Only set a JSON content type when we actually send JSON; letting the
    // browser set the multipart boundary breaks file uploads.
    if (config.json !== undefined) {
      config.body = JSON.stringify(config.json);
      config.headers = { 'Content-Type': 'application/json', ...(config.headers || {}) };
      delete config.json;
    }

    let response;
    try {
      response = await fetch(url, config);
    } catch (networkError) {
      throw new ApiError(
        'Cannot reach the backend. Start it with: python -m uvicorn backend.main:app --port 8000',
        0,
        null
      );
    }

    if (!response.ok) {
      throw new ApiError(await extractError(response), response.status, null);
    }

    if (response.status === 204) return null;

    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) return response.json();
    return response.text();
  }

  const get = (path) => request(path, { method: 'GET' });
  const post = (path, json) => request(path, { method: 'POST', json });
  const patch = (path, json) => request(path, { method: 'PATCH', json });
  const del = (path) => request(path, { method: 'DELETE' });

  /** POST multipart/form-data (used for file uploads). */
  function postForm(path, formData) {
    return request(path, { method: 'POST', body: formData });
  }

  /* ------------------------------------------------------------- endpoints */

  const endpoints = {
    health:       ()              => get('/health'),
    skills:       ()              => get('/skills'),
    analytics:    ()              => get('/analytics'),

    /* -------------------------------------------- future enhancements */
    gaps:               (formData)  => postForm('/gaps', formData),
    improvements:       (formData)  => postForm('/improvements', formData),
    interviewQuestions: (formData)  => postForm('/interview-questions', formData),
    recommendJobs:      (formData)  => postForm('/recommendations/jobs', formData),

    /** Semantic candidate search takes named fields rather than multipart. */
    searchCandidates: (params) => {
      const form = new FormData();
      Object.entries(params || {}).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== '') form.append(key, String(value));
      });
      return postForm('/search/candidates', form);
    },

    listResumes:  (params = {})    => get(`/resumes${query(params)}`),
    getResume:    (id)             => get(`/resumes/${id}`),
    deleteResume: (id)             => del(`/resumes/${id}`),
    uploadResume: (formData)       => postForm('/resumes', formData),

    listJobs:     (params = {})    => get(`/jobs${query(params)}`),
    getJob:       (id)             => get(`/jobs/${id}`),
    deleteJob:    (id)             => del(`/jobs/${id}`),
    createJob:    (json)           => post('/jobs', json),

    match:        (formData)       => postForm('/match', formData),
    matchBatch:   (formData)       => postForm('/match/batch', formData),
    candidates:   (jobId, params = {}) => get(`/jobs/${jobId}/candidates${query(params)}`),
    getMatch:     (id)             => get(`/matches/${id}`),
    updateStage:  (id, json)       => patch(`/matches/${id}/stage`, json),
  };

  /** Build a query string, skipping empty values. */
  function query(params) {
    const pairs = Object.entries(params || {})
      .filter(([, value]) => value !== undefined && value !== null && value !== '')
      .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`);

    return pairs.length ? `?${pairs.join('&')}` : '';
  }

  /* ----------------------------------------------------------------- utils */

  function fileSize(bytes) {
    if (!bytes && bytes !== 0) return '';
    const units = ['B', 'KB', 'MB', 'GB'];
    let size = bytes;
    let unit = 0;
    while (size >= 1024 && unit < units.length - 1) {
      size /= 1024;
      unit += 1;
    }
    return `${size.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
  }

  /** Toggle a loading state on a button and swap its label. */
  async function withLoading(button, label, task) {
    const original = button.querySelector('.btn-label')?.textContent || button.textContent;
    button.classList.add('loading');
    button.disabled = true;
    try {
      return await task();
    } finally {
      button.classList.remove('loading');
      button.disabled = false;
      if (button.querySelector('.btn-label')) {
        button.querySelector('.btn-label').textContent = original || label;
      }
    }
  }

  return {
    BASE, toast, ApiError, withLoading, fileSize,
    ...endpoints,
    get, post, patch, del, postForm, query,
  };
})();

window.API = API;