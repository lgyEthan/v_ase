/* Filter the feature tables while typing. Without JavaScript every row stays. */
document.addEventListener('DOMContentLoaded', () => {
  const filter = document.querySelector('.feature-filter');
  if (!filter) return;
  const input = filter.querySelector('input');
  const empty = filter.querySelector('p');
  const rows = [...document.querySelectorAll('table.feature-table tbody tr')];
  const groups = new Set(rows.map(row => row.closest('section')));
  const plain = text => text.toLowerCase().replace(/[\s\-–₂]+/g, ' ').trim();
  const words = rows.map(row => plain(row.textContent));
  function update() {
    const terms = plain(input.value).split(' ');
    rows.forEach((row, i) => { row.hidden = !terms.every(term => words[i].includes(term)); });
    groups.forEach(group => { group.hidden = ![...group.querySelectorAll('tbody tr')].some(row => !row.hidden); });
    empty.hidden = rows.some(row => !row.hidden);
  }
  input.addEventListener('input', update);
  input.value = new URLSearchParams(location.search).get('q') || '';
  if (input.value) update();
});
