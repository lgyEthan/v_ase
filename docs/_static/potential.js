/* Samples are embedded by Sphinx from the downloadable LOCPOT CSV. */
document.addEventListener('DOMContentLoaded', () => {
  const chart = document.querySelector('.vase-profile');
  if (!chart) return;
  const ko = chart.lang === 'ko';
  const data = JSON.parse(chart.dataset.samples);
  const end = data.length - 1;
  const x = z => 50 + 730 * z / data[end][0];
  const y = v => 20 + 9 * (6 - v);
  const ticks = [-20, -15, -10, -5, 0, 5];
  chart.innerHTML = `<div><strong>${ko ? '평면 평균 전위' : 'Planar average'}</strong><output></output></div>
    <svg viewBox="0 0 800 300" role="img" aria-label="Cu(111) LOCPOT">
      <text x="16" y="18">eV</text>
      ${ticks.map(t => `<path stroke="#d3dfe5" d="M50 ${y(t)}h730"/><text x="38" y="${y(t)+5}" text-anchor="end">${t}</text>`).join('')}
      ${[0,5,10,15,20,25,30].map(z => `<text x="${x(z)}" y="275" text-anchor="middle">${z}</text>`).join('')}
      <text x="415" y="296" text-anchor="middle">z (Å)</text>
      <path d="M${data.map(([z,v]) => x(z)+','+y(v)).join('L')}" stroke="#08796f" stroke-width="3" fill="none"/>
      <line y1="18" y2="254" stroke="#29333b" stroke-dasharray="4 3" stroke-width="1.5"/>
      <circle fill="#b25b27" stroke="white" stroke-width="2" r="7"/>
    </svg>
    <label>${ko ? '슬라이더로 높이를 바꿔 보세요.' : 'Move the slider to probe a height.'}
      <input type="range" min="0" max="${end}" value="439"></label>`;
  const slider = chart.querySelector('input');
  const dot = chart.querySelector('circle');
  const line = chart.querySelector('line');
  const svg = chart.querySelector('svg');
  function probe() {
    const [z,v] = data[slider.valueAsNumber];
    for (const key of ['x1','x2']) line.setAttribute(key, x(z));
    dot.setAttribute('cx', x(z));
    dot.setAttribute('cy', y(v));
    const reading = z.toFixed(3)+' Å · '+v.toFixed(5)+' eV';
    chart.querySelector('output').textContent = reading;
    slider.setAttribute('aria-valuetext', reading);
  }
  function move(e) {
    const box = svg.getBoundingClientRect();
    slider.value = Math.round(end * ((e.clientX - box.left) * 800 / box.width - 50) / 730);
    probe();
  }
  svg.onpointermove = e => { if (e.pointerType === 'mouse') move(e); };
  svg.onclick = move;
  slider.oninput = probe;
  probe();

  const practice = document.querySelector('.vase-practice');
  practice.innerHTML = `<label>${ko ? '진공 구간' : 'Vacuum interval'}
      <select><option value="4.526339">${ko ? '위' : 'Upper'} · 4.526339 eV</option>
      <option value="4.526314">${ko ? '아래' : 'Lower'} · 4.526314 eV</option></select></label>
    <label>${ko ? '연습용' : 'Practice'} E<sub>F</sub> (eV)
      <input type="number" step="any" value="-0.40"></label><output aria-live="polite"></output>`;
  const field = practice.querySelector('input');
  const face = practice.querySelector('select');
  function compute() {
    const value = Number(face.value) - field.valueAsNumber;
    practice.querySelector('output').textContent = Number.isFinite(value) ? 'Φ ≈ '+value.toFixed(2)+' eV' : 'Φ = —';
  }
  face.onchange = field.oninput = compute;
  compute();
});
