document.addEventListener('DOMContentLoaded', () => {
  const activateHash = () => {
    const panel = document.getElementById(location.hash.slice(1));
    if (!panel || !panel.classList.contains('tab-pane')) return;
    const tab = document.getElementById(panel.getAttribute('aria-labelledby'));
    if (tab && window.bootstrap) bootstrap.Tab.getOrCreateInstance(tab).show();
  };
  activateHash();
  window.addEventListener('hashchange', activateHash);
});
