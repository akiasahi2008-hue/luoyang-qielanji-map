/* 洛陽ミクロGIS — Phase 1 最小表示（区域・里坊・凡例）
   唐長安ミクロGIS（../長安志/map/js/app.js）の表示方式（SVGパン・ズーム、情報カード、凡例、スケールバー）を踏襲。
   データ: data/areas.json（区域13）、data/fang.json（里坊45 = 里43・坊2、配置43・未配置2） */
(function () {
  'use strict';

  var SVGNS = 'http://www.w3.org/2000/svg';
  var MIN_VIEW_W = 1200;
  var MAX_VIEW_W_FACTOR = 1.6;

  var state = {
    areas: null,
    fang: null,
    sources: [],
    view: null,
    initialView: null,
    extent: null,
    selected: null,
    defaultInfoHTML: '',
    drag: null,
    moved: false
  };

  var els = {};

  function $(id) { return document.getElementById(id); }

  function svgEl(tag, attrs, parent) {
    var e = document.createElementNS(SVGNS, tag);
    if (attrs) {
      for (var k in attrs) {
        if (Object.prototype.hasOwnProperty.call(attrs, k) && attrs[k] !== null && attrs[k] !== undefined) {
          e.setAttribute(k, String(attrs[k]));
        }
      }
    }
    if (parent) parent.appendChild(e);
    return e;
  }

  function esc(s) {
    return String(s === null || s === undefined ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function confClass(c) {
    if (c === '高') return 'high';
    if (c === '中') return 'mid';
    return 'low';
  }

  function fmtNum(v) {
    return Number(v).toLocaleString('ja-JP');
  }

  function transLink(volume, row) {
    return '../和訳/' + encodeURIComponent(volume) + '.html#row-' + row;
  }

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  // ---------- view (pan / zoom) ----------
  function applyView() {
    var v = state.view;
    els.svg.setAttribute('viewBox', v.x + ' ' + v.y + ' ' + v.w + ' ' + v.h);
    updateScale();
  }

  function clampView() {
    var v = state.view, e = state.extent;
    var cx = clamp(v.x + v.w / 2, e.x0, e.x1);
    var cy = clamp(v.y + v.h / 2, e.y0, e.y1);
    v.x = cx - v.w / 2;
    v.y = cy - v.h / 2;
  }

  function clientToSvg(evt) {
    var pt = els.svg.createSVGPoint();
    pt.x = evt.clientX;
    pt.y = evt.clientY;
    var ctm = els.svg.getScreenCTM();
    if (!ctm) return { x: state.view.x, y: state.view.y };
    var p = pt.matrixTransform(ctm.inverse());
    return { x: p.x, y: p.y };
  }

  function zoomAt(clientX, clientY, factor) {
    var v = state.view, init = state.initialView;
    var newW = clamp(v.w * factor, MIN_VIEW_W, init.w * MAX_VIEW_W_FACTOR);
    var scale = newW / v.w;
    if (Math.abs(scale - 1) < 1e-6) return;
    var newH = v.h * scale;
    var pt = { x: v.x + v.w / 2, y: v.y + v.h / 2 };
    if (clientX !== undefined && clientY !== undefined) {
      pt = clientToSvg({ clientX: clientX, clientY: clientY });
    }
    var rx = (pt.x - v.x) / v.w;
    var ry = (pt.y - v.y) / v.h;
    state.view = {
      x: pt.x - rx * newW,
      y: pt.y - ry * newH,
      w: newW,
      h: newH
    };
    clampView();
    applyView();
  }

  function updateScale() {
    var v = state.view;
    var rect = els.svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    var pxPerUnit = Math.min(rect.width / v.w, rect.height / v.h);
    var targetPx = 110;
    var raw = targetPx / pxPerUnit; // metres at target width
    var steps = [50, 100, 200, 300, 500, 1000, 2000, 3000, 5000, 10000];
    var chosen = steps[0];
    for (var i = 0; i < steps.length; i++) {
      if (steps[i] <= raw * 1.6) chosen = steps[i];
    }
    var widthPx = chosen * pxPerUnit;
    els.scaleLine.style.width = Math.max(20, Math.round(widthPx)) + 'px';
    els.scaleLabel.textContent = chosen >= 1000 ? (chosen / 1000) + ' km' : chosen + ' m';
  }

  // ---------- render ----------
  function render() {
    var svg = els.svg;
    while (svg.firstChild) svg.removeChild(svg.firstChild);

    var gBase = svgEl('g', { id: 'layer-base' }, svg);
    var gWalls = svgEl('g', { id: 'layer-walls' }, svg);
    var gGrid = svgEl('g', { id: 'layer-grid', class: 'layer-grid' }, svg);
    var gAreas = svgEl('g', { id: 'layer-areas' }, svg);
    var gWards = svgEl('g', { id: 'layer-wards' }, svg);
    var gAreaLabels = svgEl('g', { id: 'layer-area-labels' }, svg);
    var gWardLabels = svgEl('g', { id: 'layer-ward-labels' }, svg);
    var gOrigin = svgEl('g', { id: 'layer-origin' }, svg);

    // base shapes (non-interactive)
    state.areas.areas.forEach(function (a) {
      if (a.id === 'area-outer') {
        svgEl('rect', { x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h, class: 'outer-base' }, gBase);
      }
      if (a.id === 'area-outer-south') {
        svgEl('rect', { x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h, class: 'outer-base south' }, gBase);
      }
    });

    // 1-li grid lines (outer 20x15 + south 4x5)
    var g = state.fang.grid;
    var li = g.li_m;
    drawGrid(gGrid, g.outer, li);
    drawGrid(gGrid, g.south, li);

    // outer walls (on top of grid)
    var outer = state.areas.areas.filter(function (a) { return a.id === 'area-outer'; })[0];
    var south = state.areas.areas.filter(function (a) { return a.id === 'area-outer-south'; })[0];
    if (outer) svgEl('rect', { x: outer.rect.x, y: outer.rect.y, width: outer.rect.w, height: outer.rect.h, class: 'outer-wall' }, gWalls);
    if (south) svgEl('rect', { x: south.rect.x, y: south.rect.y, width: south.rect.w, height: south.rect.h, class: 'outer-wall', 'stroke-dasharray': '10 6' }, gWalls);

    // areas
    state.areas.areas.forEach(function (a) {
      var r = svgEl('rect', {
        x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h,
        class: 'area ' + a.style + ' conf-' + confClass(a.confidence),
        'data-type': 'area', 'data-id': a.id,
        tabindex: '0', role: 'button',
        'aria-label': a.name + '（' + a.kind + '・確度' + a.confidence + '）'
      }, gAreas);
      svgEl('title', null, r).textContent = a.name + '（' + a.kind + '・確度' + a.confidence + '）';
    });

    // wards (placed)
    state.fang.fang.forEach(function (f) {
      if (!f.rect) return;
      var r = svgEl('rect', {
        x: f.rect.x, y: f.rect.y, width: f.rect.w, height: f.rect.h,
        class: 'fang conf-' + confClass(f.confidence),
        'data-type': 'fang', 'data-id': f.id,
        tabindex: '0', role: 'button',
        'aria-label': f.name + '（' + f.kind + '・確度' + f.confidence + '）'
      }, gWards);
      svgEl('title', null, r).textContent = f.name + '（' + f.kind + '・確度' + f.confidence + '）';
    });

    // area labels
    state.areas.areas.forEach(function (a) {
      var lb = a.map_label;
      if (!lb) return;
      var attrs = {
        x: lb.x, y: lb.y, 'font-size': lb.size,
        class: 'area-label' + (a.term_status === '原文に無い用語' ? ' term-absent' : ''),
        'data-label-id': a.id
      };
      if (lb.rotate) attrs.transform = 'rotate(' + lb.rotate + ' ' + lb.x + ' ' + lb.y + ')';
      var tel = svgEl('text', attrs, gAreaLabels);
      tel.style.strokeWidth = (lb.size >= 110 ? 24 : 9) + 'px';
      tel.textContent = lb.text;
    });

    // ward labels
    state.fang.fang.forEach(function (f) {
      if (!f.rect) return;
      svgEl('text', {
        x: f.center[0], y: f.center[1], 'font-size': f.label_size || 98,
        class: 'fang-label conf-' + confClass(f.confidence),
        'data-label-id': f.id
      }, gWardLabels).textContent = f.name;
    });

    // origin marker (0,0)
    var s = 55;
    svgEl('line', { x1: -s, y1: 0, x2: s, y2: 0, class: 'origin-mark' }, gOrigin);
    svgEl('line', { x1: 0, y1: -s, x2: 0, y2: s, class: 'origin-mark' }, gOrigin);
    svgEl('text', { x: 42, y: 128, class: 'origin-label' }, gOrigin).textContent = '原点: 宮前閶闔門';

    // keep references for toggles
    els.gGrid = gGrid;
    els.gAreas = gAreas;
    els.gAreaLabels = gAreaLabels;
  }

  function drawGrid(parent, spec, li) {
    var x0 = spec.x0, y0 = spec.y0, x1 = spec.x0 + spec.cols * li, y1 = spec.y0 + spec.rows * li;
    for (var c = 1; c < spec.cols; c++) {
      var x = x0 + c * li;
      svgEl('line', { x1: x, y1: y0, x2: x, y2: y1, class: 'grid-line' }, parent);
    }
    for (var r = 1; r < spec.rows; r++) {
      var y = y0 + r * li;
      svgEl('line', { x1: x0, y1: y, x2: x1, y2: y, class: 'grid-line' }, parent);
    }
  }

  // ---------- info card ----------
  function clearSelection() {
    state.selected = null;
    els.svg.querySelectorAll('.selected').forEach(function (n) { n.classList.remove('selected'); });
  }

  function selectShape(type, id) {
    clearSelection();
    state.selected = { type: type, id: id };
    els.svg.querySelectorAll('[data-type="' + type + '"][data-id="' + id + '"], [data-label-id="' + id + '"]').forEach(function (n) {
      n.classList.add('selected');
    });
    if (type === 'area') showArea(id); else showWard(id);
  }

  function badge(text, cls) {
    return '<span class="info-badge ' + cls + '">' + esc(text) + '</span>';
  }

  function refHTML(volume, row, quote) {
    return '<div class="source-ref"><span class="src-meta">' + esc(volume) + ' 行' + (row + 3) + '（row ' + row + '） ／ ' +
      '<a href="' + transLink(volume, row) + '" target="_blank" rel="noopener">和訳 ' + esc(volume) + ' #row-' + row + '</a></span>' +
      '<span class="source-text">「' + esc(quote) + '」</span></div>';
  }

  function showArea(id) {
    var a = state.areas.areas.filter(function (x) { return x.id === id; })[0];
    if (!a) return;
    var html = '';
    html += '<h2 class="info-title">' + esc(a.name) + '</h2>';
    html += '<p class="info-subtitle">' + esc(a.kind) + ' ／ 区域 ／ ' + esc(a.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + a.confidence, 'conf-' + confClass(a.confidence));
    html += a.term_status === '原文に無い用語' ? badge('原文に無い用語', 'term-absent') : badge('原文表記', 'term-original');
    html += '</div>';
    html += '<dl>';
    html += '<dt>範囲（m）</dt><dd>' + fmtNum(a.rect.w) + ' × ' + fmtNum(a.rect.h) + ' m<br><span class="muted">x ' + fmtNum(a.rect.x) + '〜' + fmtNum(a.rect.x + a.rect.w) + ' ／ y ' + fmtNum(a.rect.y) + '〜' + fmtNum(a.rect.y + a.rect.h) + '</span></dd>';
    if (a.original_terms) html += '<dt>原文の語</dt><dd>' + esc(a.original_terms) + '</dd>';
    html += '<dt>原文</dt><dd>';
    if (a.source_refs && a.source_refs.length) {
      a.source_refs.forEach(function (r) { html += refHTML(r.volume, r.row, r.source_text); });
    } else {
      html += '<span class="muted">原文に直接の寸法記載なし（復原研究の値を採用。下の根拠・外部参考を参照）</span>';
    }
    html += '</dd>';
    html += '<dt>根拠</dt><dd>' + esc(a.basis) + '</dd>';
    html += '<dt>注記</dt><dd>' + esc(a.note) + '</dd>';
    var ids = [];
    var m = (a.basis + ' ' + a.note).match(/S\d+/g) || [];
    m.forEach(function (x) { if (ids.indexOf(x) === -1) ids.push(x); });
    var refs = state.sources.filter(function (s) { return ids.indexOf(s.id) !== -1; });
    if (refs.length) {
      html += '<dt>外部参考</dt><dd><ul class="ext-list">';
      refs.forEach(function (s) {
        html += '<li>[' + esc(s.id) + '] ' + esc(s.citation) + ' <a href="' + esc(s.url) + '" target="_blank" rel="noopener">リンク</a></li>';
      });
      html += '</ul></dd>';
    }
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function showWard(id) {
    var f = state.fang.fang.filter(function (x) { return x.id === id; })[0];
    if (!f) return;
    var html = '';
    html += '<h2 class="info-title">' + esc(f.name) + '</h2>';
    html += '<p class="info-subtitle">' + esc(f.kind) + ' ／ ' + esc(f.volume) + ' 行' + f.line + '（row ' + f.row + '） ／ ' + esc(f.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + f.confidence, 'conf-' + confClass(f.confidence));
    html += f.rect ? badge('配置', 'term-original') : badge('未配置', 'status-unplaced');
    html += '</div>';
    html += '<dl>';
    html += '<dt>状態</dt><dd>' + (f.rect ? '配置（' + esc(f.grid_cell) + '、1里方眼の模式セル）' : '未配置（原文から位置を特定できない）') + '</dd>';
    if (f.aliases && f.aliases.length) html += '<dt>別名・舊名</dt><dd>' + esc(f.aliases.join('、')) + '</dd>';
    html += '<dt>原文</dt><dd>' + refHTML(f.volume, f.row, f.source_text) + '</dd>';
    html += '<dt>配置根拠</dt><dd>' + esc(f.basis) + '</dd>';
    html += '<dt>注記</dt><dd>' + esc(f.note || '—') + '</dd>';
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function makeDefaultInfo() {
    var unplaced = state.fang.unplaced.map(function (u) { return u.name + '（' + u.reason + '）'; }).join('、');
    return '<p class="info-default">区域または里坊をクリックすると、『洛陽伽藍記』の原文・位置の根拠・確度・注記を表示します。<br>ドラッグで移動、ホイールで拡大・縮小できます。<br><strong>模式図</strong>です。位置は原文の相対記載と復原研究から推定したもので、実測の境界ではありません。線種で確度を示します（実線＝高／破線＝中／点線＝低）。<br>「外郭」「内城」「宮城」「皇城」「銅駝街」などは<strong>原文に無い用語</strong>であり、その旨を各カードに注記しています。</p>' +
      '<p class="info-default" style="margin-top:6px"><strong>未配置の里坊（' + state.fang.unplaced.length + '）</strong>: ' + esc(unplaced) + '</p>';
  }

  function resetInfo() {
    clearSelection();
    els.info.innerHTML = state.defaultInfoHTML;
  }

  // ---------- events ----------
  function bindEvents() {
    // click (delegated)
    els.svg.addEventListener('click', function (evt) {
      if (state.moved) { state.moved = false; return; }
      var t = evt.target;
      var hit = t && t.closest ? t.closest('[data-type]') : null;
      if (hit) {
        selectShape(hit.getAttribute('data-type'), hit.getAttribute('data-id'));
      } else {
        resetInfo();
      }
    });
    // keyboard activation on shapes
    els.svg.addEventListener('keydown', function (evt) {
      if (evt.key !== 'Enter' && evt.key !== ' ') return;
      var t = evt.target;
      var hit = t && t.closest ? t.closest('[data-type]') : null;
      if (hit) {
        evt.preventDefault();
        selectShape(hit.getAttribute('data-type'), hit.getAttribute('data-id'));
      }
    });

    // drag pan
    els.svg.addEventListener('pointerdown', function (evt) {
      if (evt.button !== undefined && evt.button !== 0) return;
      var rect = els.svg.getBoundingClientRect();
      var v = state.view;
      state.drag = {
        pointerId: evt.pointerId,
        clientX: evt.clientX,
        clientY: evt.clientY,
        startView: { x: v.x, y: v.y, w: v.w, h: v.h },
        pxPerUnit: Math.min(rect.width / v.w, rect.height / v.h),
        moved: false
      };
      state.moved = false;
      try { els.svg.setPointerCapture(evt.pointerId); } catch (e) {}
      els.svg.classList.add('dragging');
    });
    els.svg.addEventListener('pointermove', function (evt) {
      var d = state.drag;
      if (!d || evt.pointerId !== d.pointerId) return;
      var dx = evt.clientX - d.clientX;
      var dy = evt.clientY - d.clientY;
      if (!d.moved && Math.sqrt(dx * dx + dy * dy) > 3) {
        d.moved = true;
        state.moved = true;
      }
      if (!d.moved) return;
      state.view = {
        x: d.startView.x - dx / d.pxPerUnit,
        y: d.startView.y - dy / d.pxPerUnit,
        w: d.startView.w,
        h: d.startView.h
      };
      clampView();
      applyView();
    });
    function endDrag(evt) {
      var d = state.drag;
      if (!d || (evt && evt.pointerId !== undefined && evt.pointerId !== d.pointerId)) return;
      state.drag = null;
      els.svg.classList.remove('dragging');
      try { els.svg.releasePointerCapture(d.pointerId); } catch (e) {}
    }
    els.svg.addEventListener('pointerup', endDrag);
    els.svg.addEventListener('pointercancel', endDrag);

    // wheel zoom
    els.svg.addEventListener('wheel', function (evt) {
      evt.preventDefault();
      var factor = Math.exp(evt.deltaY * 0.0015);
      zoomAt(evt.clientX, evt.clientY, factor);
    }, { passive: false });

    // toolbar
    $('zoom-in').addEventListener('click', function () {
      var r = els.svg.getBoundingClientRect();
      zoomAt(r.left + r.width / 2, r.top + r.height / 2, 0.75);
    });
    $('zoom-out').addEventListener('click', function () {
      var r = els.svg.getBoundingClientRect();
      zoomAt(r.left + r.width / 2, r.top + r.height / 2, 1 / 0.75);
    });
    $('zoom-reset').addEventListener('click', function () {
      state.view = { x: state.initialView.x, y: state.initialView.y, w: state.initialView.w, h: state.initialView.h };
      applyView();
    });

    // layers
    $('toggle-grid').addEventListener('change', function (evt) {
      if (els.gGrid) els.gGrid.style.display = evt.target.checked ? '' : 'none';
    });
    $('toggle-areas').addEventListener('change', function (evt) {
      var disp = evt.target.checked ? '' : 'none';
      if (els.gAreas) els.gAreas.style.display = disp;
      if (els.gAreaLabels) els.gAreaLabels.style.display = disp;
    });

    window.addEventListener('resize', updateScale);
  }

  function updateStats() {
    var a = state.areas, f = state.fang;
    var ac = a.summary.by_confidence;
    var s = f.summary;
    els.stats.textContent = '区域' + a.summary.areas_total + '（高' + ac['高'] + '・中' + ac['中'] + '・低' + ac['低'] + '）・里坊' + s.total +
      '（里' + s.ri + '・坊' + s.fang + ' ／ 配置' + s.placed + '・未配置' + s.unplaced + '）';
  }

  function showError(msg) {
    els.loading.hidden = false;
    els.loading.classList.add('error');
    els.loading.textContent = msg;
  }

  async function init() {
    els.svg = $('map');
    els.loading = $('loading');
    els.info = $('info');
    els.stats = $('stats');
    els.scaleLine = $('scale-line');
    els.scaleLabel = $('scale-label');

    try {
      var results = await Promise.all([
        fetch('data/areas.json', { cache: 'no-cache' }),
        fetch('data/fang.json', { cache: 'no-cache' })
      ]);
      if (!results[0].ok) throw new Error('data/areas.json の読み込みに失敗（HTTP ' + results[0].status + '）');
      if (!results[1].ok) throw new Error('data/fang.json の読み込みに失敗（HTTP ' + results[1].status + '）');
      state.areas = await results[0].json();
      state.fang = await results[1].json();
    } catch (e) {
      showError('データを読み込めませんでした: ' + e.message);
      return;
    }
    state.sources = state.areas.sources || [];

    var ext = state.areas.coordinate_system.view_extent;
    state.extent = { x0: ext.x0, y0: ext.y0, x1: ext.x1, y1: ext.y1 };
    state.initialView = { x: ext.x0, y: ext.y0, w: ext.x1 - ext.x0, h: ext.y1 - ext.y0 };
    state.view = { x: ext.x0, y: ext.y0, w: state.initialView.w, h: state.initialView.h };

    render();
    state.defaultInfoHTML = makeDefaultInfo();
    els.info.innerHTML = state.defaultInfoHTML;
    updateStats();
    bindEvents();
    applyView();
    els.loading.hidden = true;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
