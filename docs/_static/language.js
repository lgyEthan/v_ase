/* Keep the reader's place when they switch language. The section number carries
   over when both editions of the page have the same number of sections. */
document.addEventListener('DOMContentLoaded', () => {
  const sections = [...document.querySelectorAll('.rst-content section section')];
  const target = /^#section-(\d+)-of-(\d+)$/.exec(location.hash);
  if (target && sections.length === Number(target[2])) sections[target[1] - 1].scrollIntoView();
  document.querySelectorAll('.vase-language a, .vase-language-link a').forEach(link => {
    link.addEventListener('click', () => {
      let number = 0;
      sections.forEach((section, i) => { if (section.getBoundingClientRect().top < 140) number = i + 1; });
      link.hash = number && scrollY > 200 ? `section-${number}-of-${sections.length}` : '';
    });
  });
});
