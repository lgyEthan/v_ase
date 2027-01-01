// A local file can load the search index but cannot fetch other HTML files
// for result excerpts or the 3D viewer's modules and JSON.
if (location.protocol === 'file:') {
  DOCUMENTATION_OPTIONS.SHOW_SEARCH_SUMMARY = false;
  document.addEventListener('DOMContentLoaded', () => {
    const figure = document.querySelector('.vase-demo[data-vase-scene="logo"]');
    if (!figure) return;
    const poster = new Image();
    poster.alt = 'v_ase castle';
    poster.src = '_static/interactive/posters/v_ase-castle.png';
    figure.querySelector('iframe').replaceWith(poster);
    const link = document.createElement('a');
    link.href = poster.src;
    link.textContent = document.documentElement.lang === 'ko' ? '큰 그림으로 보기' : 'Open full-size image';
    figure.querySelector('figcaption').replaceChildren('v_ase castle', link);
  });
}
