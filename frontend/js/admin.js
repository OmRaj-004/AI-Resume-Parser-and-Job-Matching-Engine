/**
 * admin.js - admin dashboard: authentication gate plus cross-job candidate
 * monitoring.
 *
 * The dashboard is a separate page (not a tab) so the login gate is a hard
 * boundary: no admin markup is rendered until /api/admin/me confirms a session.
 */

(() => {
  'use strict';

  const state = {
    admin: null,
    view: 'table',
    offset: 0,
    limit: 50,
    total: 0,
    candidates: [],
    taxonomy: null,
  };

  /* ------------------------------------------------------------- helpers */

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const esc = (value) => String(value ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  const scoreClass = (score) => {
    const pct = (Number(score) || 0) / 100;
    return pct >= 0.7 ? 'good' : pct >= 0.4 ? 'mid' : 'poor';
  };

  const scoreColor = (score) => {
    const tone = scoreClass(score);
    return tone === 'good' ? 'var(--green)' : tone === 'mid' ? 'var(--amber)' : 'var(--red)';
  };

  const STAGES = ['applied', 'under_review', 'interview', 'offer', 'rejected'];

  /* ==================================================================== */
  /* API                                                                   */
  /* ==================================================================== */

  async function adminApi(path, options = {}) {
    const isLogin = path.startsWith('/login');

    const response = await fetch(`${API.BASE}/admin${path}`, {
      credentials: 'same-origin',
      ...options,
      headers: {
        ...(options.json !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers || {}),
      },
      body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
    });

    // A 401 on the login endpoint means "wrong credentials", which the login
    // form reports itself. Only an expired session should bounce to the gate.
    if (response.status === 401 && !isLogin) {
      showLogin();
      throw new API.ApiError('Your session has expired. Please sign in again.', 401);
    }

    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try {
        const body = await response.json();
        if (body && body.detail) {
          detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
        }
      } catch { /* keep default */ }
      throw new API.ApiError(detail, response.status);
    }

    if (response.status === 204) return null;
    return response.json();
  }

  /* ==================================================================== */
  /* Login / logout                                                        */
  /* ==================================================================== */

  function showLogin() {
    $('#dashView').classList.add('hidden');
    $('#loginView').classList.remove('hidden');
    $('#loginError').classList.add('hidden');
    document.title = 'Admin Sign In — AI Resume Parser';
  }

  function showDashboard(admin) {
    state.admin = admin;
    $('#loginView').classList.add('hidden');
    $('#dashView').classList.remove('hidden');
    $('#adminWho').textContent = admin.admin_id;
    document.title = 'Admin Dashboard — AI Resume Parser';
    loadAll();
  }

  async function submitLogin(event) {
    event.preventDefault();

    const adminId = $('#adminId').value.trim();
    const password = $('#adminPassword').value;
    const errorBox = $('#loginError');
    const button = $('#loginBtn');

    errorBox.classList.add('hidden');

    if (!adminId || !password) {
      errorBox.textContent = 'Enter both an admin ID and a password.';
      errorBox.classList.remove('hidden');
      return;
    }

    await API.withLoading(button, 'Sign in', async () => {
      try {
        const result = await adminApi('/login', {
          method: 'POST',
          json: { admin_id: adminId, password },
        });

        $('#adminPassword').value = '';
        showDashboard(result.admin);
        API.toast(`Welcome back, ${result.admin.admin_id}.`, 'success');
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.classList.remove('hidden');
        $('#adminPassword').value = '';
        $('#adminPassword').focus();
      }
    });
  }

  async function logout() {
    try {
      await adminApi('/logout', { method: 'POST' });
    } catch { /* sign out locally even if the call failed */ }

    state.admin = null;
    state.candidates = [];
    showLogin();
    API.toast('Signed out.', 'success');
  }

  /* ==================================================================== */
  /* Overview                                                              */
  /* ==================================================================== */

  async function loadOverview() {
    const data = await adminApi('/overview');
    const totals = data.totals || {};

    /* --- Metric cards --------------------------------------------------- */
    const metrics = [
      ['Candidates screened', totals.matches ?? 0, 'var(--accent)'],
      ['Resumes stored', totals.resumes ?? 0, 'var(--purple)'],
      ['Jobs', totals.jobs ?? 0, 'var(--green)'],
      ['Average score', Number(totals.average_score || 0).toFixed(1), 'var(--amber)'],
    ];
    $('#metricCards').innerHTML = metrics.map(([label, value, color]) => `
      <div class="metric-card">
        <div class="metric-value" style="color:${color}">${esc(value)}</div>
        <div class="metric-label">${esc(label)}</div>
      </div>`).join('');

    /* --- Score histogram ------------------------------------------------ */
    const bands = data.score_bands || {};
    const entries = Object.entries(bands);
    const maxBand = Math.max(...entries.map(([, v]) => v), 1);
    $('#scoreHistogram').innerHTML = entries.map(([range, count]) => `
      <div class="hist-bar-wrap">
        <span class="hist-value">${esc(count)}</span>
        <div class="hist-bar" style="height:${Math.max(Math.round((count / maxBand) * 100), 2)}%"></div>
        <span class="hist-label">${esc(range)}</span>
      </div>`).join('') || '<p class="empty-inline">No matches yet.</p>';

    /* --- Pipeline ------------------------------------------------------- */
    // data.pipeline is an object keyed by stage, not an array.
    $('#pipelineChart').innerHTML = barList(
      Object.entries(data.pipeline || {}).map(([stage, count]) => ({
        label: stage.replace('_', ' '), value: String(count), numeric: count,
      }))
    );

    /* --- Skills and gaps ------------------------------------------------ */
    $('#topSkills').innerHTML = barList(
      (data.top_skills || []).map((entry) => ({
        label: entry.skill,
        value: `${entry.count} resume${entry.count === 1 ? '' : 's'}`,
        numeric: entry.count,
        tone: 'var(--green)',
      }))
    );

    $('#topGaps').innerHTML = barList(
      (data.top_gaps || []).map((entry) => ({
        label: entry.skill,
        value: `${entry.count} candidate${entry.count === 1 ? '' : 's'} missing it`,
        numeric: entry.count,
        tone: 'var(--red)',
      }))
    );

    /* --- Per-job rollup ------------------------------------------------- */
    const jobs = data.jobs || [];
    $('#jobRollup').innerHTML = jobs.length ? jobs.map((job) => `
      <div class="job-item">
        <div>
          <div class="job-item-title">${esc(job.title)}</div>
          <div class="job-item-meta">
            ${job.company ? `<span>${esc(job.company)}</span>` : ''}
            <span>${esc(job.candidates)} candidate${job.candidates === 1 ? '' : 's'}</span>
          </div>
        </div>
        <div class="row-actions">
          <div class="score-cell" style="color:${scoreColor(job.average_score)}">
            ${Number(job.average_score).toFixed(1)}
          </div>
          <button type="button" class="btn-icon" data-admin-delete-job="${job.id}" title="Delete job">&times;</button>
        </div>
      </div>`).join('')
      : '<div class="empty-state">No jobs have candidates yet.</div>';

    $$('[data-admin-delete-job]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.dataset.adminDeleteJob;
        const job = jobs.find((j) => String(j.id) === String(id));
        const ok = await UI.confirmDialog({
          title: 'Delete job',
          message: `Delete "${job?.title || `Job #${id}`}" and all of its stored matches?`,
          confirmLabel: 'Delete job',
        });
        if (!ok) return;
        try {
          await adminApi(`/jobs/${id}`, { method: 'DELETE' });
          API.toast('Job deleted.', 'success');
          loadAll();
        } catch (err) {
          API.toast(err.message, 'error');
        }
      });
    });

    /* --- Recent activity ------------------------------------------------ */
    const recent = data.recent_matches || [];
    $('#recentMatches').innerHTML = recent.length ? recent.map((entry) => `
      <div class="insight neutral">
        <span class="insight-icon">·</span>
        <span>
          <strong>${esc(entry.name)}</strong> scored
          <strong style="color:${scoreColor(entry.score)}">${Number(entry.score).toFixed(1)}</strong>
          for ${esc(entry.job_title)}
        </span>
      </div>`).join('')
      : '<p class="empty-inline">No activity yet.</p>';
  }

  /** Render a simple labelled bar list. */
  function barList(rows) {
    if (!rows || !rows.length) return '<p class="empty-inline">No data yet.</p>';
    const max = Math.max(...rows.map((r) => r.numeric), 1);

    return rows.map((row) => `
      <div class="bar-list-row">
        <div>
          <div class="bar-list-label">
            <span>${esc(row.label)}</span>
            <span class="bar-list-count">${esc(row.value)}</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${Math.round((row.numeric / max) * 100)}%;${row.tone ? `background:${row.tone}` : ''}"></div>
          </div>
        </div>
      </div>`).join('');
  }

  /* ==================================================================== */
  /* Candidate monitor                                                     */
  /* ==================================================================== */

  function filters() {
    const num = (id) => {
      const node = $(id);
      return node && node.value !== '' ? Number(node.value) : undefined;
    };
    return {
      search: $('#fSearch').value.trim() || undefined,
      job_id: $('#fJob').value || undefined,
      stage: $('#fStage').value || undefined,
      skill: $('#fSkill').value.trim() || undefined,
      min_score: num('#fMinScore'),
      sort: $('#fSort').value || 'score',
    };
  }

  async function loadCandidates() {
    const params = API.query({ ...filters(), limit: state.limit, offset: state.offset });

    const data = await adminApi(`/candidates${params}`);
    state.candidates = data.candidates || [];
    state.total = data.total || 0;

    renderPaging();
    renderCandidates();
  }

  function renderPaging() {
    const from = state.total === 0 ? 0 : state.offset + 1;
    const to = Math.min(state.offset + state.limit, state.total);
    $('#pageInfo').textContent = `Showing ${from}–${to} of ${state.total}`;
    $('#prevPage').disabled = state.offset <= 0;
    $('#nextPage').disabled = to >= state.total;
  }

  function renderCandidates() {
    const rows = state.candidates;
    const empty = $('#candEmpty');
    const tableWrap = $('#candTableWrap');
    const cards = $('#candCards');

    if (!rows.length) {
      empty.classList.remove('hidden');
      tableWrap.classList.add('hidden');
      cards.classList.add('hidden');
      // Clear stale rows so hidden content cannot be read or mis-screenshotted.
      $('#candTable tbody').innerHTML = '';
      $('#candCards').innerHTML = '';
      return;
    }

    empty.classList.add('hidden');
    renderTable(rows);
    renderCards(rows);

    const isTable = state.view === 'table';
    tableWrap.classList.toggle('hidden', !isTable);
    cards.classList.toggle('hidden', isTable);
  }

  function renderTable(rows) {
    const tbody = $('#candTable tbody');

    tbody.innerHTML = rows.map((entry) => {
      const candidate = entry.candidate || {};
      const job = entry.job || {};
      const score = Number(entry.score) || 0;
      const skills = candidate.skills || [];
      const missing = entry.missing_skills || [];

      return `
        <tr data-match="${entry.match_id}">
          <td>
            <strong>${esc(candidate.name)}</strong>
            ${candidate.email ? `<div class="evidence-cell">${esc(candidate.email)}</div>` : ''}
            ${candidate.location ? `<div class="evidence-cell">${esc(candidate.location)}</div>` : ''}
          </td>
          <td>
            ${esc(job.title)}
            ${job.company ? `<div class="evidence-cell">${esc(job.company)}</div>` : ''}
          </td>
          <td class="score-cell">
            <span class="mini-bar"><span class="mini-bar-fill ${scoreClass(score)}" style="width:${Math.min(score, 100)}%"></span></span>
            <span style="color:${scoreColor(score)}">${score.toFixed(1)}</span>
            <div class="evidence-cell">${esc(entry.verdict)}</div>
          </td>
          <td>
            <div class="candidate-card-skills" style="max-height:none">
              ${skills.slice(0, 4).map((s) => `<span class="skill-tag skill-neutral">${esc(s)}</span>`).join('')}
              ${skills.length > 4 ? `<span class="skill-tag skill-neutral">+${skills.length - 4}</span>` : ''}
            </div>
          </td>
          <td>
            ${missing.length
              ? missing.slice(0, 3).map((s) => `<span class="skill-tag skill-missing">${esc(s)}</span>`).join(' ')
              : '<span class="empty-inline">None</span>'}
          </td>
          <td>${esc(candidate.experience_years)} yrs</td>
          <td>
            <select class="stage-select" data-match-id="${entry.match_id}"
                    style="padding:4px 8px;font-size:12px;width:auto">
              ${STAGES.map((stage) =>
                `<option value="${stage}" ${entry.stage === stage ? 'selected' : ''}>${stage.replace('_', ' ')}</option>`
              ).join('')}
            </select>
          </td>
          <td>
            <div class="row-actions">
              <button class="btn btn-secondary" data-detail="${entry.match_id}">Details</button>
              <button class="btn-icon" data-delete-resume="${entry.resume_id}" title="Delete this resume">&times;</button>
            </div>
          </td>
        </tr>`;
    }).join('');

    /* --- Stage changes --- */
    tbody.querySelectorAll('.stage-select').forEach((select) => {
      select.addEventListener('change', async () => {
        const matchId = select.dataset.matchId;
        const stage = select.value;
        try {
          await adminApi(`/matches/${matchId}/stage`, { method: 'PATCH', json: { stage } });
          API.toast(`Moved to "${stage.replace('_', ' ')}".`, 'success');
          loadCandidates();
          loadOverview();
          loadAudit();
        } catch (err) {
          API.toast(err.message, 'error');
          loadCandidates();
        }
      });
    });

    /* --- Detail --- */
    tbody.querySelectorAll('[data-detail]').forEach((button) => {
      button.addEventListener('click', () => openDetail(button.dataset.detail));
    });

    /* --- Delete resume --- */
    tbody.querySelectorAll('[data-delete-resume]').forEach((button) => {
      button.addEventListener('click', async () => {
        const id = button.dataset.deleteResume;
        const name = rows.find((r) => String(r.resume_id) === String(id))?.candidate?.name || id;
        const ok = await UI.confirmDialog({
          title: 'Delete candidate resume',
          message: `Delete ${name}? This also removes all of their stored matches.`,
          confirmLabel: 'Delete resume',
        });
        if (!ok) return;

        try {
          await adminApi(`/resumes/${id}`, { method: 'DELETE' });
          API.toast('Resume deleted.', 'success');
          loadCandidates();
          loadOverview();
          loadAudit();
        } catch (err) {
          API.toast(err.message, 'error');
        }
      });
    });
  }

  function renderCards(rows) {
    const container = $('#candCards');

    container.innerHTML = rows.map((entry) => {
      const candidate = entry.candidate || {};
      const job = entry.job || {};
      const score = Number(entry.score) || 0;
      const skills = candidate.skills || [];

      return `
        <div class="candidate-card">
          <div class="candidate-card-head">
            <div class="candidate-card-name" title="${esc(candidate.name)}">${esc(candidate.name)}</div>
            <span class="candidate-card-score" style="color:${scoreColor(score)}">${score.toFixed(0)}</span>
          </div>
          <div class="candidate-card-meta">
            <span title="Job">${esc(job.title)}</span>
          </div>
          <div class="candidate-card-meta">
            <span>${esc(candidate.experience_years)} yrs</span>
            <span>·</span>
            <span>${esc(candidate.education)}</span>
          </div>
          <div class="candidate-card-skills">
            ${skills.slice(0, 8).map((s) => `<span class="skill-tag skill-neutral">${esc(s)}</span>`).join('')}
            ${skills.length > 8 ? `<span class="skill-tag skill-neutral">+${skills.length - 8}</span>` : ''}
          </div>
          ${(entry.missing_skills || []).length ? `
            <div class="candidate-card-meta" style="margin-bottom:8px">
              ${entry.missing_skills.slice(0, 3).map((s) => `<span class="skill-tag skill-missing">${esc(s)}</span>`).join('')}
            </div>` : ''}
          <div class="candidate-card-foot">
            <span class="stage-pill stage-${esc(entry.stage)}">${esc(String(entry.stage || '').replace('_', ' '))}</span>
            <button class="btn btn-secondary" data-card-detail="${entry.match_id}">Details</button>
          </div>
        </div>`;
    }).join('');

    container.querySelectorAll('[data-card-detail]').forEach((button) => {
      button.addEventListener('click', () => openDetail(button.dataset.cardDetail));
    });
  }

  /* ==================================================================== */
  /* Detail modal                                                          */
  /* ==================================================================== */

  async function openDetail(matchId) {
    UI.openModal('Candidate detail', '<p class="empty-inline">Loading…</p>');
    const content = $('#modalContent');
    const title = $('#modalTitle');

    try {
      const record = await adminApi(`/candidates/${matchId}`);
      const candidate = record.resume || {};
      const job = record.job || {};
      const result = record.result || {};

      if (title) title.textContent = `${candidate.name || 'Candidate'} — ${job.title || 'Match'}`;

      const components = (result.components || []).map((component) => {
        const pct = Math.round((Number(component.score) || 0) * 100);
        return `
          <div class="component-bar">
            <div class="component-bar-head">
              <span class="component-bar-name">${esc(component.label)}
                <span class="component-bar-weight">weight ${Math.round(component.weight * 100)}%</span>
              </span>
              <span class="component-bar-score">${pct}%</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill ${scoreClass(pct)}" style="width:${pct}%"></div>
            </div>
            <p class="component-bar-explain">${esc(component.explanation)}</p>
          </div>`;
      }).join('');

      const tags = (items, cls) => (items || []).length
        ? items.map((i) => `<span class="skill-tag ${cls}">${esc(i)}</span>`).join('')
        : '<p class="empty-inline">None</p>';

      const statusLabels = { exact: 'Matched', related: 'Related', missing: 'Missing' };
      const requirements = (result.requirements || []).map((req) => `
        <tr>
          <td><strong>${esc(req.display)}</strong></td>
          <td>${esc(req.requirement_type)}</td>
          <td>
            <span class="status-pill status-${esc(req.matched_via)}">
              ${esc(statusLabels[req.matched_via] || req.matched_via)}
              ${req.related_skill ? `(${esc(req.related_skill)})` : ''}
            </span>
          </td>
          <td class="evidence-cell">${esc(req.evidence || '—')}</td>
        </tr>`).join('');

      const resumeBlock = candidate.raw_text
        ? `<details>
             <summary class="sub-heading" style="cursor:pointer">Full resume text</summary>
             <pre class="resume-raw">${esc(candidate.raw_text)}</pre>
           </details>`
        : '';

      content.innerHTML = `
        <div class="score-hero" style="padding:18px">
          <div>
            <span class="verdict-badge verdict-${(record.verdict || '').toLowerCase().includes('excellent') ? 'excellent'
              : (record.verdict || '').toLowerCase().includes('strong') ? 'strong'
              : (record.verdict || '').toLowerCase().includes('good') ? 'good'
              : (record.verdict || '').toLowerCase().includes('partial') ? 'partial' : 'weak'}">
              ${esc(record.verdict)}
            </span>
            <div class="candidate-name" style="font-size:26px">
              ${Number(record.score).toFixed(1)}<span style="font-size:14px;color:var(--text-dim)"> / 100</span>
            </div>
            <p class="score-summary">${esc(result.summary || '')}</p>
            <p class="decision-notice">
              Decision-support indicator only: scores reflect weighted skill, experience,
              education, certification, and text similarity against this posting—not an
              overall measure of a candidate&rsquo;s professional worth.
            </p>
          </div>
          <div class="chip-row">
            <span class="chip"><strong>${esc(record.stage || '')}</strong> stage</span>
            ${candidate.email ? `<span class="chip">${esc(candidate.email)}</span>` : ''}
            ${candidate.phone ? `<span class="chip">${esc(candidate.phone)}</span>` : ''}
            ${candidate.location ? `<span class="chip">${esc(candidate.location)}</span>` : ''}
          </div>
        </div>

        <div><h3 class="card-title">Score breakdown</h3>${components}</div>

        <div>
          <h3 class="card-title">Skills</h3>
          <h4 class="sub-heading">Matched</h4>
          <div class="skill-list">${tags(result.matched_skills, 'skill-matched')}</div>
          <h4 class="sub-heading">Related / transferable</h4>
          <div class="skill-list">${tags(result.related_skills, 'skill-related')}</div>
          <h4 class="sub-heading">Missing</h4>
          <div class="skill-list">${tags(result.missing_skills, 'skill-missing')}</div>
        </div>

        <div>
          <h3 class="card-title">Requirement detail</h3>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>Skill</th><th>Type</th><th>Status</th><th>Evidence</th></tr></thead>
              <tbody>${requirements || '<tr><td colspan="4" class="empty-state">None recorded.</td></tr>'}</tbody>
            </table>
          </div>
        </div>

        ${resumeBlock}`;

      const stages = ['applied', 'under_review', 'interview', 'offer', 'rejected'];
      content.insertAdjacentHTML('beforeend', `
        <form id="adminModalStageForm" class="modal-notes-form">
          <h3 class="card-title">Pipeline stage &amp; reviewer notes</h3>
          <div class="modal-notes-row">
            <select id="adminModalStageSelect" aria-label="Pipeline stage" style="width:auto">
              ${stages.map((s) => `<option value="${s}" ${record.stage === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}
            </select>
            <button type="submit" class="btn btn-secondary">Save review</button>
          </div>
          <textarea id="adminModalNotesInput" rows="2" aria-label="Reviewer notes" placeholder="Add administrative or screening notes…">${esc(record.notes || '')}</textarea>
        </form>`);

      $('#adminModalStageForm')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const stage = $('#adminModalStageSelect')?.value;
        const notes = $('#adminModalNotesInput')?.value || '';
        try {
          await adminApi(`/matches/${matchId}/stage`, { method: 'PATCH', json: { stage, notes } });
          API.toast('Review saved.', 'success');
          loadCandidates();
          loadOverview();
          loadAudit();
        } catch (err) {
          API.toast(err.message, 'error');
        }
      });
    } catch (err) {
      content.innerHTML = `<p class="empty-inline">${esc(err.message)}</p>`;
    }
  }

  /* ==================================================================== */
  /* Audit log + taxonomy                                                  */
  /* ==================================================================== */

  async function loadAudit() {
    try {
      const data = await adminApi('/audit?limit=50');
      const entries = data.entries || [];

      $('#auditTable tbody').innerHTML = entries.length ? entries.map((entry) => `
        <tr>
          <td>${esc((entry.created_at || '').replace('T', ' ').slice(0, 19))}</td>
          <td>${esc(entry.admin_id)}</td>
          <td><strong>${esc(entry.action)}</strong></td>
          <td>${esc(entry.target_type || '—')}${entry.target_id ? ` #${esc(entry.target_id)}` : ''}</td>
          <td class="evidence-cell">${esc(entry.detail || '—')}</td>
          <td class="mono">${esc(entry.ip || '—')}</td>
        </tr>`).join('')
        : '<tr><td colspan="6" class="empty-state">No administrative activity yet.</td></tr>';
    } catch (err) {
      $('#auditTable tbody').innerHTML =
        `<tr><td colspan="6" class="empty-state">${esc(err.message)}</td></tr>`;
    }
  }

  async function loadTaxonomy() {
    if (state.taxonomy) return;
    try {
      state.taxonomy = await API.skills();
      const options = Object.values(state.taxonomy.by_category)
        .flat()
        .map((skill) => `<option value="${esc(skill)}"></option>`)
        .join('');
      $('#adminSkillList').innerHTML = options;
    } catch { /* autocomplete is a nicety, not required */ }
  }

  async function populateJobFilter() {
    const select = $('#fJob');
    const current = select.value;

    try {
      const data = await adminApi('/jobs');
      const jobs = data.jobs || [];
      select.innerHTML = '<option value="">All jobs</option>' + jobs.map((job) =>
        `<option value="${job.id}">${esc(job.title)}${job.company ? ` — ${esc(job.company)}` : ''} (${job.candidates})</option>`
      ).join('');
      select.value = current;
    } catch { /* leave the filter empty */ }
  }

  /* ==================================================================== */
  /* Load orchestration                                                    */
  /* ==================================================================== */

  async function loadAll() {
    // Each panel loads independently so a single failing request cannot blank
    // the rest of the dashboard.
    const results = await Promise.allSettled([
      loadOverview(),
      loadCandidates(),
      loadAudit(),
      loadTaxonomy().then(populateJobFilter),
    ]);

    const failure = results.find((r) => r.status === 'rejected');
    if (failure) {
      const err = failure.reason;
      if (err && err.status !== 401) {
        console.error('Dashboard load failed:', err);
        API.toast(err.message || 'Some dashboard data failed to load.', 'error');
      }
    }
  }

  /* ==================================================================== */
  /* Init                                                                   */
  /* ==================================================================== */

  async function init() {
    $('#loginForm').addEventListener('submit', submitLogin);
    $('#logoutBtn').addEventListener('click', logout);
    $('#refreshBtn').addEventListener('click', () => {
      loadAll();
      API.toast('Refreshed.', 'success');
    });

    // Password visibility toggle.
    $('#togglePassword').addEventListener('click', (event) => {
      const input = $('#adminPassword');
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      event.target.textContent = show ? 'Hide' : 'Show';
      event.target.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    });

    // Filters: apply on change; Enter in a text field applies immediately.
    ['#fJob', '#fStage', '#fSort'].forEach((id) => {
      $(id).addEventListener('change', () => { state.offset = 0; loadCandidates(); });
    });

    ['#fSearch', '#fSkill', '#fMinScore'].forEach((id) => {
      $(id).addEventListener('input', debounce(() => {
        state.offset = 0;
        loadCandidates();
      }, 350));
      $(id).addEventListener('keydown', (event) => {
        if (event.key === 'Enter') { state.offset = 0; loadCandidates(); }
      });
    });

    // Paging.
    $('#prevPage').addEventListener('click', () => {
      state.offset = Math.max(0, state.offset - state.limit);
      loadCandidates();
    });
    $('#nextPage').addEventListener('click', () => {
      if (state.offset + state.limit < state.total) {
        state.offset += state.limit;
        loadCandidates();
      }
    });

    // Table / cards toggle.
    $$('.view-btn').forEach((button) => {
      button.addEventListener('click', () => {
        state.view = button.dataset.view;
        $$('.view-btn').forEach((other) => other.classList.toggle('active', other === button));
        renderCandidates();
      });
    });

    // Restore an existing session, otherwise show the login form.
    try {
      const info = await adminApi('/me');
      showDashboard(info.admin);
    } catch {
      showLogin();
    }
  }

  function debounce(fn, wait) {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), wait);
    };
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.AdminDashboard = { reload: loadAll };
})();