/**
 * insights.js - the AI Insights tab: skill gaps, resume improvement, interview
 * guide and job recommendations.
 *
 * Plus semantic candidate search, which lives in the Candidate Dashboard.
 *
 * All four analyses share one resume/job selection, so switching between them
 * does not require re-picking inputs.
 */

(() => {
  'use strict';

  /* ------------------------------------------------------------- helpers */

  const $ = (sel) => document.querySelector(sel);

  const esc = (value) => UI.esc(value);

  const SEVERITY_ORDER = { high: 0, medium: 1, low: 2, nice_to_have: 2, critical: 0, important: 1 };

  const state = {
    resumeId: null,        // stored resume id, when one is selected
    pendingFile: null,     // uploaded file awaiting analysis
    jobId: null,           // stored job id, when one is selected
  };

  /** Is there a resume to work with? */
  function hasResume() {
    return Boolean(state.pendingFile || state.resumeId);
  }

  /** Is there a job to work with? */
  function hasJob() {
    if (state.jobId) return true;
    // Falls back to whatever was typed on the Analyze tab.
    return Boolean(window.JobForm && window.JobForm.isFilled());
  }

  function setEnabled() {
    const ready = hasResume();
    ['#gapBtn', '#improveBtn', '#interviewBtn', '#recommendBtn', '#runAllInsightsBtn'].forEach((sel) => {
      const node = $(sel);
      if (node) {
        node.disabled = !ready;
        node.title = ready ? '' : 'Upload or select a resume first';
      }
    });

    const banner = $('#insightsPrereqBanner');
    if (banner) banner.classList.toggle('hidden', ready);
  }

  async function runAllInsights() {
    if (!hasResume()) return;
    const btn = $('#runAllInsightsBtn');
    const tasks = [runRecommendations()];
    if (hasJob()) {
      tasks.push(runGapAnalysis(), runImprovements(), runInterviewQuestions());
    } else {
      API.toast('Running job recommendations (select a target job for gap, resume review, and interview insights).', 'info');
    }
    if (btn) {
      await API.withLoading(btn, 'Run All Insights', async () => {
        await Promise.allSettled(tasks);
      });
    } else {
      await Promise.allSettled(tasks);
    }
  }

  /**
   * Build the multipart payload shared by the three resume+job analyses.
   *
   * Always includes the inline job fields as a fallback, so the analysis works
   * even when no job has been saved yet.
   */
  function buildForm(extra = {}) {
    const form = new FormData();

    if (state.pendingFile) {
      form.append('resume', state.pendingFile);
    } else if (state.resumeId) {
      form.append('resume_id', String(state.resumeId));
    }

    if (state.jobId) {
      form.append('job_id', String(state.jobId));
    } else if (window.JobForm) {
      window.JobForm.appendTo(form);
    }

    Object.entries(extra).forEach(([key, value]) => form.append(key, String(value)));
    return form;
  }

  function showBusy(sel, message = 'Analysing…') {
    const node = $(sel);
    if (node) node.innerHTML = `<p class="empty-inline">${esc(message)}</p>`;
  }

  function showError(sel, message) {
    const node = $(sel);
    if (node) {
      node.classList.remove('insight-empty');
      node.innerHTML = `<div class="insight negative"><span class="insight-icon">!</span><span>${esc(message)}</span></div>`;
    }
  }

  /* ==================================================================== */
  /* 1. Skill gap analysis                                                 */
  /* ==================================================================== */

  const SEVERITY_BADGE = {
    critical: 'skill-missing',
    important: 'skill-related',
    nice_to_have: 'skill-neutral',
  };

  function renderGaps(data) {
    const node = $('#gapResult');
    if (!node) return;
    node.classList.remove('insight-empty');

    const readiness = Math.round(Number(data.readiness_score) || 0);
    const tone = readiness >= 70 ? 'var(--green)' : readiness >= 40 ? 'var(--amber)' : 'var(--red)';

    const gapRows = (data.gaps || []).map((gap) => `
      <div class="gap-row">
        <div class="gap-row-head">
          <span class="skill-tag ${SEVERITY_BADGE[gap.severity] || 'skill-neutral'}">${esc(gap.severity.replace('_', ' '))}</span>
          <strong>${esc(gap.display)}</strong>
          <span class="chip">${esc(gap.category)}</span>
          <span class="gap-impact" title="Share of the final score this gap accounts for">${gap.score_impact} pts</span>
        </div>
        <p class="gap-reason">${esc(gap.reason)}</p>
        <p class="gap-action"><strong>Do this:</strong> ${esc(gap.action)}</p>
        ${gap.resources && gap.resources.length ? `
          <div class="chip-row">
            ${gap.resources.map((r) => `<a class="skill-tag skill-neutral gap-resource" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a>`).join('')}
          </div>` : ''}
      </div>`).join('');

    const plan = (data.learning_plan || []).map((step) => `
      <div class="insight action">
        <span class="insight-icon">${step.order}</span>
        <span>
          <strong>${esc(step.focus)}</strong> — ${esc(step.action)}
          <br><span class="muted">Done when: ${esc(step.done_when)}</span>
        </span>
      </div>`).join('');

    const strengths = (data.strengths || []).map((s) => `
      <span class="skill-tag ${s.evidence_quality === 'weak' ? 'skill-related' : 'skill-matched'}">
        ${esc(s.display)}${s.evidence_quality === 'weak' ? ' (weak evidence)' : ''}
      </span>`).join('');

    node.innerHTML = `
      <div class="insight-head">
        <div>
          <div class="metric-value" style="color:${tone}">${readiness}</div>
          <div class="metric-label">${esc(data.readiness_label)}</div>
        </div>
        <div class="insight-head-body">
          <p class="score-summary">${esc(data.summary)}</p>
          <p class="hint">${esc(data.readiness_note)}</p>
          <div class="chip-row">
            <span class="chip"><strong>${data.total_gaps}</strong> gaps</span>
            <span class="chip"><strong>${data.critical_gaps}</strong> blocking</span>
            <span class="chip"><strong>${data.important_gaps}</strong> important</span>
            <span class="chip"><strong>${data.nice_to_have_gaps}</strong> optional</span>
            <span class="chip">Recoverable <strong>${data.recoverable_score_points}</strong> of ${data.max_available_points} pts</span>
            <span class="chip">Effort <strong>${esc(data.estimated_effort_weeks)}</strong></span>
          </div>
        </div>
      </div>

      ${(data.weak_evidence || []).length ? `
        <h4 class="sub-heading">Claimed but not demonstrated</h4>
        <div class="skill-list">
          ${data.weak_evidence.map((s) => `<span class="skill-tag skill-related" title="${esc(s.note)}">${esc(s.display)}</span>`).join('')}
        </div>
        <p class="hint">These appear in your skills list but never in your experience. Add a concrete example.</p>` : ''}

      ${strengths ? `<h4 class="sub-heading">Already evidenced</h4><div class="skill-list">${strengths}</div>` : ''}

      ${gapRows ? `<h4 class="sub-heading">Gaps, most important first</h4><div class="gap-list">${gapRows}</div>` : ''}

      ${plan ? `<h4 class="sub-heading">Learning plan</h4><div class="insight-list">${plan}</div>` : ''}`;
  }

  async function runGapAnalysis() {
    const target = '#gapResult';
    if (!hasJob()) {
      showError(target, 'Pick a job, or fill in the job description on the Analyze tab first.');
      return;
    }

    const button = $('#gapBtn');
    showBusy(target);

    await API.withLoading(button, 'Analyse gaps', async () => {
      try {
        renderGaps(await API.gaps(buildForm({ include_resources: 'true' })));
      } catch (error) {
        showError(target, error.message);
        API.toast(error.message, 'error');
      }
    });
  }

  /* ==================================================================== */
  /* 2. Resume improvement                                                */
  /* ==================================================================== */

  function renderImprovements(data) {
    const node = $('#improveResult');
    if (!node) return;
    node.classList.remove('insight-empty');

    const score = Number(data.quality_score) || 0;
    const tone = score >= 80 ? 'var(--green)' : score >= 55 ? 'var(--amber)' : 'var(--red)';

    const suggestions = (data.suggestions || []).map((item) => {
      const rewrite = (item.example_before && item.example_after) ? `
        <div class="rewrite">
          <div class="rewrite-line rewrite-before"><span class="rewrite-label">Before</span>${esc(item.example_before)}</div>
          <div class="rewrite-line rewrite-after"><span class="rewrite-label">After</span>${esc(item.example_after)}</div>
        </div>` : '';

      return `
        <div class="insight ${item.severity === 'high' ? 'negative' : item.severity === 'medium' ? 'action' : 'neutral'}">
          <span class="insight-icon">${item.severity === 'high' ? '!' : item.severity === 'medium' ? '·' : 'i'}</span>
          <span>
            <strong>${esc(item.issue)}</strong><br>
            ${esc(item.fix)}
            ${rewrite}
          </span>
        </div>`;
    }).join('');

    const coverage = data.keyword_coverage || {};
    const quant = data.quantification || {};

    node.innerHTML = `
      <div class="insight-head">
        <div>
          <div class="metric-value" style="color:${tone}">${score}</div>
          <div class="metric-label">${esc(data.quality_label)}</div>
        </div>
        <div class="insight-head-body">
          <p class="score-summary">${esc(data.summary)}</p>
          <div class="chip-row">
            <span class="chip"><strong>${data.high_priority}</strong> high priority</span>
            <span class="chip"><strong>${data.medium_priority}</strong> medium</span>
            <span class="chip"><strong>${data.low_priority}</strong> low</span>
            ${quant.total ? `<span class="chip"><strong>${quant.with_metrics}/${quant.total}</strong> bullets have a metric</span>` : ''}
            ${coverage.job_analysed ? `<span class="chip">Keyword coverage <strong>${Math.round((coverage.rate || 0) * 100)}%</strong></span>` : ''}
          </div>
        </div>
      </div>

      ${(data.strengths || []).length ? `
        <h4 class="sub-heading">What is already working</h4>
        <div class="insight-list">
          ${data.strengths.map((s) => `<div class="insight positive"><span class="insight-icon">✓</span><span>${esc(s)}</span></div>`).join('')}
        </div>` : ''}

      ${suggestions ? `<h4 class="sub-heading">Suggestions</h4><div class="insight-list">${suggestions}</div>`
        : '<p class="empty-inline">No issues found.</p>'}

      ${coverage.job_analysed && (coverage.missing_required || []).length ? `
        <h4 class="sub-heading">Required keywords missing for this role</h4>
        <div class="skill-list">
          ${coverage.missing_required.map((s) => `<span class="skill-tag skill-missing">${esc(s)}</span>`).join('')}
        </div>` : ''}`;
  }

  async function runImprovements() {
    const target = '#improveResult';
    const button = $('#improveBtn');
    showBusy(target, 'Reviewing…');

    await API.withLoading(button, 'Review resume', async () => {
      try {
        renderImprovements(await API.improvements(buildForm()));
      } catch (error) {
        showError(target, error.message);
        API.toast(error.message, 'error');
      }
    });
  }

  /* ==================================================================== */
  /* 3. Interview questions                                               */
  /* ==================================================================== */

  function renderInterview(data) {
    const node = $('#interviewResult');
    if (!node) return;
    node.classList.remove('insight-empty');

    const groups = (data.groups || []).map((group) => {
      const questions = (group.questions || []).map((q, index) => `
        <details class="question">
          <summary>
            <span class="question-num">${index + 1}</span>
            <span class="question-text">${esc(q.question)}</span>
            ${q.difficulty ? `<span class="chip">${esc(q.difficulty)}</span>` : ''}
          </summary>
          <div class="question-body">
            <p class="question-why"><strong>Why ask:</strong> ${esc(q.why)}</p>
            ${(q.follow_ups || []).length ? `
              <p class="question-follow"><strong>Follow-ups:</strong></p>
              <ul class="follow-list">${q.follow_ups.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}
          </div>
        </details>`).join('');

      if (!questions) return '';

      return `
        <div class="question-group">
          <h4 class="sub-heading">${esc(group.title)} <span class="count">${(group.questions || []).length}</span></h4>
          <p class="hint">${esc(group.description)}</p>
          ${questions}
        </div>`;
    }).join('');

    const focus = data.focus_areas || {};
    const focusChips = [
      ...(focus.probe_deeply || []).map((s) => `<span class="skill-tag skill-matched">${esc(s)}</span>`),
      ...(focus.verify_gaps || []).map((s) => `<span class="skill-tag skill-missing">${esc(s)}</span>`),
      ...(focus.clarify_experience || []).map((s) => `<span class="chip">${esc(s)}</span>`),
    ].join('');

    node.innerHTML = `
      <div class="insight-head">
        <div>
          <div class="metric-value">${data.total_questions}</div>
          <div class="metric-label">questions</div>
        </div>
        <div class="insight-head-body">
          <p class="score-summary">${esc(data.summary)}</p>
          <div class="chip-row">
            <span class="chip">~<strong>${data.estimated_minutes}</strong> minutes</span>
            <span class="chip">Coverage <strong>${Math.round((data.coverage?.coverage_rate || 0) * 100)}%</strong> of required skills</span>
            ${data.coverage?.uncovered_skills?.length
              ? `<span class="chip">Uncovered: ${esc(data.coverage.uncovered_skills.join(', '))}</span>`
              : ''}
          </div>
        </div>
      </div>

      ${focusChips ? `<h4 class="sub-heading">Where to focus</h4><div class="skill-list">${focusChips}</div>` : ''}

      ${groups || '<p class="empty-inline">No questions generated.</p>'}

      <button id="copyQuestionsBtn" class="btn btn-ghost" style="margin-top:14px">Copy guide as text</button>`;

    $('#copyQuestionsBtn')?.addEventListener('click', copyInterview);
  }

  function interviewAsText(data) {
    const lines = [
      `INTERVIEW GUIDE — ${data.role?.title || 'Role'}${data.role?.company ? ` (${data.role.company})` : ''}`,
      `Candidate: ${data.candidate?.name || 'Candidate'}`,
      `${data.total_questions} questions, about ${data.estimated_minutes} minutes`,
      '',
    ];

    for (const group of data.groups || []) {
      if (!group.questions?.length) continue;
      lines.push(`## ${group.title.toUpperCase()}`, group.description, '');
      group.questions.forEach((q, index) => {
        lines.push(`${index + 1}. ${q.question}`);
        lines.push(`   Why: ${q.why}`);
        if (q.follow_ups?.length) {
          lines.push(`   Follow-ups: ${q.follow_ups.join(' | ')}`);
        }
        lines.push('');
      });
    }
    return lines.join('\n');
  }

  async function copyInterview() {
    const node = $('#interviewResult');
    if (!node) return;

    // Rebuild from the rendered data rather than storing a second copy.
    const groups = Array.from(node.querySelectorAll('.question-group')).map((groupEl) => {
      const title = groupEl.querySelector('.sub-heading')?.textContent.trim() || '';
      const questions = Array.from(groupEl.querySelectorAll('.question')).map((el) => ({
        question: el.querySelector('.question-text')?.textContent.trim() || '',
        why: el.querySelector('.question-why')?.textContent.replace('Why ask:', '').trim() || '',
        follow_ups: Array.from(el.querySelectorAll('.follow-list li')).map((li) => li.textContent.trim()),
      }));
      return { title, questions };
    });

    const text = [
      'INTERVIEW GUIDE',
      `${groups.reduce((n, g) => n + g.questions.length, 0)} questions`,
      '',
      ...groups.flatMap((g) => [
        `## ${g.title.toUpperCase()}`,
        ...g.questions.flatMap((q, i) => [
          `${i + 1}. ${q.question}`,
          `   Why: ${q.why}`,
          ...(q.follow_ups.length ? [`   Follow-ups: ${q.follow_ups.join(' | ')}`] : []),
          '',
        ]),
      ]),
    ].join('\n');

    try {
      await navigator.clipboard.writeText(text);
      API.toast('Interview guide copied to the clipboard.', 'success');
    } catch {
      API.toast('Could not copy. Your browser blocked clipboard access.', 'error');
    }
  }

  async function runInterview() {
    const target = '#interviewResult';
    if (!hasJob()) {
      showError(target, 'Pick a job, or fill in the job description on the Analyze tab first.');
      return;
    }

    const button = $('#interviewBtn');
    showBusy(target, 'Generating…');

    await API.withLoading(button, 'Generate', async () => {
      try {
        renderInterview(await API.interviewQuestions(buildForm({ per_skill: '1', behavioural_limit: '5' })));
      } catch (error) {
        showError(target, error.message);
        API.toast(error.message, 'error');
      }
    });
  }

  /* ==================================================================== */
  /* 4. Job recommendations                                               */
  /* ==================================================================== */

  function renderRecommendations(data) {
    const node = $('#recommendResult');
    if (!node) return;
    node.classList.remove('insight-empty');

    if (!data.recommendations?.length) {
      node.innerHTML = `<p class="empty-inline">${esc(data.summary)}</p>`;
      return;
    }

    const rows = data.recommendations.map((item) => {
      const score = Number(item.score) || 0;
      const tone = score >= 70 ? 'var(--green)' : score >= 45 ? 'var(--amber)' : 'var(--red)';

      return `
        <div class="rec-row ${item.is_blocked ? 'rec-blocked' : ''}">
          <div class="rec-row-head">
            <span class="rank-badge ${item.rank <= 3 && !item.is_blocked ? 'top' : ''}">${item.rank}</span>
            <div class="rec-title">
              <strong>${esc(item.title)}</strong>
              ${item.company ? `<span class="muted"> — ${esc(item.company)}</span>` : ''}
              <div class="chip-row">
                ${item.seniority ? `<span class="chip">${esc(item.seniority)}</span>` : ''}
                ${item.is_remote ? '<span class="chip">Remote</span>' : ''}
                ${item.min_experience_years ? `<span class="chip">${item.min_experience_years}+ yrs</span>` : ''}
                ${item.stage ? `<span class="stage-pill stage-${esc(item.stage)}">${esc(item.stage)}</span>` : ''}
              </div>
            </div>
            <div class="rec-score" style="color:${tone}">
              ${score.toFixed(1)}
              <span class="muted">${esc(item.verdict)}</span>
            </div>
          </div>

          <div class="skill-list" style="margin:10px 0">
            ${(item.matched_skills || []).slice(0, 8).map((s) => `<span class="skill-tag skill-matched">${esc(s)}</span>`).join('')}
            ${(item.missing_skills || []).slice(0, 6).map((s) => `<span class="skill-tag skill-missing">${esc(s)}</span>`).join('')}
          </div>

          <ul class="reason-list">
            ${(item.reasons || []).map((r) => `<li>${esc(r)}</li>`).join('')}
          </ul>

          ${(item.blockers || []).length ? `
            <div class="insight negative" style="margin-top:8px">
              <span class="insight-icon">!</span>
              <span><strong>Blocked by:</strong> ${esc(item.blockers.join(' '))}</span>
            </div>` : ''}
        </div>`;
    }).join('');

    const investments = (data.investments?.investments || []).slice(0, 5).map((inv) => `
      <div class="insight action">
        <span class="insight-icon">→</span>
        <span><strong>${esc(inv.display)}</strong> — ${esc(inv.why)}</span>
      </div>`).join('');

    node.innerHTML = `
      <div class="insight-head">
        <div>
          <div class="metric-value">${data.total_recommended}</div>
          <div class="metric-label">recommended</div>
        </div>
        <div class="insight-head-body">
          <p class="score-summary">${esc(data.summary)}</p>
          <div class="chip-row">
            <span class="chip"><strong>${data.total_jobs_considered}</strong> jobs considered</span>
            <span class="chip"><strong>${data.total_blocked}</strong> blocked</span>
          </div>
        </div>
      </div>

      <div class="rec-list">${rows}</div>

      ${investments ? `
        <h4 class="sub-heading">Highest-return skills to learn</h4>
        <p class="hint">${esc(data.investments.note)}</p>
        <div class="insight-list">${investments}</div>` : ''}`;
  }

  async function runRecommendations() {
    const target = '#recommendResult';
    const button = $('#recommendBtn');
    showBusy(target, 'Ranking jobs…');

    await API.withLoading(button, 'Recommend', async () => {
      try {
        const form = new FormData();
        if (state.pendingFile) {
          form.append('resume', state.pendingFile);
        } else if (state.resumeId) {
          form.append('resume_id', String(state.resumeId));
        }
        form.append('limit', '10');
        form.append('include_blocked', 'true');
        form.append('include_investments', 'true');

        renderRecommendations(await API.recommendJobs(form));
      } catch (error) {
        showError(target, error.message);
        API.toast(error.message, 'error');
      }
    });
  }

  /* ==================================================================== */
  /* Semantic candidate search                                             */
  /* ==================================================================== */

  function renderSearchResults(data) {
    const node = $('#semanticResult');
    const meta = $('#semanticMeta');
    if (!node) return;

    if (meta) meta.textContent = data.explanation || '';

    node.classList.remove('insight-empty');

    if (!data.results?.length) {
      node.innerHTML = '<p class="empty-inline">No candidates matched. Try different wording or relax the filters.</p>';
      return;
    }

    const cards = data.results.map((hit) => `
      <div class="candidate-card">
        <div class="candidate-card-head">
          <div class="candidate-card-name" title="${esc(hit.name)}">${esc(hit.name)}</div>
          <div style="text-align:right">
            <div class="candidate-card-score" style="color:var(--accent)">${hit.relevance}</div>
            <div class="muted" style="font-size:11px">${esc(hit.relevance_label)}</div>
          </div>
        </div>
        <div class="candidate-card-meta">
          <span>${esc(hit.experience_years)} yrs</span>
          <span>·</span>
          <span>${esc(hit.education)}</span>
          ${hit.location ? `<span>· ${esc(hit.location)}</span>` : ''}
        </div>
        ${hit.summary ? `<p class="hint">${esc(hit.summary)}</p>` : ''}
        <div class="candidate-card-skills">
          ${(hit.skills || []).slice(0, 8).map((s) => `<span class="skill-tag skill-neutral">${esc(s)}</span>`).join('')}
        </div>
        ${(hit.matched_terms || []).length ? `
          <div class="chip-row" style="margin-top:8px">
            ${hit.matched_terms.map((t) =>
              `<span class="chip">${t.matched_as_skill ? '✓' : '·'} ${esc(t.display || t.term)}</span>`).join('')}
          </div>` : ''}
      </div>`).join('');

    node.innerHTML = `<div class="candidate-cards">${cards}</div>`;
  }

  async function runSemanticSearch() {
    const input = $('#semanticQuery');
    const query = (input?.value || '').trim();
    const node = $('#semanticResult');
    const button = $('#semanticBtn');

    if (!query) {
      if (node) node.innerHTML = '<p class="empty-inline">Type a description of the candidate you need.</p>';
      return;
    }

    showBusy('#semanticResult', 'Searching…');

    await API.withLoading(button, 'Search', async () => {
      try {
        const data = await API.searchCandidates({ query, limit: 10 });
        renderSearchResults(data);
        renderSuggestions(data.suggested_queries);
      } catch (error) {
        showError('#semanticResult', error.message);
        API.toast(error.message, 'error');
      }
    });
  }

  function renderSuggestions(queries) {
    const node = $('#semanticSuggestions');
    if (!node) return;

    if (!queries?.length) {
      node.innerHTML = '';
      return;
    }

    node.innerHTML =
      '<span class="muted" style="font-size:11.5px;width:100%">Try:</span>' +
      queries.map((q) =>
        `<button class="skill-tag skill-neutral suggestion-chip" data-q="${esc(q)}">${esc(q)}</button>`
      ).join('');

    node.querySelectorAll('.suggestion-chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        const input = $('#semanticQuery');
        input.value = chip.dataset.q;
        runSemanticSearch();
      });
    });
  }

  /* ==================================================================== */
  /* Selection wiring                                                      */
  /* ==================================================================== */

  async function refreshSelectors() {
    try {
      const [resumes, jobs] = await Promise.all([API.listResumes({ limit: 200 }), API.listJobs({ limit: 200 })]);

      const resumeSelect = $('#insightResumeSelect');
      if (resumeSelect) {
        const current = state.resumeId;
        resumeSelect.innerHTML = '<option value="">Use the uploaded resume below</option>' +
          resumes.map((resume) =>
            `<option value="${resume.id}">${esc(resume.name || resume.filename)}${
              resume.experience_years ? ` — ${resume.experience_years} yrs` : ''}</option>`).join('');
        resumeSelect.value = current && resumes.some((r) => r.id === Number(current)) ? String(current) : '';
        state.resumeId = resumeSelect.value ? Number(resumeSelect.value) : null;
      }

      const jobSelect = $('#insightJobSelect');
      if (jobSelect) {
        const current = state.jobId;
        jobSelect.innerHTML = '<option value="">Use the job from the Analyze tab</option>' +
          jobs.map((job) =>
            `<option value="${job.id}">${esc(job.title)}${job.company ? ` — ${esc(job.company)}` : ''}</option>`).join('');
        jobSelect.value = current && jobs.some((j) => j.id === Number(current)) ? String(current) : '';
        state.jobId = jobSelect.value ? Number(jobSelect.value) : null;
      }

      setEnabled();
    } catch (error) {
      console.warn('Could not refresh insight selectors:', error.message);
    }
  }

  function init() {
    $('#gapBtn')?.addEventListener('click', runGapAnalysis);
    $('#improveBtn')?.addEventListener('click', runImprovements);
    $('#interviewBtn')?.addEventListener('click', runInterview);
    $('#recommendBtn')?.addEventListener('click', runRecommendations);
    $('#insightRefreshBtn')?.addEventListener('click', refreshSelectors);

    $('#insightResumeSelect')?.addEventListener('change', (event) => {
      state.resumeId = event.target.value ? Number(event.target.value) : null;
      // An explicitly selected stored resume overrides any pending upload.
      if (state.resumeId) {
        state.pendingFile = null;
        const status = $('#insightUploadStatus');
        if (status) status.textContent = '';
      }
      setEnabled();
    });

    $('#insightJobSelect')?.addEventListener('change', (event) => {
      state.jobId = event.target.value ? Number(event.target.value) : null;
    });

    $('#insightUpload')?.addEventListener('change', (event) => {
      const file = event.target.files?.[0];
      const status = $('#insightUploadStatus');
      if (!file) {
        state.pendingFile = null;
        if (status) status.textContent = '';
        setEnabled();
        return;
      }
      state.pendingFile = file;
      // A fresh upload supersedes any stored resume selection.
      state.resumeId = null;
      const select = $('#insightResumeSelect');
      if (select) select.value = '';

      if (status) {
        status.textContent = `${file.name} ready (${API.fileSize(file.size)}).`;
      }
      setEnabled();
    });

    $('#runAllInsightsBtn')?.addEventListener('click', runAllInsights);
    $('#semanticBtn')?.addEventListener('click', runSemanticSearch);
    $('#semanticQuery')?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') runSemanticSearch();
    });

    setEnabled();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.Insights = { init, refreshSelectors, runSemanticSearch, getState: () => ({ ...state }) };
})();