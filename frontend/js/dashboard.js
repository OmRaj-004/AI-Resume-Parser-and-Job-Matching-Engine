/**
 * dashboard.js - candidate leaderboard, pipeline tracking, jobs list and the
 * skill taxonomy browser.
 */

const Dashboard = (() => {

  const state = {
    jobs: [],
    view: 'table',
    candidates: [],
    selectedJobId: null,
    selectedCompare: new Set(),
    activeBucket: null,
  };

  const esc = (value) => UI.esc(value);

  const scoreClass = (score) => UI.scoreClass(score);

  /* ==================================================================== */
  /* Jobs                                                                  */
  /* ==================================================================== */

  async function loadJobs() {
    try {
      const jobs = await API.listJobs();
      state.jobs = jobs;
      populateJobSelects(jobs);
      renderJobList(jobs);
      return jobs;
    } catch (error) {
      console.error('Failed to load jobs:', error);
      return [];
    }
  }

  function populateJobSelects(jobs) {
    const batchSelect = document.getElementById('batchJobSelect');
    const dashSelect = document.getElementById('dashJobSelect');

    if (batchSelect) {
      const current = batchSelect.value;
      batchSelect.innerHTML =
        '<option value="">Use the job description from above</option>' +
        jobs.map((job) =>
          `<option value="${job.id}">${esc(job.title)}${job.company ? ` — ${esc(job.company)}` : ''}</option>`
        ).join('');
      batchSelect.value = current;
    }

    if (dashSelect) {
      const current = dashSelect.value || state.selectedJobId || '';
      dashSelect.innerHTML = jobs.length
        ? '<option value="">Select a job…</option>' +
          jobs.map((job) =>
            `<option value="${job.id}">${esc(job.title)}${job.company ? ` — ${esc(job.company)}` : ''}</option>`
          ).join('')
        : '<option value="">No jobs yet — create one from the Analyze tab</option>';
      dashSelect.value = current;

      // Default to the newest job so the tab is never empty on first visit.
      if (!dashSelect.value && jobs.length) {
        dashSelect.value = String(jobs[0].id);
        loadCandidates();
      }
    }
  }

  function renderJobList(jobs) {
    const container = document.getElementById('jobList');
    if (!container) return;

    if (!jobs.length) {
      container.innerHTML =
        '<div class="empty-state">No jobs saved yet. Analyze a resume to create one.</div>';
      return;
    }

    container.innerHTML = jobs.map((job) => `
      <div class="job-item">
        <div>
          <div class="job-item-title">${esc(job.title)}</div>
          <div class="job-item-meta">
            ${job.company ? `<span>${esc(job.company)}</span>` : ''}
            ${job.seniority ? `<span class="chip">${esc(job.seniority)}</span>` : ''}
            ${job.is_remote ? '<span class="chip">Remote</span>' : ''}
            <span>${(job.required_skills || []).length} required skills</span>
            ${job.min_experience_years ? `<span>${job.min_experience_years}+ yrs</span>` : ''}
            ${job.education_label && job.education_label !== 'Not specified'
              ? `<span>${esc(job.education_label)}</span>` : ''}
          </div>
        </div>
        <div class="job-item-actions">
          <button class="btn btn-secondary" data-view-candidates="${job.id}">View candidates</button>
          <button class="btn-icon" data-delete-job="${job.id}" title="Delete job">&times;</button>
        </div>
      </div>`).join('');

    container.querySelectorAll('[data-view-candidates]').forEach((button) => {
      button.addEventListener('click', () => {
        switchTab('candidates');
        const select = document.getElementById('dashJobSelect');
        select.value = button.dataset.viewCandidates;
        loadCandidates();
      });
    });

    container.querySelectorAll('[data-delete-job]').forEach((button) => {
      button.addEventListener('click', async () => {
        const id = button.dataset.deleteJob;
        const ok = await UI.confirmDialog({
          title: 'Delete job',
          message: 'Delete this job and all of its stored matches?',
          confirmLabel: 'Delete job',
        });
        if (!ok) return;
        try {
          await API.deleteJob(id);
          API.toast('Job deleted.', 'success');
          await loadJobs();
          loadCandidates();
          window.Analytics?.load();
        } catch (error) {
          API.toast(error.message, 'error');
        }
      });
    });
  }

  /* ==================================================================== */
  /* Candidates                                                            */
  /* ==================================================================== */

  function currentFilters() {
    const num = (id) => {
      const node = document.getElementById(id);
      return node && node.value !== '' ? Number(node.value) : undefined;
    };
    return {
      min_score: num('filterMinScore'),
      min_experience: num('filterMinExp'),
      skill: document.getElementById('filterSkill')?.value.trim() || undefined,
      stage: document.getElementById('filterStage')?.value || undefined,
    };
  }

  async function loadCandidates() {
    const select = document.getElementById('dashJobSelect');
    const jobId = select?.value;
    const empty = document.getElementById('dashEmpty');
    const tableWrap = document.getElementById('dashTableWrap');
    const cards = document.getElementById('dashCards');

    if (!jobId) {
      state.candidates = [];
      state.selectedCompare.clear();
      updateCompareBar();
      empty?.classList.remove('hidden');
      if (empty) {
        empty.innerHTML = state.jobs.length
          ? '<p>Select a job to view its ranked candidates.</p>'
          : '<p>No jobs saved yet. Analyze a resume against a job description first.</p><button type="button" class="btn btn-primary mt-md" data-goto-analyze>Go to Analyze Resume</button>';
        empty.querySelector('[data-goto-analyze]')?.addEventListener('click', () => switchTab('analyze'));
      }
      tableWrap?.classList.add('hidden');
      cards?.classList.add('hidden');
      document.getElementById('dashStats').innerHTML = '';
      document.getElementById('dashHistogram').innerHTML = '';
      return;
    }

    state.selectedJobId = jobId;

    try {
      const payload = await API.candidates(jobId, currentFilters());
      state.candidates = payload.ranked || [];
      renderStats(payload);
      renderHistogram(payload.score_distribution || {});
      renderCandidates();
    } catch (error) {
      console.error('Failed to load candidates:', error);
      API.toast(error.message, 'error');
    }
  }

  function renderStats(payload) {
    const container = document.getElementById('dashStats');
    if (!container) return;

    const ranked = payload.ranked || [];
    if (!ranked.length) {
      container.innerHTML = '';
      return;
    }

    const scores = ranked.map((entry) => Number(entry.score) || 0);
    const average = scores.reduce((sum, value) => sum + value, 0) / scores.length;
    const strong = scores.filter((value) => value >= 70).length;
    const partial = scores.filter((value) => value >= 40 && value < 70).length;
    const weak = scores.filter((value) => value < 40).length;

    container.innerHTML = [
      ['Candidates', ranked.length],
      ['Average score', average.toFixed(1)],
      ['Strong (70+)', strong],
      ['Partial (40–69)', partial],
      ['Weak (<40)', weak],
    ].map(([label, value]) =>
      `<span class="stat-pill"><strong>${esc(value)}</strong> ${esc(label)}</span>`).join('');
  }

  function parseBucketRange(label) {
    const nums = String(label || '').match(/\d+/g);
    if (!nums || nums.length < 2) return null;
    return [Number(nums[0]), Number(nums[1])];
  }

  function filteredAndSorted(candidates) {
    const query = (document.getElementById('dashSearch')?.value || '').trim().toLowerCase();
    const sortBy = document.getElementById('dashSort')?.value || 'score';
    const bucket = state.activeBucket ? parseBucketRange(state.activeBucket) : null;

    let list = (candidates || []).filter((entry) => {
      const c = entry.candidate || {};
      if (query) {
        const hay = `${c.name || ''} ${c.email || ''}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      if (bucket) {
        const s = Number(entry.score) || 0;
        if (s < bucket[0] || s > bucket[1]) return false;
      }
      return true;
    });

    const stageOrder = { offer: 0, interview: 1, under_review: 2, applied: 3, rejected: 4 };
    list = [...list].sort((a, b) => {
      if (sortBy === 'score_asc') return (Number(a.score) || 0) - (Number(b.score) || 0);
      if (sortBy === 'experience') return (Number(b.candidate?.experience_years) || 0) - (Number(a.candidate?.experience_years) || 0);
      if (sortBy === 'name') return String(a.candidate?.name || '').localeCompare(String(b.candidate?.name || ''));
      if (sortBy === 'stage') return (stageOrder[a.stage] ?? 9) - (stageOrder[b.stage] ?? 9);
      return (Number(b.score) || 0) - (Number(a.score) || 0);
    });
    return list;
  }

  function renderHistogram(distribution) {
    const container = document.getElementById('dashHistogram');
    if (!container) return;

    const entries = Object.entries(distribution || {});
    if (!entries.length) {
      container.innerHTML = '';
      return;
    }

    const max = Math.max(...entries.map(([, value]) => value), 1);
    container.innerHTML = entries.map(([range, count]) => `
      <div class="hist-bar-wrap clickable ${state.activeBucket === range ? 'active-bucket' : ''}"
           data-bucket="${esc(range)}" role="button" tabindex="0"
           title="Click to filter by ${esc(range)}">
        <span class="hist-value">${esc(count)}</span>
        <div class="hist-bar" style="height:${count ? Math.max(Math.round((count / max) * 100), 6) : 2}%"></div>
        <span class="hist-label">${esc(range)}</span>
      </div>`).join('');

    container.querySelectorAll('[data-bucket]').forEach((node) => {
      const toggle = () => {
        const range = node.dataset.bucket;
        state.activeBucket = state.activeBucket === range ? null : range;
        renderHistogram(distribution);
        renderCandidates();
      };
      node.addEventListener('click', toggle);
      node.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); }
      });
    });
  }

  function updateCompareBar() {
    const bar = document.getElementById('compareBar');
    const countEl = document.getElementById('compareCount');
    if (!bar || !countEl) return;
    const count = state.selectedCompare.size;
    bar.classList.toggle('hidden', count === 0);
    countEl.textContent = `${count} selected (max 3)`;
    const btn = document.getElementById('compareBtn');
    if (btn) btn.disabled = count < 2;
  }

  function renderCandidates() {
    const ranked = filteredAndSorted(state.candidates);
    const empty = document.getElementById('dashEmpty');
    const tableWrap = document.getElementById('dashTableWrap');
    const cards = document.getElementById('dashCards');

    if (!ranked.length) {
      empty?.classList.remove('hidden');
      if (empty) empty.innerHTML = '<p>No candidates match these filters.</p>';
      tableWrap?.classList.add('hidden');
      cards?.classList.add('hidden');
      return;
    }

    empty?.classList.add('hidden');
    renderTable(ranked);
    renderCards(ranked);

    const isTable = state.view === 'table';
    tableWrap?.classList.toggle('hidden', !isTable);
    cards?.classList.toggle('hidden', isTable);
  }

  function renderTable(ranked) {
    const tbody = document.querySelector('#dashTable tbody');
    if (!tbody) return;

    const stages = ['applied', 'under_review', 'interview', 'offer', 'rejected'];

    tbody.innerHTML = ranked.map((entry) => {
      const candidate = entry.candidate || {};
      const score = Number(entry.score) || 0;
      const checked = state.selectedCompare.has(String(entry.match_id)) ? 'checked' : '';
      return `
        <tr>
          <td class="col-check">
            <input type="checkbox" class="compare-check" data-compare-id="${entry.match_id}" ${checked}
                   aria-label="Select ${esc(candidate.name)} for comparison" />
          </td>
          <td><span class="rank-badge ${entry.rank <= 3 ? 'top' : ''}">${entry.rank}</span></td>
          <td>
            <strong>${esc(candidate.name)}</strong>
            ${candidate.email ? `<div class="evidence-cell">${esc(candidate.email)}</div>` : ''}
          </td>
          <td class="score-cell">
            <span class="mini-bar"><span class="mini-bar-fill ${scoreClass(score)}" style="width:${score}%"></span></span>
            ${score.toFixed(1)}
          </td>
          <td>
            <div class="candidate-card-skills" style="max-height:none">
              ${(candidate.skills || []).slice(0, 5).map((skill) =>
                `<span class="skill-tag skill-neutral">${esc(skill)}</span>`).join('')}
              ${(candidate.skills || []).length > 5 ? `<span class="skill-tag skill-neutral">+${candidate.skills.length - 5}</span>` : ''}
            </div>
          </td>
          <td>${esc(candidate.experience_years)} yrs</td>
          <td>${esc(candidate.education)}</td>
          <td>
            <select class="stage-select" data-match-id="${entry.match_id}" style="padding:4px 8px;font-size:12px;width:auto">
              ${stages.map((stage) =>
                `<option value="${stage}" ${entry.stage === stage ? 'selected' : ''}>${stage.replace('_', ' ')}</option>`
              ).join('')}
            </select>
          </td>
          <td>
            <button class="btn btn-secondary" data-detail="${entry.match_id}">Details</button>
          </td>
        </tr>`;
    }).join('');

    // --- Stage changes ---
    tbody.querySelectorAll('.stage-select').forEach((select) => {
      select.addEventListener('change', async () => {
        try {
          await API.updateStage(select.dataset.matchId, { stage: select.value });
          API.toast(`Moved to "${select.value.replace('_', ' ')}".`, 'success');
          loadCandidates();
          window.Analytics?.load();
        } catch (error) {
          API.toast(error.message, 'error');
          loadCandidates();
        }
      });
    });

    // --- Detail modal ---
    tbody.querySelectorAll('[data-detail]').forEach((button) => {
      button.addEventListener('click', () => openMatchDetail(button.dataset.detail));
    });

    // --- Compare checkboxes ---
    tbody.querySelectorAll('.compare-check').forEach((box) => {
      box.addEventListener('change', () => {
        const id = String(box.dataset.compareId);
        if (box.checked) {
          if (state.selectedCompare.size >= 3) {
            box.checked = false;
            API.toast('Select up to 3 candidates to compare.', 'info');
            return;
          }
          state.selectedCompare.add(id);
        } else {
          state.selectedCompare.delete(id);
        }
        updateCompareBar();
      });
    });
  }

  function renderCards(ranked) {
    const container = document.getElementById('dashCards');
    if (!container) return;

    container.innerHTML = ranked.map((entry) => {
      const candidate = entry.candidate || {};
      const score = Number(entry.score) || 0;
      return `
        <div class="candidate-card">
          <div class="candidate-card-head">
            <div>
              <span class="rank-badge ${entry.rank <= 3 ? 'top' : ''}">${entry.rank}</span>
              <span class="candidate-card-name">${esc(candidate.name)}</span>
            </div>
            <span class="candidate-card-score" style="color:${UI.scoreColor(score)}">
              ${score.toFixed(0)}
            </span>
          </div>
          <div class="candidate-card-meta">
            <span>${esc(candidate.experience_years)} yrs exp</span>
            <span>·</span>
            <span>${esc(candidate.education)}</span>
            ${candidate.location ? `<span>· ${esc(candidate.location)}</span>` : ''}
          </div>
          <div class="candidate-card-skills">
            ${(candidate.skills || []).slice(0, 8).map((skill) =>
              `<span class="skill-tag skill-neutral">${esc(skill)}</span>`).join('')}
          </div>
          <div class="candidate-card-foot">
            <span class="stage-pill stage-${esc(entry.stage)}">${esc((entry.stage || '').replace('_', ' '))}</span>
            <button class="btn btn-secondary" data-card-detail="${entry.match_id}">Details</button>
          </div>
        </div>`;
    }).join('');

    container.querySelectorAll('[data-card-detail]').forEach((button) => {
      button.addEventListener('click', () => openMatchDetail(button.dataset.cardDetail));
    });
  }

  /* ==================================================================== */
  /* Match detail modal                                                    */
  /* ==================================================================== */

  async function openMatchDetail(matchId) {
    UI.openModal('Match detail', '<p class="empty-inline">Loading…</p>');
    const content = document.getElementById('modalContent');
    const title = document.getElementById('modalTitle');
    if (!content) return;

    try {
      const record = await API.getMatch(matchId);
      const result = record.result || {};
      const candidate = record.resume || {};
      const job = record.job || {};

      if (title) title.textContent = `${candidate.name || 'Candidate'} — ${job.title || 'Match detail'}`;

      const components = result.components || [];
      const componentBars = components.map((component) => {
        const percentage = Math.round((Number(component.score) || 0) * 100);
        return `
          <div class="component-bar">
            <div class="component-bar-head">
              <span class="component-bar-name">${esc(component.label)}
                <span class="component-bar-weight">weight ${Math.round(component.weight * 100)}%</span>
              </span>
              <span class="component-bar-score">${percentage}%</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill ${scoreClass(percentage)}" style="width:${percentage}%"></div>
            </div>
            <p class="component-bar-explain">${esc(component.explanation)}</p>
          </div>`;
      }).join('');

      const tagList = (items, className) =>
        (items || []).length
          ? items.map((item) => `<span class="skill-tag ${className}">${esc(item)}</span>`).join('')
          : '<p class="empty-inline">None</p>';

      const statusLabels = { exact: 'Matched', related: 'Related', missing: 'Missing' };
      const requirements = result.requirements || [];
      const requirementRows = requirements.length
        ? requirements.map((requirement) => `
            <tr>
              <td><strong>${esc(requirement.display)}</strong></td>
              <td>${esc(requirement.requirement_type)}</td>
              <td>
                <span class="status-pill status-${esc(requirement.matched_via)}">
                  ${esc(statusLabels[requirement.matched_via] || requirement.matched_via)}
                  ${requirement.related_skill ? `(${esc(requirement.related_skill)})` : ''}
                </span>
              </td>
              <td class="evidence-cell">${esc(requirement.evidence || '—')}</td>
            </tr>`).join('')
        : '<tr><td colspan="4" class="empty-state">No requirements recorded.</td></tr>';

      content.innerHTML = `
        <div class="score-hero" style="padding:18px">
          <div>
            <span class="verdict-badge ${Matching.verdictClass(record.verdict)}">${esc(record.verdict)}</span>
            <div class="candidate-name" style="font-size:26px">${Number(record.score).toFixed(1)}<span style="font-size:14px;color:var(--text-dim)"> / 100</span></div>
            <p class="score-summary">${esc(result.summary || '')}</p>
            <p class="decision-notice">
              Decision-support indicator only: scores reflect weighted skill, experience,
              education, certification, and text similarity against this posting—not an
              overall measure of a candidate&rsquo;s professional worth.
            </p>
          </div>
          <div class="chip-row">
            ${record.stage ? `<span class="chip"><strong>${esc(record.stage.replace('_', ' '))}</strong> stage</span>` : ''}
            ${candidate.email ? `<span class="chip">${esc(candidate.email)}</span>` : ''}
            ${candidate.location ? `<span class="chip">${esc(candidate.location)}</span>` : ''}
          </div>
        </div>

        <div><h3 class="card-title">Score breakdown</h3>${componentBars}</div>

        <div>
          <h3 class="card-title">Skills</h3>
          <h4 class="sub-heading">Matched</h4>
          <div class="skill-list">${tagList(result.matched_skills, 'skill-matched')}</div>
          <h4 class="sub-heading">Related / transferable</h4>
          <div class="skill-list">${tagList(result.related_skills, 'skill-related')}</div>
          <h4 class="sub-heading">Missing</h4>
          <div class="skill-list">${tagList(result.missing_skills, 'skill-missing')}</div>
        </div>

        <div>
          <h3 class="card-title">Requirement detail</h3>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>Skill</th><th>Type</th><th>Status</th><th>Evidence</th></tr></thead>
              <tbody>${requirementRows}</tbody>
            </table>
          </div>
        </div>`;

      const stages = ['applied', 'under_review', 'interview', 'offer', 'rejected'];
      content.insertAdjacentHTML('beforeend', `
        <form id="modalStageForm" class="modal-notes-form">
          <h3 class="card-title">Pipeline stage &amp; reviewer notes</h3>
          <div class="modal-notes-row">
            <select id="modalStageSelect" aria-label="Pipeline stage" style="width:auto">
              ${stages.map((s) => `<option value="${s}" ${record.stage === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}
            </select>
            <button type="submit" class="btn btn-secondary">Save review</button>
          </div>
          <textarea id="modalNotesInput" rows="2" aria-label="Reviewer notes" placeholder="Add structured interview or screening notes…">${esc(record.notes || '')}</textarea>
        </form>`);

      document.getElementById('modalStageForm')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const stage = document.getElementById('modalStageSelect')?.value;
        const notes = document.getElementById('modalNotesInput')?.value || '';
        try {
          await API.updateStage(matchId, { stage, notes });
          API.toast('Review saved.', 'success');
          loadCandidates();
          window.Analytics?.load();
        } catch (err) {
          API.toast(err.message, 'error');
        }
      });
    } catch (error) {
      content.innerHTML = `<p class="empty-inline">${esc(error.message)}</p>`;
    }
  }

  async function openCompareModal() {
    const ids = Array.from(state.selectedCompare);
    if (ids.length < 2) {
      API.toast('Select at least 2 candidates to compare.', 'info');
      return;
    }
    UI.openModal(`Compare ${ids.length} candidates`, '<p class="empty-inline">Loading comparison…</p>');
    const content = document.getElementById('modalContent');
    try {
      const records = await Promise.all(ids.map((id) => API.getMatch(id)));
      const cols = records.map((r) => {
        const c = r.resume || {};
        const res = r.result || {};
        const compMap = Object.fromEntries((res.components || []).map((cp) => [cp.name, Math.round((cp.score || 0) * 100)]));
        return {
          name: c.name || 'Candidate',
          score: Number(r.score) || 0,
          verdict: r.verdict || '',
          stage: (r.stage || 'applied').replace('_', ' '),
          exp: `${c.experience_years ?? 0} yrs`,
          edu: c.education || '—',
          skills: `${(res.matched_skills || []).length} matched / ${(res.missing_skills || []).length} missing`,
          missing: (res.missing_skills || []).slice(0, 6).join(', ') || 'None',
          compMap,
        };
      });

      const compRows = [
        ['Overall Score', (c) => `<strong style="color:${UI.scoreColor(c.score)}">${c.score.toFixed(1)}</strong> (${esc(c.verdict)})`],
        ['Pipeline Stage', (c) => esc(c.stage)],
        ['Experience', (c) => esc(c.exp)],
        ['Education', (c) => esc(c.edu)],
        ['Skills (40%)', (c) => `${c.compMap.skills ?? 0}%`],
        ['Experience (20%)', (c) => `${c.compMap.experience ?? 0}%`],
        ['Semantic (20%)', (c) => `${c.compMap.semantic ?? 0}%`],
        ['Education (10%)', (c) => `${c.compMap.education ?? 0}%`],
        ['Certifications (10%)', (c) => `${c.compMap.certifications ?? 0}%`],
        ['Skill Coverage', (c) => esc(c.skills)],
        ['Top Missing Skills', (c) => esc(c.missing)],
      ];

      if (content) {
        content.innerHTML = `
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>Criterion</th>${cols.map((c) => `<th>${esc(c.name)}</th>`).join('')}</tr></thead>
              <tbody>
                ${compRows.map(([label, fn]) => `<tr><td><strong>${label}</strong></td>${cols.map((c) => `<td>${fn(c)}</td>`).join('')}</tr>`).join('')}
              </tbody>
            </table>
          </div>`;
      }
    } catch (err) {
      if (content) content.innerHTML = `<p class="empty-inline">${esc(err.message)}</p>`;
    }
  }

  function exportCsv() {
    const rows = filteredAndSorted(state.candidates);
    if (!rows.length) {
      API.toast('No candidates to export.', 'info');
      return;
    }
    const q = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const header = ['Rank', 'Name', 'Email', 'Score', 'Verdict', 'Experience_Years', 'Education', 'Stage', 'Top_Skills'];
    const lines = [header.join(',')];
    rows.forEach((entry) => {
      const c = entry.candidate || {};
      lines.push([
        entry.rank,
        q(c.name),
        q(c.email || ''),
        Number(entry.score || 0).toFixed(1),
        q(entry.verdict || ''),
        c.experience_years ?? 0,
        q(c.education || ''),
        q(entry.stage || ''),
        q((c.skills || []).slice(0, 10).join('; ')),
      ].join(','));
    });

    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `candidates-job-${state.selectedJobId || 'shortlist'}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    API.toast(`Exported ${rows.length} candidate${rows.length === 1 ? '' : 's'} to CSV.`, 'success');
  }

  /* ==================================================================== */
  /* Skill taxonomy                                                        */
  /* ==================================================================== */

  let taxonomyData = null;

  async function loadTaxonomy() {
    const container = document.getElementById('taxonomyGroups');
    const datalist = document.getElementById('skillList');
    if (!container) return;

    if (!taxonomyData) {
      try {
        taxonomyData = await API.skills();
      } catch (error) {
        container.innerHTML = `<p class="empty-inline">${esc(error.message)}</p>`;
        return;
      }
    }

    if (datalist) {
      datalist.innerHTML = Object.values(taxonomyData.by_category)
        .flat()
        .map((skill) => `<option value="${esc(skill)}"></option>`)
        .join('');
    }

    renderTaxonomy('');
  }

  function renderTaxonomy(filter) {
    const container = document.getElementById('taxonomyGroups');
    if (!container || !taxonomyData) return;

    const needle = filter.trim().toLowerCase();
    const groups = Object.entries(taxonomyData.by_category)
      .map(([category, skills]) => [
        category,
        needle ? skills.filter((skill) => skill.toLowerCase().includes(needle)) : skills,
      ])
      .filter(([, skills]) => skills.length);

    if (!groups.length) {
      container.innerHTML = `<p class="empty-inline">No skills match "${esc(filter)}".</p>`;
      return;
    }

    container.innerHTML = groups.map(([category, skills]) => `
      <div class="taxonomy-group">
        <div class="taxonomy-group-title">${esc(category)} (${skills.length})</div>
        <div class="taxonomy-items">
          ${skills.map((skill) => `<span class="skill-tag skill-neutral">${esc(skill)}</span>`).join('')}
        </div>
      </div>`).join('');
  }

  /* ==================================================================== */
  /* Resume management                                                     */
  /* ==================================================================== */

  async function deleteResume(resumeId) {
    const ok = await UI.confirmDialog({
      title: 'Delete resume',
      message: 'Delete this resume and all of its stored matches?',
      confirmLabel: 'Delete resume',
    });
    if (!ok) return;
    try {
      await API.deleteResume(resumeId);
      API.toast('Resume deleted.', 'success');
      loadCandidates();
      window.Analytics?.load();
    } catch (error) {
      API.toast(error.message, 'error');
    }
  }

  /* ==================================================================== */
  /* Init                                                                   */
  /* ==================================================================== */

  function init() {
    document.getElementById('dashJobSelect')?.addEventListener('change', () => {
      state.activeBucket = null;
      state.selectedCompare.clear();
      updateCompareBar();
      loadCandidates();
    });
    document.getElementById('applyFilters')?.addEventListener('click', loadCandidates);
    document.getElementById('dashSearch')?.addEventListener('input', renderCandidates);
    document.getElementById('dashSort')?.addEventListener('change', renderCandidates);
    document.getElementById('compareBtn')?.addEventListener('click', openCompareModal);
    document.getElementById('clearCompareBtn')?.addEventListener('click', () => {
      state.selectedCompare.clear();
      updateCompareBar();
      renderCandidates();
    });
    document.getElementById('exportCsvBtn')?.addEventListener('click', exportCsv);

    document.getElementById('clearFilters')?.addEventListener('click', () => {
      ['filterSkill', 'filterMinExp', 'filterMinScore', 'dashSearch'].forEach((id) => {
        const node = document.getElementById(id);
        if (node) node.value = '';
      });
      const stage = document.getElementById('filterStage');
      if (stage) stage.value = '';
      const sort = document.getElementById('dashSort');
      if (sort) sort.value = 'score';
      state.activeBucket = null;
      loadCandidates();
    });

    // Enter inside any filter field applies immediately.
    ['filterSkill', 'filterMinExp', 'filterMinScore'].forEach((id) => {
      document.getElementById(id)?.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') loadCandidates();
      });
    });

    // Table / cards toggle.
    document.querySelectorAll('.view-btn').forEach((button) => {
      button.addEventListener('click', () => {
        state.view = button.dataset.view;
        document.querySelectorAll('.view-btn').forEach((other) => {
          other.classList.toggle('active', other === button);
        });
        renderCandidates();
      });
    });

    document.getElementById('taxonomySearch')?.addEventListener('input', (event) => {
      renderTaxonomy(event.target.value);
    });
  }

  return {
    init, loadJobs, loadCandidates, loadTaxonomy,
    renderTaxonomy, openMatchDetail, deleteResume,
    getState: () => ({ ...state }),
  };
})();

window.Dashboard = Dashboard;

/**
 * Switch to a named tab and run that tab's first-load logic.
 *
 * Lazy loading lives here rather than in the click handler so that any route
 * into a tab (button, keyboard nav, programmatic call) loads its data.
 */
function switchTab(name) {
  let activeLabel = '';
  document.querySelectorAll('.tab').forEach((tab) => {
    const active = tab.dataset.tab === name;
    tab.classList.toggle('active', active);
    tab.setAttribute('aria-selected', String(active));
    if (active) activeLabel = tab.textContent.trim();
  });
  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `tab-${name}`);
  });

  const topbarTitle = document.getElementById('topbarTitle');
  if (topbarTitle && activeLabel) topbarTitle.textContent = activeLabel;

  // Close mobile sidebar after navigation
  document.getElementById('appSidebar')?.classList.remove('open');
  document.getElementById('sidebarBackdrop')?.classList.add('hidden');
  document.getElementById('sidebarToggle')?.setAttribute('aria-expanded', 'false');

  if (name === 'analytics') window.Analytics?.load();
  if (name === 'jobs') window.Dashboard?.loadTaxonomy();
  if (name === 'insights') window.Insights?.refreshSelectors();
  if (name === 'candidates') window.Dashboard?.loadCandidates();

  if (window.location.hash !== `#${name}`) {
    history.replaceState(null, '', `#${name}`);
  }

  window.scrollTo({ top: 0, behavior: 'smooth' });
}
window.switchTab = switchTab;