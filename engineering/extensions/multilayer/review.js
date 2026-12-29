(() => {
  'use strict';
  const one = s => document.querySelector(s);
  const field = one('#field');
  if (!field) return;
  const tip = one('#tip'), key = one('#key');
  const views = [...document.querySelectorAll('[data-view]')];
  const layers = [...document.querySelectorAll('[data-layer]')];
  const prompt = '点选高亮 · 滚轮缩放 · 拖动平移';
  let svg, box, full, drag, layer = '', query = '', mode;
  const apply = () => svg.setAttribute('viewBox', box.join(' '));
  const fit = () => { box = [...full]; apply(); };
  function zoom(factor, x, y) {
    const width = Math.max(full[2]/60, Math.min(full[2]*1.25, box[2]*factor));
    const scale = width / box[2];
    const p = x === undefined ? {x: box[0]+box[2]/2, y: box[1]+box[3]/2}
      : new DOMPoint(x, y).matrixTransform(svg.getScreenCTM().inverse());
    box = [p.x+(box[0]-p.x)*scale, p.y+(box[1]-p.y)*scale, width, box[3]*scale];
    apply();
  }
  function showLayer(value) {
    layer = value;
    for (const b of layers) {
      b.disabled = mode === 'sheet';
      b.setAttribute('aria-pressed', String(!b.disabled && b.dataset.layer === value));
    }
    const top = !value || value === layers[1]?.dataset.layer;
    for (const el of svg.querySelectorAll('[data-foil]')) {
      el.style.display = !value || value === el.dataset.foil ? '' : 'none';
    }
    for (const el of svg.querySelectorAll('.surfaceLand,.cases,.numbers')) {
      el.style.display = top ? '' : 'none';
    }
  }
  function select(value, focus = false) {
    query = value.trim().toUpperCase();
    key.value = value;
    const found = [];
    for (const el of svg.querySelectorAll('[data-pin],[data-net],[data-ref],[data-via]')) {
      const hit = Boolean(query && ['pin','net','ref','via'].some(
        name => el.dataset[name]?.toUpperCase() === query));
      el.classList.toggle('quiet', Boolean(query && !hit));
      el.classList.toggle('chosen', hit);
      el.classList.toggle('picked', hit);
      if (hit) found.push(el);
    }
    if (query && !found.length) {
      for (const el of svg.querySelectorAll('.quiet')) el.classList.remove('quiet');
    }
    tip.textContent = !query ? prompt : found.length ? value + ' · ' + found.length + ' 处匹配'
      : '当前图纸未找到 ' + value;
    if (focus && found.length) {
      showLayer('');
      const rects = found.map(el => el.getBBox());
      const x = Math.min(...rects.map(r => r.x)), y = Math.min(...rects.map(r => r.y));
      const w = Math.max(...rects.map(r => r.x+r.width)) - x;
      const h = Math.max(...rects.map(r => r.y+r.height)) - y;
      const factor = Math.max(.08, Math.min(1.2, 1.35*Math.max(w/full[2], h/full[3])));
      box = [x+(w-full[2]*factor)/2,y+(h-full[3]*factor)/2,full[2]*factor,full[3]*factor];
      apply();
    }
  }
  function view(value) {
    const keepPosition = mode && mode !== 'sheet' && value !== 'sheet';
    mode = value;
    field.dataset.mode = value;
    field.replaceChildren(one('#src-'+value).content.cloneNode(true));
    svg = field.querySelector('svg');
    full = svg.getAttribute('viewBox').split(/\s+/).map(Number);
    if (!keepPosition) fit(); else apply();
    for (const b of views) b.setAttribute('aria-pressed', String(b.dataset.view === value));
    const names = new Set();
    for (const el of svg.querySelectorAll('[data-net],[data-ref],[data-via]')) {
      for (const name of ['ref','net','via']) if (el.dataset[name]) names.add(el.dataset[name]);
    }
    one('#names').replaceChildren(...[...names].sort().map(name => new Option(name, name)));
    showLayer(layer);
    select(key.value);
  }
  for (const b of views) b.onclick = () => view(b.dataset.view);
  for (const b of layers) b.onclick = () => showLayer(b.dataset.layer);
  if (one('#locate')) one('#locate').onclick = () => {
    const pair = one('#locate').dataset.pair.split(',').map(n => 'V' + n);
    view('revision');
    select(pair[0], true);
    const adjacent = svg.querySelector('[data-via="' + pair[1] + '"]');
    adjacent.classList.remove('quiet');
    adjacent.classList.add('picked');
    tip.textContent = pair.join(' / ') + ' · 保持缩放切换基线和试改';
  };
  one('#in').onclick = () => zoom(.71);
  one('#out').onclick = () => zoom(1.4);
  one('#fit').onclick = fit;
  one('#clear').onclick = () => { select(''); fit(); };
  one('#search').onsubmit = e => { e.preventDefault(); select(key.value, true); };
  field.addEventListener('wheel', e => {
    e.preventDefault();
    zoom(e.deltaY < 0 ? .80 : 1.25, e.clientX, e.clientY);
  }, {passive:false});
  field.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    const el = e.target.closest('[data-net],[data-ref],[data-via]');
    drag = {x:e.clientX,y:e.clientY,id:e.pointerId,box:[...box],scale:svg.getScreenCTM().a,el};
    field.setPointerCapture(e.pointerId);
  });
  field.addEventListener('pointermove', e => {
    if (!drag || drag.id !== e.pointerId) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.hypot(dx,dy) > 3) drag.moved = true;
    if (!drag.moved) return;
    box[0] = drag.box[0] - dx/drag.scale;
    box[1] = drag.box[1] - dy/drag.scale;
    apply();
  });
  field.addEventListener('pointerup', e => {
    if (!drag || drag.id !== e.pointerId) return;
    if (!drag.moved) {
      const d = drag.el?.dataset;
      const value = d?.net || d?.ref || d?.via || '';
      select(value.toUpperCase() === query ? '' : value);
    }
    drag = null;
  });
  field.addEventListener('pointercancel', () => { drag = null; });
  field.addEventListener('keydown', e => {
    if (e.key === 'Escape') { select(''); fit(); }
    if (e.key === '+') zoom(.71);
    if (e.key === '-') zoom(1.4);
  });
  view(one('#src-board') ? 'board' : 'sheet');
})();
