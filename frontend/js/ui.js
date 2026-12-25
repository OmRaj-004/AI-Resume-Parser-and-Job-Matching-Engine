/**
 * ui.js - shared UI utilities, accessible modal & confirmation dialog.
 *
 * Loaded before feature modules so every page (index.html and admin.html)
 * shares consistent escaping, score tiering, and dialog behaviour without
 * duplicating helpers or relying on native browser confirm() popups.
 */

const UI = (() => {
  'use strict';

  /** Escape text before inserting into innerHTML. */
  function esc(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  /** Map a 0-100 score to a semantic tier class ('good' | 'mid' | 'poor'). */
  function scoreClass(score) {
    const n = Number(score) || 0;
    if (n >= 70) return 'good';
    if (n >= 40) return 'mid';
    return 'poor';
  }

  /** Map a 0-100 score to its CSS color token. */
  function scoreColor(score) {
    const tier = scoreClass(score);
    if (tier === 'good') return 'var(--green)';
    if (tier === 'mid') return 'var(--amber)';
    return 'var(--red)';
  }

  /* ------------------------------------------------------------------ modal */

  let lastFocused = null;

  function focusableIn(container) {
    return Array.from(
      container.querySelectorAll(
        'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
      )
    ).filter((el) => el.offsetParent !== null);
  }

  function trapFocus(event) {
    if (event.key !== 'Tab') return;
    const modal = document.getElementById('modal');
    if (!modal || modal.classList.contains('hidden')) return;
    const body = modal.querySelector('.modal-body');
    if (!body) return;

    const nodes = focusableIn(body);
    if (!nodes.length) return;
    const first = nodes[0];
    const last = nodes[nodes.length - 1];

    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function openModal(title, htmlContent) {
    const modal = document.getElementById('modal');
    const titleEl = document.getElementById('modalTitle');
    const bodyEl = document.getElementById('modalContent');
    if (!modal || !titleEl || !bodyEl) return;

    lastFocused = document.activeElement;
    titleEl.textContent = title || 'Details';
    bodyEl.innerHTML = htmlContent || '';
    modal.classList.remove('hidden');

    const closeBtn = modal.querySelector('[data-close-modal].btn-icon');
    if (closeBtn) closeBtn.focus();
  }

  function closeModal() {
    const modal = document.getElementById('modal');
    if (!modal || modal.classList.contains('hidden')) return;
    modal.classList.add('hidden');
    if (lastFocused && typeof lastFocused.focus === 'function') {
      lastFocused.focus();
      lastFocused = null;
    }
  }

  /* --------------------------------------------------------- confirm dialog */

  /**
   * Accessible in-app confirmation dialog returning Promise<boolean>.
   * Replaces native window.confirm() for destructive actions.
   */
  function confirmDialog({
    title = 'Confirm action',
    message = 'Are you sure you want to continue?',
    confirmLabel = 'Confirm',
    cancelLabel = 'Cancel',
    danger = true,
  } = {}) {
    return new Promise((resolve) => {
      const priorFocus = document.activeElement;
      const overlay = document.createElement('div');
      overlay.className = 'modal confirm-modal';
      overlay.innerHTML = `
        <div class="modal-backdrop"></div>
        <div class="modal-body confirm-body" role="alertdialog" aria-modal="true"
             aria-labelledby="confirmTitle" aria-describedby="confirmMsg">
          <div class="modal-head">
            <h2 id="confirmTitle" class="modal-title">${esc(title)}</h2>
          </div>
          <div class="modal-content">
            <p id="confirmMsg" class="confirm-message">${esc(message)}</p>
            <div class="confirm-actions">
              <button type="button" class="btn btn-ghost" data-confirm-cancel>${esc(cancelLabel)}</button>
              <button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-confirm-ok>${esc(confirmLabel)}</button>
            </div>
          </div>
        </div>
      `;

      const cleanup = (result) => {
        document.removeEventListener('keydown', onKey);
        overlay.remove();
        if (priorFocus && typeof priorFocus.focus === 'function') {
          priorFocus.focus();
        }
        resolve(result);
      };

      const onKey = (e) => {
        if (e.key === 'Escape') {
          e.preventDefault();
          cleanup(false);
        }
      };

      overlay.querySelector('.modal-backdrop').addEventListener('click', () => cleanup(false));
      overlay.querySelector('[data-confirm-cancel]').addEventListener('click', () => cleanup(false));
      overlay.querySelector('[data-confirm-ok]').addEventListener('click', () => cleanup(true));
      document.addEventListener('keydown', onKey);

      document.body.appendChild(overlay);
      overlay.querySelector('[data-confirm-cancel]').focus();
    });
  }

  /* ------------------------------------------------------------------ theme */

  const THEME_KEY = 'arm_theme';

  function applyTheme(theme) {
    const isDark = theme === 'dark';
    document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    const icon = document.getElementById('themeIcon');
    const label = document.getElementById('themeLabel');
    if (icon) icon.innerHTML = isDark ? '&#9728;' : '&#9790;';
    if (label) label.textContent = isDark ? 'Light' : 'Dark';
  }

  function initTheme() {
    let saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch { /* ignore */ }
    const preferred = saved || (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    applyTheme(preferred);

    document.getElementById('themeToggle')?.addEventListener('click', () => {
      const current = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
      const next = current === 'dark' ? 'light' : 'dark';
      applyTheme(next);
      try { localStorage.setItem(THEME_KEY, next); } catch { /* ignore */ }
    });
  }

  function initModalListeners() {
    initTheme();
    document.querySelectorAll('[data-close-modal]').forEach((node) => {
      node.addEventListener('click', closeModal);
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeModal();
      trapFocus(event);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initModalListeners);
  } else {
    initModalListeners();
  }

  return { esc, scoreClass, scoreColor, openModal, closeModal, confirmDialog };
})();

window.UI = UI;
