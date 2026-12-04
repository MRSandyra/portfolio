document.addEventListener('DOMContentLoaded', () => {
  const coverageButton = document.querySelector('[data-coverage-toggle]');
  const coveragePanel = document.getElementById('coverage');
  if (coverageButton && coveragePanel) {
    coverageButton.addEventListener('click', () => {
      const expanded = coverageButton.getAttribute('aria-expanded') === 'true';
      coverageButton.setAttribute('aria-expanded', String(!expanded));
      coverageButton.textContent = expanded ? 'Explore detection coverage' : 'Hide detection coverage';
      coveragePanel.hidden = expanded;
      if (!expanded) {
        const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        coveragePanel.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
      }
    });
  }

  const fileInput = document.getElementById('logfile');
  const fileName = document.querySelector('[data-file-name]');
  if (fileInput && fileName) {
    fileInput.addEventListener('change', () => {
      fileName.textContent = fileInput.files?.[0]?.name || 'No file selected';
    });
  }

  document.querySelectorAll('form[data-loading-form]').forEach((form) => {
    form.addEventListener('submit', () => {
      const submit = form.querySelector('button[type="submit"]');
      if (!submit) return;
      submit.disabled = true;
      submit.textContent = submit.dataset.loadingText || 'Working…';
    });
  });
});
