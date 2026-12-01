/**
 * resumeUpload.js - drag & drop file selection for the resume upload card.
 *
 * Owns the selected File object and exposes it to the rest of the app via
 * `ResumeUpload.getFile()`. Validation (extension + size) happens here so the
 * analyze button can be gated without a server round-trip.
 */

const ResumeUpload = (() => {
  const MAX_BYTES = 10 * 1024 * 1024;
  const ALLOWED = ['.pdf', '.docx', '.txt'];

  const state = { file: null };

  const dropzone = () => document.getElementById('dropzone');
  const input = () => document.getElementById('resumeInput');
  const info = () => document.getElementById('fileInfo');
  const nameEl = () => document.getElementById('fileName');
  const metaEl = () => document.getElementById('fileMeta');
  const clearBtn = () => document.getElementById('clearFile');
  const analyzeBtn = () => document.getElementById('analyzeBtn');
  const jobForm = () => window.JobForm || null;

  /* ------------------------------------------------------------ validation */

  function validate(file) {
    if (!file) return 'No file selected.';

    const dot = file.name.lastIndexOf('.');
    const extension = dot >= 0 ? file.name.slice(dot).toLowerCase() : '';

    if (!ALLOWED.includes(extension)) {
      return `Unsupported file type "${extension || 'unknown'}". Allowed: ${ALLOWED.join(', ')}.`;
    }
    if (file.size === 0) return 'That file is empty.';
    if (file.size > MAX_BYTES) {
      return `That file is ${API.fileSize(file.size)}. The limit is 10 MB.`;
    }
    return null;
  }

  /* --------------------------------------------------------------- display */

  function showError(message) {
    const panel = info();
    panel.classList.remove('hidden', 'error');
    panel.classList.add('error');
    nameEl().textContent = message;
    metaEl().textContent = 'Please choose a different file.';
    dropzone().classList.add('has-error');
  }

  function showFile(file) {
    const panel = info();
    panel.classList.remove('hidden', 'error');
    dropzone().classList.remove('has-error');

    nameEl().textContent = file.name;
    metaEl().textContent = `${API.fileSize(file.size)} · ${
      file.name.slice(file.name.lastIndexOf('.') + 1).toUpperCase()
    } · ready to analyze`;
  }

  function clear() {
    state.file = null;
    input().value = '';
    info().classList.add('hidden');
    dropzone().classList.remove('has-error');
    updateAnalyzeButton();
  }

  /* ---------------------------------------------------------------- gating */

  function updateAnalyzeButton() {
    const button = analyzeBtn();
    if (!button) return;

    const form = jobForm();
    const hasJob = form ? form.isFilled() : false;
    const ready = Boolean(state.file) && hasJob;

    button.disabled = !ready;
    button.title = !state.file
      ? 'Select a resume file first'
      : !hasJob
        ? 'Add a job description, title or required skills'
        : 'Analyze this resume';
  }

  /* ----------------------------------------------------------------- init */

  function setFile(file) {
    const error = validate(file);
    if (error) {
      state.file = null;
      showError(error);
      API.toast(error, 'error');
    } else {
      state.file = file;
      showFile(file);
    }
    updateAnalyzeButton();
  }

  function init() {
    const zone = dropzone();
    const fileInput = input();
    if (!zone || !fileInput) return;

    // --- Click / keyboard activation ------------------------------------
    zone.addEventListener('click', () => fileInput.click());
    zone.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        fileInput.click();
      }
    });

    fileInput.addEventListener('change', () => {
      if (fileInput.files && fileInput.files.length) setFile(fileInput.files[0]);
    });

    // --- Drag & drop -----------------------------------------------------
    // preventDefault on dragover is required for the drop event to fire.
    ['dragenter', 'dragover'].forEach((type) => {
      zone.addEventListener(type, (event) => {
        event.preventDefault();
        event.stopPropagation();
        zone.classList.add('dragover');
      });
    });

    ['dragleave', 'drop'].forEach((type) => {
      zone.addEventListener(type, (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (type === 'dragleave' && zone.contains(event.relatedTarget)) return;
        zone.classList.remove('dragover');
      });
    });

    zone.addEventListener('drop', (event) => {
      const files = event.dataTransfer && event.dataTransfer.files;
      if (files && files.length) setFile(files[0]);
    });

    // Stop the browser from navigating away when a file misses the zone.
    window.addEventListener('dragover', (e) => e.preventDefault());
    window.addEventListener('drop', (e) => e.preventDefault());

    clearBtn().addEventListener('click', (event) => {
      event.stopPropagation();
      clear();
    });
  }

  return {
    init,
    getFile: () => state.file,
    clear,
    refresh: updateAnalyzeButton,
  };
})();

window.ResumeUpload = ResumeUpload;