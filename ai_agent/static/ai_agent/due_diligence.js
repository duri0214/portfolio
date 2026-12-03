(() => {
  const form = document.querySelector('#due-diligence-form');
  if (!form) return;
  const search = document.querySelector('#corporate-search');
  const name = document.querySelector('#corporate-name');
  const candidates = document.querySelector('#corporate-candidates');
  const status = document.querySelector('#corporate-status');
  name.addEventListener('input', () => { form.elements.candidate.value = ''; candidates.replaceChildren(); });
  search.addEventListener('click', async () => {
    form.elements.candidate.value = '';
    candidates.replaceChildren();
    if (!name.value.trim()) { status.textContent = '企業名を入力してください。'; return; }
    search.disabled = true;
    status.textContent = '法人を検索しています。';
    try {
      const url = new URL(search.dataset.url, window.location.href);
      url.searchParams.set('name', name.value.trim());
      const response = await fetch(url);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || '検索に失敗しました。');
      status.textContent = data.candidates.length ? (data.divided ? '候補の一部を表示しています。企業名を詳しく入力してください。' : '対象の法人を選択してください。') : '候補が見つかりませんでした。別の企業名で検索してください。';
      data.candidates.forEach((candidate, index) => {
        const div = document.createElement('div'); div.className = 'form-check';
        const input = document.createElement('input'); input.type = 'radio'; input.name = 'corporate-choice'; input.id = `corporate-${index}`; input.className = 'form-check-input';
        input.addEventListener('change', () => { form.elements.candidate.value = candidate.token; });
        const label = document.createElement('label'); label.htmlFor = input.id; label.className = 'form-check-label';
        label.textContent = `${candidate.company} / ${candidate.location} / 法人番号 ${candidate.corporate_number}`;
        div.append(input, label); candidates.append(div);
      });
    } catch (error) { status.textContent = error.message; }
    finally { search.disabled = false; }
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type=submit]');
    if (!form.elements.candidate.value) { status.textContent = '法人を検索して選択してください。'; return; }
    const progress = document.querySelector('#due-diligence-progress');
    if (!form.querySelector('input[name="topics"]:checked') && !form.elements.purpose.value.trim()) {
      progress.textContent = '確認したい項目を選ぶか、詳しく確認したいことを入力してください。';
      return;
    }
    button.disabled = true;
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
    } catch (error) { progress.textContent = error.message; button.disabled = false; }
  });
})();
