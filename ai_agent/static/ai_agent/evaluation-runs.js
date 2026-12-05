document.addEventListener('DOMContentLoaded', () => {
  const openRun = () => {
    const run = document.getElementById(location.hash.slice(1));
    if (run && run.tagName === 'DETAILS') run.open = true;
  };
  openRun();
  window.addEventListener('hashchange', openRun);
});
