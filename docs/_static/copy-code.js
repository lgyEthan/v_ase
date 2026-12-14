/* Local, dependency-free copy controls for Sphinx code examples. */
document.addEventListener('DOMContentLoaded', () => {
  const ko = /-ko(\.html)?\/?$/.test(location.pathname);
  document.querySelectorAll('div.highlight > pre').forEach((pre) => {
    const container = pre.parentElement;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'copy-code';
    button.textContent = ko ? '복사' : 'Copy';
    button.setAttribute('aria-label', ko ? '코드 복사' : 'Copy this code block');
    const status = document.createElement('span');
    status.className = 'copy-status';
    status.setAttribute('role', 'status');
    container.append(button, status);
    let reset;
    button.addEventListener('click', async () => {
      const content = pre.cloneNode(true);
      content.querySelectorAll('.linenos').forEach((node) => node.remove());
      const text = content.textContent;
      let copied = false;
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_) {
        // Supports downloaded/offline manuals where Clipboard API is absent.
        const input = document.createElement('textarea');
        input.value = text;
        input.setAttribute('aria-label', ko ? '복사할 코드' : 'Code to copy');
        input.style.cssText = 'position:fixed;left:-10000px;top:0';
        document.body.append(input);
        input.select();
        try { copied = document.execCommand('copy'); } catch (_) { /* select below */ }
        input.remove();
        button.focus();
      }
      if (!copied) {
        const range = document.createRange();
        range.selectNodeContents(pre);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
      button.textContent = copied ? (ko ? '복사됨' : 'Copied') : (ko ? '선택됨' : 'Selected');
      status.textContent = copied
        ? (ko ? '코드를 복사했습니다.' : 'Code copied.')
        : (ko ? '코드를 선택했습니다. 복사 단축키를 누르세요.' : 'Code selected. Use your keyboard copy shortcut.');
      clearTimeout(reset);
      reset = setTimeout(() => { button.textContent = ko ? '복사' : 'Copy'; status.textContent = ''; }, 2500);
    });
  });
});
