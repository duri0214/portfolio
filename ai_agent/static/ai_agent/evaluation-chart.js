(() => {
  const data = document.getElementById('usage-chart-data');
  const container = document.getElementById('usage-chart');
  const legend = document.getElementById('usage-chart-legend');
  const message = document.getElementById('usage-chart-message');
  if (!data || !container || !legend || !message) return;

  const rows = JSON.parse(data.textContent).filter((row) => row.usage !== null);
  if (rows.length < 3) {
    message.textContent = 'チャートの表示には、使用率を計算できる Tool が3種類以上必要です。';
    message.hidden = false;
    return;
  }

  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 420 420');
  svg.setAttribute('width', '100%');
  svg.setAttribute('height', 'auto');
  svg.setAttribute('aria-hidden', 'true');
  const center = 210;
  const radius = 160;
  const point = (index, scale) => {
    const angle = -Math.PI / 2 + 2 * Math.PI * index / rows.length;
    return [center + Math.cos(angle) * radius * scale, center + Math.sin(angle) * radius * scale];
  };
  const element = (name, attrs) => {
    const node = document.createElementNS(ns, name);
    Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
    svg.appendChild(node);
    return node;
  };
  const points = (scale) => rows.map((_, i) => point(i, scale).join(',')).join(' ');
  [0.25, 0.5, 0.75, 1].forEach((scale) => element('polygon', {
    points: points(scale), fill: 'none', stroke: '#ced4da', 'stroke-width': '1',
  }));
  rows.forEach((row, i) => {
    const [x, y] = point(i, 1);
    element('line', {x1: center, y1: center, x2: x, y2: y, stroke: '#ced4da'});
    const [labelX, labelY] = point(i, 1.12);
    const label = element('text', {x: labelX, y: labelY, 'text-anchor': 'middle', 'dominant-baseline': 'middle', fill: '#212529', 'font-size': '14'});
    label.textContent = String(i + 1);
    const item = document.createElement('li');
    item.textContent = `${row.name}: ${row.usage}%（${row.selected} / ${row.eligible} 実行）`;
    legend.appendChild(item);
  });
  element('polygon', {points: rows.map((row, i) => point(i, row.usage / 100).join(',')).join(' '), fill: 'rgba(13,110,253,.22)', stroke: '#0d6efd', 'stroke-width': '2'});
  [0.25, 0.5, 0.75, 1].forEach((scale) => {
    const label = element('text', {x: center + 5, y: center - radius * scale + 3, fill: '#495057', 'font-size': '11', stroke: 'white', 'stroke-width': '3', 'paint-order': 'stroke'});
    label.textContent = `${scale * 100}%`;
  });
  rows.forEach((row, i) => {
    const [cx, cy] = point(i, row.usage / 100);
    element('circle', {cx, cy, r: 3, fill: '#0d6efd'});
  });
  container.appendChild(svg);
})();
