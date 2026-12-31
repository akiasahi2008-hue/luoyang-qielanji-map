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
    '観': { icon: '観', color: '#6a5a9e' },
    '宮殿': { icon: '宮', color: '#8a4b2a' },
    '台閣': { icon: '台', color: '#7259a6' },
    '官署': { icon: '官', color: '#3f6d8e' },
    '礼制': { icon: '礼', color: '#b04b5a' },
    '邸宅': { icon: '宅', color: '#a35d3b' },
    '門': { icon: '門', color: '#5b6b73' },
    '池園': { icon: '池', color: '#3f8f7a' },
    '橋': { icon: '橋', color: '#6b7f8c' },
    '市場': { icon: '市', color: '#b8892b' },
    '里': { icon: '里', color: '#7a6a52' },
    '坊': { icon: '坊', color: '#8a6a45' },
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
    layer: 'beiwei',
    areas: null,
    fang: null,
    places: null,
    episodes: null,
    streets: null,
    water: null,
    tang: null,
    tangFacilities: null,
    tangHenanzhi: null,
    eraLayers: null,
    eraFangById: {},
    eraFacilityById: {},
    eraAreaById: { sui: {}, wudai: {}, song: {} },
    eraMarkers: {},
    eraLabels: [],
    eraSearchIndexes: null,
    hanweiLayers: null,
    hanweiAreaById: { houhan: {}, wei: {}, jin: {} },
    hanweiFacilityById: {},
    hanweiMarkers: {},
    hanweiLabels: [],
    hanweiSearchIndexes: null,
    henanzhiFangById: {},
    henanzhiFacilityById: {},
    henanzhiAreaById: {},
    tangFacilityById: {},
    tangMarkers: {},
    tangLabels: [],
    tangFangById: {},
    tangMarketById: {},
    tangAreaById: {},
    tangLinearById: {},
    tangCrosswalkByTang: {},
    tangSearchIndex: null,
    linearLabels: { streets: [], water: [] },
    sources: [],
    episodesByFacility: {},
    markers: {},
    view: null,
    initialView: null,
    weiInitialView: null,
    extent: null,
    weiExtent: null,
    selected: null,
    defaultInfoHTML: '',
    drag: null,
    pointers: {},
    pinch: null,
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
    if (state.layer === 'tang') updateTangLabels();
    else if (state.layer === 'sui' || state.layer === 'wudai' || state.layer === 'song') updateEraLabels();
    else if (state.layer === 'houhan' || state.layer === 'wei' || state.layer === 'jin') updateHanWeiLabels();
    else updateMarkerScaleAndVisibility();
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
    var gateFont = clamp(vw * 0.012, 38, 95);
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
      m.dot.setAttribute('r', (m.isGate ? r * 1.08 : r).toFixed(1));
      m.glyph.setAttribute('font-size', (r * (m.isGate ? 1.16 : 1.12)).toFixed(1));
      if (m.isGate) {
        // 序に列挙される13城門は、全体表示でも名前が読めるよう城壁の外側へラベルを常時表示する。
        var gx = m.x, gy = m.y, anchor = 'middle';
        if (m.gateSide === 'east') { gx = m.x + r + 52; gy = m.y + gateFont * 0.34; anchor = 'start'; }
        else if (m.gateSide === 'west') { gx = m.x - r - 52; gy = m.y + gateFont * 0.34; anchor = 'end'; }
        else if (m.gateSide === 'south') { gx = m.x; gy = m.y + r + gateFont * 0.98; anchor = 'middle'; }
        else { gx = m.x; gy = m.y - r - gateFont * 0.12; anchor = 'middle'; }
        m.label.setAttribute('x', gx.toFixed(1));
        m.label.setAttribute('y', gy.toFixed(1));
        m.label.setAttribute('text-anchor', anchor);
        m.label.style.textAnchor = anchor;
        m.label.setAttribute('font-size', gateFont.toFixed(1));
        m.label.style.display = '';
      } else {
        m.label.setAttribute('x', m.x.toFixed(1));
        m.label.setAttribute('y', (m.y + r + labelFont * 1.05).toFixed(1));
        m.label.setAttribute('font-size', labelFont.toFixed(1));
        if (showLabels) candidates.push(m);
      }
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
      var isGate = (p.kind === '門' && p.subtype === '城門');
      var gateSide = '';
      if (isGate) {
        if (p.area && p.area.indexOf('東壁') !== -1) gateSide = 'east';
        else if (p.area && p.area.indexOf('西壁') !== -1) gateSide = 'west';
        else if (p.area && p.area.indexOf('南壁') !== -1) gateSide = 'south';
        else if (p.area && p.area.indexOf('北壁') !== -1) gateSide = 'north';
      }
      var gEl = svgEl('g', {
        class: 'place-marker conf-' + confClass(p.confidence) + (isGate ? ' city-gate gate-' + gateSide : ''),
        'data-type': 'facility', 'data-id': p.id, 'data-kind': p.kind, 'data-subtype': p.subtype, 'data-conf': p.confidence,
        'data-gate-side': gateSide || null,
        tabindex: '0', role: 'button',
        'aria-label': p.name + '（' + p.kind + '・' + p.subtype + (isGate && p.area ? '・' + p.area : '') + '・確度' + p.confidence + '）'
      }, gPlaces);
      var hit = svgEl('circle', { cx: p.x, cy: p.y, r: 90, class: 'place-hit' }, gEl);
      if (isGate) {
        // 城壁上の門位置を示す短い袖石（門の両脇）を描く
        if (gateSide === 'east' || gateSide === 'west') {
          svgEl('line', { x1: p.x - 42, y1: p.y - 62, x2: p.x + 42, y2: p.y - 62, class: 'gate-jamb' }, gEl);
          svgEl('line', { x1: p.x - 42, y1: p.y + 62, x2: p.x + 42, y2: p.y + 62, class: 'gate-jamb' }, gEl);
        } else {
          svgEl('line', { x1: p.x - 62, y1: p.y - 42, x2: p.x - 62, y2: p.y + 42, class: 'gate-jamb' }, gEl);
          svgEl('line', { x1: p.x + 62, y1: p.y - 42, x2: p.x + 62, y2: p.y + 42, class: 'gate-jamb' }, gEl);
        }
      }
      var dot = svgEl('circle', { cx: p.x, cy: p.y, r: 42, class: 'place-dot', fill: meta.color }, gEl);
      var glyph = svgEl('text', { x: p.x, y: p.y, 'font-size': 46, class: 'place-glyph' }, gEl);
      glyph.textContent = meta.icon;
      svgEl('title', null, gEl).textContent = p.name + '（' + p.kind + '・' + p.subtype + (isGate && p.area ? '・' + p.area : '') + '・確度' + p.confidence + '）';
      var label = svgEl('text', {
        x: p.x, y: p.y, 'font-size': 40, class: 'place-label' + (isGate ? ' gate-label' : ''), 'data-label-id': p.id
      }, gPlaceLabels);
      label.textContent = p.name;
      label.style.display = 'none';
      state.markers[p.id] = {
        g: gEl, hit: hit, dot: dot, glyph: glyph, label: label, x: p.x, y: p.y,
        conf: p.confidence, kind: p.kind, subtype: p.subtype, name: p.name,
        isGate: isGate, gateSide: gateSide
      };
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

  // ---------- 唐洛陽レイヤー（Issue #6・独自座標系） ----------
  function renderTang() {
    var t = state.tang;
    var svg = els.svg;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    state.tangLabels = [];

    var gBase = svgEl('g', { id: 'tang-layer-base' }, svg);
    var gAreas = svgEl('g', { id: 'tang-layer-areas' }, svg);
    var gWater = svgEl('g', { id: 'tang-layer-water', class: 'layer-water' }, svg);
    var gWards = svgEl('g', { id: 'tang-layer-wards' }, svg);
    var gMarkets = svgEl('g', { id: 'tang-layer-markets' }, svg);
    var gFacilities = svgEl('g', { id: 'tang-layer-facilities', class: 'layer-places' }, svg);
    var gStreets = svgEl('g', { id: 'tang-layer-streets', class: 'layer-streets' }, svg);
    var gAreaLabels = svgEl('g', { id: 'tang-layer-area-labels' }, svg);
    var gWardLabels = svgEl('g', { id: 'tang-layer-ward-labels' }, svg);
    var gMarketLabels = svgEl('g', { id: 'tang-layer-market-labels' }, svg);
    var gFacilityLabels = svgEl('g', { id: 'tang-layer-facility-labels' }, svg);
    var gLinearLabels = svgEl('g', { id: 'tang-layer-linear-labels' }, svg);
    var gGates = svgEl('g', { id: 'tang-layer-gates', class: 'layer-gates' }, svg);
    var gOrigin = svgEl('g', { id: 'tang-layer-origin' }, svg);
    var gBanner = svgEl('g', { id: 'tang-layer-banner' }, svg);

    svgEl('rect', { x: t.outer.x, y: t.outer.y, width: t.outer.w, height: t.outer.h, class: 'tang-outer-base' }, gBase);
    svgEl('rect', { x: t.outer.x, y: t.outer.y, width: t.outer.w, height: t.outer.h, class: 'tang-outer-wall' }, gBase);

    var areaStyle = {
      'tang-area-outer': 'tang-area-outer',
      'tang-area-palace': 'tang-area-palace',
      'tang-area-imperial': 'tang-area-imperial',
      'tang-area-dongcheng': 'tang-area-dongcheng',
      'tang-area-joyu': 'tang-area-joyu',
      'tang-area-dongduyuan': 'tang-area-dongduyuan'
    };
    t.areas.forEach(function (a) {
      var r = svgEl('rect', {
        x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h,
        class: 'area tang-area ' + (areaStyle[a.id] || 'tang-area-outer') + ' conf-' + confClass(a.confidence),
        'data-type': 'tang-area', 'data-id': a.id,
        tabindex: '0', role: 'button',
        'aria-label': a.name + '（唐洛陽・' + a.kind + '・確度' + a.confidence + '・模式）'
      }, gAreas);
      svgEl('title', null, r).textContent = a.name + '（唐洛陽・' + a.kind + '・確度' + a.confidence + '・模式）';
    });

    // 洛水・定鼎門街（独自座標系の基準線）
    t.linears.forEach(function (w) {
      var g = w.geometry;
      var isWater = w.type === 'water';
      var grp = svgEl('g', {
        class: (isWater ? 'water' : 'street') + ' tang-linear tang-' + w.type + ' conf-' + confClass(w.confidence),
        'data-type': 'tang-linear', 'data-id': w.id, tabindex: '0', role: 'button',
        'aria-label': w.name + '（唐洛陽・' + w.kind + '・確度' + w.confidence + '・模式）'
      }, isWater ? gWater : gStreets);
      var hitW = Math.max((w.width_m || 30) + 110, 150);
      if (isWater) {
        svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, 'stroke-width': hitW, class: 'water-hit' }, grp);
        svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, 'stroke-width': w.width_m || 30, class: 'water-line' }, grp);
      } else {
        svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, 'stroke-width': hitW, class: 'street-hit' }, grp);
        svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, 'stroke-width': w.width_m || 30, class: 'street-band' }, grp);
      }
      svgEl('title', null, grp).textContent = w.name + '（唐洛陽・' + w.kind + '・確度' + w.confidence + '・模式）';
      var lb = w.map_label;
      if (lb) {
        var attrs = {
          x: lb.x, y: lb.y, 'font-size': lb.size,
          class: (isWater ? 'water-label' : 'street-label') + ' tang-linear-label',
          'data-label-id': w.id
        };
        if (lb.rotate) attrs.transform = 'rotate(' + lb.rotate + ' ' + lb.x + ' ' + lb.y + ')';
        var tel = svgEl('text', attrs, gLinearLabels);
        tel.textContent = lb.text;
        state.tangLabels.push({ el: tel, kind: 'linear', base: lb.size });
      }
    });

    // 坊（材料108条目のうち配置107。本固本坊は参考のためセルなし）
    t.fangs.forEach(function (f) {
      if (!f.rect) return;
      var r = svgEl('rect', {
        x: f.rect.x, y: f.rect.y, width: f.rect.w, height: f.rect.h,
        class: 'fang tang-fang conf-' + confClass(f.confidence),
        'data-type': 'tang-fang', 'data-id': f.id,
        tabindex: '0', role: 'button',
        'aria-label': f.name + '（唐洛陽の坊・確度' + f.confidence + '・模式・要確認）'
      }, gWards);
      svgEl('title', null, r).textContent = f.name + '（唐洛陽の坊・確度' + f.confidence + '・模式・要確認）';
    });

    // 市（南市・西市・北市）
    t.markets.forEach(function (m) {
      if (!m.rect) return;
      var r = svgEl('rect', {
        x: m.rect.x, y: m.rect.y, width: m.rect.w, height: m.rect.h,
        class: 'area area-market tang-market conf-' + confClass(m.confidence),
        'data-type': 'tang-market', 'data-id': m.id,
        tabindex: '0', role: 'button',
        'aria-label': m.name + '（唐洛陽の市・確度' + m.confidence + '・模式・要確認）'
      }, gMarkets);
      svgEl('title', null, r).textContent = m.name + '（唐洛陽の市・確度' + m.confidence + '・模式・要確認）';
    });

    // 寺観・邸宅官署などの施設マーカー（材料541件のうち配置416件。確度でズーム間引き）
    state.tangMarkers = {};
    if (state.tangFacilities) {
      state.tangFacilities.facilities.forEach(function (f) {
        if (f.status !== '配置' || f.x === null || f.y === null) return;
        var meta = kindMeta(f.kind);
        var gEl = svgEl('g', {
          class: 'place-marker tang-facility-marker conf-' + confClass(f.confidence),
          'data-type': 'tang-facility', 'data-id': f.id, 'data-kind': f.kind, 'data-conf': f.confidence,
          tabindex: '0', role: 'button',
          'aria-label': f.name + '（唐洛陽・' + f.kind + '・確度' + f.confidence + '・模式・要確認）'
        }, gFacilities);
        var hit = svgEl('circle', { cx: f.x, cy: f.y, r: 36, class: 'place-hit' }, gEl);
        var dot = svgEl('circle', { cx: f.x, cy: f.y, r: 18, class: 'place-dot', fill: meta.color }, gEl);
        var glyph = svgEl('text', { x: f.x, y: f.y, 'font-size': 20, class: 'place-glyph' }, gEl);
        glyph.textContent = meta.icon;
        svgEl('title', null, gEl).textContent = f.name + '（' + f.kind + '・確度' + f.confidence + '・要確認）';
        var label = svgEl('text', {
          x: f.x, y: f.y, 'font-size': 36, class: 'place-label tang-facility-label', 'data-label-id': f.id
        }, gFacilityLabels);
        label.textContent = f.name;
        label.style.display = 'none';
        state.tangMarkers[f.id] = {
          g: gEl, hit: hit, dot: dot, glyph: glyph, label: label, x: f.x, y: f.y,
          conf: f.confidence, kind: f.kind, name: f.name, wardName: f.ward_name || f.area_name || ''
        };
      });
    }

    // 区域ラベル
    t.areas.forEach(function (a) {
      var lb = a.map_label;
      if (!lb) return;
      var attrs = { x: lb.x, y: lb.y, 'font-size': lb.size, class: 'area-label tang-area-label', 'data-label-id': a.id };
      if (lb.rotate) attrs.transform = 'rotate(' + lb.rotate + ' ' + lb.x + ' ' + lb.y + ')';
      var tel = svgEl('text', attrs, gAreaLabels);
      tel.textContent = lb.text;
    });

    // 坊ラベル（表示幅に応じてサイズ調整）
    t.fangs.forEach(function (f) {
      if (!f.rect) return;
      var tel = svgEl('text', {
        x: f.center[0], y: f.center[1], 'font-size': 100,
        class: 'fang-label tang-fang-label conf-' + confClass(f.confidence),
        'data-label-id': f.id
      }, gWardLabels);
      tel.textContent = f.name;
      state.tangLabels.push({ el: tel, kind: 'fang', base: 100 });
    });

    // 市ラベル
    t.markets.forEach(function (m) {
      if (!m.rect) return;
      var tel = svgEl('text', {
        x: m.center[0], y: m.center[1], 'font-size': 105,
        class: 'tang-market-label conf-' + confClass(m.confidence),
        'data-label-id': m.id
      }, gMarketLabels);
      tel.textContent = m.name;
      state.tangLabels.push({ el: tel, kind: 'market', base: 105 });
    });

    // 城門（南3・東3・北2。東面の門は東壁の外側に名称を置く）
    t.gates.forEach(function (gate) {
      var onEastWest = (gate.side === 'east' || gate.side === 'west') ||
        gate.x <= t.outer.x + 1 || gate.x >= t.outer.x + t.outer.w - 1;
      if (onEastWest) {
        svgEl('rect', { x: gate.x - 24, y: gate.y - 60, width: 48, height: 120, class: 'tang-gate-mark' }, gGates);
      } else {
        svgEl('rect', { x: gate.x - 60, y: gate.y - 24, width: 120, height: 48, class: 'tang-gate-mark' }, gGates);
      }
      var attrs = { class: 'tang-gate-label' };
      if (gate.side === 'east' || gate.x >= t.outer.x + t.outer.w - 1) {
        attrs.x = gate.x + 85; attrs.y = gate.y + 36; attrs['text-anchor'] = 'start';
      } else if (gate.side === 'west' || gate.x <= t.outer.x + 1) {
        attrs.x = gate.x - 85; attrs.y = gate.y + 36; attrs['text-anchor'] = 'end';
      } else if (gate.side === 'south' || gate.y >= t.outer.y + t.outer.h - 1) {
        attrs.x = gate.x; attrs.y = gate.y + 185; attrs['text-anchor'] = 'middle';
      } else {
        attrs.x = gate.x; attrs.y = gate.y - 90; attrs['text-anchor'] = 'middle';
      }
      var tel = svgEl('text', attrs, gGates);
      tel.style.textAnchor = attrs['text-anchor'];
      tel.textContent = gate.name;
    });

    // 原点：定鼎門街×洛水
    var s = 72;
    svgEl('line', { x1: -s, y1: 0, x2: s, y2: 0, class: 'origin-mark' }, gOrigin);
    svgEl('line', { x1: 0, y1: -s, x2: 0, y2: s, class: 'origin-mark' }, gOrigin);
    svgEl('text', { x: 85, y: -115, class: 'origin-label tang-origin-label' }, gOrigin).textContent = '原点: 定鼎門街×洛水（模式）';

    // レイヤー注記（模式図・要確認）
    svgEl('text', { x: -2300, y: -3830, class: 'tang-banner-title' }, gBanner).textContent = '唐洛陽レイヤー（『唐兩京城坊考』巻五・清・徐松の考証）';
    svgEl('text', { x: -2300, y: -3625, class: 'tang-banner-sub' }, gBanner).textContent = '独自座標系（原点＝定鼎門街×洛水）・模式図・確度 低／推定配置・同定は要確認';

    els.gAreas = gAreas;
    els.gAreaLabels = gAreaLabels;
    els.gTangFacilities = gFacilities;
    els.gTangFacilityLabels = gFacilityLabels;
  }

  function updateTangFacilityVisibility(vw) {
    var rect = els.svg.getBoundingClientRect();
    var view = state.view || { w: vw, h: vw };
    var ppu = (rect.width && rect.height && view.w && view.h)
      ? Math.min(rect.width / view.w, rect.height / view.h) : 0.08;
    var r = clamp(6.5 / Math.max(ppu, 1e-6), 18, 120);
    var showAll = vw <= OVERVIEW_ALL_THRESHOLD;
    var showLabels = vw <= LABEL_THRESHOLD;
    var overviewLabels = vw > OVERVIEW_ALL_THRESHOLD;
    var labelFont = clamp(11 / Math.max(ppu, 1e-6), 30, 150);
    var byConf = { '高': 0, '中': 0, '低': 0 };
    var visible = 0;
    var candidates = [];
    var confRank = { '高': 0, '中': 1, '低': 2 };
    for (var id in state.tangMarkers) {
      if (!Object.prototype.hasOwnProperty.call(state.tangMarkers, id)) continue;
      var m = state.tangMarkers[id];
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
      if (showLabels || (overviewLabels && m.conf === '高')) candidates.push(m);
    }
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
    state.tangFacilityVisible = visible;
    state.tangFacilityByConf = byConf;
    state.tangFacilityShowAll = showAll;
  }

  function updateTangLabels() {
    if (!state.tang) return;
    var v = state.view;
    var rect = els.svg.getBoundingClientRect();
    var ppu = (rect.width && rect.height) ? Math.min(rect.width / v.w, rect.height / v.h) : 0.1;
    var fangFont = clamp(9.5 / Math.max(ppu, 1e-6), 55, 170);
    state.tangLabels.forEach(function (it) {
      if (it.kind === 'fang' || it.kind === 'market') {
        var f = it.kind === 'market' ? fangFont * 1.04 : fangFont;
        it.el.setAttribute('font-size', f.toFixed(1));
      }
    });
    updateTangFacilityVisibility(v.w);
    if (els.zoomLegend) {
      var s = state.tang.summary;
      var txt = '唐洛陽: 坊' + s.fang_placed + 'セル（参考' + s.fang_alias_unplaced + '）＋市' + s.markets_total +
        '・区域' + s.areas_total + '・線状' + s.linears_total;
      if (state.tangFacilities) {
        var tf = state.tangFacilities.summary;
        var bc = state.tangFacilityByConf || { '高': 0, '中': 0, '低': 0 };
        txt += '・施設表示 ' + (state.tangFacilityVisible || 0) + '/' + tf.placed +
          '（高' + bc['高'] + '・中' + bc['中'] + '・低' + bc['低'] + '）';
        if (!state.tangFacilityShowAll) txt += '（拡大で低を表示）';
        txt += '／未配置' + tf.unplaced + 'は一覧・検索';
      }
      txt += '／模式・要確認';
      els.zoomLegend.textContent = txt;
    }
  }

  // ---------- 隋・五代・北宋 時代別レイヤー（Issue #9・河南志） ----------
  function renderEra(eraKey) {
    var data = state.eraLayers.eras[eraKey];
    var grid = state.eraLayers.fang_grid;
    var t = state.tang;
    var svg = els.svg;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    state.eraLabels = [];
    state.eraMarkers = {};

    var gBase = svgEl('g', { id: 'era-layer-base' }, svg);
    var gAreas = svgEl('g', { id: 'era-layer-areas' }, svg);
    var gWards = svgEl('g', { id: 'era-layer-wards' }, svg);
    var gFacilities = svgEl('g', { id: 'era-layer-facilities', class: 'layer-places' }, svg);
    var gAreaLabels = svgEl('g', { id: 'era-layer-area-labels' }, svg);
    var gWardLabels = svgEl('g', { id: 'era-layer-ward-labels' }, svg);
    var gFacilityLabels = svgEl('g', { id: 'era-layer-facility-labels' }, svg);
    var gOrigin = svgEl('g', { id: 'era-layer-origin' }, svg);
    var gBanner = svgEl('g', { id: 'era-layer-banner' }, svg);

    svgEl('rect', { x: t.outer.x, y: t.outer.y, width: t.outer.w, height: t.outer.h, class: 'tang-outer-base' }, gBase);
    svgEl('rect', { x: t.outer.x, y: t.outer.y, width: t.outer.w, height: t.outer.h, class: 'tang-outer-wall' }, gBase);

    var areaStyle = {
      'tang-area-outer': 'tang-area-outer',
      'tang-area-palace': 'tang-area-palace',
      'tang-area-imperial': 'tang-area-imperial',
      'tang-area-dongcheng': 'tang-area-dongcheng',
      'tang-area-joyu': 'tang-area-joyu',
      'tang-area-dongduyuan': 'tang-area-dongduyuan'
    };
    data.areas.forEach(function (a) {
      var r = svgEl('rect', {
        x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h,
        class: 'area tang-area era-area ' + (areaStyle[a.id] || 'tang-area-outer') + ' conf-low',
        'data-type': 'era-area', 'data-id': a.id, tabindex: '0', role: 'button',
        'aria-label': a.name + '（' + data.label + '・' + a.kind + '・模式・要確認）'
      }, gAreas);
      svgEl('title', null, r).textContent = a.name + '（' + data.label + '・' + a.kind + '・模式・要確認）';
    });

    grid.forEach(function (f) {
      var r = svgEl('rect', {
        x: f.rect.x, y: f.rect.y, width: f.rect.w, height: f.rect.h,
        class: 'fang era-fang conf-' + confClass(f.confidence || '低'),
        'data-type': 'era-fang', 'data-id': f.id, tabindex: '0', role: 'button',
        'aria-label': f.name + '（' + data.label + '・河南志120坊・' + f.status + '・要確認）'
      }, gWards);
      svgEl('title', null, r).textContent = f.name + '（' + data.label + '・河南志120坊・' + f.status + '・要確認）';
    });

    data.facilities.forEach(function (f) {
      if (f.status !== '配置' || f.x === null || f.y === null) return;
      var meta = kindMeta(f.kind);
      var gEl = svgEl('g', {
        class: 'place-marker era-facility-marker conf-' + confClass(f.confidence),
        'data-type': 'era-facility', 'data-id': f.id, 'data-kind': f.kind, 'data-conf': f.confidence,
        tabindex: '0', role: 'button',
        'aria-label': f.name + '（' + data.label + '・' + f.kind + '・確度' + f.confidence + '・模式・要確認）'
      }, gFacilities);
      var hit = svgEl('circle', { cx: f.x, cy: f.y, r: 36, class: 'place-hit' }, gEl);
      var dot = svgEl('circle', { cx: f.x, cy: f.y, r: 18, class: 'place-dot', fill: meta.color }, gEl);
      var glyph = svgEl('text', { x: f.x, y: f.y, 'font-size': 20, class: 'place-glyph' }, gEl);
      glyph.textContent = meta.icon;
      svgEl('title', null, gEl).textContent = f.name + '（' + data.label + '・' + f.kind + '・確度' + f.confidence + '・要確認）';
      var label = svgEl('text', {
        x: f.x, y: f.y, 'font-size': 36, class: 'place-label era-facility-label', 'data-label-id': f.id
      }, gFacilityLabels);
      label.textContent = f.name;
      label.style.display = 'none';
      state.eraMarkers[f.id] = {
        g: gEl, hit: hit, dot: dot, glyph: glyph, label: label, x: f.x, y: f.y,
        conf: f.confidence, kind: f.kind, name: f.name
      };
    });

    data.areas.forEach(function (a) {
      var lb = a.map_label;
      if (!lb) return;
      var tel = svgEl('text', {
        x: lb.x, y: lb.y, 'font-size': lb.size, class: 'area-label tang-area-label era-area-label', 'data-label-id': a.id
      }, gAreaLabels);
      tel.textContent = lb.text;
    });

    grid.forEach(function (f) {
      var tel = svgEl('text', {
        x: f.center[0], y: f.center[1], 'font-size': 100,
        class: 'fang-label era-fang-label conf-' + confClass(f.confidence || '低'), 'data-label-id': f.id
      }, gWardLabels);
      tel.textContent = f.name;
      state.eraLabels.push({ el: tel, kind: 'fang' });
    });

    var s = 72;
    svgEl('line', { x1: -s, y1: 0, x2: s, y2: 0, class: 'origin-mark' }, gOrigin);
    svgEl('line', { x1: 0, y1: -s, x2: 0, y2: s, class: 'origin-mark' }, gOrigin);
    svgEl('text', { x: 85, y: -115, class: 'origin-label tang-origin-label' }, gOrigin).textContent = '原点: 定鼎門街×洛水（模式）';

    svgEl('text', { x: -2300, y: -3830, class: 'tang-banner-title' }, gBanner).textContent = data.title;
    svgEl('text', { x: -2300, y: -3625, class: 'tang-banner-sub' }, gBanner).textContent = '『河南志』（元代重編本系統・二次編纂）・模式図／位置・同定は要確認';

    els.gAreas = gAreas;
    els.gAreaLabels = gAreaLabels;
  }

  function updateEraLabels() {
    if (!state.eraLayers || !state.eraLayers.eras[state.layer]) return;
    var data = state.eraLayers.eras[state.layer];
    var v = state.view;
    var rect = els.svg.getBoundingClientRect();
    var ppu = (rect.width && rect.height) ? Math.min(rect.width / v.w, rect.height / v.h) : 0.1;
    var fangFont = clamp(9.5 / Math.max(ppu, 1e-6), 55, 170);
    state.eraLabels.forEach(function (it) {
      it.el.setAttribute('font-size', fangFont.toFixed(1));
    });
    var r = clamp(6.5 / Math.max(ppu, 1e-6), 16, 115);
    var showAll = v.w <= OVERVIEW_ALL_THRESHOLD;
    var showLabels = v.w <= 4200;
    var labelFont = clamp(11 / Math.max(ppu, 1e-6), 28, 120);
    var visible = 0;
    var byConf = { '高': 0, '中': 0, '低': 0 };
    var candidates = [];
    var confRank = { '高': 0, '中': 1, '低': 2 };
    for (var id in state.eraMarkers) {
      if (!Object.prototype.hasOwnProperty.call(state.eraMarkers, id)) continue;
      var m = state.eraMarkers[id];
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
    if (candidates.length) {
      candidates.sort(function (a, b) {
        return (confRank[a.conf] - confRank[b.conf]) || ((a.kind === '寺' ? 0 : 1) - (b.kind === '寺' ? 0 : 1)) || (a.y - b.y) || (a.x - b.x);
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
    if (els.zoomLegend) {
      var s = data.summary;
      var txt = data.label + 'レイヤー（『河南志』元代重編本系統・二次編纂）: 坊120（河南志）・区域' + s.areas_total +
        '・施設表示 ' + visible + '/' + s.placed + '（高' + byConf['高'] + '・中' + byConf['中'] + '・低' + byConf['低'] + '）';
      if (!showAll) txt += '（全体表示は高＋中のみ・拡大で低も表示）';
      if (!showLabels) txt += '（拡大で名称表示）';
      txt += '／未配置' + s.unplaced + '／模式・要確認';
      els.zoomLegend.textContent = txt;
    }
  }

  function updateEraLegend(eraKey) {
    if (!els.eraLegend) return;
    var data = state.eraLayers.eras[eraKey];
    var s = data.summary;
    if (els.eraLegendHeading) {
      els.eraLegendHeading.textContent = data.title + '（坊120・区域' + s.areas_total + '・施設' + s.facilities_total + '：配置' + s.placed + '・未配置' + s.unplaced + '）';
    }
    if (els.eraLegendSummary) {
      var kindTxt = Object.keys(s.by_kind).map(function (k) { return k + s.by_kind[k]; }).join('・');
      els.eraLegendSummary.textContent = '確度 高' + s.by_confidence['高'] + '・中' + s.by_confidence['中'] + '・低' + s.by_confidence['低'] +
        '（全体表示は高＋中、拡大で低も表示）／種別: ' + kindTxt + '／除外' + s.excluded_count + '件（人物・用語・坊・断片等）';
    }
    if (els.eraKindLegend) {
      var html = '';
      state.tangFacilities.kinds.forEach(function (k) {
        if (k.id === 'その他') return;
        var n = s.by_kind[k.id] || 0;
        if (!n) return;
        var m = kindMeta(k.id);
        html += '<div class="legend-row kind-legend-row"><span class="kind-chip chip-legend" style="background:' + m.color + '">' + esc(m.icon) + '</span><span class="kind-legend-label">' + esc(k.id) + ' ' + n + '</span></div>';
      });
      els.eraKindLegend.innerHTML = html;
    }
    if (els.eraLegendNote) {
      var note = '『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）で、清・徐松『唐兩京城坊考』とは別系統の出典。位置・範囲・同定は模式・要確認。';
      if (eraKey === 'sui') note += ' 坊格子は河南志120坊を共有（隋103里＝『唐兩京城坊考』L2987「隋曰里一百三」との関係は要確認）。上林苑は唐の東都苑の位置に模式表示。';
      if (eraKey === 'wudai') note += ' 五代（後梁・後唐・後晉・後漢・後周）は宋城闕古跡の五代タグ施設・京城部の五代明記に加え、外城8門（定鼎・長夏・厚載・上東・建春・永通・安喜・徽安）を追加。永通門は周廣順中猶存、宋初廢塞（河南志L0021）。羅門・關門は五代の記載未確認のため含めない。';
      if (eraKey === 'song') note += ' 北宋は河南志120坊を坊格子として表示（唐108条目に未収録16坊・表記異同5件・唐のみ4坊は校注）。京城部の「今」施設と宋城闕古跡の宋施設に加え、外城9門（南3・東3・西1關門・北2、宋史地理志）を表示。Issue #12 で河南志京城部坊注の再抽出16件と李格非『洛陽名園記』19園（配置8・未配置11）を追加。洛陽名園記は底本未確定・要確認。金・元記述は参考情報として分離。';
      if (eraKey === 'song') {
        note += ' 外郭城門は8門（南3・東3・北2）で西壁に門はない。ただし北宋は河南志・宋会要の8門に対し宋史地理志が西1關門を挙げる異同があり、關門を補遺表示（要確認）。麗景門は金代以降の洛陽城の西門であり、隋唐外郭の西門ではない（既存の麗景門レコードは皇城・夾城の門）。';
      } else {
        note += ' 外郭城門は8門（南3・東3・北2）で西壁に門はない。麗景門は金代以降の洛陽城の西門であり、隋唐外郭の西門ではない（既存の麗景門レコードは皇城・夾城の門）。';
      }
      els.eraLegendNote.textContent = note;
    }
    if (els.eraUnplacedBtn) {
      els.eraUnplacedBtn.textContent = data.label + ' 未配置（' + s.unplaced + '件）を一覧表示';
    }
    if (els.eraWudaiCandidatesBtn) {
      var cands = (eraKey === 'wudai' && state.eraLayers.eras.wudai.temple_candidates) ? state.eraLayers.eras.wudai.temple_candidates.length : 0;
      els.eraWudaiCandidatesBtn.hidden = !(eraKey === 'wudai' && cands > 0);
      els.eraWudaiCandidatesBtn.textContent = '五代候補（' + cands + '件）を一覧表示';
    }
  }

  function showEraUnplaced() {
    if (!state.eraLayers || !state.eraLayers.eras[state.layer]) return;
    var data = state.eraLayers.eras[state.layer];
    var fs = data.facilities.filter(function (f) { return f.status === '未配置'; });
    var html = '<h2 class="info-title">' + esc(data.label) + 'レイヤー 未配置一覧（' + fs.length + '件）</h2>';
    html += '<p class="info-subtitle">位置情報が乏しい、または配置先を特定できない施設（すべて要確認・模式）</p>';
    if (!fs.length) {
      html += '<div class="info-default">未配置の施設はありません。</div>';
    } else {
      html += '<div class="henanzhi-source"><h3>未配置施設（' + fs.length + '件）</h3><ul class="tang-gap-list">';
      fs.forEach(function (f) {
        html += '<li><span class="tang-gap-title">' + esc(f.name) + '</span> <span class="muted">' + esc(f.kind) + '・確度' + esc(f.confidence) + '</span><br><span class="tang-gap-note">' + esc(f.unplaced_reason || f.note) + '</span></li>';
      });
      html += '</ul></div>';
    }
    els.info.innerHTML = html;
    els.info.scrollTop = 0;
  }

  function showEraWudaiCandidates() {
    if (!state.eraLayers || !state.eraLayers.eras.wudai) return;
    var cands = state.eraLayers.eras.wudai.temple_candidates || [];
    var html = '<h2 class="info-title">五代レイヤー 寺院・道観候補（' + cands.length + '件）</h2>';
    html += '<p class="info-subtitle">河南志京城部坊注の五代建院・道観で、北宋存続が未確認のもの（要確認）</p>';
    html += '<div class="info-default">これらは北宋レイヤーには追加せず、五代レイヤー側の候補として分離記録しています。判定根拠の原文句・行IDは各項目に付しています（すべて要確認）。</div>';
    html += '<div class="henanzhi-source"><h3>五代候補（' + cands.length + '件）</h3><ul class="tang-gap-list">';
    cands.forEach(function (c) {
      html += '<li><span class="tang-gap-title">' + esc(c.name) + '</span> <span class="muted">' + esc(c.kind) + '・' + esc(c.ward) + '・' + esc(c.line_id) + '</span><br><span class="tang-gap-note">' + esc(c.note) + '</span></li>';
    });
    html += '</ul></div>';
    els.info.innerHTML = html;
    els.info.scrollTop = 0;
  }

  function buildEraSearchIndexes() {
    if (!state.eraLayers) return;
    var norm = window.LuoyangSearchNorm.normalize;
    state.eraSearchIndexes = {};
    ['sui', 'wudai', 'song'].forEach(function (ek) {
      var data = state.eraLayers.eras[ek];
      var idx = { fangs: [], facilities: [] };
      state.eraLayers.fang_grid.forEach(function (f) {
        idx.fangs.push({
          type: 'era-fang', id: f.id, name: f.name, nameN: norm(f.name + ' ' + (f.tang_name || '')),
          text: norm([f.status, f.tang_name || '', f.note].join(' ')),
          sub: data.label + '坊・河南志' + f.henanzhi_no + '・' + f.status, obj: f
        });
      });
      data.facilities.forEach(function (f) {
        idx.facilities.push({
          type: 'era-facility', id: f.id, name: f.name, nameN: norm(f.name + ' ' + f.raw_name),
          text: norm([f.kind, (f.era_tags || []).join(' '), f.ward_name, f.area_name, f.note, f.basis, f.source_text, f.description].join(' ')),
          sub: data.label + '施設・' + f.kind + '・' + (f.location_name || '—') + '・確度' + f.confidence, obj: f
        });
      });
      state.eraSearchIndexes[ek] = idx;
    });
  }

  function runEraSearch(raw, eraKey) {
    var norm = window.LuoyangSearchNorm.normalize;
    var qn = norm(raw || '').trim();
    if (!qn) return null;
    var tokens = qn.split(/\s+/).filter(Boolean);
    var first = tokens[0];
    var idx = state.eraSearchIndexes ? state.eraSearchIndexes[eraKey] : null;
    if (!idx) return null;
    function group(arr, limit) {
      var hits = arr.filter(function (it) { return searchMatches(it, tokens); });
      hits.sort(function (a, b) {
        var d = searchScore(a, qn, first) - searchScore(b, qn, first);
        if (Math.abs(d) > 1e-9) return d;
        return a.name.length - b.name.length || a.name.localeCompare(b.name, 'ja');
      });
      return { total: hits.length, hits: hits.slice(0, limit) };
    }
    return { fangs: group(idx.fangs, 12), facilities: group(idx.facilities, 14) };
  }

  // ---------- 後漢・魏・晉 時代別レイヤー（Issue #10・漢魏洛陽故城・北魏と同座標系） ----------
  function hwAreaClass(kind) {
    if (kind === '宮城') return 'palace';
    if (kind === '内城') return 'inner';
    if (kind === '外郭') return 'outer';
    if (kind === '苑囿') return 'garden';
    if (kind === '城外') return 'outside';
    return 'inner';
  }

  function renderHanWei(eraKey) {
    var data = state.hanweiLayers.eras[eraKey];
    var svg = els.svg;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    state.hanweiMarkers = {};
    state.hanweiLabels = [];
    var gBase = svgEl('g', { id: 'hw-layer-base' }, svg);
    var gContext = svgEl('g', { id: 'hw-layer-context' }, svg);
    var gAreas = svgEl('g', { id: 'hw-layer-areas' }, svg);
    var gFacilities = svgEl('g', { id: 'hw-layer-facilities', class: 'layer-places' }, svg);
    var gAreaLabels = svgEl('g', { id: 'hw-layer-area-labels' }, svg);
    var gFacilityLabels = svgEl('g', { id: 'hw-layer-facility-labels' }, svg);
    var gOrigin = svgEl('g', { id: 'hw-layer-origin' }, svg);
    var gBanner = svgEl('g', { id: 'hw-layer-banner' }, svg);

    var outer = null, inner = null;
    state.areas.areas.forEach(function (a) {
      if (a.id === 'area-outer') outer = a.rect;
      if (a.id === 'area-inner') inner = a.rect;
    });
    if (outer) {
      svgEl('rect', { x: outer.x, y: outer.y, width: outer.w, height: outer.h, class: 'hw-outer-base' }, gBase);
      svgEl('rect', { x: outer.x, y: outer.y, width: outer.w, height: outer.h, class: 'hw-outer-wall' }, gBase);
    }
    if (inner) {
      svgEl('rect', { x: inner.x, y: inner.y, width: inner.w, height: inner.h, class: 'hw-inner-base' }, gBase);
      svgEl('rect', { x: inner.x, y: inner.y, width: inner.w, height: inner.h, class: 'hw-inner-wall' }, gBase);
    }
    // 北魏レイヤーの街路・水系を座標土台として文脈表示（非クリック）
    state.streets.streets.forEach(function (s) {
      var g = s.geometry;
      if (g.type === 'line') svgEl('line', { x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, class: 'hw-street-context' }, gContext);
    });
    state.water.water.forEach(function (w) {
      var g = w.geometry;
      if (g.type === 'polyline') {
        svgEl('polyline', { points: g.points.map(function (p) { return p[0] + ',' + p[1]; }).join(' '), class: 'hw-water-context' }, gContext);
      } else if (g.type === 'ellipse') {
        svgEl('ellipse', { cx: g.cx, cy: g.cy, rx: g.rx, ry: g.ry, class: 'hw-water-context' }, gContext);
      }
    });

    data.areas.forEach(function (a) {
      var r = svgEl('rect', {
        x: a.rect.x, y: a.rect.y, width: a.rect.w, height: a.rect.h,
        class: 'area hanwei-area hw-area-' + hwAreaClass(a.kind),
        'data-type': 'hanwei-area', 'data-id': a.id, tabindex: '0', role: 'button',
        'aria-label': a.name + '（' + data.label + '・' + a.kind + '・模式・要確認）'
      }, gAreas);
      svgEl('title', null, r).textContent = a.name + '（' + data.label + '・' + a.kind + '・模式・要確認）';
    });

    data.facilities.forEach(function (f) {
      if (f.status !== '配置' || f.x === null || f.y === null) return;
      var meta = kindMeta(f.kind);
      var gEl = svgEl('g', {
        class: 'place-marker hanwei-facility-marker conf-' + confClass(f.confidence),
        'data-type': 'hanwei-facility', 'data-id': f.id, 'data-kind': f.kind, 'data-conf': f.confidence,
        tabindex: '0', role: 'button',
        'aria-label': f.name + '（' + data.label + '・' + f.kind + '・確度' + f.confidence + '・模式・要確認）'
      }, gFacilities);
      var hit = svgEl('circle', { cx: f.x, cy: f.y, r: 36, class: 'place-hit' }, gEl);
      var dot = svgEl('circle', { cx: f.x, cy: f.y, r: 18, class: 'place-dot', fill: meta.color }, gEl);
      var glyph = svgEl('text', { x: f.x, y: f.y, 'font-size': 20, class: 'place-glyph' }, gEl);
      glyph.textContent = meta.icon;
      svgEl('title', null, gEl).textContent = f.name + '（' + data.label + '・' + f.kind + '・確度' + f.confidence + '・要確認）';
      var label = svgEl('text', {
        x: f.x, y: f.y, 'font-size': 36, class: 'place-label hanwei-facility-label', 'data-label-id': f.id
      }, gFacilityLabels);
      label.textContent = f.name;
      label.style.display = 'none';
      state.hanweiMarkers[f.id] = {
        g: gEl, hit: hit, dot: dot, glyph: glyph, label: label, x: f.x, y: f.y,
        conf: f.confidence, kind: f.kind, name: f.name
      };
    });

    data.areas.forEach(function (a) {
      var lb = a.map_label;
      if (!lb) return;
      var tel = svgEl('text', {
        x: lb.x, y: lb.y, 'font-size': lb.size, class: 'area-label hanwei-area-label', 'data-label-id': a.id
      }, gAreaLabels);
      tel.textContent = lb.text;
      if (lb.rotate) tel.setAttribute('transform', 'rotate(' + lb.rotate + ' ' + lb.x + ' ' + lb.y + ')');
    });

    var s = 72;
    svgEl('line', { x1: -s, y1: 0, x2: s, y2: 0, class: 'origin-mark' }, gOrigin);
    svgEl('line', { x1: 0, y1: -s, x2: 0, y2: s, class: 'origin-mark' }, gOrigin);
    svgEl('text', { x: 85, y: -115, class: 'origin-label tang-origin-label' }, gOrigin).textContent = '原点: 宮前閶闔門（北魏レイヤーと同座標系・模式）';

    svgEl('text', { x: -3700, y: -3230, class: 'tang-banner-title' }, gBanner).textContent = data.title;
    svgEl('text', { x: -3700, y: -3050, class: 'tang-banner-sub' }, gBanner).textContent = '『河南志』（元代重編本系統・二次編纂）・漢魏洛陽故城 模式座標（北魏と同座標系）／位置・同定は要確認';
  }

  function updateHanWeiLabels() {
    if (!state.hanweiLayers || !state.hanweiLayers.eras[state.layer]) return;
    var data = state.hanweiLayers.eras[state.layer];
    var v = state.view;
    var rect = els.svg.getBoundingClientRect();
    var ppu = (rect.width && rect.height) ? Math.min(rect.width / v.w, rect.height / v.h) : 0.1;
    var r = clamp(6.5 / Math.max(ppu, 1e-6), 16, 110);
    var showAll = v.w <= OVERVIEW_ALL_THRESHOLD;
    var showLabels = v.w <= 4200;
    var labelFont = clamp(11 / Math.max(ppu, 1e-6), 28, 120);
    var visible = 0;
    var byConf = { '高': 0, '中': 0, '低': 0 };
    var candidates = [];
    var confRank = { '高': 0, '中': 1, '低': 2 };
    for (var id in state.hanweiMarkers) {
      if (!Object.prototype.hasOwnProperty.call(state.hanweiMarkers, id)) continue;
      var m = state.hanweiMarkers[id];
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
    if (candidates.length) {
      candidates.sort(function (a, b) {
        return (confRank[a.conf] - confRank[b.conf]) || ((a.kind === '宮殿' ? 0 : (a.kind === '門' ? 1 : 2)) - (b.kind === '宮殿' ? 0 : (b.kind === '門' ? 1 : 2))) || (a.y - b.y) || (a.x - b.x);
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
    if (els.zoomLegend) {
      var s = data.summary;
      var txt = data.label + 'レイヤー（『河南志』元代重編本系統・二次編纂・北魏と同座標系）: 区域' + s.areas_total +
        '・施設表示 ' + visible + '/' + s.placed + '（高' + byConf['高'] + '・中' + byConf['中'] + '・低' + byConf['低'] + '）';
      if (!showAll) txt += '（全体表示は高＋中のみ・拡大で低も表示）';
      if (!showLabels) txt += '（拡大で名称表示）';
      txt += '／未配置' + s.unplaced + '／模式・要確認';
      els.zoomLegend.textContent = txt;
    }
  }

  function updateHanWeiLegend(eraKey) {
    if (!els.hanweiLegend) return;
    var data = state.hanweiLayers.eras[eraKey];
    var s = data.summary;
    if (els.hanweiLegendHeading) {
      els.hanweiLegendHeading.textContent = data.title + '（区域' + s.areas_total + '・施設' + s.facilities_total + '：配置' + s.placed + '・未配置' + s.unplaced + '）';
    }
    if (els.hanweiLegendSummary) {
      var kindTxt = Object.keys(s.by_kind).map(function (k) { return k + s.by_kind[k]; }).join('・');
      var sumTxt = '確度 高' + s.by_confidence['高'] + '・中' + s.by_confidence['中'] + '・低' + s.by_confidence['低'] +
        '（全体表示は高＋中、拡大で低も表示）／種別: ' + kindTxt + '／除外' + s.excluded_count +
        '件・補遺' + s.extra_count + '件・北魏同名対応' + s.wei_crosswalk_count + '件（要確認）';
      if (s.yiwen_new_count) sumTxt += '／佚文輯佚 新規' + s.yiwen_new_count + '・既存出典' + s.yiwen_existing_count + '・引書' + s.yiwen_citation_count + '件（里' + (s.by_kind['里'] || 0) + '・坊' + (s.by_kind['坊'] || 0) + 'は未配置一覧）';
      els.hanweiLegendSummary.textContent = sumTxt;
    }
    if (els.hanweiKindLegend) {
      var order = ['宮殿', '門', '官署', '礼制', '観', '寺', '池園', '邸宅', '橋', '水利', '市場', '里', '坊', 'その他'];
      var html = '';
      order.forEach(function (k) {
        var n = s.by_kind[k] || 0;
        if (!n) return;
        var m = kindMeta(k);
        html += '<div class="legend-row kind-legend-row"><span class="kind-chip chip-legend" style="background:' + m.color + '">' + esc(m.icon) + '</span><span class="kind-legend-label">' + esc(k) + ' ' + n + '</span></div>';
      });
      els.hanweiKindLegend.innerHTML = html;
    }
    if (els.hanweiLegendNote) {
      var note = '『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）。『洛陽伽藍記』北魏レイヤーと同じ漢魏洛陽故城の模式座標系（原点＝宮前閶闔門）・外郭/内城矩形を共有します。位置・範囲・同定は模式・要確認。';
      if (eraKey === 'houhan') note += ' 後漢は南宮・北宮・12門・三市・明堂/靈臺/辟雍/太學等。周城古跡の周施設' + state.hanweiLayers.reference_zhou.length + '件は独立レイヤーにせず参考情報として分離。';
      if (eraKey === 'wei') note += ' 魏は太極殿・華林園・諸殿観・池苑等。『魏城闕古跡』の抽出項目と本文補遺を配置。';
      if (eraKey === 'jin') note += ' 晉は『晉宮閣名』『洛陽宮殿簿』由来の宮殿・門・観・園池・太子宮・12門・三市等に、Issue #11 の佚文輯佚（『晉宮閣名』『洛陽宮殿簿』『洛陽宮室名』『陸機洛陽記』『楊龍驤洛陽記』『華延俊洛陽記』：引書' + (data.summary.yiwen_citation_count || 0) + '件）を追加。諸里45・諸坊10は位置情報なしの未配置一覧・検索で提供し、異字同名は校注で重複マーカーを抑制。底本は公開電子テキストを暫定とし要確認。';
      note += ' 金・元記述' + state.hanweiLayers.reference_gold_yuan.length + '件の分離は維持。';
      els.hanweiLegendNote.textContent = note;
    }
    if (els.hanweiUnplacedBtn) {
      els.hanweiUnplacedBtn.textContent = eraKey === 'jin'
        ? '未配置・里坊一覧（' + s.unplaced + '件）を表示'
        : '未配置（' + s.unplaced + '件）を一覧表示';
    }
  }

  function showHanWeiUnplaced() {
    if (!state.hanweiLayers || !state.hanweiLayers.eras[state.layer]) return;
    var data = state.hanweiLayers.eras[state.layer];
    var fs = data.facilities.filter(function (f) { return f.status === '未配置'; });
    var html = '<h2 class="info-title">' + esc(data.label) + 'レイヤー 未配置一覧（' + fs.length + '件）</h2>';
    html += '<p class="info-subtitle">位置情報が無い、または配置先を特定できない施設（すべて要確認・模式）</p>';
    html += '<div class="info-default">位置情報が無い里・坊（金・元・唐の坊制とは別に、『晉宮閣名』の里坊名を一覧・検索用に保持）を含みます。地図上にはマーカーを置かず、正確な位置を主張しません。</div>';
    var groups = {};
    fs.forEach(function (f) {
      var g = f.kind === '里' ? '里（『晉宮閣名』）' : (f.kind === '坊' ? '坊（『晉宮閣名』）' : 'その他の未配置');
      (groups[g] = groups[g] || []).push(f);
    });
    Object.keys(groups).forEach(function (g) {
      html += '<div class="henanzhi-source"><h3>' + esc(g) + '（' + groups[g].length + '件）</h3><ul class="tang-gap-list">';
      groups[g].forEach(function (f) {
        html += '<li><span class="tang-gap-title">' + esc(f.name) + '</span> <span class="muted">' + esc(f.kind) + '・確度' + esc(f.confidence) + '</span><br><span class="tang-gap-note">' + esc(f.unplaced_reason || f.note) + '</span></li>';
      });
      html += '</ul></div>';
    });
    els.info.innerHTML = html;
    els.info.scrollTop = 0;
  }

  function buildHanWeiSearchIndexes() {
    if (!state.hanweiLayers) return;
    var norm = window.LuoyangSearchNorm.normalize;
    state.hanweiSearchIndexes = {};
    ['houhan', 'wei', 'jin'].forEach(function (ek) {
      var data = state.hanweiLayers.eras[ek];
      var idx = { areas: [], facilities: [] };
      data.areas.forEach(function (a) {
        idx.areas.push({
          type: 'hanwei-area', id: a.id, name: a.name, nameN: norm(a.name + ' ' + a.kind),
          text: norm([a.kind, a.note, a.basis].join(' ')),
          sub: data.label + '区域・' + a.kind + '・模式', obj: a
        });
      });
      data.facilities.forEach(function (f) {
        idx.facilities.push({
          type: 'hanwei-facility', id: f.id, name: f.name, nameN: norm(f.name + ' ' + (f.raw_name || '')),
          text: norm([f.kind, (f.era_tags || []).join(' '), f.area_name, f.note, f.basis, f.source_text, f.description, f.source_kind].join(' ')),
          sub: data.label + '施設・' + f.kind + '・' + (f.location_name || '未配置') + '・確度' + f.confidence, obj: f
        });
      });
      state.hanweiSearchIndexes[ek] = idx;
    });
  }

  function runHanWeiSearch(raw, eraKey) {
    var norm = window.LuoyangSearchNorm.normalize;
    var qn = norm(raw || '').trim();
    if (!qn) return null;
    var tokens = qn.split(/\s+/).filter(Boolean);
    var first = tokens[0];
    var idx = state.hanweiSearchIndexes ? state.hanweiSearchIndexes[eraKey] : null;
    if (!idx) return null;
    function group(arr, limit) {
      var hits = arr.filter(function (it) { return searchMatches(it, tokens); });
      hits.sort(function (a, b) {
        var d = searchScore(a, qn, first) - searchScore(b, qn, first);
        if (Math.abs(d) > 1e-9) return d;
        return a.name.length - b.name.length || a.name.localeCompare(b.name, 'ja');
      });
      return { total: hits.length, hits: hits.slice(0, limit) };
    }
    return { areas: group(idx.areas, 8), facilities: group(idx.facilities, 16) };
  }

  function showHanWeiFacility(id) {
    var f = state.hanweiFacilityById[id];
    if (!f) return;
    var data = state.hanweiLayers.eras[f.era];
    var html = '';
    html += '<h2 class="info-title">' + kindChipHTML(f.kind, 'chip-card') + esc(f.name) + '</h2>';
    var subSrc = f.source_kind === '輯佚' ? '底本暫定・要確認' : '河南志・元代重編本系統・二次編纂';
    html += '<p class="info-subtitle">' + esc(data.label) + 'レイヤー ／ ' + esc(f.source_section) + '（' + esc(subSrc) + '） ／ ' + esc(f.id) + '</p>';
    html += '<div class="info-badges">' +
      badge('確度: ' + f.confidence, 'conf-' + confClass(f.confidence)) +
      badge('河南志（元代重編本系統）', 'henanzhi-layer') + badge('二次編纂', 'term-absent') +
      badge(f.status, f.status === '配置' ? 'term-original' : 'status-unplaced') +
      badge('漢魏洛陽故城・北魏と同座標系（模式）', 'term-absent') + badge('要確認', 'tang-uncertain');
    if (f.source_kind === '補遺') html += badge('本文補遺', 'tang-uncertain');
    if (f.source_kind === '輯佚') html += badge('佚文輯佚（底本未確定）', 'tang-uncertain');
    if ((f.era_tags || []).indexOf('東晉回顧') !== -1) html += badge('東晉回顧', 'tang-uncertain');
    html += '</div><dl>';
    html += '<dt>時代</dt><dd>' + esc(f.era_label) + '（時代タグ: ' + esc((f.era_tags || []).join('・')) + '）</dd>';
    html += '<dt>時代タグ根拠</dt><dd>' + esc(f.era_basis || '—') + ' <strong>要確認</strong></dd>';
    html += '<dt>状態</dt><dd>' + (f.status === '配置'
      ? '配置（漢魏洛陽故城・北魏と同座標系の模式配置）'
      : '未配置（' + esc(f.unplaced_reason) + '）') + '</dd>';
    html += '<dt>種別</dt><dd>' + esc(f.kind) + '（河南志区分: ' + esc(f.source_category) + '）</dd>';
    html += '<dt>所属</dt><dd>' + esc(f.location_name || '—') + '</dd>';
    html += '<dt>位置（模式）</dt><dd>' + esc(f.position_text || '—');
    if (f.status === '配置') html += '<br><span class="muted">x ' + fmtNum(f.x) + 'm ／ y ' + fmtNum(f.y) + 'm（原点＝宮前閶闔門・北魏と同座標系）</span>';
    html += '</dd>';
    if (f.raw_name && f.raw_name !== f.name) html += '<dt>材料の表記</dt><dd>' + esc(f.raw_name) + '</dd>';
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(f) + '</dd>';
    if (f.source_refs && f.source_refs.length) {
      html += '<dt>原文（河南志・' + esc(f.source_section) + '）</dt><dd>' + tangRefsHTML(f.source_refs) + '</dd>';
    } else if (f.source_kind === '輯佚') {
      html += '<dt>原文（河南志）</dt><dd class="muted">河南志に対応する行IDなし（佚文のみ・要確認）</dd>';
    }
    if (f.connection_note) html += '<dt>閣道接続情報（模式）</dt><dd>' + esc(f.connection_note) + ' <strong>要確認</strong></dd>';
    if (f.description && f.description !== f.source_text && f.source_kind !== '輯佚') html += '<dt>材料の記述</dt><dd class="source-text">' + esc(f.description) + '</dd>';
    html += '<dt>配置根拠</dt><dd>' + esc(f.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(f.note || '—') + '</dd></dl>';
    if (f.variant_notes && f.variant_notes.length) {
      html += '<div class="henanzhi-source yiwen-variant"><h3>異字同名の校注（重複マーカーなし・要確認）</h3>';
      f.variant_notes.forEach(function (v) {
        html += '<p><strong>' + esc(v.variant) + '</strong>：' + esc(v.note) + '</p>';
      });
      html += '</div>';
    }
    if (f.yiwen_refs && f.yiwen_refs.length) {
      html += '<div class="henanzhi-source yiwen-source"><h3>佚文出典（輯佚・底本未確定・要確認）</h3>' +
        '<p class="henanzhi-note">散逸した晉洛陽関係書の佚文を公開電子テキスト（Wikisource等）から収集した暫定データです。底本は未確定で、校注本・輯佚本の本文を直接転載せず、引書の公開テキストおよび河南志行対応表の引文を用いています。</p>';
      f.yiwen_refs.forEach(function (r) {
        html += '<div class="yiwen-ref"><p class="yiwen-meta"><strong>' + esc(r.book) + '</strong> ／ ' + esc(r.chapter) + '（' + esc(r.volume) + '） ／ 底本: ' + esc(r.base_text) + '</p>' +
          '<blockquote class="yiwen-quote">' + esc(r.quote) + '</blockquote>' +
          '<p class="yiwen-note">' + esc(r.note) + ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">引文テキストを開く</a></p></div>';
      });
      html += '</div>';
    }
    if (f.wei_crosswalk) {
      var xw = f.wei_crosswalk;
      html += '<div class="henanzhi-source"><h3>北魏レイヤーとの同名対応（校注・要確認）</h3>' +
        '<p>北魏レイヤー（『洛陽伽藍記』）の既存施設 <strong>' + esc(xw.wei_name) + '</strong>（' + esc(xw.wei_place_id) + '・' + esc(xw.wei_kind) + '）と同名です。</p>' +
        '<p class="muted">' + esc(xw.note) + '</p></div>';
    }
    els.info.innerHTML = html;
  }

  function showHanWeiArea(id) {
    var data = state.hanweiLayers.eras[state.layer];
    var a = state.hanweiAreaById[state.layer][id];
    if (!a) return;
    var html = '';
    html += '<h2 class="info-title">' + esc(a.name) + '</h2>';
    html += '<p class="info-subtitle">' + esc(data.label) + 'レイヤー ／ 区域（' + esc(a.kind) + '） ／ ' + esc(a.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + a.confidence, 'conf-' + confClass(a.confidence)) +
      badge('河南志（元代重編本系統）', 'henanzhi-layer') + badge('漢魏洛陽故城・北魏と同座標系（模式）', 'term-absent') + badge('要確認', 'tang-uncertain') + '</div>';
    html += '<dl><dt>模式範囲（m）</dt><dd>' + fmtNum(a.rect.w) + ' × ' + fmtNum(a.rect.h) +
      '<br><span class="muted">x ' + fmtNum(a.rect.x) + '〜' + fmtNum(a.rect.x + a.rect.w) + ' ／ y ' + fmtNum(a.rect.y) + '〜' + fmtNum(a.rect.y + a.rect.h) + '</span></dd>';
    html += '<dt>配置根拠</dt><dd>' + esc(a.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(a.note) + '</dd></dl>';
    els.info.innerHTML = html;
  }

  function makeHanWeiDefaultInfo(eraKey) {
    var data = state.hanweiLayers.eras[eraKey];
    var s = data.summary;
    var kindTxt = Object.keys(s.by_kind).map(function (k) { return k + s.by_kind[k]; }).join('・');
    var html = '<p class="info-default"><strong>' + esc(data.title) + '</strong>を表示中です。区域' + s.areas_total + '・施設' + s.facilities_total +
      '（配置' + s.placed + '・未配置' + s.unplaced + '）を、北魏レイヤーと同じ漢魏洛陽故城の模式座標系（原点＝宮前閶闔門）で模式表示しています。<br>' +
      '<strong>『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）</strong>です。位置・範囲・同定はすべて<strong>模式・要確認</strong>です。</p>' +
      '<p class="info-default" style="margin-top:5px"><strong>確度</strong>: 高' + s.by_confidence['高'] + '・中' + s.by_confidence['中'] + '・低' + s.by_confidence['低'] +
      '／<strong>種別</strong>: ' + esc(kindTxt) + '</p>' +
      '<p class="info-default" style="margin-top:4px"><strong>時代タグ</strong>: ' + esc(data.label) + '（抽出era_tags/era_basisに基づく。推定は要確認）／除外' + s.excluded_count +
      '件・本文補遺' + s.extra_count + '件・北魏同名対応' + s.wei_crosswalk_count + '件</p>' +
      '<p class="info-default" style="margin-top:4px">' + esc((data.notes && data.notes.default) || data.summary.notes.default) + '</p>' +
      '<p class="info-default" style="margin-top:4px">区域・施設マーカーをクリックすると、時代タグ・原文句・行ID・和訳行アンカー（<code>../../河南志/index.html#L####</code>）・出典層・確度・根拠・北魏同名対応を表示します。</p>';
    if (eraKey === 'houhan') {
      html += '<p class="info-default" style="margin-top:4px"><strong>周城古跡</strong>: 周施設' + state.hanweiLayers.reference_zhou.length +
        '件は件数が少ないため独立レイヤーにせず、参考情報（reference_zhou）として分離しています（要確認）。</p>';
    }
    if (eraKey === 'jin' && data.yiwen_summary) {
      var yw = data.yiwen_summary;
      html += '<p class="info-default" style="margin-top:4px"><strong>佚文輯佚（Issue #11）</strong>: 引書' + yw.citations_total +
        '件・既存施設への出典追加' + s.yiwen_existing_count + '件・新規' + s.yiwen_new_count + '件（うち里' + yw.li_total +
        '・坊' + yw.fang_total + 'は位置情報なしの未配置一覧・検索用）・閣道接続情報' + s.yiwen_connection_count +
        '件・異字同名校注' + s.yiwen_variant_count + '件。底本は公開電子テキスト（Wikisource等）を暫定とし、底本未確定・要確認です。</p>' +
        '<p class="info-default" style="margin-top:4px"><strong>未配置・里坊一覧</strong>: 凡例の「未配置・里坊一覧」ボタン、または検索欄から里・坊名を検索できます。位置情報が無いものは地図上にマーカーを置かず、正確な位置を主張しません（要確認）。</p>';
    }
    html += '<p class="info-default" style="margin-top:4px"><strong>金・元参考</strong>: ' + state.hanweiLayers.reference_gold_yuan.length +
      '件は時代別レイヤーに混入させず分離を維持しています。</p>';
    return html;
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
    else if (type === 'tang-fang') showTangFang(id);
    else if (type === 'era-fang') showEraFang(id);
    else if (type === 'era-facility') showEraFacility(id);
    else if (type === 'era-area') showEraArea(id);
    else if (type === 'hanwei-facility') showHanWeiFacility(id);
    else if (type === 'hanwei-area') showHanWeiArea(id);
    else if (type === 'tang-facility') showTangFacility(id);
    else if (type === 'tang-market') showTangMarket(id);
    else if (type === 'tang-area') showTangArea(id);
    else if (type === 'tang-linear') showTangLinear(id);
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

  // ---------- 唐洛陽レイヤー：情報カード ----------
  function tangLayerBadge(layer) {
    var cls = 'tang-layer-badge';
    if (layer === '徐松原文') cls += ' orig-xusong';
    else if (layer === '張穆校補') cls += ' orig-zhangmu';
    else if (layer === '程鴻詔校補記') cls += ' orig-cheng';
    return '<span class="' + cls + '">' + esc(layer || '—') + '</span>';
  }

  function tangRefHTML(r) {
    var work = r.work_label || '唐兩京城坊考 巻五';
    return '<div class="source-ref tang-source-ref' + (r.work_label === '河南志' ? ' henanzhi-ref' : '') + '">' +
      '<span class="src-meta">原文行の層: ' + tangLayerBadge(r.source_layer) + ' ／ ' +
      '<a href="' + esc(r.link) + '" target="_blank" rel="noopener">' + esc(work) + ' ' + esc(r.ref) + '（和訳行アンカー）</a></span>' +
      '<span class="source-text">「' + esc(r.source_text) + '」</span></div>';
  }

  function tangRefsHTML(refs) {
    var html = '';
    (refs || []).forEach(function (r) { html += tangRefHTML(r); });
    return html;
  }

  function tangSourceLayerHTML(item) {
    var origLayers = [];
    (item.source_refs || []).forEach(function (r) {
      if (r.source_layer && origLayers.indexOf(r.source_layer) === -1) origLayers.push(r.source_layer);
    });
    if (!origLayers.length && item.original_layer) origLayers.push(item.original_layer);
    var html = '<span class="tang-layer-badge">' + esc(item.source_layer) + '</span>';
    html += '<br><span class="muted">原文行の出典層:</span> ';
    html += origLayers.map(tangLayerBadge).join(' ') || '—';
    return html;
  }

  function tangCrosswalkHTML(name) {
    var xw = state.tangCrosswalkByTang[name];
    if (!xw) {
      return '<div class="tang-crosswalk"><h3>北魏参考対応（別表示）</h3>' +
        '<p class="muted">この唐洛陽の坊に対応する北魏里坊は参考対応データに登録されていません。唐洛陽と北魏洛陽は時代・城域・坊制が異なるため、直接対応させません。</p></div>';
    }
    return '<div class="tang-crosswalk"><h3>北魏参考対応（別表示・要確認）</h3>' +
      '<p>唐洛陽「' + esc(xw.tang_name) + '」 ↔ 北魏「' + esc(xw.beiwei_name) + '」（' + esc(xw.beiwei_id) + '）／' + esc(xw.relation) + '・確度 ' + esc(xw.confidence) + '</p>' +
      '<p class="muted">' + esc(xw.note) + ' 唐洛陽レイヤーとは別座標系・別データであり、位置や範囲の同一性を示すものではありません。</p>' +
      '<button type="button" class="tang-crosswalk-btn" data-open-wei-fang="' + esc(xw.beiwei_id) + '">北魏レイヤーへ切替えて「' + esc(xw.beiwei_name) + '」を表示</button></div>';
  }

  function henanzhiSourceHTML(kind, id) {
    var hz = state.tangHenanzhi;
    if (!hz) return '';
    var html = '<div class="henanzhi-source">';
    html += '<h3>『河南志』出典（元代重編本系統・二次編纂）</h3>';
    html += '<p class="henanzhi-note">宋敏求の都城志の元代重編本系統（二次編纂）で、清・徐松『唐兩京城坊考』とは別系統の出典です。対応・同定はGIS対応表に基づき、推定同定は要確認。</p>';
    if (kind === 'fang') {
      var f = state.henanzhiFangById[id];
      if (!f) {
        html += '<p class="muted">『河南志』京城門坊街隅古跡の120坊に対応する坊名なし（唐のみの坊・要確認）。</p>';
      } else {
        html += '<p><span class="henanzhi-badge">' + esc(f.status) + '</span> <strong>河南志 ' + esc(f.henanzhi_no) + '：' + esc(f.henanzhi_name) + '</strong>（確度 ' + esc(f.confidence) + '）</p>';
        html += '<p class="muted">' + esc(f.note) + '</p>';
        html += tangRefsHTML(f.source_refs);
      }
    } else if (kind === 'area') {
      var a = state.henanzhiAreaById[id];
      if (a) {
        html += '<p><strong>河南志「' + esc(a.title) + '」</strong></p>';
        html += '<p class="muted">' + esc(a.note) + '</p>';
        html += tangRefsHTML(a.source_refs);
      } else {
        html += '<p class="muted">この区域に対応する『河南志』唐城闕古跡の記事は登録されていません。</p>';
      }
    } else if (kind === 'facility') {
      var arr = state.henanzhiFacilityById[id] || [];
      if (!arr.length) {
        html += '<p class="muted">『河南志』唐城闕古跡の抽出226施設に対応する記載なし（要確認）。</p>';
      } else {
        arr.forEach(function (m) {
          html += '<div class="henanzhi-match"><p><span class="henanzhi-badge">' + esc(m.status) + '</span> <strong>河南志「' + esc(m.henanzhi_name) + '」</strong>（' + esc(m.category) + '・確度 ' + esc(m.confidence) + '）</p>';
          html += '<p class="muted">' + esc(m.note) + '</p>';
          html += tangRefsHTML(m.source_refs);
          html += '</div>';
        });
      }
    }
    html += '</div>';
    return html;
  }

  function tangCommonHead(item, categoryLabel) {
    var html = '';
    html += '<h2 class="info-title">' + esc(item.name) + '</h2>';
    html += '<p class="info-subtitle">唐洛陽 ' + esc(categoryLabel) + ' ／ 唐兩京城坊考 巻五（清・徐松の考証） ／ ' + esc(item.id) + '</p>';
    html += '<div class="info-badges">' +
      badge('確度: ' + item.confidence, 'conf-' + confClass(item.confidence)) +
      badge('清・徐松の考証', 'tang-layer') +
      badge('独自座標系・模式', 'term-absent') +
      badge('要確認', 'tang-uncertain') +
      badge(item.rect ? '配置（模式）' : '参考（未配置）', item.rect ? 'term-original' : 'status-unplaced') +
      '</div>';
    return html;
  }

  function showTangFang(id) {
    var f = state.tangFangById[id];
    if (!f) return;
    var html = tangCommonHead(f, '坊');
    html += '<dl>';
    html += '<dt>状態</dt><dd>' + (f.rect
      ? '配置（独自座標系の模式セル。位置は推定）'
      : '参考（西市の旧名と見られ、独立した坊かは要確認。地図セルなし）') + '</dd>';
    html += '<dt>所在地（模式）</dt><dd>' + esc(f.position_text || f.column_name) +
      '<br><span class="muted">原点＝定鼎門街×洛水。北魏レイヤーとは別座標系（直接重ねません）。</span></dd>';
    if (f.rect) {
      html += '<dt>模式矩形（m）</dt><dd>' + fmtNum(f.rect.w) + ' × ' + fmtNum(f.rect.h) +
        '<br><span class="muted">x ' + fmtNum(f.rect.x) + '〜' + fmtNum(f.rect.x + f.rect.w) + ' ／ y ' + fmtNum(f.rect.y) + '〜' + fmtNum(f.rect.y + f.rect.h) + '</span></dd>';
    }
    if (f.name_note) html += '<dt>坊名の要確認</dt><dd>' + esc(f.name_note) + '</dd>';
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(f) + '</dd>';
    html += '<dt>原文（清・徐松の考証）</dt><dd>' + tangRefsHTML(f.source_refs) + '</dd>';
    if (f.description && f.description !== f.source_text) {
      html += '<dt>材料の記述</dt><dd class="source-text">' + esc(f.description) + '</dd>';
    }
    html += '<dt>配置根拠</dt><dd>' + esc(f.basis) + ' <strong>要確認</strong></dd>';
    var fNote = f.note || '';
    if (fNote.indexOf('要確認') === -1) fNote += ' 推定配置・同定は要確認。';
    html += '<dt>注記</dt><dd>' + esc(fNote) + '</dd>';
    html += '</dl>';
    html += henanzhiSourceHTML('fang', f.id);
    html += tangCrosswalkHTML(f.name);
    els.info.innerHTML = html;
  }

  function showTangMarket(id) {
    var m = state.tangMarketById[id];
    if (!m) return;
    var html = tangCommonHead(m, '市');
    html += '<dl>';
    html += '<dt>状態</dt><dd>配置（独自座標系の模式セル。位置・範囲は推定）</dd>';
    html += '<dt>所在地（模式）</dt><dd>' + esc(m.position_text) +
      '<br><span class="muted">原点＝定鼎門街×洛水。北魏レイヤーとは別座標系。</span></dd>';
    html += '<dt>模式矩形（m）</dt><dd>' + fmtNum(m.rect.w) + ' × ' + fmtNum(m.rect.h) +
      '<br><span class="muted">x ' + fmtNum(m.rect.x) + '〜' + fmtNum(m.rect.x + m.rect.w) + ' ／ y ' + fmtNum(m.rect.y) + '〜' + fmtNum(m.rect.y + m.rect.h) + '</span></dd>';
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(m) + '</dd>';
    html += '<dt>原文（清・徐松の考証）</dt><dd>' + tangRefsHTML(m.source_refs) + '</dd>';
    html += '<dt>根拠・注記</dt><dd>' + esc(m.basis || '—') + ' <strong>要確認</strong></dd>';
    html += '</dl>';
    html += tangCrosswalkHTML(m.name);
    els.info.innerHTML = html;
  }

  function showTangArea(id) {
    var a = state.tangAreaById[id];
    if (!a) return;
    var html = tangCommonHead(a, '区域（' + a.kind + '）');
    html += '<dl>';
    html += '<dt>状態</dt><dd>' + esc(a.term_status || '—') + '</dd>';
    html += '<dt>模式範囲（m）</dt><dd>' + fmtNum(a.rect.w) + ' × ' + fmtNum(a.rect.h) +
      '<br><span class="muted">x ' + fmtNum(a.rect.x) + '〜' + fmtNum(a.rect.x + a.rect.w) + ' ／ y ' + fmtNum(a.rect.y) + '〜' + fmtNum(a.rect.y + a.rect.h) + '</span></dd>';
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(a) + '</dd>';
    html += '<dt>原文（清・徐松の考証）</dt><dd>' + tangRefsHTML(a.source_refs) + '</dd>';
    html += '<dt>根拠</dt><dd>' + esc(a.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(a.note) + '</dd>';
    html += '</dl>';
    html += henanzhiSourceHTML('area', a.id);
    els.info.innerHTML = html;
  }

  function showTangLinear(id) {
    var w = state.tangLinearById[id];
    if (!w) return;
    var html = tangCommonHead(w, (w.type === 'water' ? '水系' : '街路') + '（' + w.kind + '）');
    html += '<dl>';
    html += '<dt>幅（模式）</dt><dd>' + esc(w.width_m) + 'm<br><span class="muted">模式採用値（実測ではありません）</span></dd>';
    if (w.geometry) {
      html += '<dt>模式線</dt><dd>(' + fmtNum(w.geometry.x1) + ', ' + fmtNum(w.geometry.y1) + ') → (' + fmtNum(w.geometry.x2) + ', ' + fmtNum(w.geometry.y2) + ')</dd>';
    }
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(w) + '</dd>';
    html += '<dt>原文（清・徐松の考証）</dt><dd>' + tangRefsHTML(w.source_refs) + '</dd>';
    html += '<dt>根拠</dt><dd>' + esc(w.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(w.note) + '</dd>';
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function showTangFacility(id) {
    var f = state.tangFacilityById[id];
    if (!f) return;
    var isHz = f.source_work === '河南志';
    var html = '';
    html += '<h2 class="info-title">' + kindChipHTML(f.kind, 'chip-card') + esc(f.name) + '</h2>';
    html += '<p class="info-subtitle">唐洛陽 施設（' + esc(f.kind) + '） ／ ' +
      (isHz ? '河南志・唐城闕古跡（元代重編本系統・二次編纂）' : '唐兩京城坊考 巻五（清・徐松の考証）') + ' ／ ' + esc(f.id) + '</p>';
    html += '<div class="info-badges">' +
      badge('確度: ' + f.confidence, 'conf-' + confClass(f.confidence)) +
      (isHz ? badge('河南志（元代重編本系統）', 'henanzhi-layer') + badge('二次編纂', 'term-absent') : badge('清・徐松の考証', 'tang-layer')) +
      badge('独自座標系・模式', 'term-absent') +
      (f.excavated ? badge('発掘確認済み', 'term-original') : badge('要確認', 'tang-uncertain')) +
      badge(f.status, f.status === '配置' ? 'term-original' : 'status-unplaced') +
      '</div>';
    html += '<dl>';
    html += '<dt>状態</dt><dd>' + (f.status === '配置'
      ? '配置（独自座標系の模式配置。' + (f.place_type === 'ward' ? '坊内の相対位置' : '区域内の模式位置') + '）'
      : '未配置（' + esc(f.unplaced_reason) + '）') + '</dd>';
    html += '<dt>種別</dt><dd>' + esc(f.kind) + '（材料区分: ' + esc(f.source_category) + '）</dd>';
    html += '<dt>所属</dt><dd>' + esc(f.location_name || '—') +
      (f.ward_name ? '（坊）' : (f.area_name ? '（区域）' : '')) + '</dd>';
    html += '<dt>位置（模式）</dt><dd>' + esc(f.position_text || '—');
    if (f.status === '配置') {
      html += '<br><span class="muted">x ' + fmtNum(f.x) + 'm ／ y ' + fmtNum(f.y) + 'm（原点＝定鼎門街×洛水）</span>';
    }
    html += '</dd>';
    if (f.raw_name && f.raw_name !== f.name) {
      html += '<dt>材料の表記</dt><dd>' + esc(f.raw_name) + ' <span class="muted">（表示名は語頭整理。原文表記は保持）</span></dd>';
    }
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(f) + '</dd>';
    html += '<dt>原文（' + (isHz ? '河南志・唐城闕古跡' : '清・徐松の考証') + '）</dt><dd>' + tangRefsHTML(f.source_refs) + '</dd>';
    if (f.description && f.description !== f.source_text) {
      html += '<dt>材料の記述</dt><dd class="source-text">' + esc(f.description) + '</dd>';
    }
    html += '<dt>配置根拠</dt><dd>' + esc(f.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(f.note || '—') + '</dd>';
    html += '</dl>';
    if (!isHz) html += henanzhiSourceHTML('facility', f.id);
    var xw = state.tangCrosswalkByTang[f.name];
    if (xw) html += tangCrosswalkHTML(f.name);
    els.info.innerHTML = html;
  }

  function showTangUnplaced() {
    clearSelection();
    var d = state.tangFacilities;
    if (!d) return;
    var html = '';
    html += '<h2 class="info-title">唐洛陽 未配置施設一覧（' + d.unplaced.length + '件）</h2>';
    html += '<p class="info-subtitle">唐兩京城坊考 巻五（清・徐松の考証）＋河南志（元代重編本系統・二次編纂） ／ 全' + d.summary.total + '件のうち配置できないもの</p>';
    html += '<div class="info-badges">' + badge('全' + d.summary.total + '件', 'term-original') +
      badge('配置' + d.summary.placed, 'term-original') + badge('未配置' + d.summary.unplaced, 'status-unplaced') +
      badge('清・徐松の考証', 'tang-layer') + badge('河南志（二次編纂）', 'henanzhi-layer') + badge('要確認', 'tang-uncertain') + '</div>';
    html += '<p class="info-default">既存の外郭門との重複、門数/方位の抽出断片、河渠記事、河南志の河渠線状などを未配置として記録しています。カードは検索からも開けます。</p>';
    html += '<ol class="tang-gap-list">';
    d.unplaced.forEach(function (u) {
      html += '<li><span class="tang-gap-title">' + esc(u.name) + '</span> <span class="muted">（' + esc(u.kind) + '／' + esc(u.location_name || '—') + '）</span>' +
        '<span class="tang-gap-note">' + esc(u.reason) + '</span>' + tangRefsHTML(u.source_refs) + '</li>';
    });
    html += '</ol>';
    els.info.innerHTML = html;
    els.info.scrollTop = 0;
  }

  function showTangGaps() {
    clearSelection();
    var g = state.tang.gaps;
    var rec = g.reconciliation || {};
    var html = '';
    html += '<h2 class="info-title">唐洛陽 差分要確認（本文113坊＋3市／材料108坊）</h2>';
    html += '<p class="info-subtitle">唐兩京城坊考 巻五（清・徐松の考証） ／ 要確認記録</p>';
    html += '<div class="info-badges">' + badge('本文 113坊＋3市', 'term-original') + badge('材料 108坊＋3市', 'term-absent') +
      badge('差 5件', 'tang-uncertain') + badge('清・徐松の考証', 'tang-layer') + badge('要確認', 'tang-uncertain') + '</div>';
    html += '<dl>';
    html += '<dt>要旨</dt><dd>' + esc(g.headline) + '</dd>';
    if (rec.formula) html += '<dt>件数整合</dt><dd>' + esc(rec.formula) + '</dd>';
    if (rec.note) html += '<dt>注記</dt><dd>' + esc(rec.note) + '</dd>';
    html += '<dt>差5件の要確認項目（' + g.items.length + '件）</dt><dd><ol class="tang-gap-list">';
    g.items.forEach(function (it) {
      html += '<li><span class="tang-gap-title">' + esc(it.title) + '</span><span class="tang-gap-note">' + esc(it.note) + '</span>';
      html += tangRefsHTML(it.source_refs);
      html += '</li>';
    });
    html += '</ol></dd>';
    html += '<dt>北魏参考対応</dt><dd>' + state.tang.crosswalk.length + '件（' +
      state.tang.crosswalk.map(function (x) { return x.tang_name + '↔' + x.beiwei_name; }).join('、') +
      '）／別表示・確度 低・要確認。坊カードの「北魏参考対応」節を参照。</dd>';
    html += '</dl>';
    els.info.innerHTML = html;
    els.info.scrollTop = 0;
  }

  function showEraFang(id) {
    var f = state.eraFangById[id];
    if (!f) return;
    var data = state.eraLayers.eras[state.layer];
    var html = '';
    html += '<h2 class="info-title">' + esc(f.name) + '</h2>';
    html += '<p class="info-subtitle">' + esc(data.label) + '坊（河南志120坊・坊格子） ／ ' + esc(f.id) + '</p>';
    html += '<div class="info-badges">' +
      badge(f.status, f.status === '対応' ? 'term-original' : (f.status === '未収録' ? 'status-unplaced' : 'tang-uncertain')) +
      badge('確度: ' + f.confidence, 'conf-' + confClass(f.confidence)) +
      badge('河南志（元代重編本系統）', 'henanzhi-layer') + badge('二次編纂', 'term-absent') +
      badge('模式', 'term-absent') + badge('要確認', 'tang-uncertain') + '</div>';
    html += '<dl>';
    html += '<dt>河南志</dt><dd>' + esc(f.status) + '／第' + esc(f.henanzhi_no) + '坊・行 ' + esc(f.line_id) + '</dd>';
    html += '<dt>唐108条目との関係</dt><dd>' + (f.tang_id ? esc(f.tang_id) + '「' + esc(f.tang_name) + '」に対応' : '唐108条目に対応する坊名なし（未収録16坊の一つ）') + '</dd>';
    html += '<dt>状態</dt><dd>' + (f.extra
      ? '河南志120坊のうち唐108条目に無い16坊。近接する既存坊セルの空きスロットへ模式配置（要確認）。'
      : '河南志120坊の坊格子セル（唐レイヤーの模式セルを共有）。') + '</dd>';
    html += '<dt>模式矩形（m）</dt><dd>' + fmtNum(f.rect.w) + ' × ' + fmtNum(f.rect.h) +
      '<br><span class="muted">x ' + fmtNum(f.rect.x) + '〜' + fmtNum(f.rect.x + f.rect.w) + ' ／ y ' + fmtNum(f.rect.y) + '〜' + fmtNum(f.rect.y + f.rect.h) + '</span></dd>';
    html += '<dt>出典層</dt><dd><span class="henanzhi-badge">' + esc(f.source_layer) + '</span></dd>';
    html += '<dt>原文（河南志・京城門坊街隅古跡）</dt><dd>' + tangRefsHTML(f.source_refs) + '</dd>';
    if (f.note) html += '<dt>注記</dt><dd>' + esc(f.note) + '</dd>';
    html += '<dt>配置根拠</dt><dd>『河南志』（元代重編本系統・二次編纂）の坊見出し・GIS対応表に基づく模式配置。坊格子・同定は要確認。</dd>';
    html += '</dl>';
    if (state.layer === 'song') {
      var fc = state.eraLayers.fang_crosswalk;
      html += '<div class="henanzhi-source"><h3>坊の校注（河南志120坊と唐108条目・本文113坊）</h3>' +
        '<p class="muted">' + esc(fc.note) + ' 未収録16坊・唐のみ4坊・表記異同5件は要確認。坊格子・唐108条目は変更していません。</p></div>';
    }
    els.info.innerHTML = html;
  }

  function showEraFacility(id) {
    var f = state.eraFacilityById[id];
    if (!f) return;
    var data = state.eraLayers.eras[f.era];
    var html = '';
    html += '<h2 class="info-title">' + kindChipHTML(f.kind, 'chip-card') + esc(f.name) + '</h2>';
    var subSrc = f.source_kind === '洛陽名園記' ? '洛陽名園記（北宋・李格非・四庫全書本暫定・底本未確定）' : '河南志・元代重編本系統・二次編纂';
    html += '<p class="info-subtitle">' + esc(data.label) + 'レイヤー ／ ' + esc(f.source_section) + '（' + esc(subSrc) + '） ／ ' + esc(f.id) + '</p>';
    html += '<div class="info-badges">' +
      badge('確度: ' + f.confidence, 'conf-' + confClass(f.confidence)) +
      badge('河南志（元代重編本系統）', 'henanzhi-layer') + badge('二次編纂', 'term-absent') +
      badge(f.status, f.status === '配置' ? 'term-original' : 'status-unplaced') +
      badge('独自座標系・模式', 'term-absent') + badge('要確認', 'tang-uncertain');
    if (f.outer_gate) html += badge('外城門（' + (f.direction || '?') + '面）', 'tang-uncertain');
    if (f.source_kind === '外城門補遺') html += badge('外城門研究補遺（宋史）', 'tang-uncertain');
    if (f.source_kind === '坊注再抽出') html += badge('坊注再抽出（北宋存続・要確認）', 'tang-uncertain');
    if (f.source_kind === '洛陽名園記') html += badge('洛陽名園記（北宋・四庫全書本暫定・底本未確定）', 'tang-uncertain');
    if (f.garden) html += badge('園（亭臺は説明に含む）', 'term-absent');
    html += '</div><dl>';
    html += '<dt>時代</dt><dd>' + esc(f.era_label) + '（時代タグ: ' + esc((f.era_tags || []).join('・')) + '）</dd>';
    html += '<dt>時代タグ根拠</dt><dd>' + esc(f.era_basis || '—') + ' <strong>要確認</strong></dd>';
    html += '<dt>状態</dt><dd>' + (f.status === '配置'
      ? '配置（独自座標系の模式配置。' + (f.place_type === 'ward' ? '坊内の相対位置' : '区域内の模式位置') + '）'
      : '未配置（' + esc(f.unplaced_reason) + '）') + '</dd>';
    html += '<dt>種別</dt><dd>' + esc(f.kind) + '（河南志区分: ' + esc(f.source_category) + '）</dd>';
    if (f.source_kind === '洛陽名園記' && f.book_name && f.book_name !== f.name) {
      html += '<dt>正本表記</dt><dd>『洛陽名園記』正本では「' + esc(f.book_name) + '」（GIS表記「' + esc(f.name) + '」・要確認）</dd>';
    }
    html += '<dt>所属</dt><dd>' + esc(f.location_name || '—') + (f.ward_name ? '（坊）' : (f.area_name ? '（区域）' : '')) + '</dd>';
    html += '<dt>位置（模式）</dt><dd>' + esc(f.position_text || '—');
    if (f.status === '配置') {
      html += '<br><span class="muted">x ' + fmtNum(f.x) + 'm ／ y ' + fmtNum(f.y) + 'm（原点＝定鼎門街×洛水）</span>';
    }
    html += '</dd>';
    if (f.outer_gate) html += '<dt>外城門</dt><dd>' + esc(f.direction || '?') + '面の外城（羅郭城）門。城壁上の模式位置（要確認）。</dd>';
    if (f.owner) html += '<dt>所有者・来歴</dt><dd>' + esc(f.owner) + '</dd>';
    if (f.raw_name !== f.name) html += '<dt>材料の表記</dt><dd>' + esc(f.raw_name) + '</dd>';
    if (f.reenrich_note) html += '<dt>坊注再抽出</dt><dd>' + esc(f.reenrich_note) + ' <strong>要確認</strong></dd>';
    html += '<dt>出典層</dt><dd>' + tangSourceLayerHTML(f) + '</dd>';
    if (f.source_refs && f.source_refs.length) {
      html += '<dt>原文（河南志・' + esc(f.source_section) + '）</dt><dd>' + tangRefsHTML(f.source_refs) + '</dd>';
    } else if (f.source_kind === '外城門補遺') {
      html += '<dt>原文（河南志）</dt><dd class="muted">河南志には西面門の記載なし（宋史地理志・外城門研究を参照・要確認）。</dd>';
    } else if (f.source_kind === '洛陽名園記') {
      html += '<dt>原文（河南志）</dt><dd class="muted">河南志に行IDなし（洛陽名園記本文を参照・要確認）。</dd>';
    }
    if (f.description && f.description !== f.source_text && f.source_kind !== '洛陽名園記') html += '<dt>材料の記述</dt><dd class="source-text">' + esc(f.description) + '</dd>';
    html += '<dt>配置根拠</dt><dd>' + esc(f.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(f.note || '—') + '</dd>';
    html += '</dl>';
    if (f.research_refs && f.research_refs.length) {
      var isGardenRef = f.research_refs.some(function (r) { return r.work === '洛陽名園記'; });
      if (isGardenRef) {
        html += '<div class="henanzhi-source garden-source"><h3>洛陽名園記（北宋・李格非・四庫全書本暫定・底本未確定・要確認）</h3>' +
          '<p class="henanzhi-note">底本はWikisource『洛陽名園記 (四庫全書本)』revid 14234065（文淵閣四庫全書 0587冊・未校正）を暫定とし、<strong>底本未確定</strong>です。原文句（園条の主要句）と和訳ページの該当行アンカー（全416行）を表示します。「／」は原文行（和訳1行）の区切り。亭臺等は本文に含め、別マーカー化していません。現代校注本の本文は使用していません。</p>';
      } else {
        html += '<div class="henanzhi-source outer-gate-source"><h3>外城門研究校注（河南志・宋史・宋会要）</h3>' +
          '<p class="henanzhi-note">五代・北宋の外城（羅郭城）門について、河南志京城部・宋史地理志・宋会要輯稿の記事を併記します。底本は公開電子テキスト（Wikisource）・河南志行対応表を暫定とし、異同・位置は要確認です。</p>';
      }
      f.research_refs.forEach(function (r) {
        if (r.work === '洛陽名園記' && r.translation_url) {
          var gLineLabel = (r.line_ids || []).join('・');
          var gisCls = r.gis_status === '推定' ? ' is-estimated' : (r.gis_status === '未収録' ? ' is-unrecorded' : ' is-matched');
          html += '<div class="yiwen-ref garden-ref">' +
            '<p class="yiwen-meta"><strong>' + esc(r.work) + '</strong> ／ ' + esc(r.chapter) + '</p>' +
            '<p class="garden-main-label">原文句（園条の主要句・四庫全書本・底本未確定）</p>' +
            '<blockquote class="yiwen-quote garden-main-quote">' + esc(r.quote) + '</blockquote>' +
            '<p class="garden-line-link"><a href="' + esc(r.translation_url) + '" target="_blank" rel="noopener">和訳行 ' + esc(gLineLabel) + ' を開く（洛陽名園記）</a></p>' +
            '<p class="garden-gis"><span class="garden-gis-badge' + gisCls + '">GIS対応表: ' + esc(r.gis_status) + '</span> ' +
              esc(r.gis_clue || '') + (r.gis_note ? ' ' + esc(r.gis_note) : '') + '</p>';
          if (r.collation) {
            html += '<div class="garden-collation"><strong>校注 ' + esc(r.collation.id || '') + ' ' + esc(r.collation.title || '') + '（異同・要確認）</strong>' +
              '<p>' + esc(r.collation.note || '') + '</p>';
            if (r.collation.variants && r.collation.variants.length) {
              html += '<ul class="garden-collation-variants">';
              r.collation.variants.forEach(function (v) {
                html += '<li><span class="garden-variant-witness">' + esc(v.witness) + '</span>「' + esc(v.text) + '」</li>';
              });
              html += '</ul>';
            }
            html += '<p class="garden-collation-link"><a href="' + esc(r.collation.url) + '" target="_blank" rel="noopener">校注行 ' + esc(r.collation.anchor_line || '') + ' を開く（洛陽名園記・校注 ' + esc(r.collation.id || '') + '）</a></p></div>';
          }
          html += '<p class="yiwen-note">底本: ' + esc(r.base_text) + '。' + esc(r.note) +
            ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">引文テキストを開く</a></p>';
          if (r.full_quote) {
            html += '<details class="garden-fulltext"><summary>園条全文（四庫全書本・暫定・底本未確定）を表示</summary>' +
              '<blockquote class="yiwen-quote garden-full-quote">' + esc(r.full_quote) + '</blockquote></details>';
          }
          html += '</div>';
          return;
        }
        html += '<div class="yiwen-ref"><p class="yiwen-meta"><strong>' + esc(r.work) + '</strong> ／ ' + esc(r.chapter) + '</p>' +
          '<blockquote class="yiwen-quote">' + esc(r.quote) + '</blockquote>' +
          '<p class="yiwen-note">' + esc(r.note) + ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">引文テキストを開く</a></p></div>';
      });
      html += '</div>';
    }
    els.info.innerHTML = html;
  }

  function showEraArea(id) {
    var data = state.eraLayers.eras[state.layer];
    var a = state.eraAreaById[state.layer][id];
    if (!a) return;
    var html = '';
    html += '<h2 class="info-title">' + esc(a.name) + '</h2>';
    html += '<p class="info-subtitle">' + esc(data.label) + 'レイヤー ／ 区域（' + esc(a.kind) + '） ／ ' + esc(a.id) + '</p>';
    html += '<div class="info-badges">' + badge('確度: ' + a.confidence, 'conf-' + confClass(a.confidence)) +
      badge('河南志（元代重編本系統）', 'henanzhi-layer') + badge('独自座標系・模式', 'term-absent') + badge('要確認', 'tang-uncertain') + '</div>';
    html += '<dl>';
    html += '<dt>模式範囲（m）</dt><dd>' + fmtNum(a.rect.w) + ' × ' + fmtNum(a.rect.h) +
      '<br><span class="muted">x ' + fmtNum(a.rect.x) + '〜' + fmtNum(a.rect.x + a.rect.w) + ' ／ y ' + fmtNum(a.rect.y) + '〜' + fmtNum(a.rect.y + a.rect.h) + '</span></dd>';
    html += '<dt>配置根拠</dt><dd>' + esc(a.basis) + ' <strong>要確認</strong></dd>';
    html += '<dt>注記</dt><dd>' + esc(a.note) + '</dd>';
    html += '</dl>';
    els.info.innerHTML = html;
  }

  function makeEraDefaultInfo(eraKey) {
    var data = state.eraLayers.eras[eraKey];
    var s = data.summary;
    var kindTxt = Object.keys(s.by_kind).map(function (k) { return k + s.by_kind[k]; }).join('・');
    var html = '<p class="info-default"><strong>' + esc(data.title) + '</strong>を表示中です。坊格子120（河南志）・区域' + s.areas_total + '・施設' + s.facilities_total + '（配置' + s.placed + '・未配置' + s.unplaced + '）を模式表示しています。<br>' +
      '<strong>『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）</strong>で、清・徐松『唐兩京城坊考』とは別系統の出典です。位置・範囲・同定はすべて<strong>模式・要確認</strong>です。</p>' +
      '<p class="info-default" style="margin-top:5px"><strong>確度</strong>: 高' + s.by_confidence['高'] + '・中' + s.by_confidence['中'] + '・低' + s.by_confidence['低'] + '／<strong>種別</strong>: ' + esc(kindTxt) + '</p>' +
      '<p class="info-default" style="margin-top:4px"><strong>時代タグ</strong>: ' + esc(data.label) + '（抽出era_tags/era_basisに基づく。推定は要確認）／除外' + s.excluded_count + '件（人物・用語・坊・文脈断片等）</p>' +
      '<p class="info-default" style="margin-top:4px">' + esc((data.notes && data.notes.default) || data.summary.notes.default) + '</p>' +
      '<p class="info-default" style="margin-top:4px">坊・区域・施設マーカーをクリックすると、原文句・行ID・和訳行アンカー（<code>../../河南志/index.html#L####</code>）・出典層・確度・根拠を表示します。</p>';
    if (eraKey === 'sui') {
      html += '<p class="info-default" style="margin-top:4px"><strong>隋103里との関係</strong>: 『唐兩京城坊考』L2987に「隋曰里一百三」とありますが、本抽出・河南志120坊との対応は確定できません。坊格子は河南志120坊を共有し、隋代の里数との関係は<strong>要確認</strong>です。</p>';
    }
    if (eraKey === 'song') {
      var fc = state.eraLayers.fang_crosswalk;
      html += '<p class="info-default" style="margin-top:4px"><strong>坊の校注</strong>: 河南志120坊＝唐108条目対応104（対応99・推定5）＋未収録16。唐のみ4坊・表記異同5件は要確認。坊格子・唐108条目不変更。金・元記述' + state.eraLayers.reference_gold_yuan.length + '件は参考情報として分離しています。</p>';
    }
    if ((eraKey === 'wudai' || eraKey === 'song') && state.eraLayers.outer_gate_research) {
      var og = state.eraLayers.outer_gate_research;
      if (eraKey === 'wudai') html += '<p class="info-default" style="margin-top:4px"><strong>外城門（追加調査）</strong>: 五代の外城8門（定鼎・長夏・厚載・上東・建春・永通・安喜・徽安）を追加。永通門は周廣順中猶存、宋初に廢塞され羅門が開かれた（河南志L0021）。羅門・關門は五代の記載未確認のため含めていません（要確認）。</p>';
      if (eraKey === 'song') html += '<p class="info-default" style="margin-top:4px"><strong>外城門（追加調査）</strong>: 北宋は南3・東3・西1（關門）・北2の計9門（宋史地理志）。河南志・宋会要は西面門を挙げず8門。西面關門を追加し、既存8門に外城門の研究校注を付与。永通門は宋初廢塞、羅門は宋初に開かれた（要確認）。</p>';
    }
    if (eraKey === 'wudai') {
      var wc = (state.eraLayers.eras.wudai.temple_candidates || []).length;
      html += '<p class="info-default" style="margin-top:4px"><strong>五代の範囲</strong>: 五代（後梁・後唐・後晉・後漢・後周）タグは宋城闕古跡・京城部から抽出し、外城8門（定鼎・長夏・厚載・上東・建春・永通・安喜・徽安）を追加しています。永通門は周廣順中猶存、宋初廢塞（河南志L0021）。羅門・關門は五代の記載未確認のため含めていません（要確認）。金・元記述は参考情報として分離しています。</p>' +
        '<p class="info-default" style="margin-top:4px"><strong>五代寺院・道観候補</strong>: 河南志京城部坊注の五代建院・道観で北宋存続が未確認のもの ' + wc + '件を「五代候補」として分離記録しています（凡例の「五代候補を一覧表示」ボタン・要確認）。</p>';
    }
    if (eraKey === 'song' && state.eraLayers.song_reenrich) {
      var sr = state.eraLayers.song_reenrich, sc = sr.counts;
      html += '<p class="info-default" style="margin-top:4px"><strong>坊注再抽出・洛陽名園記（追加調査）</strong>: 河南志京城部坊注から北宋存続が確認できる施設' + sc.henanzhi_new +
        '件を追加し、李格非『洛陽名園記』19園（配置' + sc.gardens_placed + '・未配置' + sc.gardens_unplaced + '）を追加しました。洛陽名園記の底本はWikisourceの公開電子テキストを暫定とし底本未確定。亭臺等はカード説明に含め別マーカー化していません。五代建院で北宋存続未確認の' + sc.wudai_candidates + '件は五代候補として分離しています。</p>';
    }
    return html;
  }

  function makeTangDefaultInfo() {
    var t = state.tang;
    var s = t.summary;
    var rec = t.gaps.reconciliation || {};
    var tf = state.tangFacilities;
    var facHtml = '';
    if (tf) {
      var fs = tf.summary;
      var kindTxt = tf.kinds.map(function (k) { return k.id + (fs.by_kind[k.id] || 0); }).join('・');
      var hzAdd = fs.henanzhi_added || 0;
      var baseTotal = fs.tangliangjing_total || fs.total;
      facHtml = '<p class="info-default" style="margin-top:4px"><strong>施設マーカー</strong>: 唐兩京城坊考' + baseTotal + '件（寺観' + fs.source_categories['寺観'] + '・邸宅官署' + fs.source_categories['邸宅官署'] + '）' +
        (hzAdd ? '＋河南志追加' + hzAdd + '件＝合計' + fs.total + '件' : '') + 'を種別（' + esc(kindTxt) + '）に分類。配置' + fs.placed + '・未配置' + fs.unplaced +
        '、確度 高' + fs.by_confidence['高'] + '・中' + fs.by_confidence['中'] + '・低' + fs.by_confidence['低'] + '。<br>全体表示では高＋中、拡大で低も表示します。河南志は元代重編本系統（二次編纂）として清・徐松の考証と区別しています（模式・要確認）。</p>' +
        '<p class="info-default tang-default-actions"><button type="button" class="tang-gaps-btn tang-unplaced-link">未配置施設（' + fs.unplaced + '件）を一覧表示</button></p>';
    }
    return '<p class="info-default"><strong>唐洛陽レイヤー</strong>（『唐兩京城坊考』巻五・<strong>清・徐松の考証</strong>）を表示中です。坊・市・施設マーカー・区域・洛水・定鼎門街をクリックすると、原文句・和訳行アンカー（『唐兩京城坊考』<code>../../唐兩京城坊考/index.html#L####</code>ほか）・出典層（source_layer）・確度・根拠を表示します。<br>' +
      '<strong>『河南志』</strong>（宋敏求の都城志の<strong>元代重編本系統・二次編纂</strong>）の京城門坊街隅古跡・唐城闕古跡を、清・徐松の考証とは<strong>別系統の出典</strong>として追加しています（区域は上陽宮・東都苑を追加し6区域、区域カード・坊カード・施設カードに河南志出典節を表示）。<br>' +
      '<strong>模式図・独自座標系</strong>です（原点＝定鼎門街×洛水、1坊441m模式）。位置・範囲・同定はすべて<strong>要確認</strong>（確度 低）で、北魏レイヤーとは別座標系のため直接重ねていません。</p>' +
      '<p class="info-default" style="margin-top:5px"><strong>件数</strong>: 材料 坊' + s.fang_records + '条目（配置' + s.fang_placed + '・参考' + s.fang_alias_unplaced + '：本固本坊＝西市旧名の可能性）・市' + s.markets_total +
      '（南市・西市・北市）・区域' + s.areas_total + '・線状' + s.linears_total + '。本文は113坊＋3市（L2986「凡坊一百十三，市三」）で、<strong>差5件</strong>は要確認です。</p>' +
      '<p class="info-default" style="margin-top:4px"><strong>差5件の整合</strong>: ' + esc(rec.formula || t.gaps.headline) + '</p>' +
      '<p class="info-default tang-default-actions"><button type="button" class="tang-gaps-btn tang-gaps-link">差分要確認（' + t.gaps.items.length + '項目）を表示</button></p>' +
      facHtml +
      '<p class="info-default" style="margin-top:4px"><strong>北魏参考対応（別表示・要確認）</strong>: ' + t.crosswalk.length + '件（' +
      esc(t.crosswalk.map(function (x) { return x.tang_name + ' ↔ ' + x.beiwei_name + '（' + x.beiwei_id + '）'; }).join('、')) +
      '）。唐洛陽と北魏洛陽は時代・城域・坊制が異なるため、同名でも同一位置・同一範囲とは限りません。</p>';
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
    buildTangSearchIndex();
  }

  function buildTangSearchIndex() {
    if (!state.tang) return;
    var norm = window.LuoyangSearchNorm.normalize;
    var idx = { facilities: [], fangs: [], markets: [], areas: [], linears: [] };
    if (state.tangFacilities) {
      state.tangFacilities.facilities.forEach(function (f) {
        idx.facilities.push({
          type: 'tang-facility', id: f.id, name: f.name, nameN: norm(f.name + ' ' + (f.raw_name || '')),
          text: norm([f.kind, f.source_category, f.ward_name, f.area_name, f.location_name, f.position_text, f.note, f.basis, f.source_text, f.description, f.unplaced_reason].join(' ')),
          sub: '唐施設・' + f.kind + '・' + (f.location_name || '—') + '・確度' + f.confidence + '・' + f.status,
          obj: f
        });
      });
    }
    state.tang.fangs.forEach(function (f) {
      idx.fangs.push({
        type: 'tang-fang', id: f.id, name: f.name, nameN: norm(f.name),
        text: norm([f.column_name, f.position_text, f.note, f.basis, f.source_text, f.name_note, f.description].join(' ')),
        sub: '唐坊・' + f.column_name + '・確度' + f.confidence + (f.rect ? '' : '・参考（未配置）'),
        obj: f
      });
    });
    state.tang.markets.forEach(function (m) {
      idx.markets.push({
        type: 'tang-market', id: m.id, name: m.name, nameN: norm(m.name),
        text: norm([m.column_name, m.basis, m.note].concat((m.source_refs || []).map(function (r) { return r.source_text; })).join(' ')),
        sub: '唐市・' + m.column_name + '・確度' + m.confidence, obj: m
      });
    });
    state.tang.areas.forEach(function (a) {
      idx.areas.push({
        type: 'tang-area', id: a.id, name: a.name, nameN: norm(a.name),
        text: norm([a.kind, a.term_status, a.basis, a.note].join(' ')),
        sub: '唐区域・' + a.kind + '・確度' + a.confidence, obj: a
      });
    });
    state.tang.linears.forEach(function (w) {
      idx.linears.push({
        type: 'tang-linear', id: w.id, name: w.name, nameN: norm(w.name),
        text: norm([w.kind, w.basis, w.note].concat((w.source_refs || []).map(function (r) { return r.source_text; })).join(' ')),
        sub: '唐' + (w.type === 'water' ? '水系' : '街路') + '・' + w.kind + '・確度' + w.confidence, obj: w
      });
    });
    state.tangSearchIndex = idx;
  }

  function runTangSearch(raw) {
    var norm = window.LuoyangSearchNorm.normalize;
    var qn = norm(raw || '').trim();
    if (!qn) return null;
    var tokens = qn.split(/\s+/).filter(Boolean);
    var first = tokens[0];
    var idx = state.tangSearchIndex;
    if (!idx) return null;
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
      facilities: group(idx.facilities, 14),
      fangs: group(idx.fangs, 12),
      markets: group(idx.markets, 5),
      areas: group(idx.areas, 5),
      linears: group(idx.linears, 6)
    };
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

  function renderTangSearch() {
    var raw = els.searchInput.value;
    var res = runTangSearch(raw);
    els.searchFlat = [];
    state.searchActive = -1;
    if (!res) {
      els.searchResults.hidden = true;
      els.searchResults.innerHTML = '';
      return;
    }
    var html = '';
    function addGroup(label, g, markClass, markText, type) {
      if (!g.total) return;
      html += '<div class="search-group-label">' + esc(label) + '（' + g.total + '）</div>';
      g.hits.forEach(function (it) {
        var idx = state.searchFlat.length;
        var mark;
        if (type === 'tang-facility') {
          var km = kindMeta(it.obj.kind);
          mark = '<span class="search-mark" style="background:' + km.color + '">' + esc(km.icon) + '</span>';
        } else {
          mark = '<span class="search-mark" style="background:' + markClass + '">' + esc(markText) + '</span>';
        }
        html += '<button type="button" class="search-result" role="option" data-idx="' + idx + '" data-rtype="' + type + '" data-id="' + esc(it.id) + '">' + mark +
          '<span class="search-text"><span class="search-name">' + esc(it.name) + '</span><span class="search-sub">' + esc(it.sub) + '</span></span></button>';
        state.searchFlat.push(it);
      });
      if (g.total > g.hits.length) html += '<p class="search-more">ほか' + (g.total - g.hits.length) + '件（語を追加して絞り込めます）</p>';
    }
    addGroup('唐洛陽 施設', res.facilities, '#7a6a52', '施', 'tang-facility');
    addGroup('唐洛陽 坊', res.fangs, '#5c7a45', '坊', 'tang-fang');
    addGroup('唐洛陽 市', res.markets, '#9b6a2b', '市', 'tang-market');
    addGroup('唐洛陽 区域', res.areas, '#7c6449', '区', 'tang-area');
    addGroup('唐洛陽 街路・水系', res.linears, '#2f6f8f', '線', 'tang-linear');
    if (!state.searchFlat.length) {
      html = '<p class="search-empty">該当なし。唐洛陽レイヤーの施設・坊・市・区域・街路・水系を検索します。表記は原文・材料のまま（要確認の坊名・施設名も含む）です。</p>';
    }
    els.searchResults.innerHTML = html;
    els.searchResults.hidden = false;
  }

  function renderEraSearch() {
    var eraKey = state.layer;
    var raw = els.searchInput.value;
    var res = runEraSearch(raw, eraKey);
    els.searchFlat = [];
    state.searchActive = -1;
    if (!res) {
      els.searchResults.hidden = true;
      els.searchResults.innerHTML = '';
      return;
    }
    var data = state.eraLayers.eras[eraKey];
    var html = '';
    function addGroup(label, g, markClass, markText, type) {
      if (!g.total) return;
      html += '<div class="search-group-label">' + esc(label) + '（' + g.total + '）</div>';
      g.hits.forEach(function (it) {
        var idx = state.searchFlat.length;
        var mark;
        if (type === 'era-facility') {
          var km = kindMeta(it.obj.kind);
          mark = '<span class="search-mark" style="background:' + km.color + '">' + esc(km.icon) + '</span>';
        } else {
          mark = '<span class="search-mark" style="background:' + markClass + '">' + esc(markText) + '</span>';
        }
        html += '<button type="button" class="search-result" role="option" data-idx="' + idx + '" data-rtype="' + type + '" data-id="' + esc(it.id) + '">' + mark +
          '<span class="search-text"><span class="search-name">' + esc(it.name) + '</span><span class="search-sub">' + esc(it.sub) + '</span></span></button>';
        state.searchFlat.push(it);
      });
      if (g.total > g.hits.length) html += '<p class="search-more">ほか' + (g.total - g.hits.length) + '件（語を追加して絞り込めます）</p>';
    }
    addGroup(data.label + ' 坊（河南志120坊）', res.fangs, '#5c7a45', '坊', 'era-fang');
    addGroup(data.label + ' 施設', res.facilities, '#7a6a52', '施', 'era-facility');
    if (!state.searchFlat.length) {
      html = '<p class="search-empty">該当なし。この時代レイヤーの坊（河南志120坊）・施設を検索します。表記は原文・材料のまま（要確認を含む）です。</p>';
    }
    els.searchResults.innerHTML = html;
    els.searchResults.hidden = false;
  }

  function renderHanWeiSearch() {
    var eraKey = state.layer;
    var raw = els.searchInput.value;
    var res = runHanWeiSearch(raw, eraKey);
    els.searchFlat = [];
    state.searchActive = -1;
    if (!res) {
      els.searchResults.hidden = true;
      els.searchResults.innerHTML = '';
      return;
    }
    var data = state.hanweiLayers.eras[eraKey];
    var html = '';
    function addGroup(label, g, type) {
      if (!g.total) return;
      html += '<div class="search-group-label">' + esc(label) + '（' + g.total + '）</div>';
      g.hits.forEach(function (it) {
        var idx = state.searchFlat.length;
        var mark;
        if (type === 'hanwei-facility') {
          var km = kindMeta(it.obj.kind);
          mark = '<span class="search-mark" style="background:' + km.color + '">' + esc(km.icon) + '</span>';
        } else {
          mark = '<span class="search-mark" style="background:#8a6a45">区</span>';
        }
        html += '<button type="button" class="search-result" role="option" data-idx="' + idx + '" data-rtype="' + type + '" data-id="' + esc(it.id) + '">' + mark +
          '<span class="search-text"><span class="search-name">' + esc(it.name) + '</span><span class="search-sub">' + esc(it.sub) + '</span></span></button>';
        state.searchFlat.push(it);
      });
      if (g.total > g.hits.length) html += '<p class="search-more">ほか' + (g.total - g.hits.length) + '件（語を追加して絞り込めます）</p>';
    }
    addGroup(data.label + ' 区域', res.areas, 'hanwei-area');
    addGroup(data.label + ' 施設', res.facilities, 'hanwei-facility');
    if (!state.searchFlat.length) {
      html = '<p class="search-empty">該当なし。この時代レイヤーの区域・施設を検索します。表記は原文・材料のまま（要確認を含む）です。</p>';
    }
    els.searchResults.innerHTML = html;
    els.searchResults.hidden = false;
  }

  function renderSearch() {
    if (state.layer === 'sui' || state.layer === 'wudai' || state.layer === 'song') { renderEraSearch(); return; }
    if (state.layer === 'houhan' || state.layer === 'wei' || state.layer === 'jin') { renderHanWeiSearch(); return; }
    if (state.layer === 'tang') { renderTangSearch(); return; }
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
    } else if (type === 'tang-facility') {
      focusTangFacility(id);
    } else if (type === 'era-fang') {
      var ef = state.eraFangById[id];
      if (ef) {
        focusRect(ef.rect, 1500, 2.0);
        selectShape('era-fang', id);
      }
    } else if (type === 'era-facility') {
      var efac = state.eraFacilityById[id];
      if (efac) {
        if (efac.status === '配置' && efac.x !== null && efac.y !== null && state.view.w > 4200) {
          var eInit = state.initialView;
          var eW = 2200, eH = eW * (eInit.h / eInit.w);
          state.view = { x: efac.x - eW / 2, y: efac.y - eH / 2, w: eW, h: eH };
          clampView();
          applyView();
        }
        selectShape('era-facility', id);
      }
    } else if (type === 'hanwei-facility') {
      var hwf = state.hanweiFacilityById[id];
      if (hwf) {
        if (hwf.status === '配置' && hwf.x !== null && hwf.y !== null && state.view.w > 4200) {
          var hInit = state.initialView;
          var hW = 2200, hH = hW * (hInit.h / hInit.w);
          state.view = { x: hwf.x - hW / 2, y: hwf.y - hH / 2, w: hW, h: hH };
          clampView();
          applyView();
        }
        selectShape('hanwei-facility', id);
      }
    } else if (type === 'hanwei-area') {
      var hwa = state.hanweiAreaById[state.layer] ? state.hanweiAreaById[state.layer][id] : null;
      if (hwa) {
        if (id === 'area-outer' || id === 'area-inner') {
          state.view = { x: state.initialView.x, y: state.initialView.y, w: state.initialView.w, h: state.initialView.h };
          applyView();
        } else {
          focusRect(hwa.rect, 1800, 1.5);
        }
        selectShape('hanwei-area', id);
      }
    } else if (type === 'tang-fang') {
      var tf = state.tangFangById[id];
      if (tf) {
        if (tf.rect) focusRect(tf.rect, 1500, 2.0);
        selectShape('tang-fang', id);
      }
    } else if (type === 'tang-market') {
      var tm = state.tangMarketById[id];
      if (tm) {
        focusRect(tm.rect, 1500, 2.0);
        selectShape('tang-market', id);
      }
    } else if (type === 'tang-area') {
      var ta = state.tangAreaById[id];
      if (ta) {
        if (ta.id === 'tang-area-outer') {
          state.view = { x: state.initialView.x, y: state.initialView.y, w: state.initialView.w, h: state.initialView.h };
          applyView();
        } else {
          focusRect(ta.rect, 1500, 1.5);
        }
        selectShape('tang-area', id);
      }
    } else if (type === 'tang-linear') {
      focusTangLinear(id);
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

  function focusTangLinear(id) {
    var w = state.tangLinearById[id];
    if (!w) return;
    var g = w.geometry;
    var b = {
      x: Math.min(g.x1, g.x2), y: Math.min(g.y1, g.y2),
      w: Math.abs(g.x2 - g.x1), h: Math.abs(g.y2 - g.y1)
    };
    var init = state.initialView;
    var targetW = clamp(Math.max(b.w, b.h) * 1.6 + 500, 1500, init.w);
    var targetH = targetW * (init.h / init.w);
    state.view = { x: b.x + b.w / 2 - targetW / 2, y: b.y + b.h / 2 - targetH / 2, w: targetW, h: targetH };
    clampView();
    applyView();
    selectShape('tang-linear', id);
  }

  function focusTangFacility(id) {
    var f = state.tangFacilityById[id];
    if (!f) return;
    if (f.status === '配置' && f.x !== null && f.y !== null) {
      if (state.view.w > 4200) {
        var init = state.initialView;
        var targetW = 2200;
        var targetH = targetW * (init.h / init.w);
        state.view = { x: f.x - targetW / 2, y: f.y - targetH / 2, w: targetW, h: targetH };
        clampView();
        applyView();
      }
    }
    selectShape('tang-facility', id);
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

  function buildTangKindLegend() {
    if (!els.tangKindLegend || !state.tangFacilities) return;
    var html = '';
    var tf = state.tangFacilities;
    tf.kinds.forEach(function (k) {
      if (k.id === 'その他') return;
      var m = kindMeta(k.id);
      var n = tf.summary.by_kind[k.id] || 0;
      html += '<div class="legend-row kind-legend-row"><span class="kind-chip chip-legend" style="background:' + m.color + '">' + esc(m.icon) + '</span><span class="kind-legend-label">' + esc(k.id) + ' ' + n + '</span></div>';
    });
    els.tangKindLegend.innerHTML = html;
    if (els.tangUnplacedBtn) {
      els.tangUnplacedBtn.textContent = '未配置施設（' + tf.summary.unplaced + '件）を一覧表示';
    }
  }

  // ---------- events ----------
  function setLegendOpen(open) {
    if (!els.legend) return;
    var isOpen = !!open;
    els.legend.classList.toggle('is-collapsed', !isOpen);
    if (els.legendToggle) {
      els.legendToggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
      els.legendToggle.textContent = isOpen ? '凡例を閉じる ▴' : '凡例・マーカー ▾';
    }
  }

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

    // info panel: related facility buttons / Tang gaps / crosswalk buttons
    els.info.addEventListener('click', function (evt) {
      var unplacedBtn = evt.target.closest ? evt.target.closest('.tang-unplaced-btn, .tang-unplaced-link') : null;
      if (unplacedBtn) {
        evt.preventDefault();
        showTangUnplaced();
        return;
      }
      var gapBtn = evt.target.closest ? evt.target.closest('.tang-gaps-btn, .tang-gaps-link') : null;
      if (gapBtn) {
        evt.preventDefault();
        showTangGaps();
        return;
      }
      var weiBtn = evt.target.closest ? evt.target.closest('[data-open-wei-fang]') : null;
      if (weiBtn) {
        evt.preventDefault();
        openWeiFang(weiBtn.getAttribute('data-open-wei-fang'));
        return;
      }
      var b = evt.target.closest ? evt.target.closest('.rel-btn') : null;
      if (b) {
        evt.preventDefault();
        focusFacility(b.getAttribute('data-fid'));
      }
    });

    // drag pan + pinch zoom (Pointer Events)
    function activePointerIds() {
      return Object.keys(state.pointers).map(function (k) { return Number(k); });
    }
    function startPinch() {
      var ids = activePointerIds();
      if (ids.length < 2) return;
      var a = state.pointers[ids[0]], b = state.pointers[ids[1]];
      var rect = els.svg.getBoundingClientRect();
      var v = state.view;
      var dist = Math.hypot(b.clientX - a.clientX, b.clientY - a.clientY);
      if (!dist || !rect.width || !rect.height) return;
      var midX = (a.clientX + b.clientX) / 2, midY = (a.clientY + b.clientY) / 2;
      var anchor = clientToSvg({ clientX: midX, clientY: midY });
      state.pinch = {
        pointerIds: [ids[0], ids[1]],
        startDist: dist,
        startMidX: midX, startMidY: midY,
        startView: { x: v.x, y: v.y, w: v.w, h: v.h },
        pxPerUnit: Math.min(rect.width / v.w, rect.height / v.h),
        anchorX: anchor.x, anchorY: anchor.y,
        rx: (anchor.x - v.x) / v.w,
        ry: (anchor.y - v.y) / v.h
      };
      state.drag = null;
      state.moved = true;
      state.suppressClick = true;
      els.svg.classList.remove('dragging');
      // ピンチ中は2本指のポインタをキャプチャし、指がSVG外に出ても追従する
      [ids[0], ids[1]].forEach(function (id) {
        try { els.svg.setPointerCapture(id); } catch (e) {}
      });
    }
    function updatePinch() {
      var p = state.pinch;
      if (!p) return;
      var a = state.pointers[p.pointerIds[0]], b = state.pointers[p.pointerIds[1]];
      if (!a || !b) return;
      var dist = Math.hypot(b.clientX - a.clientX, b.clientY - a.clientY);
      if (!dist) return;
      var midX = (a.clientX + b.clientX) / 2, midY = (a.clientY + b.clientY) / 2;
      var init = state.initialView;
      var newW = clamp(p.startView.w * (p.startDist / dist), MIN_VIEW_W, init.w * MAX_VIEW_W_FACTOR);
      var scale = newW / p.startView.w;
      var newH = p.startView.h * scale;
      // ピンチ中心の移動（2本指パン）も反映する
      var anchorX = p.anchorX + (midX - p.startMidX) / p.pxPerUnit;
      var anchorY = p.anchorY + (midY - p.startMidY) / p.pxPerUnit;
      state.view = { x: anchorX - p.rx * newW, y: anchorY - p.ry * newH, w: newW, h: newH };
      clampView();
      applyView();
    }
    els.svg.addEventListener('pointerdown', function (evt) {
      if (evt.pointerType === 'mouse' && evt.button !== undefined && evt.button !== 0) return;
      // マウス操作開始時は残留したタッチポインタ情報を破棄（SVG外で離した場合等の保険）
      if (evt.pointerType === 'mouse') state.pointers = {};
      state.pointers[evt.pointerId] = { clientX: evt.clientX, clientY: evt.clientY };
      var ids = activePointerIds();
      if (ids.length >= 2) {
        startPinch();
        return;
      }
      if (state.pinch) return;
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
      if (state.pointers[evt.pointerId]) {
        state.pointers[evt.pointerId].clientX = evt.clientX;
        state.pointers[evt.pointerId].clientY = evt.clientY;
      }
      if (state.pinch) {
        if (state.pinch.pointerIds.indexOf(evt.pointerId) !== -1) {
          evt.preventDefault();
          updatePinch();
        }
        return;
      }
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
    function endPointer(evt) {
      var pid = evt && evt.pointerId !== undefined ? evt.pointerId : null;
      if (pid !== null) delete state.pointers[pid];
      if (state.pinch) {
        if (pid === null || state.pinch.pointerIds.indexOf(pid) !== -1) {
          var ids = state.pinch.pointerIds.slice();
          state.pinch = null;
          ids.forEach(function (id) {
            try { if (els.svg.hasPointerCapture && els.svg.hasPointerCapture(id)) els.svg.releasePointerCapture(id); } catch (e) {}
          });
          state.drag = null;
          state.moved = false;
          els.svg.classList.remove('dragging');
          state.suppressClick = true;
          setTimeout(function () { state.suppressClick = false; state.moved = false; }, 0);
        }
        return;
      }
      var d = state.drag;
      if (!d || (pid !== null && pid !== d.pointerId)) return;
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
    els.svg.addEventListener('pointerup', endPointer);
    els.svg.addEventListener('pointercancel', endPointer);
    // 古いSafari等のGesture Eventsによるページピンチを地図上で抑止
    els.svg.addEventListener('gesturestart', function (evt) { evt.preventDefault(); });
    els.svg.addEventListener('gesturechange', function (evt) { evt.preventDefault(); });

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
    if (els.toggleTang) {
      els.toggleTang.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'tang' : 'beiwei');
      });
    }
    if (els.toggleSui) {
      els.toggleSui.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'sui' : 'beiwei');
      });
    }
    if (els.toggleWudai) {
      els.toggleWudai.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'wudai' : 'beiwei');
      });
    }
    if (els.toggleSong) {
      els.toggleSong.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'song' : 'beiwei');
      });
    }
    if (els.toggleHouhan) {
      els.toggleHouhan.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'houhan' : 'beiwei');
      });
    }
    if (els.toggleWei) {
      els.toggleWei.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'wei' : 'beiwei');
      });
    }
    if (els.toggleJin) {
      els.toggleJin.addEventListener('change', function (evt) {
        setLayer(evt.target.checked ? 'jin' : 'beiwei');
      });
    }
    if (els.legendToggle) {
      els.legendToggle.addEventListener('click', function () {
        var open = els.legend.classList.contains('is-collapsed');
        setLegendOpen(open);
      });
    }
    document.addEventListener('keydown', function (evt) {
      if (evt.key === 'Escape' && els.legend && !els.legend.classList.contains('is-collapsed')) {
        setLegendOpen(false);
      }
    });
    if (els.tangGapsBtn) {
      els.tangGapsBtn.addEventListener('click', function (evt) {
        evt.preventDefault();
        showTangGaps();
      });
    }
    if (els.tangUnplacedBtn) {
      els.tangUnplacedBtn.addEventListener('click', function (evt) {
        evt.preventDefault();
        showTangUnplaced();
      });
    }
    if (els.hanweiUnplacedBtn) {
      els.hanweiUnplacedBtn.addEventListener('click', function (evt) {
        evt.preventDefault();
        showHanWeiUnplaced();
      });
    }
    if (els.eraUnplacedBtn) {
      els.eraUnplacedBtn.addEventListener('click', function (evt) {
        evt.preventDefault();
        showEraUnplaced();
      });
    }
    if (els.eraWudaiCandidatesBtn) {
      els.eraWudaiCandidatesBtn.addEventListener('click', function (evt) {
        evt.preventDefault();
        showEraWudaiCandidates();
      });
    }

    window.addEventListener('resize', function () {
      updateScale();
      if (state.layer === 'tang') updateTangLabels();
      else if (state.layer === 'sui' || state.layer === 'wudai' || state.layer === 'song') updateEraLabels();
      else if (state.layer === 'houhan' || state.layer === 'wei' || state.layer === 'jin') updateHanWeiLabels();
    });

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

  function setLayer(layer) {
    if (!state.tang && layer === 'tang') return;
    var isEra = layer === 'sui' || layer === 'wudai' || layer === 'song';
    if (isEra && !(state.eraLayers && state.eraLayers.eras && state.eraLayers.eras[layer])) return;
    var isHanWei = layer === 'houhan' || layer === 'wei' || layer === 'jin';
    if (isHanWei && !(state.hanweiLayers && state.hanweiLayers.eras && state.hanweiLayers.eras[layer])) return;
    state.layer = layer;
    var isTang = layer === 'tang';
    var tangCoord = isTang || isEra;
    if (tangCoord) {
      var te = state.tang.extent;
      state.extent = { x0: te.x0, y0: te.y0, x1: te.x1, y1: te.y1 };
      state.initialView = { x: te.x0, y: te.y0, w: te.x1 - te.x0, h: te.y1 - te.y0 };
    } else {
      state.extent = { x0: state.weiExtent.x0, y0: state.weiExtent.y0, x1: state.weiExtent.x1, y1: state.weiExtent.y1 };
      state.initialView = { x: state.weiInitialView.x, y: state.weiInitialView.y, w: state.weiInitialView.w, h: state.weiInitialView.h };
    }
    if (isHanWei) {
      state.initialView = { x: -3818.0, y: -3400.0, w: 7636.0, h: 7600.0 };
    }
    state.view = { x: state.initialView.x, y: state.initialView.y, w: state.initialView.w, h: state.initialView.h };
    clearSelection();
    if (isTang) renderTang();
    else if (isEra) { renderEra(layer); updateEraLegend(layer); }
    else if (isHanWei) { renderHanWei(layer); updateHanWeiLegend(layer); }
    else render();
    if (isTang) state.defaultInfoHTML = makeTangDefaultInfo();
    else if (isEra) state.defaultInfoHTML = makeEraDefaultInfo(layer);
    else if (isHanWei) state.defaultInfoHTML = makeHanWeiDefaultInfo(layer);
    else state.defaultInfoHTML = makeDefaultInfo();
    els.info.innerHTML = state.defaultInfoHTML;
    var hideWei = tangCoord || isHanWei;
    els.legend.classList.toggle('tang-active', isTang);
    els.legend.classList.toggle('era-active', isEra);
    els.legend.classList.toggle('hanwei-active', isHanWei);
    if (els.stage) {
      els.stage.classList.toggle('tang-active', isTang);
      els.stage.classList.toggle('era-active', isEra);
      els.stage.classList.toggle('hanwei-active', isHanWei);
    }
    if (els.weiLegend) els.weiLegend.hidden = hideWei;
    if (els.tangLegend) els.tangLegend.hidden = !isTang;
    if (els.eraLegend) els.eraLegend.hidden = !isEra;
    if (els.hanweiLegend) els.hanweiLegend.hidden = !isHanWei;
    if (els.tangLegendNote) els.tangLegendNote.hidden = hideWei;
    els.svg.setAttribute('aria-label', isTang
      ? '唐洛陽の外郭・宮城・皇城・東城・坊・市・洛水・定鼎門街の模式地図（清・徐松の考証・要確認）'
      : (isEra
        ? state.eraLayers.eras[layer].title + 'の模式地図（『河南志』元代重編本系統・二次編纂・要確認）'
        : (isHanWei
          ? state.hanweiLayers.eras[layer].title + 'の模式地図（『河南志』元代重編本系統・二次編纂・北魏と同座標系・要確認）'
          : '北魏洛陽の外郭・内城・宮城・苑囿・市場・里坊の模式地図')));
    if (els.searchInput) {
      els.searchInput.placeholder = isTang ? '唐の施設・坊・市・区域・街路・水系を検索（要確認）'
        : (isEra ? state.eraLayers.eras[layer].label + 'レイヤーの坊（河南志120坊）・施設を検索（要確認）'
          : (isHanWei ? state.hanweiLayers.eras[layer].label + 'レイヤーの区域・施設を検索（要確認）'
            : '施設・人物・区域・里坊を検索（異体字吸収）'));
      els.searchInput.setAttribute('aria-label', isTang ? '唐洛陽の施設・坊・市・区域・街路・水系を検索'
        : (isEra ? state.eraLayers.eras[layer].label + 'レイヤーの坊・施設を検索'
          : (isHanWei ? state.hanweiLayers.eras[layer].label + 'レイヤーの区域・施設を検索' : '施設・人物・区域・里坊を検索')));
      els.searchResults.hidden = true;
    }
    if (els.toggleTang) els.toggleTang.checked = isTang;
    if (els.toggleSui) els.toggleSui.checked = layer === 'sui';
    if (els.toggleWudai) els.toggleWudai.checked = layer === 'wudai';
    if (els.toggleSong) els.toggleSong.checked = layer === 'song';
    if (els.toggleHouhan) els.toggleHouhan.checked = layer === 'houhan';
    if (els.toggleWei) els.toggleWei.checked = layer === 'wei';
    if (els.toggleJin) els.toggleJin.checked = layer === 'jin';
    updateStats();
    applyView();
  }

  function openWeiFang(id) {
    if (!state.fang) return;
    setLayer('beiwei');
    var f = state.fang.fang.filter(function (x) { return x.id === id; })[0];
    if (f) {
      if (f.rect) focusRect(f.rect, 1800, 1.8);
      selectShape('fang', id);
    }
  }

  function updateStats() {
    if (state.layer === 'tang' && state.tang) {
      var ts = state.tang.summary;
      els.stats.textContent = '唐洛陽（『唐兩京城坊考』巻五・清・徐松の考証）: 坊' + ts.fang_records +
        '（配置' + ts.fang_placed + '・参考' + ts.fang_alias_unplaced + '）・市' + ts.markets_total +
        '・区域' + ts.areas_total + '・線状' + ts.linears_total + '・確度 低／独自座標系・模式・要確認';
      return;
    }
    if (state.eraLayers && state.eraLayers.eras && state.eraLayers.eras[state.layer]) {
      var ed = state.eraLayers.eras[state.layer];
      var es = ed.summary;
      els.stats.textContent = ed.label + '洛陽（『河南志』元代重編本系統・二次編纂）: 坊120（河南志）・区域' + es.areas_total +
        '・施設' + es.facilities_total + '（配置' + es.placed + '・未配置' + es.unplaced + '）・確度 高' + es.by_confidence['高'] +
        '・中' + es.by_confidence['中'] + '・低' + es.by_confidence['低'] + '／独自座標系・模式・要確認';
      return;
    }
    if (state.hanweiLayers && state.hanweiLayers.eras && state.hanweiLayers.eras[state.layer]) {
      var hd = state.hanweiLayers.eras[state.layer];
      var hs = hd.summary;
      els.stats.textContent = hd.label + '洛陽（『河南志』元代重編本系統・二次編纂）: 区域' + hs.areas_total +
        '・施設' + hs.facilities_total + '（配置' + hs.placed + '・未配置' + hs.unplaced + '）・確度 高' + hs.by_confidence['高'] +
        '・中' + hs.by_confidence['中'] + '・低' + hs.by_confidence['低'] + '／漢魏洛陽故城・北魏と同座標系・模式・要確認';
      return;
    }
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

  function mergeTangHenanzhiFacilities() {
    if (!state.tangFacilities || !state.tangHenanzhi) return;
    var tf = state.tangFacilities;
    var base = JSON.parse(JSON.stringify(tf.summary));
    var originals = tf.facilities.slice();
    var added = state.tangHenanzhi.new_facilities || [];
    var all = originals.concat(added);
    var byStatus = { '配置': 0, '未配置': 0 };
    var byKind = {};
    var placedByKind = {};
    var byConf = { '高': 0, '中': 0, '低': 0 };
    var placedByConf = { '高': 0, '中': 0, '低': 0 };
    tf.kinds.forEach(function (k) { byKind[k.id] = 0; placedByKind[k.id] = 0; });
    all.forEach(function (f) {
      byStatus[f.status] = (byStatus[f.status] || 0) + 1;
      byKind[f.kind] = (byKind[f.kind] || 0) + 1;
      byConf[f.confidence] = (byConf[f.confidence] || 0) + 1;
      if (f.status === '配置') {
        placedByKind[f.kind] = (placedByKind[f.kind] || 0) + 1;
        placedByConf[f.confidence] = (placedByConf[f.confidence] || 0) + 1;
      }
    });
    tf.facilities = all;
    tf.unplaced = (tf.unplaced || []).concat(state.tangHenanzhi.new_unplaced || []);
    tf.summary = {
      total: all.length,
      tangliangjing_total: base.total,
      henanzhi_added: added.length,
      source_categories: base.source_categories,
      placed: byStatus['配置'] || 0,
      unplaced: byStatus['未配置'] || 0,
      by_status: byStatus,
      by_kind: byKind,
      placed_by_kind: placedByKind,
      by_confidence: byConf,
      placed_by_confidence: placedByConf,
      high_confidence: all.filter(function (f) { return f.confidence === '高'; }).length,
      unplaced_total: byStatus['未配置'] || 0
    };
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
    els.stage = $('stage');
    els.legend = $('legend');
    els.legendToggle = $('legend-toggle');
    els.weiLegend = $('wei-legend');
    els.tangLegend = $('tang-legend');
    els.tangLegendNote = $('tang-legend-note');
    els.toggleTang = $('toggle-tang');
    els.toggleSui = $('toggle-sui');
    els.toggleWudai = $('toggle-wudai');
    els.toggleSong = $('toggle-song');
    els.toggleHouhan = $('toggle-houhan');
    els.toggleWei = $('toggle-wei');
    els.toggleJin = $('toggle-jin');
    els.hanweiLegend = $('hanwei-legend');
    els.hanweiLegendHeading = $('hanwei-legend-heading');
    els.hanweiLegendSummary = $('hanwei-legend-summary');
    els.hanweiKindLegend = $('hanwei-kind-legend');
    els.hanweiLegendNote = $('hanwei-legend-note-full');
    els.hanweiUnplacedBtn = $('hanwei-unplaced-btn');
    els.tangGapsBtn = $('tang-gaps-btn');
    els.tangUnplacedBtn = $('tang-unplaced-btn');
    els.tangKindLegend = $('tang-kind-legend');
    els.eraLegend = $('era-legend');
    els.eraLegendHeading = $('era-legend-heading');
    els.eraLegendSummary = $('era-legend-summary');
    els.eraKindLegend = $('era-kind-legend');
    els.eraLegendNote = $('era-legend-note-full');
    els.eraUnplacedBtn = $('era-unplaced-btn');
    els.eraWudaiCandidatesBtn = $('era-wudai-candidates-btn');

    try {
      var results = await Promise.all([
        fetch('js/public_data/areas.json', { cache: 'no-cache' }),
        fetch('js/public_data/fang.json', { cache: 'no-cache' }),
        fetch('js/public_data/places.json', { cache: 'no-cache' }),
        fetch('js/public_data/episodes.json', { cache: 'no-cache' }),
        fetch('js/public_data/streets.json', { cache: 'no-cache' }),
        fetch('js/public_data/water.json', { cache: 'no-cache' }),
        fetch('js/public_data/tang.json', { cache: 'no-cache' }),
        fetch('js/public_data/tang_facilities.json', { cache: 'no-cache' }),
        fetch('js/public_data/tang_henanzhi.json', { cache: 'no-cache' }),
        fetch('js/public_data/era_layers.json', { cache: 'no-cache' }),
        fetch('js/public_data/era_hanwei.json', { cache: 'no-cache' })
      ]);
      var urls = ['js/public_data/areas.json', 'js/public_data/fang.json', 'js/public_data/places.json', 'js/public_data/episodes.json', 'js/public_data/streets.json', 'js/public_data/water.json', 'js/public_data/tang.json', 'js/public_data/tang_facilities.json', 'js/public_data/tang_henanzhi.json', 'js/public_data/era_layers.json', 'js/public_data/era_hanwei.json'];
      for (var i = 0; i < results.length; i++) {
        if (!results[i].ok) throw new Error(urls[i] + ' の読み込みに失敗（HTTP ' + results[i].status + '）');
      }
      state.areas = await results[0].json();
      state.fang = await results[1].json();
      state.places = await results[2].json();
      state.episodes = await results[3].json();
      state.streets = await results[4].json();
      state.water = await results[5].json();
      state.tang = await results[6].json();
      state.tangFacilities = await results[7].json();
      state.tangHenanzhi = await results[8].json();
      state.eraLayers = await results[9].json();
      state.hanweiLayers = await results[10].json();
      mergeTangHenanzhiFacilities();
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
    state.tangFangById = {};
    state.tang.fangs.forEach(function (f) { state.tangFangById[f.id] = f; });
    state.tangMarketById = {};
    state.tang.markets.forEach(function (m) { state.tangMarketById[m.id] = m; });
    state.tangAreaById = {};
    state.tang.areas.forEach(function (a) { state.tangAreaById[a.id] = a; });
    state.tangLinearById = {};
    state.tang.linears.forEach(function (w) { state.tangLinearById[w.id] = w; });
    state.henanzhiFangById = state.tangHenanzhi.fang_links || {};
    state.henanzhiFacilityById = state.tangHenanzhi.facility_links || {};
    state.henanzhiAreaById = state.tangHenanzhi.area_links || {};
    state.eraFangById = {};
    state.eraLayers.fang_grid.forEach(function (f) { state.eraFangById[f.id] = f; });
    state.eraFacilityById = {};
    ['sui', 'wudai', 'song'].forEach(function (ek) {
      var e = state.eraLayers.eras[ek];
      state.eraAreaById[ek] = {};
      e.areas.forEach(function (a) { state.eraAreaById[ek][a.id] = a; });
      e.facilities.forEach(function (f) { state.eraFacilityById[f.id] = f; });
    });
    state.hanweiFacilityById = {};
    state.hanweiAreaById = {};
    ['houhan', 'wei', 'jin'].forEach(function (ek) {
      var e = state.hanweiLayers.eras[ek];
      state.hanweiAreaById[ek] = {};
      e.areas.forEach(function (a) { state.hanweiAreaById[ek][a.id] = a; });
      e.facilities.forEach(function (f) { state.hanweiFacilityById[f.id] = f; });
    });
    state.tangFacilityById = {};
    (state.tangFacilities.facilities || []).forEach(function (f) { state.tangFacilityById[f.id] = f; });
    state.tangCrosswalkByTang = {};
    (state.tang.crosswalk || []).forEach(function (x) { state.tangCrosswalkByTang[x.tang_name] = x; });

    var ext = state.areas.coordinate_system.view_extent;
    state.weiExtent = { x0: ext.x0, y0: ext.y0, x1: ext.x1, y1: ext.y1 };
    state.weiInitialView = { x: ext.x0, y: ext.y0, w: ext.x1 - ext.x0, h: ext.y1 - ext.y0 };
    state.extent = { x0: ext.x0, y0: ext.y0, x1: ext.x1, y1: ext.y1 };
    state.initialView = { x: ext.x0, y: ext.y0, w: ext.x1 - ext.x0, h: ext.y1 - ext.y0 };
    state.view = { x: ext.x0, y: ext.y0, w: state.initialView.w, h: state.initialView.h };

    render();
    buildKindLegend();
    buildTangKindLegend();
    buildSearchIndex();
    buildEraSearchIndexes();
    buildHanWeiSearchIndexes();
    state.defaultInfoHTML = makeDefaultInfo();
    els.info.innerHTML = state.defaultInfoHTML;
    updateStats();
    bindEvents();
    setLegendOpen(false);
    applyView();
    els.loading.hidden = true;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
