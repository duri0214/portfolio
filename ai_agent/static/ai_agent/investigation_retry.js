(() => {
  const activeTab = document.getElementById(window.location.hash.slice(1));
  if (activeTab?.getAttribute('role') === 'tab' && window.bootstrap) {
    bootstrap.Tab.getOrCreateInstance(activeTab).show();
  }

  document.querySelectorAll('.investigation-retry').forEach((form) => {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const button = form.querySelector('button');
      const icon = button.querySelector('.bi-arrow-clockwise');
      const spinner = button.querySelector('.spinner-border');
      const label = button.querySelector('.retry-label');
      const status = form.querySelector('[role="status"]');
      button.disabled = true;
      icon.classList.add('d-none');
      spinner.classList.remove('d-none');
      label.textContent = '調査中';
      status.textContent = '再調査しています。';
      try {
        const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || '再調査に失敗しました。');
        if (!data.updated) {
          status.textContent = '再調査しましたが、新しい情報は見つかりませんでした。元の結果は残っています。';
          return;
        }
        window.location.hash = form.closest('[role="tabpanel"]').getAttribute('aria-labelledby');
        window.location.reload();
      } catch (error) {
        status.textContent = error instanceof TypeError ? '通信できませんでした。元の結果は残っています。' : error.message;
      } finally {
        button.disabled = false;
        icon.classList.remove('d-none');
        spinner.classList.add('d-none');
        label.textContent = 'もう一度調べる';
      }
    });
  });
})();
