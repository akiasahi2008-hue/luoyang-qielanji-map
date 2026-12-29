/* 洛陽ミクロGIS — Phase 2（区域・里坊・施設マーカー・カード・検索・人物逸話）
   Phase 1 最小表示（唐長安ミクロGISの表示方式を踏襲）に Phase 2 機能を追加。
   データ: data/areas.json（区域13）、data/fang.json（里坊45）、data/places.json（施設180）、data/episodes.json（人物・逸話24）。 */
(function () {
  'use strict';

  var SVGNS = 'http://www.w3.org/2000/svg';
  var MIN_VIEW_W = 1200;
  var MAX_VIEW_W_FACTOR = 1.6;
  var OVERVIEW_ALL_THRESHOLD = 7000; // これより広い表示では 高＋中 のみ表示
  var LABEL_THRESHOLD = 2800;

  var KIND_META = {
    '寺': { icon: '寺', color: '#b07d14' },
    '宮殿': { icon: '宮', color: '#8a4b2a' },
    '台閣': { icon: '台', color: '#7259a6' },
    '官署': { icon: '官', color: '#3f6d8e' },
    '礼制': { icon: '礼', color: '#b04b5a' },
    '邸宅': { icon: '宅', color: '#a35d3b' },
    '門': { icon: '門', color: '#5b6b73' },
    '池園': { icon: '池', color: '#3f8f7a' },
    '橋': { icon: '橋', color: '#6b7f8c' },
    '水利': { icon: '水', color: '#2f6f8f' },
    'その他': { icon: '他', color: '#6f675c' }
  };

  // 水系ラベルの模式位置（x,y,rotate）。線形は data/water.json の geometry。
  var WATER_LABEL_POS = {
    'water-luoshu': { x: -1600.0, y: 4180.0, rotate: 0 },
    'water-gushui': { x: -3700.0, y: -2280.0, rotate: 0 },
    'water-yangqu': { x: 3550.0, y: -630.0, rotate: 0 },
    'water-zhangfanggou': { x: -5135.0, y: -1000.0, rotate: -90 },
    'water-zhaiqiang': { x: 1000.0, y: -1700.0, rotate: 0 }
  };

  var state = {
    areas: null,
    fang: null,
    places: null,
    episodes: null,
    streets: null,
    water: null,
    linearLabels: { streets: [], water: [] },
    sources: [],
    episodesByFacility: {},
    markers: {},
    view: null,
    initialView: null,
    extent: null,
    selected: null,
    defaultInfoHTML: '',
    drag: null,
    moved: false,
    suppressClick: false,
    searchIndex: null,
    searchFlat: [],
    searchActive: -1,
    searchTimer: null,
    visibleCount: 0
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

  function kindMeta(kind) {
    return KIND_META[kind] || KIND_META['その他'];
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
    updateMarkerScaleAndVisibility();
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
    state.view = { x: pt.x - rx * newW, y: pt.y - ry * newH, w: newW, h: newH };
    clampView();
    applyView();
  }

  function focusRect(r, minW, pad) {
    var init = state.initialView;
    var targetW = clamp(Math.max((r.w || r.width) * (pad || 1.8), minW || 1800), MIN_VIEW_W, init.w);
    var targetH = targetW * (init.h / init.w);
    var cx = (r.x !== undefined ? r.x : r.cx) + (r.w !== undefined ? r.w / 2 : 0);
    var cy = (r.y !== undefined ? r.y : r.cy) + (r.h !== undefined ? r.h / 2 : 0);
    state.view = { x: cx - targetW / 2, y: cy - targetH / 2, w: targetW, h: targetH };
    clampView();
    applyView();
  }

  function updateScale() {
    var v = state.view;
    var rect = els.svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    var pxPerUnit = Math.min(rect.width / v.w, rect.height / v.h);
    var targetPx = 110;
    var raw = targetPx / pxPerUnit;
    var steps = [50, 100, 200, 300, 500, 1000, 2000, 3000, 5000, 10000];
    var chosen = steps[0];
    for (var i = 0; i < steps.length; i++) {
      if (steps[i] <= raw * 1.6) chosen = steps[i];
    }
    var widthPx = chosen * pxPerUnit;
    els.scaleLine.style.width = Math.max(20, Math.round(widthPx)) + 'px';
    els.scaleLabel.textContent = chosen >= 1000 ? (chosen / 1000) + ' km' : chosen + ' m';
  }

  function updateMarkerScaleAndVisibility() {
    var vw = state.view.w;
    var r = clamp(vw * 0.0072, 24, 95);
    var showAll = vw <= OVERVIEW_ALL_THRESHOLD;
    var showLabels = vw <= LABEL_THRESHOLD;
    var labelFont = clamp(vw * 0.015, 34, 64);
    var byConf = { '高': 0, '中': 0, '低': 0 };
    var visible = 0;
    var candidates = [];
    var confRank = { '高': 0, '中': 1, '低': 2 };
    for (var id in state.markers) {
      if (!Object.prototype.hasOwnProperty.call(state.markers, id)) continue;
      var m = state.markers[id];
      var show = showAll || m.conf !== '低';
      m.g.style.display = show ? '' : 'none';
      m.label.style.display = 'none';
      if (!show) continue;
      visible++;
      byConf[m.conf] = (byConf[m.conf] || 0) + 1;
      m.hit.setAttribute('r', (r * 2.1).toFixed(1));
      m.dot.setAttribute('r', r.toFixed(1));
      m.glyph.setAttribute('font-size', (r * 1.12).toFixed(1));
      m.label.setAttribute('x', m.x.toFixed(1));
      m.label.setAttribute('y', (m.y + r + labelFont * 1.05).toFixed(1));
      m.label.setAttribute('font-size', labelFont.toFixed(1));
      if (showLabels) candidates.push(m);
    }
    // ラベルの重なりを間引く（高→中→低、寺を優先）
    if (candidates.length) {
      candidates.sort(function (a, b) {
        return (confRank[a.conf] - confRank[b.conf]) ||
          ((a.kind === '寺' ? 0 : 1) - (b.kind === '寺' ? 0 : 1)) ||
          (a.y - b.y) || (a.x - b.x);
      });
      var boxes = [];
      var lh = labelFont * 1.16;
      for (var i = 0; i < candidates.length; i++) {
        var c = candidates[i];
        var lw = Math.max(labelFont, c.name.length * labelFont * 0.98 + 6);
        var lx = c.x, ly = c.y + r + labelFont * 1.05;
        var box = { x0: lx - lw / 2, x1: lx + lw / 2, y0: ly - labelFont * 0.92, y1: ly + lh * 0.24 };
        var clash = false;
        for (var j = 0; j < boxes.length; j++) {
          var b = boxes[j];
          if (!(box.x1 < b.x0 || b.x1 < box.x0 || box.y1 < b.y0 || b.y1 < box.y0)) { clash = true; break; }
        }
        if (clash) continue;
        boxes.push(box);
        c.label.style.display = '';
      }
    }
    state.visibleCount = visible;
    if (els.zoomLegend) {
      var total = state.places.summary.by_status['配置'];
      var txt = '表示: ' + visible + '/' + total + '施設（高' + byConf['高'] + '・中' + byConf['中'] + '・低' + byConf['低'] + '）';
      if (!showAll) txt += '（拡大で低を表示）';
      txt += ' ／ 郭外14・未配置3は地図外';
      els.zoomLegend.textContent = txt;
    }
    updateLinearLabels(vw);
  }

  function updateLinearLabels(vw) {
    var streetFont = clamp(vw * 0.0072, 26, 78);
    var waterFont = clamp(vw * 0.0105, 32, 108);
    var showStreetLabels = vw <= 6500;
    (state.linearLabels.streets || []).forEach(function (it) {
      it.el.style.display = showStreetLabels ? '' : 'none';
      it.el.setAttribute('font-size', streetFont.toFixed(1));
    });
    (state.linearLabels.water || []).forEach(function (it) {
      it.el.style.display = '';
      it.el.setAttribute('font-size', waterFont.toFixed(1));
    });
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
    var gStreets = svgEl('g', { id: 'layer-streets', class: 'layer-streets' }, svg);
    var gWater = svgEl('g', { id: 'layer-water', class: 'layer-water' }, svg);
    var gPlaces = svgEl('g', { id: 'layer-places', class: 'layer-places' }, svg);
    var gAreaLabels = svgEl('g', { id: 'layer-area-labels' }, svg);
    var gWardLabels = svgEl('g', { id: 'layer-ward-labels' }, svg);
    var gStreetLabels = svgEl('g', { id: 'layer-street-labels' }, svg);
    var gWaterLabels = svgEl('g', { id: 'layer-water-labels' }, svg);
    var gPlaceLabels = svgEl('g', { id: 'layer-place-labels' }, svg);
    var gOrigin = svgEl('g', { id: 'layer-origin' }, svg);

    // base shapes
    state.areas.areas.forEach(function (a) {
      if (a.id === 'area-outer') svgEl('rect', { x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h, class: 'outer-base' }, gBase);
      if (a.id === 'area-outer-south') svgEl('rect', { x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h, class: 'outer-base south' }, gBase);
    });

    // 1-li grid
    var g = state.fang.grid;
    var li = g.li_m;
    drawGrid(gGrid, g.outer, li);
    drawGrid(gGrid, g.south, li);

    // outer walls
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

    // wards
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

    // streets & water (T3-1)
    renderStreets(gStreets, gStreetLabels);
    renderWater(gWater, gWaterLabels);

    // facility markers (placed only)
    state.markers = {};
    state.places.places.forEach(function (p) {
      if (p.status !== '配置' || p.x === null || p.y === null) return;
      var meta = kindMeta(p.kind);
      var gEl = svgEl('g', {
        class: 'place-marker conf-' + confClass(p.confidence),
        'data-type': 'facility', 'data-id': p.id, 'data-kind': p.kind, 'data-conf': p.confidence,
        tabindex: '0', role: 'button',
        'aria-label': p.name + '（' + p.kind + '・' + p.subtype + '・確度' + p.confidence + '）'
      }, gPlaces);
      var hit = svgEl('circle', { cx: p.x, cy: p.y, r: 90, class: 'place-hit' }, gEl);
      var dot = svgEl('circle', { cx: p.x, cy: p.y, r: 42, class: 'place-dot', fill: meta.color }, gEl);
      var glyph = svgEl('text', { x: p.x, y: p.y, 'font-size': 46, class: 'place-glyph' }, gEl);
      glyph.textContent = meta.icon;
      svgEl('title', null, gEl).textContent = p.name + '（' + p.kind + '・' + p.subtype + '・確度' + p.confidence + '）';
      var label = svgEl('text', {
        x: p.x, y: p.y, 'font-size': 40, class: 'place-label', 'data-label-id': p.id
      }, gPlaceLabels);
      label.textContent = p.name;
      label.style.display = 'none';
      state.markers[p.id] = { g: gEl, hit: hit, dot: dot, glyph: glyph, label: label, x: p.x, y: p.y, conf: p.confidence, kind: p.kind, name: p.name };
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

    // origin marker
    var s = 55;
    svgEl('line', { x1: -s, y1: 0, x2: s, y2: 0, class: 'origin-mark' }, gOrigin);
    svgEl('line', { x1: 0, y1: -s, x2: 0, y2: s, class: 'origin-mark' }, gOrigin);
    svgEl('text', { x: 42, y: 128, class: 'origin-label' }, gOrigin).textContent = '原点: 宮前閶闔門';

    els.gGrid = gGrid;
    els.gAreas = gAreas;
    els.gAreaLabels = gAreaLabels;
    els.gStreets = gStreets;
    els.gWater = gWater;
    els.gStreetLabels = gStreetLabels;
    els.gWaterLabels = gWaterLabels;
    els.gPlaces = gPlaces;
    els.gPlaceLabels = gPlaceLabels;
  }

  function renderStreets(gLayer, gLabels) {
    state.linearLabels.streets = [];
    state.streets.streets.forEach(function (s) {
      var g = s.geometry;
      if (g.type !== 'line') return;
      var grp = svgEl('g', {
        class: 'street conf-' + confClass(s.confidence),
        'data-type': 'street', 'data-id': s.id, tabindex: '0', role: 'button',
        'aria-label': s.name + '（街路・幅' + s.width_m + 'm・確度' + s.confidence + '）'
      }, gLayer);
      var hitW = Math.max((s.width_m || 30) + 110, 150);
      svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, 'stroke-width': hitW, class: 'street-hit' }, grp);
      svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, 'stroke-width': s.width_m || 30, class: 'street-band' }, grp);
      svgEl('title', null, grp).textContent = s.name + '（幅' + s.width_m + 'm・確度' + s.confidence + '）';
      var mx = (g.x1 + g.x2) / 2, my = (g.y1 + g.y2) / 2;
      var vertical = Math.abs(g.x1 - g.x2) < 1e-6;
      var lb = svgEl('text', {
        x: vertical ? mx + 80 : mx, y: vertical ? my : my - 55,
        'font-size': 60, class: 'street-label', 'data-label-id': s.id
      }, gLabels);
      if (vertical) lb.setAttribute('transform', 'rotate(-90 ' + (mx + 80) + ' ' + my + ')');
      lb.textContent = s.short_name || s.name;
      lb.style.display = 'none';
      state.linearLabels.streets.push({ el: lb, id: s.id });
    });
  }

  function renderWater(gLayer, gLabels) {
    state.linearLabels.water = [];
    state.water.water.forEach(function (w) {
      var g = w.geometry;
      var grp = svgEl('g', {
        class: 'water conf-' + confClass(w.confidence),
        'data-type': 'water', 'data-id': w.id, tabindex: '0', role: 'button',
        'aria-label': w.name + '（水系・' + w.kind + '・確度' + w.confidence + '）'
      }, gLayer);
      if (g.type === 'polyline') {
        var pts = g.points.map(function (p) { return p[0] + ',' + p[1]; }).join(' ');
        var hitW = Math.max((w.width_m || 30) + 110, 140);
        svgEl('polyline', { points: pts, fill: 'none', 'stroke-width': hitW, class: 'water-hit' }, grp);
        svgEl('polyline', { points: pts, 'stroke-width': w.width_m || 30, class: 'water-line' }, grp);
      } else if (g.type === 'ellipse') {
        svgEl('ellipse', { cx: g.cx, cy: g.cy, rx: g.rx, ry: g.ry, class: 'water-hit pond' }, grp);
        svgEl('ellipse', { cx: g.cx, cy: g.cy, rx: g.rx, ry: g.ry, class: 'water-pond' }, grp);
      }
      svgEl('title', null, grp).textContent = w.name + '（' + w.kind + '・確度' + w.confidence + '）';
      var pos = WATER_LABEL_POS[w.id] || (g.type === 'ellipse' ? { x: g.cx, y: g.cy, rotate: 0 } : { x: g.points[0][0], y: g.points[0][1], rotate: 0 });
      var attrs = { x: pos.x, y: pos.y, 'font-size': 60, class: 'water-label', 'data-label-id': w.id };
      if (pos.rotate) attrs.transform = 'rotate(' + pos.rotate + ' ' + pos.x + ' ' + pos.y + ')';
      var lb = svgEl('text', attrs, gLabels);
      lb.textContent = w.name;
      state.linearLabels.water.push({ el: lb, id: w.id });
    });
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
    if (type === 'area') showArea(id);
    else if (type === 'fang') showWard(id);
    else if (type === 'facility') showFacility(id);
    else if (type === 'street') showStreet(id);
    else if (type === 'water') showWater(id);
    els.info.scrollTop = 0;
  }

  function badge(text, cls) {
    return '<span class="info-badge ' + cls + '">' + esc(text) + '</span>';
  }

  function refHTML(volume, row, quote) {
    return '<div class="source-ref"><span class="src-meta">' + esc(volume) + ' 行' + (row + 3) + '（row ' + row + '） ／ ' +
      '<a href="' + transLink(volume, row) + '" target="_blank" rel="noopener">和訳 ' + esc(volume) + ' #row-' + row + '</a></span>' +
      '<span class="source-text">「' + esc(quote) + '」</span></div>';
  }

  function kindChipHTML(kind, chipClass) {
    var m = kindMeta(kind);
    return '<span class="kind-chip ' + (chipClass || 'chip-card') + '" style="background:' + m.color + '">' + esc(m.icon) + '</span>';
  }

  function placedFacilities() {
    return state.places.places.filter(function (p) { return p.status === '配置' && p.x !== null && p.y !== null; });
  }

  function facilitiesInRect(r) {
    return placedFacilities().filter(function (p) {
      return p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h;
    });
  }

  function relatedListHTML(r, label, limit) {
    var list = facilitiesInRect(r);
    if (!list.length) return '<dt>' + esc(label) + '</dt><dd><span class="muted">なし</span></dd>';
    var lim = limit || 30;
    var html = '<dt>' + esc(label) + '（' + list.length + '）</dt><dd><ul class="rel-list">';
    list.slice(0, lim).forEach(function (p) {
      var m = kindMeta(p.kind);
      html += '<li><button type="button" class="rel-btn" data-fid="' + esc(p.id) + '">' +
        '<span class="rel-kind-dot" style="background:' + m.color + '"></span>' +
        '<span>' + esc(p.name) + '</span><span class="muted">（' + esc(p.kind) + '・確度' + esc(p.confidence) + '）</span></button></li>';
    });
    if (list.length > lim) html += '<li class="muted">ほか' + (list.length - lim) + '件（検索で表示）</li>';
    html += '</ul></dd>';
    return html;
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
    if (a.id !== 'area-outer') html += relatedListHTML(a.rect, '区域内の施設', 35);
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
    if (f.rect) html += relatedListHTML(f.rect, 'この里坊セル内の施設', 20);
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function showFacility(id) {
    var p = state.places.places.filter(function (x) { return x.id === id; })[0];
    if (!p) return;
    var html = '';
    html += '<h2 class="info-title">' + kindChipHTML(p.kind, 'chip-card') + esc(p.name) + '</h2>';
    html += '<p class="info-subtitle">' + esc(p.kind) + '・' + esc(p.subtype) + ' ／ ' + esc(p.volume) + ' 行' + p.line + '（row ' + p.row + '） ／ ' + esc(p.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + p.confidence, 'conf-' + confClass(p.confidence));
    if (p.status === '配置') html += badge('配置', 'term-original');
    else if (p.status === '未配置') html += badge('未配置', 'status-unplaced');
    else html += badge('郭外（不在數限）', 'term-absent');
    if (p.kind === '寺' && p.subtype) html += badge(p.subtype, 'term-original');
    html += '</div>';
    html += '<dl>';
    if (p.status === '配置') {
      html += '<dt>状態</dt><dd>配置（x ' + fmtNum(p.x) + 'm, y ' + fmtNum(p.y) + 'm）</dd>';
    } else if (p.status === '郭外') {
      html += '<dt>状態</dt><dd>郭外（地図外・マーカーなし）<br><span class="muted">巻5 r58 に「如此之寺，既郭外，不在數限」と明記。一覧・検索のみ。</span></dd>';
    } else {
      html += '<dt>状態</dt><dd>未配置（原文から位置を特定できない）</dd>';
    }
    var belong = [p.area, p.ward].filter(Boolean).join(' ／ ');
    html += '<dt>所属</dt><dd>' + esc(belong || '—') + '</dd>';
    html += '<dt>原文</dt><dd>' + refHTML(p.volume, p.row, p.source_text) + '</dd>';
    if (p.pos_text) html += '<dt>位置表現</dt><dd>' + esc(p.pos_text) + '</dd>';
    html += '<dt>配置根拠</dt><dd>' + esc(p.basis) + '</dd>';
    html += '<dt>注記</dt><dd>' + esc(p.note || '—') + '</dd>';
    var eps = state.episodesByFacility[p.id] || [];
    if (eps.length) {
      html += '<dt>人物・逸話</dt><dd>';
      eps.forEach(function (e) {
        html += '<div class="episode"><div class="episode-title"><span class="episode-tag cat-' + esc(e.category) + '">' + esc(e.category) + '</span>' + esc(e.title) + '</div>';
        html += '<div class="episode-meta">' + (e.persons && e.persons.length ? '人物: ' + esc(e.persons.join('、')) + ' ／ ' : '') +
          '<a href="' + transLink(e.volume, e.row) + '" target="_blank" rel="noopener">' + esc(e.volume) + ' 行' + e.line + ' #row-' + e.row + '</a></div>';
        html += '<div class="episode-quote">「' + esc(e.source_text) + '」</div>';
        html += '<div class="episode-summary">' + esc(e.summary) + '</div></div>';
      });
      html += '</dd>';
    }
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function linearRefsHTML(refs) {
    var html = '';
    refs.forEach(function (r) { html += refHTML(r.volume, r.row, r.source_text); });
    return html;
  }

  function geomBBox(g) {
    var pts = [];
    if (g.type === 'line') pts = [[g.x1, g.y1], [g.x2, g.y2]];
    else if (g.type === 'polyline') pts = g.points;
    else if (g.type === 'ellipse') pts = [[g.cx - g.rx, g.cy - g.ry], [g.cx + g.rx, g.cy + g.ry]];
    var xs = pts.map(function (p) { return p[0]; }), ys = pts.map(function (p) { return p[1]; });
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
  }

  function showStreet(id) {
    var s = state.streets.streets.filter(function (x) { return x.id === id; })[0];
    if (!s) return;
    var html = '';
    html += '<h2 class="info-title">' + esc(s.name) + '</h2>';
    html += '<p class="info-subtitle">街路 ／ 幅 ' + esc(s.width_m) + 'm ／ ' + esc(s.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + s.confidence, 'conf-' + confClass(s.confidence));
    html += badge(s.term_status === '原文表記' ? '原文表記' : '原文表記＋通称注記', s.term_status === '原文表記' ? 'term-original' : 'term-absent');
    html += '</div>';
    html += '<dl>';
    html += '<dt>幅（採用）</dt><dd>' + esc(s.width_m) + 'm<br><span class="muted">' + esc(s.width_basis) + '</span></dd>';
    html += '<dt>長さ（模式）</dt><dd>' + fmtNum(s.length_m) + 'm</dd>';
    var g = s.geometry;
    if (g.type === 'line') html += '<dt>端点</dt><dd>(' + fmtNum(g.x1) + ', ' + fmtNum(g.y1) + ') → (' + fmtNum(g.x2) + ', ' + fmtNum(g.y2) + ')</dd>';
    if (s.original_terms) html += '<dt>原文の語</dt><dd>' + esc(s.original_terms) + '</dd>';
    if (s.aliases && s.aliases.length) html += '<dt>別名・注記</dt><dd>' + esc(s.aliases.join('、')) + '</dd>';
    html += '<dt>原文</dt><dd>' + linearRefsHTML(s.source_refs) + '</dd>';
    html += '<dt>根拠</dt><dd>' + esc(s.basis) + '</dd>';
    html += '<dt>注記</dt><dd>' + esc(s.note || '—') + '</dd>';
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function showWater(id) {
    var w = state.water.water.filter(function (x) { return x.id === id; })[0];
    if (!w) return;
    var html = '';
    html += '<h2 class="info-title">' + esc(w.name) + '</h2>';
    html += '<p class="info-subtitle">水系・' + esc(w.kind) + ' ／ ' + esc(w.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + w.confidence, 'conf-' + confClass(w.confidence)) + badge('推定経路（破線）', 'term-absent') + '</div>';
    html += '<dl>';
    if (w.width_m !== null && w.width_m !== undefined) html += '<dt>幅（模式）</dt><dd>' + esc(w.width_m) + 'm<br><span class="muted">' + esc(w.width_basis) + '</span></dd>';
    if (w.length_m !== null && w.length_m !== undefined) html += '<dt>延長（模式）</dt><dd>' + fmtNum(w.length_m) + 'm</dd>';
    else html += '<dt>形状</dt><dd>楕円（模式） ' + esc(w.geometry.rx) + '×' + esc(w.geometry.ry) + 'm</dd>';
    if (w.original_terms) html += '<dt>原文の語</dt><dd>' + esc(w.original_terms) + '</dd>';
    if (w.aliases && w.aliases.length) html += '<dt>別名</dt><dd>' + esc(w.aliases.join('、')) + '</dd>';
    html += '<dt>原文</dt><dd>' + linearRefsHTML(w.source_refs) + '</dd>';
    html += '<dt>根拠</dt><dd>' + esc(w.basis) + '</dd>';
    html += '<dt>注記</dt><dd>' + esc(w.note || '—') + '</dd>';
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function makeDefaultInfo() {
    var unplacedWards = state.fang.unplaced.map(function (u) { return u.name + '（' + u.reason + '）'; }).join('、');
    var unplacedFac = state.places.summary.unplaced.map(function (u) { return u.name; }).join('、');
    return '<p class="info-default">区域・里坊・施設マーカー・街路・水系をクリックすると、原文・確度・根拠・注記・人物逸話を表示します。ドラッグ移動／ホイール拡大、上部の検索（異体字吸収）で施設・人物・街路・水系を探せます。<br><strong>模式図</strong>です（位置・線形は推定、線種: 実線=高／破線=中／点線=低。マーカーは拡大で間引き: 高＋中→全施設。街路は採用幅の帯、水系は推定経路の破線）。「外郭」「内城」「宮城」「銅駝街」などは<strong>原文に無い用語</strong>として注記しています。</p>' +
      '<p class="info-default" style="margin-top:5px"><strong>未配置の里坊（' + state.fang.unplaced.length + '）</strong>: ' + esc(unplacedWards) + '</p>' +
      '<p class="info-default" style="margin-top:4px"><strong>未配置の施設（' + state.places.summary.unplaced.length + '）</strong>: ' + esc(unplacedFac) + '（原文に「城內」「城西」とのみ）</p>' +
      '<p class="info-default" style="margin-top:4px"><strong>郭外14寺</strong>は「不在數限」として地図外（検索でカード表示）。</p>';
  }

  function resetInfo() {
    clearSelection();
    els.info.innerHTML = state.defaultInfoHTML;
  }

  // ---------- search ----------
  function buildSearchIndex() {
    var norm = window.LuoyangSearchNorm.normalize;
    var idx = { facilities: [], episodes: [], areas: [], wards: [], streets: [], water: [] };
    state.places.places.forEach(function (p) {
      idx.facilities.push({
        type: 'facility', id: p.id, name: p.name, nameN: norm(p.name),
        text: norm([p.kind, p.subtype, p.ward, p.area, p.pos_text, p.note, p.basis, p.source_text].join(' ')),
        sub: [p.kind, p.subtype, p.volume + ' 行' + p.line, p.ward || p.area, p.status === '配置' ? '' : p.status].filter(Boolean).join('・'),
        obj: p
      });
    });
    state.episodes.episodes.forEach(function (e) {
      idx.episodes.push({
        type: 'episode', id: e.id, facilityId: e.facility_id, name: e.title, nameN: norm(e.title),
        text: norm([e.category, e.facility_name, (e.persons || []).join(' '), e.summary, e.source_text].join(' ')),
        sub: e.category + '・' + (e.persons && e.persons.length ? e.persons.join('、') + '・' : '') + e.facility_name,
        obj: e
      });
    });
    state.areas.areas.forEach(function (a) {
      idx.areas.push({
        type: 'area', id: a.id, name: a.name, nameN: norm(a.name),
        text: norm([a.kind, a.original_terms || '', a.note, a.basis].join(' ')),
        sub: '区域・' + a.kind + '・確度' + a.confidence, obj: a
      });
    });
    state.fang.fang.forEach(function (f) {
      idx.wards.push({
        type: 'ward', id: f.id, name: f.name, nameN: norm(f.name),
        text: norm([f.kind, (f.aliases || []).join(' '), f.note, f.basis, f.source_text].join(' ')),
        sub: f.kind + '・' + f.volume + ' 行' + f.line + '・' + f.status + (f.aliases && f.aliases.length ? '・別名 ' + f.aliases.join('、') : ''),
        obj: f
      });
    });
    state.streets.streets.forEach(function (s) {
      idx.streets.push({
        type: 'street', id: s.id, name: s.name, nameN: norm(s.name + ' ' + (s.aliases || []).join(' ')),
        text: norm([s.original_terms, (s.aliases || []).join(' '), s.note, s.basis, (s.source_refs || []).map(function (r) { return r.source_text; }).join(' ')].join(' ')),
        sub: '街路・幅' + s.width_m + 'm・確度' + s.confidence + ((s.aliases || []).length ? '・別名 ' + s.aliases.join('、') : ''),
        obj: s
      });
    });
    state.water.water.forEach(function (w) {
      idx.water.push({
        type: 'water', id: w.id, name: w.name, nameN: norm(w.name + ' ' + (w.aliases || []).join(' ')),
        text: norm([w.kind, w.original_terms, (w.aliases || []).join(' '), w.note, w.basis, (w.source_refs || []).map(function (r) { return r.source_text; }).join(' ')].join(' ')),
        sub: '水系・' + w.kind + '・確度' + w.confidence + ((w.aliases || []).length ? '・別名 ' + w.aliases.join('、') : ''),
        obj: w
      });
    });
    state.searchIndex = idx;
  }

  function searchMatches(item, tokens) {
    for (var i = 0; i < tokens.length; i++) {
      var t = tokens[i];
      if (item.nameN.indexOf(t) === -1 && item.text.indexOf(t) === -1) return false;
    }
    return true;
  }

  function searchScore(item, qn, firstToken) {
    if (item.nameN === qn) return 0;
    if (item.nameN.indexOf(qn) === 0) return 1;
    if (item.nameN.indexOf(firstToken) === 0) return 2;
    if (item.nameN.indexOf(qn) !== -1) return 3;
    var pos = item.text.indexOf(firstToken);
    return pos >= 0 ? 4 + Math.min(pos / 1000, 1) : 5;
  }

  function runSearch(raw) {
    var norm = window.LuoyangSearchNorm.normalize;
    var qn = norm(raw || '').trim();
    if (!qn) return null;
    var tokens = qn.split(/\s+/).filter(Boolean);
    var first = tokens[0];
    var idx = state.searchIndex;
    function group(arr, limit) {
      var hits = arr.filter(function (it) { return searchMatches(it, tokens); });
      hits.sort(function (a, b) {
        var d = searchScore(a, qn, first) - searchScore(b, qn, first);
        if (Math.abs(d) > 1e-9) return d;
        return a.name.length - b.name.length || a.name.localeCompare(b.name, 'ja');
      });
      return { total: hits.length, hits: hits.slice(0, limit) };
    }
    return {
      facilities: group(idx.facilities, 10),
      episodes: group(idx.episodes, 8),
      areas: group(idx.areas, 5),
      wards: group(idx.wards, 8),
      streets: group(idx.streets, 6),
      water: group(idx.water, 5)
    };
  }

  function renderSearch() {
    var raw = els.searchInput.value;
    var res = runSearch(raw);
    els.searchFlat = [];
    state.searchActive = -1;
    if (!res) {
      els.searchResults.hidden = true;
      els.searchResults.innerHTML = '';
      return;
    }
    var html = '';
    function esc2(s) { return esc(s); }
    function addGroup(label, g, markClass, markText, type) {
      if (!g.total) return;
      html += '<div class="search-group-label">' + esc2(label) + '（' + g.total + '）</div>';
      g.hits.forEach(function (it) {
        var idx = state.searchFlat.length;
        var mark = '';
        if (type === 'facility') {
          var m = kindMeta(it.obj.kind);
          mark = '<span class="search-mark" style="background:' + m.color + '">' + esc(m.icon) + '</span>';
        } else {
          mark = '<span class="search-mark" style="background:' + markClass + '">' + esc(markText) + '</span>';
        }
        var attrs = 'data-idx="' + idx + '" data-rtype="' + type + '" data-id="' + esc(it.id) + '"' + (it.facilityId ? ' data-fid="' + esc(it.facilityId) + '"' : '');
        html += '<button type="button" class="search-result" role="option" ' + attrs + '>' + mark +
          '<span class="search-text"><span class="search-name">' + esc(it.name) + '</span><span class="search-sub">' + esc(it.sub) + '</span></span></button>';
        state.searchFlat.push(it);
      });
      if (g.total > g.hits.length) html += '<p class="search-more">ほか' + (g.total - g.hits.length) + '件（語を追加して絞り込めます）</p>';
    }
    addGroup('施設', res.facilities, '', '', 'facility');
    addGroup('人物・逸話', res.episodes, '#7a3e5c', '話', 'episode');
    addGroup('区域', res.areas, '#7c6449', '区', 'area');
    addGroup('里坊', res.wards, '#8b6d3f', '坊', 'ward');
    addGroup('街路', res.streets, '#8b6d3f', '街', 'street');
    addGroup('水系', res.water, '#2f6f8f', '水', 'water');
    if (!state.searchFlat.length) {
      html = '<p class="search-empty">該当なし。新字体・異体字（例: 竜/龍、徳/德、恵/惠、仏/佛、巻/卷）は吸収して検索します。施設名・人物名・里坊名・原文語の一部でお試しください。</p>';
    }
    els.searchResults.innerHTML = html;
    els.searchResults.hidden = false;
  }

  function activateSearchItem(i) {
    var items = els.searchResults.querySelectorAll('.search-result');
    if (!items.length) return;
    state.searchActive = clamp(i, 0, items.length - 1);
    items.forEach(function (b, j) { b.classList.toggle('active', j === state.searchActive); });
    var act = items[state.searchActive];
    if (act && act.scrollIntoView) act.scrollIntoView({ block: 'nearest' });
  }

  function selectSearchResult(btn) {
    var type = btn.getAttribute('data-rtype');
    var id = btn.getAttribute('data-id');
    var fid = btn.getAttribute('data-fid');
    els.searchResults.hidden = true;
    if (type === 'facility') {
      focusFacility(id);
    } else if (type === 'episode') {
      focusFacility(fid);
    } else if (type === 'area') {
      var a = state.areas.areas.filter(function (x) { return x.id === id; })[0];
      if (a) {
        if (a.id === 'area-outer') {
          state.view = { x: state.initialView.x, y: state.initialView.y, w: state.initialView.w, h: state.initialView.h };
          applyView();
        } else {
          focusRect(a.rect, 1800, 1.5);
        }
        selectShape('area', id);
      }
    } else if (type === 'ward') {
      var f = state.fang.fang.filter(function (x) { return x.id === id; })[0];
      if (f) {
        if (f.rect) focusRect(f.rect, 1800, 1.8);
        selectShape('fang', id);
      }
    } else if (type === 'street') {
      focusLinear('street', id);
    } else if (type === 'water') {
      focusLinear('water', id);
    }
  }

  function focusLinear(type, id) {
    var obj = type === 'street'
      ? state.streets.streets.filter(function (x) { return x.id === id; })[0]
      : state.water.water.filter(function (x) { return x.id === id; })[0];
    if (!obj) return;
    var b = geomBBox(obj.geometry);
    var init = state.initialView;
    var targetW = clamp(Math.max(b.w, b.h) * 1.6 + 500, 1800, init.w);
    var targetH = targetW * (init.h / init.w);
    state.view = { x: b.x + b.w / 2 - targetW / 2, y: b.y + b.h / 2 - targetH / 2, w: targetW, h: targetH };
    clampView();
    applyView();
    selectShape(type, id);
  }

  function focusFacility(id) {
    var p = state.places.places.filter(function (x) { return x.id === id; })[0];
    if (!p) return;
    if (p.status === '配置' && p.x !== null && p.x !== null) {
      if (state.view.w > 4200) {
        var init = state.initialView;
        var targetW = 3200;
        var targetH = targetW * (init.h / init.w);
        state.view = { x: p.x - targetW / 2, y: p.y - targetH / 2, w: targetW, h: targetH };
        clampView();
        applyView();
      }
    }
    selectShape('facility', id);
  }

  // ---------- legend ----------
  function buildKindLegend() {
    if (!els.kindLegend) return;
    var html = '';
    state.places.kinds.forEach(function (k) {
      var m = kindMeta(k);
      var n = state.places.summary.by_kind[k] || 0;
      html += '<div class="legend-row kind-legend-row"><span class="kind-chip chip-legend" style="background:' + m.color + '">' + esc(m.icon) + '</span><span class="kind-legend-label">' + esc(k) + ' ' + n + '</span></div>';
    });
    els.kindLegend.innerHTML = html;
  }

  // ---------- events ----------
  function bindEvents() {
    els.svg.addEventListener('click', function (evt) {
      // ドラッグ直後に発生する click は選択・リセットに使わない（誤表示・誤リセット防止）
      if (state.suppressClick) { state.suppressClick = false; state.moved = false; return; }
      state.moved = false;
      var t = evt.target;
      var hit = t && t.closest ? t.closest('[data-type]') : null;
      if (hit) selectShape(hit.getAttribute('data-type'), hit.getAttribute('data-id'));
      else resetInfo();
    });
    els.svg.addEventListener('keydown', function (evt) {
      if (evt.key !== 'Enter' && evt.key !== ' ') return;
      var t = evt.target;
      var hit = t && t.closest ? t.closest('[data-type]') : null;
      if (hit) {
        evt.preventDefault();
        selectShape(hit.getAttribute('data-type'), hit.getAttribute('data-id'));
      }
    });

    // info panel: related facility buttons
    els.info.addEventListener('click', function (evt) {
      var b = evt.target.closest ? evt.target.closest('.rel-btn') : null;
      if (b) {
        evt.preventDefault();
        focusFacility(b.getAttribute('data-fid'));
      }
    });

    // drag pan
    els.svg.addEventListener('pointerdown', function (evt) {
      if (evt.button !== undefined && evt.button !== 0) return;
      var rect = els.svg.getBoundingClientRect();
      var v = state.view;
      state.drag = {
        pointerId: evt.pointerId, clientX: evt.clientX, clientY: evt.clientY,
        startView: { x: v.x, y: v.y, w: v.w, h: v.h },
        pxPerUnit: Math.min(rect.width / v.w, rect.height / v.h),
        moved: false
      };
      state.moved = false;
      state.suppressClick = false;
      // ポインタキャプチャはドラッグ開始（移動量が3pxを超えた時点）まで遅らせる。
      // pointerdown で即時キャプチャすると click の target が SVG 自体に差し替わり、
      // マーカー等のクリックで情報カードが出なくなるため（Issue #5）。
    });
    els.svg.addEventListener('pointermove', function (evt) {
      var d = state.drag;
      if (!d || evt.pointerId !== d.pointerId) return;
      var dx = evt.clientX - d.clientX, dy = evt.clientY - d.clientY;
      if (!d.moved && Math.sqrt(dx * dx + dy * dy) > 3) {
        d.moved = true;
        state.moved = true;
        els.svg.classList.add('dragging');
        try { els.svg.setPointerCapture(evt.pointerId); } catch (e) {}
      }
      if (!d.moved) return;
      state.view = { x: d.startView.x - dx / d.pxPerUnit, y: d.startView.y - dy / d.pxPerUnit, w: d.startView.w, h: d.startView.h };
      clampView();
      applyView();
    });
    function endDrag(evt) {
      var d = state.drag;
      if (!d || (evt && evt.pointerId !== undefined && evt.pointerId !== d.pointerId)) return;
      var wasMoved = d.moved;
      state.drag = null;
      els.svg.classList.remove('dragging');
      try {
        if (els.svg.hasPointerCapture && els.svg.hasPointerCapture(d.pointerId)) els.svg.releasePointerCapture(d.pointerId);
      } catch (e) {}
      if (wasMoved) {
        state.suppressClick = true;
        // ドラッグ直後の click が発生しなかった場合に次の正常クリックを飲み込まないよう、次タスクで解除
        setTimeout(function () { state.suppressClick = false; state.moved = false; }, 0);
      }
    }
    els.svg.addEventListener('pointerup', endDrag);
    els.svg.addEventListener('pointercancel', endDrag);

    // wheel zoom
    els.svg.addEventListener('wheel', function (evt) {
      evt.preventDefault();
      zoomAt(evt.clientX, evt.clientY, Math.exp(evt.deltaY * 0.0015));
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
    $('toggle-places').addEventListener('change', function (evt) {
      var disp = evt.target.checked ? '' : 'none';
      if (els.gPlaces) els.gPlaces.style.display = disp;
      if (els.gPlaceLabels) els.gPlaceLabels.style.display = disp;
    });
    $('toggle-streets').addEventListener('change', function (evt) {
      var disp = evt.target.checked ? '' : 'none';
      if (els.gStreets) els.gStreets.style.display = disp;
      if (els.gStreetLabels) els.gStreetLabels.style.display = disp;
    });
    $('toggle-water').addEventListener('change', function (evt) {
      var disp = evt.target.checked ? '' : 'none';
      if (els.gWater) els.gWater.style.display = disp;
      if (els.gWaterLabels) els.gWaterLabels.style.display = disp;
    });

    window.addEventListener('resize', updateScale);

    // search
    els.searchInput.addEventListener('input', function () {
      if (state.searchTimer) clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(renderSearch, 70);
    });
    els.searchInput.addEventListener('focus', function () {
      if (els.searchInput.value.trim()) renderSearch();
    });
    els.searchInput.addEventListener('keydown', function (evt) {
      if (evt.key === 'ArrowDown') {
        evt.preventDefault();
        if (els.searchResults.hidden) renderSearch();
        activateSearchItem(state.searchActive + 1);
      } else if (evt.key === 'ArrowUp') {
        evt.preventDefault();
        activateSearchItem(state.searchActive - 1);
      } else if (evt.key === 'Enter') {
        evt.preventDefault();
        var items = els.searchResults.querySelectorAll('.search-result');
        var idx = state.searchActive >= 0 ? state.searchActive : 0;
        if (items.length) selectSearchResult(items[idx]);
      } else if (evt.key === 'Escape') {
        els.searchResults.hidden = true;
      }
    });
    els.searchResults.addEventListener('click', function (evt) {
      var btn = evt.target.closest ? evt.target.closest('.search-result') : null;
      if (btn) selectSearchResult(btn);
    });
    document.addEventListener('click', function (evt) {
      if (!els.searchWrap.contains(evt.target)) els.searchResults.hidden = true;
    });
  }

  function updateStats() {
    var a = state.areas, f = state.fang, p = state.places, e = state.episodes, st = state.streets, w = state.water;
    var s = f.summary;
    var ps = p.summary;
    els.stats.textContent = '区域' + a.summary.areas_total + '・里坊' + s.total +
      '（里' + s.ri + '・坊' + s.fang + ' ／ 配置' + s.placed + '・未配置' + s.unplaced + '）・施設' + ps.total +
      '（配置' + ps.by_status['配置'] + '・未配置' + ps.by_status['未配置'] + '・郭外' + ps.by_status['郭外'] + '）・人物逸話' + e.summary.total +
      '・街路' + st.summary.total + '・水系' + w.summary.total;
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
    els.zoomLegend = $('zoom-legend');
    els.searchInput = $('search-input');
    els.searchResults = $('search-results');
    els.searchWrap = els.searchInput ? els.searchInput.closest('.search-wrap') : null;
    els.kindLegend = $('kind-legend');

    try {
      var results = await Promise.all([
        fetch('js/public_data/areas.json', { cache: 'no-cache' }),
        fetch('js/public_data/fang.json', { cache: 'no-cache' }),
        fetch('js/public_data/places.json', { cache: 'no-cache' }),
        fetch('js/public_data/episodes.json', { cache: 'no-cache' }),
        fetch('js/public_data/streets.json', { cache: 'no-cache' }),
        fetch('js/public_data/water.json', { cache: 'no-cache' })
      ]);
      var urls = ['js/public_data/areas.json', 'js/public_data/fang.json', 'js/public_data/places.json', 'js/public_data/episodes.json', 'js/public_data/streets.json', 'js/public_data/water.json'];
      for (var i = 0; i < results.length; i++) {
        if (!results[i].ok) throw new Error(urls[i] + ' の読み込みに失敗（HTTP ' + results[i].status + '）');
      }
      state.areas = await results[0].json();
      state.fang = await results[1].json();
      state.places = await results[2].json();
      state.episodes = await results[3].json();
      state.streets = await results[4].json();
      state.water = await results[5].json();
    } catch (e) {
      showError('データを読み込めませんでした: ' + e.message);
      return;
    }
    state.sources = state.areas.sources || [];
    state.episodesByFacility = {};
    state.episodes.episodes.forEach(function (e) {
      if (!state.episodesByFacility[e.facility_id]) state.episodesByFacility[e.facility_id] = [];
      state.episodesByFacility[e.facility_id].push(e);
    });

    var ext = state.areas.coordinate_system.view_extent;
    state.extent = { x0: ext.x0, y0: ext.y0, x1: ext.x1, y1: ext.y1 };
    state.initialView = { x: ext.x0, y: ext.y0, w: ext.x1 - ext.x0, h: ext.y1 - ext.y0 };
    state.view = { x: ext.x0, y: ext.y0, w: state.initialView.w, h: state.initialView.h };

    render();
    buildKindLegend();
    buildSearchIndex();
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
