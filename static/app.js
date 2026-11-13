const marketFilters = {
  PTS: ['min_fga'], REB: [], AST: [], '3PM': ['min_3pa'],
  PR: ['min_fga'], PA: ['min_fga'], RA: [], PRA: []
};
const market = document.getElementById('market');
function updateFilters() {
  if (!market) return;
  document.querySelectorAll('[data-filter]').forEach(field => {
    const active = marketFilters[market.value].includes(field.dataset.filter);
    field.hidden = !active;
    field.querySelector('input').disabled = !active;
  });
}
market?.addEventListener('change', updateFilters);
updateFilters();

const pickForm = document.getElementById('pick-form');
if (pickForm) {
  const line = document.getElementById('line');
  const status = document.getElementById('average-status');
  let requestId = 0;
  let lineRevision = 0;
  let controller;
  line.addEventListener('input', () => { lineRevision += 1; });

  async function loadAverage(clearLine = false) {
    controller?.abort();
    controller = new AbortController();
    const currentRequest = ++requestId;
    const revision = lineRevision;
    if (clearLine) line.value = '';
    status.textContent = 'Loading player average… You can also enter a line manually.';
    try {
      const response = await fetch(pickForm.dataset.averageUrl, {
        method: 'POST', body: new FormData(pickForm), signal: controller.signal
      });
      if (currentRequest !== requestId) return;
      if (!response.headers.get('content-type')?.includes('application/json')) {
        throw new Error('Refresh this page and try again, or enter a line manually.');
      }
      const data = await response.json();
      if (currentRequest !== requestId) return;
      if (!response.ok) throw new Error(data.error || 'Average unavailable. Enter a line manually.');
      // A slow lookup must not replace a number the user typed while waiting.
      if (lineRevision === revision) line.value = data.suggested_line;
      status.textContent = `Average: ${data.average}. Suggested line: ${data.suggested_line} across ${data.sample_size} games (before filters). ${data.warnings.join(' ')}`;
    } catch (error) {
      if (error.name !== 'AbortError' && currentRequest === requestId) {
        status.textContent = error.message || 'Average unavailable. Enter a line manually.';
      }
    }
  }
  ['player', 'market', 'seasons'].forEach(id => {
    document.getElementById(id)?.addEventListener('change', () => loadAverage(true));
  });
  document.getElementById('use-average').addEventListener('click', () => loadAverage());
  // Preserve saved lines when editing and values returned after validation errors.
  if (!line.value) loadAverage();
}

document.querySelectorAll('form[data-busy]').forEach(form => {
  form.addEventListener('submit', () => {
    document.getElementById('busy-text').textContent = form.dataset.busy;
    document.getElementById('busy').hidden = false;
    form.querySelector('button[type="submit"]').disabled = true;
  });
});
window.addEventListener('pageshow', () => {
  document.getElementById('busy').hidden = true;
  document.querySelectorAll('form[data-busy] button').forEach(button => button.disabled = false);
});
