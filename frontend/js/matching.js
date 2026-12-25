/**
 * matching.js - drives the Analyze flow and renders the explainable result.
 *
 * Contains both the request orchestration (single match + batch ranking) and
 * the pure rendering functions, so result rendering could be reused for a
 * stored match with no network call.
 */

const Matching = (() => {

  /* ==================================================================== */
  /* Helpers                                                               */
  /* ==================================================================== */

  /** Score -> one of three CSS classes. */
  const scoreClass = (score) => UI.scoreClass(score);

  /** Verdict label -> CSS class. */
  function verdictClass(verdict) {
    const key = (verdict || '').toLowerCase();
    if (key.includes('excellent')) return 'verdict-excellent';
    if (key.includes('strong')) return 'verdict-strong';
    if (key.includes('good')) return 'verdict-good';
    if (key.includes('partial')) return 'verdict-partial';
    return 'verdict-weak';
  }

  function setText(id, value) {
    const node = document.getElementById(id);
    if (node) node.textContent = value ?? '';
  }

  /** Escape text before inserting into innerHTML. */
  const esc = (value) => UI.esc(value);

  const RING_CIRCUMFERENCE = 2 * Math.PI * 52;

  /**
   * Run an animation, but guarantee the final state regardless.
   *
   * `requestAnimationFrame` is paused while the tab is backgrounded and under
   * `prefers-reduced-motion`, so an rAF-only animation can strand the score at
   * 0 with no way to recover. Every animation therefore also schedules a
   * timeout that applies the end state directly.
   */
  function animate(durationMs, onFrame, onSettled) {
    let settled = false;

    const settle = () => {
      if (settled) return;
      settled = true;
      onSettled();
    };

    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      settle();
      return;
    }

    const start = performance.now();
    const step = (now) => {
      if (settled) return;
      const progress = Math.min((now - start) / durationMs, 1);
      // easeOutCubic
      onFrame(1 - Math.pow(1 - progress, 3));
      if (progress < 1) requestAnimationFrame(step);
      else settle();
    };
    requestAnimationFrame(step);

    // Safety net: applies the final state even if rAF never fires.
    setTimeout(settle, durationMs + 250);
  }

  /* ==================================================================== */
  /* Rendering: single match result                                         */
  /* ==================================================================== */

  /** Animate the score counter and ring, always ending on the true value. */
  function animateScore(score) {
    const ring = document.getElementById('scoreRing');
    const valueEl = document.getElementById('scoreValue');
    const clamped = Math.max(0, Math.min(score, 100));

    if (ring) {
      const offset = RING_CIRCUMFERENCE * (1 - clamped / 100);
      ring.style.strokeDasharray = String(RING_CIRCUMFERENCE);
      ring.style.strokeDashoffset = String(RING_CIRCUMFERENCE);
      ring.style.stroke = UI.scoreColor(clamped);
      // Force a reflow so the CSS transition actually runs.
      void ring.getBoundingClientRect();
      ring.style.strokeDashoffset = String(offset);
    }

    animate(
      900,
      (eased) => {
        if (valueEl) valueEl.textContent = (clamped * eased).toFixed(1);
      },
      () => {
        if (valueEl) valueEl.textContent = clamped.toFixed(1);
        if (ring) ring.style.strokeDashoffset = String(RING_CIRCUMFERENCE * (1 - clamped / 100));
      }
    );
  }

  function renderScore(result) {
    const score = Number(result.score) || 0;

    animateScore(score);
    setText('scoreVerdict', result.verdict || '');
    const verdictBadge = document.getElementById('scoreVerdict');
    if (verdictBadge) {
      verdictBadge.className = `verdict-badge ${verdictClass(result.verdict)}`;
    }

    const candidate = result.candidate || {};
    const override = document.getElementById('candidateName')?.value.trim();
    setText('candidateNameOut', override || candidate.name || 'Unknown candidate');
    setText('scoreSummary', result.summary || '');

    // --- Candidate fact chips ---
    const facts = [];
    if (candidate.email) facts.push(['Email', candidate.email]);
    if (candidate.phone) facts.push(['Phone', candidate.phone]);
    if (candidate.location) facts.push(['Location', candidate.location]);
    if (candidate.experience_years !== undefined) {
      facts.push(['Experience', `${candidate.experience_years} yrs`]);
    }
    if (candidate.education) facts.push(['Education', candidate.education]);
    const skillsCount = (candidate.skills || []).length;
    if (skillsCount) facts.push(['Skills detected', String(skillsCount)]);
    if (Array.isArray(candidate.sections_found) && candidate.sections_found.length) {
      facts.push(['Sections parsed', candidate.sections_found.join(', ')]);
    }
    if (candidate.parser_backend) {
      facts.push(['Parser', candidate.parser_backend]);
    }

    const chips = document.getElementById('candidateFacts');
    if (chips) {
      chips.innerHTML = facts
        .map(([label, value]) =>
          `<span class="chip"><strong>${esc(value)}</strong> ${esc(label)}</span>`)
        .join('');
    }
  }

  function renderComponents(components) {
    const container = document.getElementById('componentBars');
    if (!container) return;

    if (!components || !components.length) {
      container.innerHTML = '<p class="empty-inline">No score components available.</p>';
      return;
    }

    container.innerHTML = components.map((component) => {
      const percentage = Math.round((Number(component.score) || 0) * 100);
      const tone = scoreClass(percentage);
      const color = tone === 'good' ? 'green' : tone === 'mid' ? 'amber' : 'red';
      return `
        <div class="component-bar">
          <div class="component-bar-head">
            <span class="component-bar-name">
              ${esc(component.label)}
              <span class="component-bar-weight">weight ${Math.round(component.weight * 100)}%</span>
            </span>
            <span class="component-bar-score" style="color:var(--${color})">${percentage}%</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill ${tone}" data-width="${percentage}"></div>
          </div>
          <p class="component-bar-explain">${esc(component.explanation)}</p>
        </div>`;
    }).join('');

    // Animate widths after the DOM is painted.
    animate(
      800,
      (eased) => {
        container.querySelectorAll('.progress-fill').forEach((fill) => {
          fill.style.width = `${(Number(fill.dataset.width) || 0) * eased}%`;
        });
      },
      () => {
        container.querySelectorAll('.progress-fill').forEach((fill) => {
          fill.style.width = `${fill.dataset.width}%`;
        });
      }
    );
  }

  function renderSkillTags(targetId, items, className, emptyText) {
    const container = document.getElementById(targetId);
    if (!container) return;

    if (!items || !items.length) {
      container.innerHTML = `<p class="empty-inline">${esc(emptyText)}</p>`;
      return;
    }

    container.innerHTML = items
      .map((item) => `<button type="button" class="skill-tag clickable ${className}" data-skill-jump="${esc(item)}" title="Jump to ${esc(item)} evidence">${esc(item)}</button>`)
      .join('');

    container.querySelectorAll('[data-skill-jump]').forEach((btn) => {
      btn.addEventListener('click', () => jumpToRequirement(btn.dataset.skillJump));
    });
  }

  function applyReqFilter(status) {
    document.querySelectorAll('#reqFilterBar .req-filter-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.reqFilter === status);
    });
    document.querySelectorAll('#requirementTable tbody tr[data-status]').forEach((row) => {
      const show = status === 'all' || row.dataset.status === status;
      row.classList.toggle('hidden', !show);
    });
  }

  function jumpToRequirement(skillLabel) {
    const needle = String(skillLabel || '').split('(')[0].trim().toLowerCase();
    applyReqFilter('all');
    const rows = Array.from(document.querySelectorAll('#requirementTable tbody tr[data-skill-name]'));
    const match = rows.find((r) => r.dataset.skillName === needle)
      || rows.find((r) => r.dataset.skillName.includes(needle));
    if (!match) return;
    match.scrollIntoView({ behavior: 'smooth', block: 'center' });
    match.classList.remove('req-row-highlight');
    void match.offsetWidth;
    match.classList.add('req-row-highlight');
  }

  function renderSkillGroups(result) {
    renderSkillTags('matchedSkills', result.matched_skills, 'skill-matched', 'None of the required skills were found.');
    renderSkillTags('relatedSkills', result.related_skills, 'skill-related', 'No transferable-skill matches detected.');
    renderSkillTags('missingSkills', result.missing_skills, 'skill-missing', 'No required skills are missing. Full match.');

    setText('matchedCount', (result.matched_skills || []).length);
    setText('relatedCount', (result.related_skills || []).length);
    setText('missingCount', (result.missing_skills || []).length);

    // --- Preferred skills, in their own block -----------------------------
    const matched = result.preferred_matched || [];
    const missing = result.preferred_missing || [];
    const total = matched.length + missing.length;
    const card = document.getElementById('preferredCard');
    const container = document.getElementById('preferredSkills');

    if (!total) {
      if (card) card.hidden = true;
      return;
    }
    if (card) card.hidden = false;

    setText('preferredCount', `${matched.length}/${total}`);

    if (container) {
      container.innerHTML = [...matched, ...missing]
        .map((skill) => {
          const has = matched.includes(skill);
          const mark = has ? '✓' : '○';
          return `<span class="skill-tag ${has ? 'skill-matched' : 'skill-neutral'}" title="${has ? 'Present' : 'Not found'}">${mark} ${esc(skill)}</span>`;
        })
        .join('');
    }
  }

  function renderInsights(result) {
    const strengthList = document.getElementById('strengthList');
    const gapList = document.getElementById('gapList');
    const recommendationList = document.getElementById('recommendationList');

    if (strengthList) {
      const strengths = result.strengths || [];
      strengthList.innerHTML = strengths.length
        ? strengths.map((text) =>
            `<div class="insight positive"><span class="insight-icon">✓</span><span>${esc(text)}</span></div>`).join('')
        : '<p class="empty-inline">No components scored particularly high.</p>';
    }

    if (gapList) {
      const gaps = result.gaps || [];
      gapList.innerHTML = gaps.length
        ? gaps.map((text) =>
            `<div class="insight negative"><span class="insight-icon">!</span><span>${esc(text)}</span></div>`).join('')
        : '<p class="empty-inline">No significant gaps detected.</p>';
    }

    if (recommendationList) {
      const recommendations = result.recommendations || [];
      recommendationList.innerHTML = recommendations.length
        ? recommendations.map((text) =>
            `<div class="insight action"><span class="insight-icon">→</span><span>${esc(text)}</span></div>`).join('')
        : '<p class="empty-inline">No specific recommendations.</p>';
    }
  }

  function renderSemanticEvidence(result) {
    const container = document.getElementById('semanticMatches');
    const hint = document.getElementById('semanticHint');
    const pairs = result.semantic_matches || [];

    if (hint) {
      const component = (result.components || []).find((c) => c.name === 'semantic');
      const backend = component?.details?.backend || 'unknown';
      hint.textContent = component
        ? `Backend: ${backend}. Measures overall contextual similarity between resume and job text (distinct from exact skill matching).`
        : '';
    }

    if (!container) return;

    if (!pairs.length) {
      container.innerHTML =
        '<p class="empty-inline">No sentence pairs exceeded the similarity threshold.</p>';
      return;
    }

    container.innerHTML = pairs.map((pair) => `
      <div class="evidence">
        <span class="evidence-score">${Number(pair.score).toFixed(2)} similarity</span>
        <div class="evidence-row">
          <span class="evidence-row-label">Resume</span><br>${esc(pair.resume_sentence)}
        </div>
        <div class="evidence-row">
          <span class="evidence-row-label">Job</span><br>${esc(pair.job_sentence)}
        </div>
      </div>`).join('');
  }

  function renderRequirements(result) {
    const table = document.getElementById('requirementTable');
    const body = table?.querySelector('tbody');
    if (!body) return;

    const requirements = result.requirements || [];
    if (!requirements.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-state">No requirements were parsed from this job.</td></tr>';
      return;
    }

    const statusLabels = { exact: 'Matched', related: 'Related', missing: 'Missing' };

    body.innerHTML = requirements.map((requirement) => `
      <tr data-status="${esc(requirement.matched_via)}" data-skill-name="${esc(String(requirement.display || '').toLowerCase())}">
        <td><strong>${esc(requirement.display)}</strong></td>
        <td>${esc(requirement.category)}</td>
        <td>${esc(requirement.requirement_type)}</td>
        <td>
          <span class="status-pill status-${esc(requirement.matched_via)}">
            ${esc(statusLabels[requirement.matched_via] || requirement.matched_via)}
            ${requirement.related_skill ? `(${esc(requirement.related_skill)})` : ''}
          </span>
        </td>
        <td class="evidence-cell">${esc(requirement.evidence || '—')}</td>
      </tr>`).join('');
    applyReqFilter('all');
  }

  /** Render a complete match result into the results panel. */
  function render(result) {
    const panel = document.getElementById('results');
    if (!panel) return;

    renderScore(result);
    renderComponents(result.components);
    renderSkillGroups(result);
    renderInsights(result);
    renderSemanticEvidence(result);
    renderRequirements(result);

    panel.classList.remove('hidden');
    panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  /* ==================================================================== */
  /* Flow: analyze a single resume                                         */
  /* ==================================================================== */

  async function analyze() {
    const file = window.ResumeUpload?.getFile();
    const button = document.getElementById('analyzeBtn');
    if (!file || !button) return;

    const formData = new FormData();
    formData.append('resume', file);
    window.JobForm.appendTo(formData);
    formData.append('persist', document.getElementById('persistCheck')?.checked ? 'true' : 'false');

    await API.withLoading(button, 'Analyzing', async () => {
      try {
        const result = await API.match(formData);
        render(result);

        API.toast(
          result.saved
            ? `Analyzed and saved (resume #${result.resume_id}, job #${result.job_id}).`
            : 'Analysis complete.',
          'success'
        );

        // Refresh the job dropdown so the new job is selectable.
        window.Dashboard?.loadJobs();
      } catch (error) {
        console.error('Analysis failed:', error);
        API.toast(error.message, 'error', 8000);
      }
    });
  }

  /* ==================================================================== */
  /* Flow: batch ranking                                                   */
  /* ==================================================================== */

  function renderBatch(payload) {
    const ranked = payload.ranked || [];
    if (!ranked.length) {
      API.toast('No readable resumes were found in that upload.', 'error');
      return;
    }

    const modalTitle = `Ranked candidates — ${payload.job?.title || 'Job'}`;

    const distribution = payload.score_distribution || {};
    const distHtml = Object.entries(distribution).map(([range, count]) => {
      const max = Math.max(...Object.values(distribution), 1);
      const height = Math.round((count / max) * 100);
      return `
        <div class="hist-bar-wrap">
          <span class="hist-value">${count}</span>
          <div class="hist-bar" style="height:${Math.max(height, 2)}%"></div>
          <span class="hist-label">${esc(range)}</span>
        </div>`;
    }).join('');

    const rows = ranked.map((entry) => {
      const candidate = entry.candidate || {};
      const score = Number(entry.score) || 0;
      return `
        <tr>
          <td><span class="rank-badge ${entry.rank <= 3 ? 'top' : ''}">${entry.rank}</span></td>
          <td><strong>${esc(candidate.name)}</strong></td>
          <td class="score-cell">
            <span class="mini-bar"><span class="mini-bar-fill ${scoreClass(score)}" style="width:${score}%"></span></span>
            ${score.toFixed(1)}
          </td>
          <td>
            <div class="candidate-card-skills" style="max-height:none">
              ${(candidate.skills || []).slice(0, 6).map((skill) =>
                `<span class="skill-tag skill-neutral">${esc(skill)}</span>`).join('')}
              ${(candidate.skills || []).length > 6 ? `<span class="skill-tag skill-neutral">+${candidate.skills.length - 6}</span>` : ''}
            </div>
          </td>
          <td>${esc(candidate.experience_years)} yrs</td>
          <td>${esc(candidate.education)}</td>
        </tr>`;
    }).join('');

    const errors = payload.errors || [];
    const errorHtml = errors.length
      ? `<div class="batch-errors" role="alert">
           <strong>${errors.length} file${errors.length === 1 ? '' : 's'} could not be parsed:</strong>
           <ul>${errors.map((e) => `<li>${esc(e.filename || 'File')}: ${esc(e.error || 'Unknown error')}</li>`).join('')}</ul>
         </div>`
      : '';

    UI.openModal(modalTitle, `
      <div>
        <p class="card-subtitle">
          ${ranked.length} candidate${ranked.length === 1 ? '' : 's'} scored against
          <strong>${esc(payload.job?.title || 'the job')}</strong>.
          Scores are saved — open the Candidate Dashboard to filter and track them.
        </p>
      </div>
      ${errorHtml}
      <div class="histogram">${distHtml}</div>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>Rank</th><th>Candidate</th><th>Score</th><th>Skills</th><th>Exp.</th><th>Education</th></tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`);

    API.toast(`Ranked ${ranked.length} candidate${ranked.length === 1 ? '' : 's'}.`, 'success');
  }

  async function runBatch() {
    const input = document.getElementById('batchInput');
    const button = document.getElementById('batchBtn');
    const files = input?.files;
    if (!files || !files.length || !button) return;

    const jobSelect = document.getElementById('batchJobSelect');
    const jobId = jobSelect?.value;

    if (!jobId && !window.JobForm.isFilled()) {
      API.toast('Select a saved job, or fill in the job description above.', 'error');
      return;
    }

    const formData = new FormData();
    for (const file of files) formData.append('resumes', file);

    if (jobId) {
      formData.append('job_id', jobId);
    } else {
      window.JobForm.appendTo(formData);
    }
    formData.append('persist', document.getElementById('persistCheck')?.checked ? 'true' : 'false');

    const statusEl = document.getElementById('batchStatus');
    if (statusEl) {
      statusEl.textContent = `Scoring ${files.length} resume${files.length === 1 ? '' : 's'} locally…`;
    }

    await API.withLoading(button, 'Ranking', async () => {
      try {
        const payload = await API.matchBatch(formData);
        renderBatch(payload);
        window.Dashboard?.loadJobs();
        window.Analytics?.load();
        if (statusEl) {
          statusEl.textContent = `Completed: ${(payload.ranked || []).length} scored.`;
        }
      } catch (error) {
        console.error('Batch ranking failed:', error);
        API.toast(error.message, 'error', 8000);
        if (statusEl) statusEl.textContent = '';
      }
    });
  }

  /* ==================================================================== */
  /* Init                                                                   */
  /* ==================================================================== */

  /* ==================================================================== */
  /* Demo data                                                             */
  /* ==================================================================== */

  /**
   * Fill the form with the bundled sample resume and job description.
   * Saves users from hunting for files on disk when first trying the app.
   */
  async function loadSample() {
    const button = document.getElementById('loadSampleBtn');
    if (!button) return;

    await API.withLoading(button, 'Loading sample', async () => {
      try {
        const index = await fetch('/samples').then((response) => response.json());
        const resumeName = index.resumes?.[0];
        const jobName = index.jobs?.[0];
        if (!resumeName || !jobName) throw new Error('No samples are bundled.');

        // --- Resume: set the real file through the upload module ---------
        const resumeBlob = await fetch(`/samples/${encodeURIComponent(resumeName)}`).then(
          (response) => {
            if (!response.ok) throw new Error(`Could not load ${resumeName}`);
            return response.blob();
          }
        );
        const file = new File([resumeBlob], resumeName, { type: resumeBlob.type });

        const input = document.getElementById('resumeInput');
        const transfer = new DataTransfer();
        transfer.items.add(file);
        input.files = transfer.files;
        input.dispatchEvent(new Event('change', { bubbles: true }));

        // --- Job: populate the description --------------------------------
        const jobText = await fetch(`/samples/${encodeURIComponent(jobName)}`).then((r) => r.text());
        const description = document.getElementById('jobDescription');
        description.value = jobText;
        document.getElementById('jobTitle').value = 'Senior Backend Engineer';

        // Dispatch input so the existing JobForm listeners re-gate the button.
        // Calling JobForm.init() again would stack duplicate listeners.
        description.dispatchEvent(new Event('input', { bubbles: true }));
        document.getElementById('jobTitle').dispatchEvent(new Event('input', { bubbles: true }));
        window.ResumeUpload.refresh();

        API.toast('Sample loaded. Click "Analyze Resume" to score it.', 'success');
      } catch (error) {
        API.toast(error.message, 'error');
      }
    });
  }

  /* ==================================================================== */
  /* Init                                                                   */
  /* ==================================================================== */

  function setAnalyzeMode(mode) {
    const isBatch = mode === 'batch';
    document.getElementById('singleModePane')?.classList.toggle('hidden', isBatch);
    document.getElementById('batchModePane')?.classList.toggle('hidden', !isBatch);
    document.getElementById('modeSingleBtn')?.classList.toggle('active', !isBatch);
    document.getElementById('modeBatchBtn')?.classList.toggle('active', isBatch);
  }

  function init() {
    document.getElementById('modeSingleBtn')?.addEventListener('click', () => setAnalyzeMode('single'));
    document.getElementById('modeBatchBtn')?.addEventListener('click', () => setAnalyzeMode('batch'));
    document.querySelectorAll('#reqFilterBar .req-filter-btn').forEach((btn) => {
      btn.addEventListener('click', () => applyReqFilter(btn.dataset.reqFilter));
    });
    document.getElementById('analyzeBtn')?.addEventListener('click', analyze);
    document.getElementById('batchBtn')?.addEventListener('click', runBatch);
    document.getElementById('loadSampleBtn')?.addEventListener('click', loadSample);

    const batchInput = document.getElementById('batchInput');
    const batchBtn = document.getElementById('batchBtn');

    batchInput?.addEventListener('change', () => {
      const count = batchInput.files?.length || 0;
      const label = document.getElementById('batchFileCount');
      if (label) {
        label.textContent = count
          ? `${count} file${count === 1 ? '' : 's'} selected`
          : 'No files selected';
      }
      if (batchBtn) {
        batchBtn.disabled = count === 0;
        batchBtn.title = count === 0 ? 'Select at least one resume' : 'Rank these candidates';
      }
    });
  }

  return { init, render, renderScore, analyze, runBatch, loadSample, scoreClass, verdictClass };
})();

window.Matching = Matching;