/**
 * analytics.js - recruitment analytics tab.
 *
 * Shows platform volumes, skill demand across the talent pool, the pipeline
 * breakdown and the live engine configuration (including which NLP backends
 * actually loaded, so a missing spaCy model is visible rather than silent).
 */

const Analytics = (() => {

  const esc = (value) => String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

  function barList(rows, max, emptyText) {
    if (!rows || !rows.length) return `<p class="empty-inline">${esc(emptyText)}</p>`;
    return rows.map((row) => `
      <div class="bar-list-row">
        <div>
          <div class="bar-list-label">
            <span>${esc(row.label)}</span>
            <span class="bar-list-count">${esc(row.value)}</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${max ? Math.round((row.numeric / max) * 100) : 0}%"></div>
          </div>
        </div>
      </div>`).join('');
  }

  async function load() {
    let data;
    let health = null;

    try {
      [data, health] = await Promise.all([API.analytics(), API.health()]);
    } catch (error) {
      console.error('Analytics load failed:', error);
      API.toast(error.message, 'error');
      return;
    }

    /* ---------------------------------------------------------- metrics */
    const cards = document.getElementById('analyticsCards');
    if (cards) {
      const metrics = [
        ['Resumes parsed', data.total_resumes, 'var(--accent)'],
        ['Jobs created', data.total_jobs, 'var(--purple)'],
        ['Matches computed', data.total_matches, 'var(--green)'],
        ['Average score', Number(data.average_score || 0).toFixed(1), 'var(--amber)'],
      ];
      cards.innerHTML = metrics.map(([label, value, color]) => `
        <div class="metric-card">
          <div class="metric-value" style="color:${color}">${esc(value)}</div>
          <div class="metric-label">${esc(label)}</div>
        </div>`).join('');
    }

    /* ------------------------------------------------------ top skills */
    const topSkills = (data.top_skills || []).map((entry) => ({
      label: entry.skill,
      value: `${entry.count} resume${entry.count === 1 ? '' : 's'}`,
      numeric: entry.count,
    }));
    const skillsContainer = document.getElementById('topSkills');
    if (skillsContainer) {
      const max = Math.max(...topSkills.map((row) => row.numeric), 1);
      skillsContainer.innerHTML = barList(topSkills, max, 'No skills extracted yet. Upload a resume.');
    }

    /* --------------------------------------------------------- pipeline */
    const pipeline = Object.entries(data.pipeline || {}).map(([stage, count]) => ({
      label: stage.replace('_', ' '),
      value: String(count),
      numeric: count,
    }));
    const pipelineContainer = document.getElementById('pipelineChart');
    if (pipelineContainer) {
      const max = Math.max(...pipeline.map((row) => row.numeric), 1);
      pipelineContainer.innerHTML = barList(pipeline, max, 'No pipeline data yet.');
    }

    /* ---------------------------------------------------- engine config */
    const info = document.getElementById('engineInfo');
    if (info && health) {
      const models = health.models || {};
      const st = models.sentence_transformers || {};
      const spaCy = models.spacy || {};

      const describe = (backend, fallbackText) => {
        if (!backend.installed) return fallbackText;
        return backend.loaded
          ? `${backend.model} (loaded)`
          : `${backend.model} (installed, loads on first use)`;
      };

      const cells = [
        ['Status', health.status],
        ['Version', health.version],
        ['Database', health.database?.url],
        ['Semantic backend', models.active_semantic_backend || 'tf-idf'],
        ['Scoring weights', Object.entries(health.weights || {})
          .map(([key, value]) => `${key} ${Math.round(value * 100)}%`)
          .join(' · ')],
        ['Sentence Transformers', describe(st, 'not installed — using tf-idf')],
        ['spaCy', describe(spaCy, 'not installed — using regex rules')],
      ];

      info.innerHTML = cells.map(([label, value]) => `
        <div class="info-cell">
          <div class="info-cell-label">${esc(label)}</div>
          <div class="info-cell-value">${esc(value)}</div>
        </div>`).join('');

      // Surface a degraded NLP stack once, rather than failing silently.
      const missing = [
        !spaCy.installed && 'spaCy',
        !st.installed && 'Sentence Transformers',
      ].filter(Boolean);

      if (missing.length) {
        API.toast(
          `${missing.join(' and ')} not installed. The engine is running in reduced mode — ` +
          'see README for the install command.',
          'info', 9000
        );
      }
    }
  }

  function init() {
    load();
  }

  return { init, load };
})();

window.Analytics = Analytics;