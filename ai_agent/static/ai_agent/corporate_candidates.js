(() => {
  window.addEventListener('pageshow', (event) => { if (event.persisted) window.location.reload(); });
  const container = document.querySelector('#corporate-candidates');
  if (!container) return;
  const button = container.querySelector('#load-corporate-candidates');
  const status = container.querySelector('#corporate-candidate-status');
  const form = container.querySelector('#corporate-candidate-form');
  const select = container.querySelector('#corporate-candidate-select');
  const details = container.querySelector('#corporate-candidate-details');
  const retryForm = container.closest('[role=tabpanel]').querySelector('.investigation-retry');
  let candidates = [];
  let retrievedAt = '';
  select.addEventListener('change', () => {
    const candidate = candidates.find((item) => item.token === select.value);
    details.replaceChildren();
    details.hidden = !candidate;
    if (!candidate) return;
    const fields = [
      ['事業概要', candidate.business], ['業種', candidate.industry],
      ['従業員数', candidate.employees], ['資本金', candidate.capital],
      ['企業サイト', candidate.website],
    ];
    fields.forEach(([label, value]) => {
      const line = document.createElement('p');
      line.className = 'mb-1';
      line.append(document.createTextNode(`${label}：`));
      const fieldValue = document.createElement('span');
      fieldValue.textContent = value || '情報未取得';
      if (!value) fieldValue.className = 'text-body-tertiary';
      line.append(fieldValue);
      details.append(line);
    });
    if (candidate.matched_terms.length) {
      const match = document.createElement('p');
      match.className = 'mb-1';
      match.textContent = `調査目的との文字列一致：${candidate.matched_terms.join('、')}（対象法人の確定ではありません）`;
      details.append(match);
    }
    const source = document.createElement('a');
    source.href = candidate.url;
    source.target = '_blank';
    source.rel = 'noopener noreferrer';
    source.textContent = '出典：gBizINFO';
    const note = document.createElement('p');
    note.className = 'mb-0';
    note.append(source, document.createTextNode(` / 取得：${retrievedAt} / 情報の時点：未取得（保存なし）`));
    details.append(note);
  });
  async function loadCandidates() {
    button.disabled = true;
    button.hidden = true;
    status.textContent = '法人候補を確認しています。';
    form.hidden = true;
    select.replaceChildren(new Option('法人を選択してください', ''));
    details.hidden = true;
    if (retryForm) retryForm.hidden = true;
    try {
      const response = await fetch(container.dataset.url);
      if (!response.ok) throw new Error('法人候補を取得できませんでした。');
      const data = await response.json();
      candidates = data.candidates;
      if (retryForm) retryForm.hidden = candidates.length > 1;
      retrievedAt = new Date(data.retrieved_at).toLocaleString('ja-JP');
      candidates.forEach((candidate) => {
        const match = candidate.matched_terms.length ? '【調査目的と一致】 ' : '';
        const business = candidate.business || candidate.industry || '事業情報未取得';
        const text = `${match}${candidate.company} / ${candidate.location} / ${business} / 従業員 ${candidate.employees || '未取得'} / 法人番号 ${candidate.number}`;
        select.add(new Option(text, candidate.token));
      });
      if (!data.candidates.length) {
        status.textContent = data.incomplete ? '法人候補を取得できませんでした。時間をおいてお試しください。' : '検索で法人候補が見つかりませんでした。';
        button.hidden = !data.incomplete;
      } else {
        const message = candidates.length > 1 ? '複数の法人候補が見つかりました。調査する法人を選択してください。' : '法人候補が1件見つかりました。調査する法人を確認して選択してください。';
        status.textContent = data.incomplete ? message + ' 取得できなかった候補があります。' : message;
        form.hidden = false;
        button.hidden = !data.incomplete;
      }
    } catch (error) {
      if (retryForm) retryForm.hidden = false;
      status.textContent = error.message;
      button.hidden = false;
    } finally {
      button.disabled = false;
    }
  }
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const submit = form.querySelector('button[type=submit]');
    const spinner = submit.querySelector('.spinner-border');
    const label = submit.querySelector('.candidate-submit-label');
    submit.disabled = true;
    select.disabled = true;
    spinner.classList.remove('d-none');
    label.textContent = '調査中';
    status.textContent = '選択した法人を調査しています。';
    try {
      const body = new FormData(form);
      body.set('candidate', select.value);
      const response = await fetch(form.action, {method: 'POST', body});
      if (!response.ok || !response.body) throw new Error('調査を開始できませんでした。');
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const {value, done} = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), {stream: !done});
        let index;
        while ((index = buffer.indexOf('\n\n')) >= 0) {
          const chunk = buffer.slice(0, index); buffer = buffer.slice(index + 2);
          if (!chunk.startsWith('data: ')) continue;
          const data = JSON.parse(chunk.slice(6));
          if (data.type === 'tool.selected') status.textContent = `${data.tool_name} を選択しました。`;
          if (data.type === 'report.completed') {
            window.location.assign(`${container.dataset.resultBase}${encodeURIComponent(data.run_id)}/`);
            return;
          }
        }
        if (done) break;
      }
      throw new Error('通信が中断されました。評価画面で実行状況を確認してください。');
    } catch (error) {
      status.textContent = error.message;
      submit.disabled = false;
      select.disabled = false;
      spinner.classList.add('d-none');
      label.textContent = 'この法人に決定';
    }
  });
  button.addEventListener('click', loadCandidates);
  loadCandidates();
})();
