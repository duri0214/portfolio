(() => {
  window.addEventListener('pageshow', (event) => { if (event.persisted) window.location.reload(); });
  const form = document.querySelector('#due-diligence-form');
  if (!form) return;
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button');
    const progress = document.querySelector('#due-diligence-progress');
    const spinner = button.querySelector('.spinner-border');
    const label = button.querySelector('.start-label');
    progress.setAttribute('role', 'status');
    progress.setAttribute('aria-live', 'polite');
    button.disabled = true;
    spinner.classList.remove('d-none');
    label.textContent = '調査中';
    progress.textContent = '調査を開始しています。';
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form), headers: {'Accept': 'text/event-stream'}});
      if (!response.ok || !response.body) throw new Error('調査を開始できませんでした。');
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let finished = false;
      while (true) {
        const {value, done} = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), {stream: !done});
        let index;
        while ((index = buffer.indexOf('\n\n')) >= 0) {
          const chunk = buffer.slice(0, index); buffer = buffer.slice(index + 2);
          if (!chunk.startsWith('data: ')) continue;
          const data = JSON.parse(chunk.slice(6));
          if (data.type === 'tool.selected') progress.textContent = `${data.tool_name} を選択しました。`;
          if (data.type === 'tool.completed' || data.type === 'tool.failed') progress.textContent = `${data.tool_name}: ${data.type === 'tool.completed' ? '完了' : '失敗'}`;
          if (data.type === 'report.completed') {
            finished = true;
            window.location.assign(`${form.action}${encodeURIComponent(data.run_id)}/`);
          }
        }
        if (done) break;
      }
      if (!finished) throw new Error('通信が中断されました。評価画面で実行状況を確認してください。');
    } catch (error) {
      progress.setAttribute('role', 'alert');
      progress.setAttribute('aria-live', 'assertive');
      progress.textContent = error.message;
      button.disabled = false;
      spinner.classList.add('d-none');
      label.textContent = '調査を開始';
      window.portfolioErrorFeedback?.shakeButton(button);
      button.focus();
    }
  });
})();
