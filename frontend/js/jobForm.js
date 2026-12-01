/**
 * jobForm.js - reads the job description card and builds the multipart payload.
 *
 * Also keeps the analyze button enabled whenever the form gains enough
 * information to produce a meaningful score.
 */

const JobForm = (() => {

  const ids = {
    title: 'jobTitle',
    company: 'jobCompany',
    description: 'jobDescription',
    requiredSkills: 'requiredSkills',
    preferredSkills: 'preferredSkills',
    minExperience: 'minExperience',
    education: 'requiredEducation',
  };

  const el = (key) => document.getElementById(ids[key]);

  /** Split a comma/newline separated input into a trimmed array. */
  function splitList(value) {
    if (!value) return [];
    return String(value)
      .split(/[,\n]/)
      .map((item) => item.trim())
      .filter(Boolean);
  }

  function values() {
    const minExperience = el('minExperience').value.trim();
    return {
      job_title: el('title').value.trim(),
      job_company: el('company').value.trim(),
      job_description: el('description').value.trim(),
      required_skills: splitList(el('requiredSkills').value),
      preferred_skills: splitList(el('preferredSkills').value),
      min_experience: minExperience === '' ? '' : Number(minExperience),
      required_education: el('education').value,
    };
  }

  /** Enough information to score against? */
  function isFilled() {
    const data = values();
    return Boolean(
      data.job_description ||
      data.job_title ||
      data.required_skills.length
    );
  }

  /** Append every job field to a FormData instance. */
  function appendTo(formData) {
    const data = values();
    formData.append('job_title', data.job_title);
    formData.append('job_company', data.job_company);
    formData.append('job_description', data.job_description);
    formData.append('required_skills', data.required_skills.join(', '));
    formData.append('preferred_skills', data.preferred_skills.join(', '));
    formData.append('required_education', data.required_education);
    if (data.min_experience !== '') {
      formData.append('min_experience', String(data.min_experience));
    }
    return formData;
  }

  function clear() {
    Object.values(ids).forEach((id) => {
      const node = document.getElementById(id);
      if (node) node.value = '';
    });
    window.ResumeUpload?.refresh();
  }

  function init() {
    // Re-gate the analyze button whenever the form changes.
    Object.values(ids).forEach((id) => {
      const node = document.getElementById(id);
      if (!node) return;
      node.addEventListener('input', () => window.ResumeUpload?.refresh());
      node.addEventListener('change', () => window.ResumeUpload?.refresh());
    });
  }

  return { init, values, isFilled, appendTo, clear, splitList };
})();

window.JobForm = JobForm;