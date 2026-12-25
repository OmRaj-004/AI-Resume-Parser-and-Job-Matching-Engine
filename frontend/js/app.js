/**
 * app.js - application bootstrap.
 *
 * Wires up tab navigation, checks backend health on load and triggers the
 * initial data fetches. Each feature module owns its own DOM from here on.
 */

(() => {
  'use strict';

  /* ------------------------------------------------------------- tabs */

  function initTabs() {
    const tabs = document.querySelectorAll('.tab');

    tabs.forEach((tab) => {
      // switchTab owns the lazy-load for the target tab.
      tab.addEventListener('click', () => switchTab(tab.dataset.tab));
    });

    // Keyboard navigation across the tab list.
    tabs.forEach((tab, index) => {
      tab.addEventListener('keydown', (event) => {
        if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
        event.preventDefault();
        const offset = event.key === 'ArrowRight' ? 1 : -1;
        const next = tabs[(index + offset + tabs.length) % tabs.length];
        next.focus();
        next.click();
      });
    });
  }

  /* ----------------------------------------------------------- health */

  async function checkHealth() {
    const dot = document.getElementById('healthDot');
    const text = document.getElementById('healthText');
    if (!dot || !text) return;

    try {
      const health = await API.health();
      const ok = health.status === 'ok';
      dot.className = `status-dot ${ok ? 'ok' : 'error'}`;
      text.textContent = ok
        ? `Backend online · v${health.version}`
        : `Backend degraded · v${health.version}`;
    } catch (error) {
      dot.className = 'status-dot error';
      text.textContent = 'Backend offline';
      // Only warn once, on first load, so the UI stays usable.
      console.warn('Health check failed:', error.message);
    }
  }

  /* ------------------------------------------------------------- init */

  function initSidebar() {
    const sidebar = document.getElementById('appSidebar');
    const toggle = document.getElementById('sidebarToggle');
    const backdrop = document.getElementById('sidebarBackdrop');
    if (!sidebar || !toggle || !backdrop) return;

    const setOpen = (open) => {
      sidebar.classList.toggle('open', open);
      backdrop.classList.toggle('hidden', !open);
      toggle.setAttribute('aria-expanded', String(open));
    };

    toggle.addEventListener('click', () => setOpen(!sidebar.classList.contains('open')));
    backdrop.addEventListener('click', () => setOpen(false));
  }

  function init() {
    initSidebar();
    initTabs();
    ResumeUpload.init();
    JobForm.init();
    Matching.init();
    Dashboard.init();
    Analytics.init();
    Insights.init();

    checkHealth();

    // Load the existing job list so the dashboard has something to show.
    Dashboard.loadJobs();

    // Restore tab from URL hash if present (e.g. #candidates, #insights).
    const validTabs = new Set(['analyze', 'insights', 'candidates', 'jobs', 'analytics']);
    const initialHash = window.location.hash.replace(/^#/, '');
    if (validTabs.has(initialHash) && initialHash !== 'analyze') {
      switchTab(initialHash);
    }

    window.addEventListener('hashchange', () => {
      const target = window.location.hash.replace(/^#/, '');
      if (validTabs.has(target)) switchTab(target);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // Expose a tiny console helper for debugging.
  window.ARM = { api: API, dashboard: Dashboard, matching: Matching };
})();