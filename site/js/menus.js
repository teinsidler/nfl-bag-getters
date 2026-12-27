(() => {
  const nav = document.querySelector('.mast nav');
  function dismiss(event) {
    for (const menu of nav.querySelectorAll('details[open]')) {
      if (event.key === 'Escape' || !menu.contains(event.target)) {
        menu.open = false;
        if (event.key === 'Escape') menu.querySelector('summary').focus();
      }
    }
  }
  document.addEventListener('click', dismiss);
  document.addEventListener('focusin', dismiss);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') dismiss(event);
  });
  window.addEventListener('pageshow', () => {
    for (const menu of nav.querySelectorAll('details')) menu.open = false;
  });
})();
