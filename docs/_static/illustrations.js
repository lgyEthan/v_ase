/* Enhance Sphinx figures without requiring JS to read or print a lesson. */
document.addEventListener('DOMContentLoaded', () => {
  const page = document.querySelector('.rst-content');
  const tools = page?.querySelector('.lesson-tools');
  if (!page) return;
  const steps = [...page.querySelectorAll('.lesson-step')];
  const korean = document.documentElement.lang === 'ko';
  // Addresses shared before the manual had a Korean edition.
  const other = document.querySelector('.vase-language a[lang="ko"]');
  if (other && new URLSearchParams(location.search).get('lang') === 'ko') {
    location.replace(other.href.split('#')[0] + location.hash);
    return;
  }
  if (tools && steps.length) {
    const jump = document.createElement('select');
    jump.setAttribute('aria-label', korean ? '단계 선택' : 'Go to step');
    jump.append(...steps.map(step => new Option(step.querySelector('h2').firstChild.textContent, step.id)));
    tools.append(jump);
    if (steps.some(s => s.id === location.hash.slice(1))) jump.value = location.hash.slice(1);
    jump.onchange = () => { location.hash = jump.value; };
    window.addEventListener('scroll', () => {
      const current = steps.find(s => s.getBoundingClientRect().bottom > 110);
      if (current && document.activeElement !== jump) jump.value = current.id;
    }, {passive:true});
  }

  const viewer = document.createElement('dialog');
  viewer.className = 'vase-zoom';
  viewer.innerHTML = '<header><span></span><button type="button">1:1</button><button type="button">×</button></header><div><img alt=""></div>';
  document.body.append(viewer);
  const [scale, close] = viewer.querySelectorAll('button');
  const large = viewer.querySelector('img');
  const scroller = viewer.querySelector('div');
  close.onclick = () => viewer.close();
  viewer.onclick = e => { if (e.target === viewer) viewer.close(); };
  scale.onclick = () => {
    const actual = viewer.classList.toggle('actual');
    scale.textContent = actual ? (korean ? '맞춤' : 'Fit') : '1:1';
    scroller.scrollLeft = (scroller.scrollWidth - scroller.clientWidth) / 2;
    scroller.scrollTop = (scroller.scrollHeight - scroller.clientHeight) / 2;
  };
  large.onclick = scale.onclick;
  page.querySelectorAll('section img').forEach(img => {
    if (img.closest('a')) return;
    const link = document.createElement('a');
    link.href = img.src;
    link.className = 'vase-enlarge';
    link.title = korean ? '화면 확대' : 'Enlarge image';
    link.setAttribute('aria-haspopup', 'dialog');
    img.replaceWith(link);
    link.append(img);
    if (img.closest('.lesson-shots')) {
      img.loading = 'lazy';
      img.width = 1440;
      img.height = 940;
    }
    link.onclick = e => {
      if (e.ctrlKey || e.metaKey || e.shiftKey || !viewer.showModal) return;
      e.preventDefault();
      viewer.classList.remove('actual');
      scale.textContent = '1:1';
      close.setAttribute('aria-label', korean ? '닫기' : 'Close');
      viewer.querySelector('span').textContent = img.alt;
      large.src = img.src;
      large.alt = img.alt;
      viewer.showModal();
      scroller.scrollTo(0, 0);
    };
  });
});
