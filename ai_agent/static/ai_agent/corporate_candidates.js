(() => {
  const container = document.querySelector('#corporate-candidates');
  if (!container) return;
  const button = container.querySelector('#load-corporate-candidates');
  const status = container.querySelector('#corporate-candidate-status');
  const form = container.querySelector('#corporate-candidate-form');
  const select = container.querySelector('#corporate-candidate-select');
  button.addEventListener('click', async () => {
    button.disabled = true;
    status.textContent = '法人候補を確認しています。';
    form.hidden = true;
    select.replaceChildren(new Option('法人を選択してください', ''));
    try {
      const response = await fetch(container.dataset.url);
      if (!response.ok) throw new Error('法人候補を取得できませんでした。');
      const data = await response.json();
      data.candidates.forEach((candidate) => {
        const text = `${candidate.company} / ${candidate.location} / 法人番号 ${candidate.number}`;
        select.add(new Option(text, candidate.token));
      });
      if (!data.candidates.length) {
        status.textContent = data.incomplete ? '法人候補を取得できませんでした。時間をおいてお試しください。' : '表示できる法人候補はありません。';
      } else {
        status.textContent = data.incomplete ? '取得できなかった候補があります。表示された候補を確認してください。' : '対象法人を選択してください。';
        form.hidden = false;
      }
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
})();
