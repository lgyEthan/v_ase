/* Enhance Sphinx figures without requiring JS to read or print a lesson. */
document.addEventListener('DOMContentLoaded', () => {
  const page = document.querySelector('.rst-content');
  const tools = page?.querySelector('.lesson-tools');
  if (!page) return;
  const steps = [...page.querySelectorAll('.lesson-step')];
  const url = new URL(location.href);
  const korean = /-ko(\.html)?\/?$/.test(url.pathname);
  function linkLessons(lang) {
    document.querySelectorAll('a[href*=".html"]').forEach(link => {
      const dest = new URL(link.href);
      if (dest.origin !== location.origin || !/\/tutorial(s\/[^/]+)?\.html$/.test(dest.pathname)) return;
      dest.searchParams.set('lang', lang);
      link.href = dest.href;
    });
  }
  if (korean) linkLessons('ko');
  if (tools) {
    const labels = JSON.parse(document.querySelector('script[data-lessons]').dataset.lessons);
    const navigation = [];
    // Keep the theme's expand buttons, navigation icons and event handlers.
    for (const item of document.querySelectorAll('.wy-menu-vertical li.current a, .breadcrumb-item, .breadcrumb-item a, .rst-footer-buttons a')) {
      for (const node of item.childNodes) {
        if (node.nodeType !== Node.TEXT_NODE) continue;
        const key = node.nodeValue.trim();
        const translation = item.closest('.rst-footer-buttons')
          ? {Previous: '이전', Next: '다음'}[key] : labels[key];
        if (translation) navigation.push([node, node.nodeValue, node.nodeValue.replace(key, translation)]);
      }
    }
    tools.innerHTML = '<div role="group" aria-label="Tutorial language"><button lang="en">English</button><button lang="ko">한국어</button></div><select aria-label="Go to step"></select>';
    const heading = page.querySelector('h1').firstChild;
    const englishTitle = heading.textContent;
    const documentTitle = document.title;
    const jump = tools.querySelector('select');
    if (!steps.length) jump.remove();
    const buttons = tools.querySelectorAll('button');
    page.querySelectorAll('.lesson-ko').forEach(node => { node.lang = 'ko'; });
    function choose(lang) {
      page.dataset.lesson = lang;
      heading.textContent = lang === 'ko' ? tools.dataset.ko : englishTitle;
      heading.parentElement.lang = lang;
      document.title = documentTitle.replace(englishTitle, heading.textContent);
      for (const [node, en, ko] of navigation) node.nodeValue = lang === 'ko' ? ko : en;
      jump.setAttribute('aria-label', lang === 'ko' ? '단계 선택' : 'Go to step');
      buttons.forEach(btn => btn.setAttribute('aria-pressed', String(btn.lang === lang)));
      jump.replaceChildren(...steps.map(step => new Option(step.querySelector('h2 .lesson-' + lang).textContent, step.id)));
      if (steps.some(s => s.id === location.hash.slice(1))) jump.value = location.hash.slice(1);
      linkLessons(lang);
    }
    buttons.forEach(btn => btn.addEventListener('click', () => {
      const current = steps.find(step => step.getBoundingClientRect().bottom > 105) || steps.at(-1);
      const top = current?.getBoundingClientRect().top;
      choose(btn.lang);
      if (current) {
        if (top < 110) scrollBy(0, current.getBoundingClientRect().top - top);
        jump.value = current.id;
      }
      url.searchParams.set('lang', btn.lang);
      url.hash = location.hash;
      try { history.replaceState(null, '', url); } catch { /* file: URLs can restrict history */ }
    }));
    choose(url.searchParams.get('lang') === 'ko' ? 'ko' : 'en');
    jump.onchange = () => { location.hash = jump.value; };
    const update = () => {
      const current = steps.find(s => s.getBoundingClientRect().bottom > 110);
      if (current && document.activeElement !== jump) jump.value = current.id;
    };
    window.addEventListener('scroll', update, {passive:true});
  }

  const viewer = document.createElement('dialog');
  viewer.className = 'vase-zoom';
  viewer.innerHTML = '<header><span></span><button type="button">1:1</button><button type="button">×</button></header><div><img alt=""></div>';
  document.body.append(viewer);
  const [scale, close] = viewer.querySelectorAll('button');
  const large = viewer.querySelector('img');
  const scroller = viewer.querySelector('div');
  const isKo = () => korean || page.dataset.lesson === 'ko';
  close.onclick = () => viewer.close();
  viewer.onclick = e => { if (e.target === viewer) viewer.close(); };
  scale.onclick = () => {
    const actual = viewer.classList.toggle('actual');
    scale.textContent = actual ? (isKo() ? '맞춤' : 'Fit') : '1:1';
    scroller.scrollLeft = (scroller.scrollWidth - scroller.clientWidth) / 2;
    scroller.scrollTop = (scroller.scrollHeight - scroller.clientHeight) / 2;
  };
  large.onclick = scale.onclick;
  page.querySelectorAll('section img').forEach(img => {
    if (img.closest('a')) return;
    const link = document.createElement('a');
    link.href = img.src;
    link.className = 'vase-enlarge';
    link.title = img.closest('.lesson-ko') || korean ? '화면 확대' : 'Enlarge image';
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
      close.setAttribute('aria-label', isKo() ? '닫기' : 'Close');
      viewer.querySelector('span').textContent = img.alt;
      large.src = img.src;
      large.alt = img.alt;
      viewer.showModal();
      scroller.scrollTo(0, 0);
    };
  });
});
