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
