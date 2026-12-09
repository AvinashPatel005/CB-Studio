'use strict';

const $ = sel => document.querySelector(sel);
const api = () => window.pywebview.api;

const EFFECTS = [
  ['Static', 'One steady colour'], ['Breathe', 'Fades in and out'],
  ['Fade', 'Drifts through every colour'], ['Reactive', 'Keys light up as you type'],
  ['Stars', 'Random keys twinkle'], ['Laser', 'A beam sweeps across'],
  ['Wave', 'Rainbow rolls sideways'], ['Neon', 'The whole board cycles colour'],
  ['Raindrop', 'Drops fall down the board'], ['Ripple', 'Rings spread from each key press'],
  ['Diagonal', 'Rainbow rolls corner to corner'], ['Swirl', 'Rainbow spins around the centre'],
];
const SPEED_MODES = new Set([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
const DIRECTION_MODES = new Set([5, 6, 10]);
const SWIRL = 11;
const DEFAULT_RGB = [176, 108, 255];
const BRUSHES = [[255, 0, 160], [176, 108, 255], [90, 70, 255], [0, 170, 255], [0, 255, 200],
  [60, 255, 90], [255, 230, 0], [255, 120, 0], [255, 20, 40], [255, 255, 255]];

const MAC_GLYPH = {
  'Command (left)': '⌘', 'Command (right)': '⌘', 'Option (left)': '⌥', 'Option (right)': '⌥',
  'Control (left)': '⌃', 'Control (right)': '⌃', 'Shift (left)': '⇧', 'Shift (right)': '⇧',
  'Caps Lock': '⇪', 'Escape': 'esc', 'Delete (backspace)': '⌫', 'Forward Delete': '⌦',
  'Return': '↩', 'Tab': '⇥', 'Home': '↖', 'End': '↘', 'Page Up': '⇞', 'Page Down': '⇟',
};
// Physical key name -> [label on the layout, which occurrence left to right].
const PHYS_KEY = {
  'Win': ['Win', 0], 'Alt (left)': ['Alt', 0], 'Alt (right)': ['Alt', 1], 'App / Menu': ['App', 0],
  'Ctrl (left)': ['Ctrl', 0], 'Ctrl (right)': ['Ctrl', 1], 'Shift (left)': ['Shift', 0],
  'Shift (right)': ['Shift', 1], 'Caps Lock': ['Caps', 0], 'Esc': ['Esc', 0], 'Tab': ['Tab', 0],
  '` (backquote)': ['`', 0], 'Backspace': ['Back', 0], 'Enter': ['Enter', 0],
  'Print Screen': ['Prt', 0], 'Scroll Lock': ['Scr', 0], 'Pause': ['Pau', 0], 'Insert': ['Ins', 0],
  'Home': ['Hom', 0], 'Page Up': ['PgU', 0], 'Delete': ['Del', 0], 'End': ['End', 0],
  'Page Down': ['PgD', 0],
};
const glyphFor = name => MAC_GLYPH[name] || name;
const fillSelect = (select, names) => select.replaceChildren(...names.map(n => new Option(n, n)));

const S = {
  view: 'effects',
  connected: false,
  live: null,
  customRgb: null,
  livePicture: {},
  draft: null,
  draftTouched: false,
  hoverMode: null,
  picture: {},
  pictureName: null,
  pictureSent: false,
  selectedDesign: null,
  customDesigns: {},
  brush: BRUSHES[0],
  eraser: false,
  presets: {},
  selectedPreset: null,
  rules: [],
  rulesOn: true,
  remap: null,
  mappings: [],
  writes: { used: 0, max: 60 },
};
let boot, board, tiles = [];

// -- helpers ------------------------------------------------------------------
const clone = o => JSON.parse(JSON.stringify(o));
const hex = c => '#' + c.map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
const fromHex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const css = c => `rgb(${c.map(Math.round).join(',')})`;

function baseColor(s) {
  if (s.color === boot.customSlot) return s.custom_rgb || S.customRgb || [255, 255, 255];
  return boot.palette[s.color]?.rgb || [255, 255, 255];
}

function normalized(s) {
  return { ...s, speed: Math.min(7, Math.max(1, s.speed)), direction: s.mode === SWIRL ? 0 : s.direction };
}

function sameOnDevice(a, b) {
  if (!a || !b) return false;
  a = normalized(a); b = normalized(b);
  for (const k of ['mode', 'brightness', 'speed', 'direction', 'color']) if (a[k] !== b[k]) return false;
  if (a.color !== boot.customSlot) return true;
  return S.customRgb && hex(a.custom_rgb) === hex(S.customRgb);
}

function colourName(s) {
  if (RAINBOW_MODES.has(s.mode)) return 'Every colour';
  if (s.color === boot.customSlot) return 'Custom colour';
  return boot.palette[s.color]?.name || 'Colour';
}

function describe(s) {
  if (!s) return '';
  const pct = `${Math.round(s.brightness / 63 * 100)}% brightness`;
  if (s.mode === PICTURE_MODE) return `Per-key picture, ${pct}`;
  const parts = [colourName(s), pct];
  if (SPEED_MODES.has(s.mode)) parts.push(`speed ${s.speed}`);
  return parts.join(', ');
}

const effectName = m => (m === PICTURE_MODE ? 'Your picture' : EFFECTS[m]?.[0] || `Mode ${m}`);

function chipBackground(s) {
  if (RAINBOW_MODES.has(s.mode)) return 'conic-gradient(#ff3d9a, #ffd23d, #6dffb0, #2fd4ff, #8a5cff, #ff3d9a)';
  return css(baseColor(s));
}

function toast(msg, error = false) {
  const t = document.createElement('div');
  t.className = 'toast' + (error ? ' is-error' : '');
  t.textContent = msg;
  $('#toasts').appendChild(t);
  setTimeout(() => { t.classList.add('is-leaving'); setTimeout(() => t.remove(), 260); }, 3200);
}

function keyIndexFor(physName) {
  const [label, nth] = PHYS_KEY[physName] || [physName, 0];
  let seen = 0;
  for (let i = 0; i < boot.keys.length; i++) {
    if (boot.keys[i].label === label && seen++ === nth) return i;
  }
  return -1;
}

// -- what the big keyboard shows ---------------------------------------------
function effectSpec(s) {
  if (!s) return null;
  if (s.mode === PICTURE_MODE) return { picture: S.livePicture, brightness: s.brightness };
  return { state: normalized(s), base: baseColor(s) };
}

function heroSpec() {
  if (S.view === 'effects' && S.hoverMode !== null) return effectSpec({ ...S.draft, mode: S.hoverMode });
  if (S.view === 'effects' || S.view === 'presets') return effectSpec(S.draft);
  if (S.view === 'designs') return { picture: S.picture, brightness: 63 };
  return effectSpec(S.live);
}

function stageText() {
  const v = S.view;
  if (v === 'effects' && S.hoverMode !== null) return [EFFECTS[S.hoverMode][0], EFFECTS[S.hoverMode][1]];
  if (v === 'effects' || v === 'presets') {
    const name = v === 'presets' && S.selectedPreset ? S.selectedPreset : effectName(S.draft.mode);
    return [name, describe(S.draft)];
  }
  if (v === 'designs') {
    const n = Object.keys(S.picture).length;
    return [
      S.pictureName || 'Pick or paint a design',
      n ? `${n} of ${boot.keys.length} keys lit · click or drag keys to paint`
        : 'Pick a design below or paint keys on the keyboard',
    ];
  }
  if (v === 'mac') return ['Mac keys', 'Highlighted keys act as the Mac keys shown on them'];
  return S.live ? [effectName(S.live.mode), 'On your keyboard now'] : ['Keyboard not found', 'Plug it in and press Reconnect'];
}

// -- dock -----------------------------------------------------------------------
function renderDock() {
  const dock = $('#dock'), send = $('#send'), revert = $('#revert');
  const set = (cls, title, sub) => {
    dock.classList.remove('is-live', 'is-preview');
    if (cls) dock.classList.add(cls);
    $('#dockTitle').textContent = title;
    $('#dockSub').textContent = sub;
  };
  const left = Math.max(0, S.writes.max - S.writes.used);
  $('#savesText').textContent = `${left} saves left this hour`;
  $('#savesFill').style.strokeDashoffset = 94.25 * (1 - left / S.writes.max);

  const actions = ['effects', 'presets', 'designs'].includes(S.view);
  const picture = S.view === 'designs';
  send.textContent = picture ? 'Upload to keyboard' : 'Apply to keyboard';
  dock.classList.toggle('is-hidden-actions', !actions);
  revert.hidden = true;

  if (!S.connected) {
    set(null, 'Keyboard not connected', 'Plug it in, then press Reconnect in the sidebar');
    send.disabled = true;
    return;
  }
  if (!actions) {
    set('is-live', `On your keyboard: ${effectName(S.live?.mode)}`, describe(S.live));
    return;
  }
  if (!picture) {
    if (sameOnDevice(S.draft, S.live)) {
      set('is-live', 'This is on your keyboard', describe(S.draft));
      send.disabled = true;
    } else {
      set('is-preview', 'Preview', 'Not on your keyboard yet');
      send.disabled = false;
      revert.hidden = false;
    }
    return;
  }
  const n = Object.keys(S.picture).length;
  if (!n) {
    set(null, 'Nothing to upload yet', 'Pick a design or paint some keys above');
    send.disabled = true;
  } else if (S.pictureSent) {
    set('is-live', 'This is on your keyboard', `${n} keys lit`);
    send.disabled = true;
  } else {
    set('is-preview', 'Preview', 'Not on your keyboard yet');
    send.disabled = false;
  }
}

function renderDevice() {
  const d = $('#device');
  d.classList.toggle('is-on', S.connected);
  d.classList.toggle('is-off', !S.connected);
  $('#deviceText').textContent = S.connected ? 'Connected' : 'Not connected';
  $('#reconnect').hidden = S.connected;
}

// -- effects view -------------------------------------------------------------
function buildEffects() {
  const grid = $('#effectGrid');
  EFFECTS.forEach(([name, desc], mode) => {
    const b = document.createElement('button');
    b.className = 'effect';
    b.setAttribute('role', 'option');
    b.innerHTML = `<canvas></canvas><b>${name}</b><span>${desc}</span>`;
    b.addEventListener('click', () => {
      S.draft.mode = mode;
      if (mode === SWIRL) S.draft.direction = 0;
      touchDraft();
    });
    b.addEventListener('mouseenter', () => { S.hoverMode = mode; });
    b.addEventListener('mouseleave', () => { S.hoverMode = null; });
    grid.appendChild(b);
  });
  requestAnimationFrame(() => {
    tiles = [...grid.children].map((b, mode) => {
      const mini = new MiniBoard(b.querySelector('canvas'), boot.keys);
      mini.engine.seed(2);
      return { el: b, mode, mini };
    });
    drawTiles();
  });

  const sw = $('#swatches');
  boot.palette.forEach((p, i) => sw.appendChild(swatch(p.rgb, p.name, () => { S.draft.color = i; touchDraft(); })));
  const custom = swatch(null, 'Custom colour', null, true);
  custom.querySelector('input').addEventListener('input', e => {
    S.draft.color = boot.customSlot;
    S.draft.custom_rgb = fromHex(e.target.value);
    touchDraft();
  });
  sw.appendChild(custom);

  $('#bri').addEventListener('input', e => { S.draft.brightness = +e.target.value; touchDraft(); });
  $('#spd').addEventListener('input', e => { S.draft.speed = +e.target.value; touchDraft(); });
  $('#dir').addEventListener('click', e => {
    const d = e.target.dataset.dir;
    if (d !== undefined) { S.draft.direction = +d; touchDraft(); }
  });
}

function swatch(rgb, label, onClick, custom = false) {
  const b = document.createElement(custom ? 'label' : 'button');
  b.className = 'swatch' + (custom ? ' swatch-custom' : '');
  b.title = label;
  b.setAttribute('aria-label', label);
  if (rgb) b.style.setProperty('--c', css(rgb));
  if (custom) b.innerHTML = '<input type="color">';
  if (onClick) b.addEventListener('click', onClick);
  return b;
}

function drawTiles(animatedOnly = false) {
  const t = performance.now() / 1000;
  for (const tile of tiles) {
    const active = tile.mode === S.draft.mode;
    tile.el.classList.toggle('is-active', active);
    if (animatedOnly && !active) continue;
    tile.mini.draw(effectSpec({ ...S.draft, mode: tile.mode, brightness: 63 }), active ? t : 2);
  }
}

function renderEffects() {
  const d = S.draft;
  drawTiles();
  const swatches = $('#swatches').children;
  [...swatches].forEach((s, i) => s.classList.toggle('is-active', i === d.color));
  const custom = swatches[swatches.length - 1];
  const crgb = d.custom_rgb || S.customRgb || DEFAULT_RGB;
  custom.style.setProperty('--c', css(crgb));
  custom.querySelector('input').value = hex(crgb);
  const rainbow = RAINBOW_MODES.has(d.mode);
  $('#colorField').classList.toggle('is-off', rainbow);
  $('#colorNote').textContent = rainbow ? 'This effect uses every colour' : '';
  setRange('#bri', d.brightness, 0, 63, `${Math.round(d.brightness / 63 * 100)}%`, '#briValue');
  setRange('#spd', d.speed, 1, 7, d.speed === 1 ? 'Slowest' : d.speed === 7 ? 'Fastest' : `${d.speed} of 7`, '#spdValue');
  $('#speedField').classList.toggle('is-hidden', !SPEED_MODES.has(d.mode));
  $('#dirField').classList.toggle('is-hidden', !DIRECTION_MODES.has(d.mode));
  [...$('#dir').children].forEach(b => b.classList.toggle('is-active', +b.dataset.dir === d.direction));
}

function setRange(sel, v, min, max, label, labelSel) {
  const r = $(sel);
  r.value = v;
  r.style.setProperty('--fill', `${(v - min) / (max - min) * 100}%`);
  $(labelSel).textContent = label;
}

function touchDraft() {
  S.draftTouched = true;
  S.selectedPreset = null;
  renderEffects();
  renderPresets();
  renderDock();
}

// -- designs + paint ------------------------------------------------------------
function updateDesignActive() {
  document.querySelectorAll('.design').forEach(x => {
    x.classList.toggle('is-active', S.selectedDesign !== null && x.dataset.design === S.selectedDesign);
  });
}

let customMinis = [];
function drawCustomMinis() {
  if (S.view !== 'designs') return;
  for (const [card, colors] of customMinis) {
    if (card.dataset.drawn) continue;
    new MiniBoard(card.querySelector('canvas'), boot.keys).draw({ picture: colors, brightness: 63 }, 0);
    card.dataset.drawn = '1';
  }
}

function renderCustomDesigns() {
  const grid = $('#customDesignGrid');
  grid.innerHTML = '';
  customMinis = [];
  const names = Object.keys(S.customDesigns);
  if (!names.length) {
    grid.innerHTML = '<div class="empty"><b>No custom designs yet</b>Paint keys on the keyboard above, give it a name, and click Add design.</div>';
    return;
  }
  for (const name of names) {
    const colors = S.customDesigns[name] || {};
    const card = document.createElement('div');
    card.className = 'design design-custom';
    card.dataset.design = `custom:${name}`;
    card.setAttribute('role', 'option');
    card.tabIndex = 0;
    card.innerHTML = '<canvas></canvas><div class="design-foot"><b></b><button class="icon-btn" type="button">Delete</button></div>';
    card.querySelector('b').textContent = name;
    const pick = () => {
      S.picture = clone(colors);
      S.pictureName = name;
      S.selectedDesign = `custom:${name}`;
      S.pictureSent = false;
      updateDesignActive();
      renderDock();
    };
    card.addEventListener('click', pick);
    card.addEventListener('keydown', e => { if (e.key === 'Enter') pick(); });
    const del = card.querySelector('.icon-btn');
    del.addEventListener('click', async e => {
      e.stopPropagation();
      if (!del.classList.contains('is-confirm')) {
        del.classList.add('is-confirm');
        del.textContent = 'Delete?';
        setTimeout(() => { del.classList.remove('is-confirm'); del.textContent = 'Delete'; }, 3000);
        return;
      }
      S.customDesigns = await api().delete_custom_design(name);
      if (S.selectedDesign === `custom:${name}`) S.selectedDesign = null;
      renderCustomDesigns();
      toast(`Deleted “${name}”`);
    });
    grid.appendChild(card);
    customMinis.push([card, colors]);
  }
  updateDesignActive();
  requestAnimationFrame(drawCustomMinis);
}

function buildDesigns() {
  const root = $('#designGroups');
  const minis = [];
  for (const group of boot.designs) {
    const g = document.createElement('div');
    g.className = 'design-group';
    g.innerHTML = `<h2>${group.group}</h2><div class="design-grid"></div>`;
    for (const d of group.items) {
      const b = document.createElement('button');
      b.className = 'design';
      b.dataset.design = `builtin:${d.name}`;
      b.innerHTML = `<canvas></canvas><b></b>`;
      b.querySelector('b').textContent = d.name;
      b.addEventListener('click', () => {
        S.picture = {};
        d.colors.forEach((c, i) => { if (c[0] + c[1] + c[2] > 0) S.picture[i] = c; });
        S.pictureName = d.name;
        S.selectedDesign = `builtin:${d.name}`;
        S.pictureSent = false;
        updateDesignActive();
        renderDock();
      });
      g.lastChild.appendChild(b);
      minis.push([b, d.colors]);
    }
    root.appendChild(g);
  }
  // Canvases need their layout size, which they only have once the view is visible.
  root.drawMinis = () => {
    for (const [b, colors] of minis) {
      if (b.dataset.drawn) continue;
      new MiniBoard(b.querySelector('canvas'), boot.keys).draw({ picture: colors, brightness: 63 }, 0);
      b.dataset.drawn = '1';
    }
  };
}

function bindDesignForm() {
  $('#saveDesign').addEventListener('submit', async e => {
    e.preventDefault();
    const name = $('#designName').value.trim();
    if (!name) return;
    if (!Object.keys(S.picture).length) {
      toast('Paint some keys or pick a design first', true);
      return;
    }
    S.customDesigns = await api().save_custom_design(name, S.picture);
    S.pictureName = name;
    S.selectedDesign = `custom:${name}`;
    $('#designName').value = '';
    renderCustomDesigns();
    renderDock();
    toast(`Saved custom design “${name}”`);
  });
}

function buildPaint() {
  const root = $('#brushes');
  BRUSHES.forEach(c => root.appendChild(swatch(c, hex(c), () => setBrush(c))));
  const custom = swatch(null, 'Custom brush', null, true);
  custom.querySelector('input').addEventListener('input', e => setBrush(fromHex(e.target.value)));
  root.appendChild(custom);
  $('#eraser').addEventListener('click', () => { S.eraser = !S.eraser; renderPaint(); });
  $('#fillAll').addEventListener('click', () => {
    boot.keys.forEach((k, i) => { S.picture[i] = S.brush; });
    pictureChanged();
  });
  $('#heart').addEventListener('click', () => { S.picture = clone(boot.heart); pictureChanged(); });
  $('#clearPaint').addEventListener('click', () => { S.picture = {}; pictureChanged(); });
  renderPaint();
}

function setBrush(c) { S.brush = c; S.eraser = false; renderPaint(); }

function renderPaint() {
  const swatches = [...$('#brushes').children];
  swatches.forEach((s, i) => s.classList.toggle('is-active',
    !S.eraser && i < BRUSHES.length && hex(BRUSHES[i]) === hex(S.brush)));
  const custom = swatches[swatches.length - 1];
  const isCustom = !BRUSHES.some(c => hex(c) === hex(S.brush));
  custom.classList.toggle('is-active', !S.eraser && isCustom);
  if (isCustom) custom.style.setProperty('--c', css(S.brush));
  $('#eraser').setAttribute('aria-pressed', String(S.eraser));
}

function pictureChanged() {
  S.pictureName = 'Your picture';
  S.selectedDesign = null;
  S.pictureSent = false;
  updateDesignActive();
  renderDock();
}

function bindPainting() {
  const caps = board.layers.caps;
  let painting = false, erase = false;
  const at = e => {
    const r = caps.getBoundingClientRect();
    return board.keyAt(e.clientX - r.left, e.clientY - r.top);
  };
  const paint = i => {
    if (i < 0) return;
    if (erase) delete S.picture[i]; else S.picture[i] = S.brush;
    pictureChanged();
  };
  caps.addEventListener('contextmenu', e => e.preventDefault());
  caps.addEventListener('pointerdown', e => {
    if (S.view !== 'designs') return;
    painting = true;
    erase = S.eraser || e.button === 2 || e.ctrlKey;
    caps.setPointerCapture(e.pointerId);
    paint(at(e));
  });
  caps.addEventListener('pointermove', e => {
    board.hover = S.view === 'designs' ? at(e) : -1;
    if (painting) paint(board.hover);
  });
  caps.addEventListener('pointerup', () => { painting = false; });
  caps.addEventListener('pointerleave', () => { board.hover = -1; });
}

// -- presets --------------------------------------------------------------------
function renderPresets() {
  const list = $('#presetList');
  list.innerHTML = '';
  const names = Object.keys(S.presets);
  if (!names.length) {
    list.innerHTML = '<div class="empty"><b>No presets yet</b>Set up an effect, then save it with the form on the right.</div>';
    return;
  }
  for (const name of names) {
    const p = S.presets[name];
    const row = document.createElement('div');
    row.className = 'preset' + (name === S.selectedPreset ? ' is-active' : '');
    row.setAttribute('role', 'option');
    row.tabIndex = 0;
    row.innerHTML = `<span class="preset-chip"></span><div><b></b><small></small></div>
      <button class="icon-btn" type="button">Delete</button>`;
    row.querySelector('.preset-chip').style.setProperty('--c', chipBackground(p));
    row.querySelector('b').textContent = name;
    row.querySelector('small').textContent = `${effectName(p.mode)}, ${describe(p)}`;
    const pick = () => {
      S.draft = { ...clone(p), custom_rgb: p.custom_rgb || DEFAULT_RGB };
      S.draftTouched = true;
      S.selectedPreset = name;
      renderEffects();
      renderPresets();
      renderDock();
    };
    row.addEventListener('click', pick);
    row.addEventListener('keydown', e => { if (e.key === 'Enter') pick(); });
    const del = row.querySelector('.icon-btn');
    del.addEventListener('click', async e => {
      e.stopPropagation();
      if (!del.classList.contains('is-confirm')) {
        del.classList.add('is-confirm');
        del.textContent = 'Delete?';
        setTimeout(() => { del.classList.remove('is-confirm'); del.textContent = 'Delete'; }, 3000);
        return;
      }
      const r = await api().delete_preset(name);
      S.presets = r.presets;
      S.rules = r.rules;
      if (S.selectedPreset === name) S.selectedPreset = null;
      renderPresets();
      renderRules();
      toast(`Deleted “${name}”`);
    });
    list.appendChild(row);
  }
}

function bindPresetForm() {
  $('#savePreset').addEventListener('submit', async e => {
    e.preventDefault();
    const name = $('#presetName').value.trim();
    if (!name) return;
    S.presets = await api().save_preset(name, normalized(S.draft));
    S.selectedPreset = name;
    $('#presetName').value = '';
    renderPresets();
    renderRuleForm();
    toast(`Saved preset “${name}”`);
  });
}

// -- automations ----------------------------------------------------------------
function renderRules() {
  const list = $('#ruleList');
  list.innerHTML = '';
  $('#rulesOn').checked = S.rulesOn;
  if (!S.rules.length) {
    list.innerHTML = '<div class="empty"><b>No rules yet</b>Add one below, for example: when Steam is open, use Gaming Red.</div>';
  }
  S.rules.forEach((r, i) => {
    const row = document.createElement('div');
    row.className = 'rule';
    row.innerHTML = `<span>When</span><span class="tag"></span><span>is open, use</span>
      <span class="tag mac"></span><span class="grow"></span><button class="icon-btn">Remove</button>`;
    row.querySelectorAll('.tag')[0].textContent = r.app;
    row.querySelectorAll('.tag')[1].textContent = r.preset;
    row.querySelector('button').addEventListener('click', () => {
      S.rules.splice(i, 1);
      saveRules();
    });
    list.appendChild(row);
  });
  renderRuleForm();
}

function renderRuleForm() {
  const sel = $('#rulePreset');
  const names = Object.keys(S.presets);
  if (names.length) {
    fillSelect(sel, names);
  } else {
    sel.replaceChildren(new Option('Save a preset first', ''));
  }
  sel.disabled = !names.length;
}

async function saveRules() {
  S.rules = await api().save_rules(S.rules, S.rulesOn);
  renderRules();
}

function bindRules() {
  $('#rulesOn').addEventListener('change', e => { S.rulesOn = e.target.checked; saveRules(); });
  $('#ruleAdd').addEventListener('submit', e => {
    e.preventDefault();
    const app = $('#ruleApp').value.trim(), preset = $('#rulePreset').value;
    if (!app || !preset) return;
    S.rules.push({ app, preset });
    $('#ruleApp').value = '';
    saveRules();
    toast(`Added: ${app} uses ${preset}`);
  });
}

async function loadAppNames() {
  fillSelect($('#appNames'), await api().app_names());
}

// -- Mac keys -------------------------------------------------------------------
function renderMac() {
  if (!S.remap?.supported) {
    board.legends = {};
    board.marked = new Set();
    return;
  }
  const r = S.remap;
  const head = $('.mac-head');
  const on = r.active === true || (r.active === null && r.agent);
  head.classList.toggle('is-on', on);
  $('#macTitle').textContent = r.active === true ? 'Mac keys are on'
    : on ? 'Mac keys switch on when you plug in the keyboard' : 'Mac keys are off';
  $('#macOn').textContent = on ? 'Update Mac keys' : 'Turn on Mac keys';
  $('#macOff').disabled = !on;
  $('#macAuto').checked = r.auto;
  const list = $('#mapList');
  list.innerHTML = '';
  if (!S.mappings.length) {
    list.innerHTML = '<div class="empty"><b>No keys changed</b>Use MacBook layout to put Command next to the space bar, or add keys one by one.</div>';
  }
  S.mappings.forEach(([src, dst], i) => {
    const row = document.createElement('div');
    row.className = 'map';
    row.innerHTML = `<span class="glyph"></span><span class="tag"></span><span>acts as</span>
      <span class="tag mac"></span><span class="grow"></span><button class="icon-btn">Remove</button>`;
    row.querySelector('.glyph').textContent = glyphFor(dst);
    row.querySelectorAll('.tag')[0].textContent = src;
    row.querySelectorAll('.tag')[1].textContent = dst;
    row.querySelector('button').addEventListener('click', () => { S.mappings.splice(i, 1); renderMac(); });
    list.appendChild(row);
  });
  board.legends = {};
  board.marked = new Set();
  if (S.view === 'mac') {
    for (const [src, dst] of S.mappings) {
      const i = keyIndexFor(src);
      if (i >= 0) { board.legends[i] = glyphFor(dst); board.marked.add(i); }
    }
  }
}

function bindMac() {
  fillSelect($('#mapSrc'), S.remap.physical);
  fillSelect($('#mapDst'), S.remap.mac);
  $('#mapSrc').value = 'Print Screen';
  $('#mapDst').value = 'F13';
  $('#mapAdd').addEventListener('submit', e => {
    e.preventDefault();
    const src = $('#mapSrc').value, dst = $('#mapDst').value;
    S.mappings = S.mappings.filter(m => m[0] !== src).concat([[src, dst]]);
    renderMac();
  });
  $('#macbook').addEventListener('click', () => {
    const srcs = new Set(S.remap.macbook.map(m => m[0]));
    S.mappings = S.remap.macbook.concat(S.mappings.filter(m => !srcs.has(m[0])));
    renderMac();
    toast('MacBook layout ready. Turn on Mac keys to use it');
  });
  $('#macAuto').addEventListener('change', e => { S.remap.auto = e.target.checked; });
  $('#macOn').addEventListener('click', async () => {
    const r = await api().apply_remap(S.mappings, S.remap.auto);
    if (r.ok) Object.assign(S.remap, { active: r.active, agent: r.agent });
    toast(r.msg, !r.ok);
    renderMac();
  });
  $('#macOff').addEventListener('click', async () => {
    const r = await api().remap_off(S.mappings, S.remap.auto);
    if (r.ok) Object.assign(S.remap, { active: r.active, agent: r.agent });
    toast(r.msg, !r.ok);
    renderMac();
  });
}

// -- navigation + sending ---------------------------------------------------------
function show(view) {
  S.view = view;
  S.hoverMode = null;
  document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('is-active', b.dataset.view === view));
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('is-active', v.id === `view-${view}`));
  $('#board').classList.toggle('is-painting', view === 'designs');
  board.hover = -1;
  if (view === 'designs') {
    if (!Object.keys(S.picture).length && S.live?.mode === PICTURE_MODE) {
      S.picture = clone(S.livePicture);
      S.pictureSent = true;
    }
    $('#designGroups').drawMinis();
    drawCustomMinis();
  }
  if (view === 'automations') loadAppNames();
  renderMac();
  renderDock();
}

async function send() {
  const btn = $('#send');
  btn.classList.add('is-busy');
  let r;
  try {
    if (S.view === 'designs') {
      r = await api().upload_picture(S.picture);
      if (r.sent) { S.livePicture = clone(S.picture); S.pictureSent = true; }
    } else {
      const d = normalized(S.draft);
      r = await api().apply(d);
      if (r.sent) {
        if (d.color === boot.customSlot) S.customRgb = d.custom_rgb;
        S.live = clone(d);
      }
    }
  } finally {
    btn.classList.remove('is-busy');
  }
  S.writes = r.writes;
  if (r.sent) board.sweep = performance.now() / 1000;
  toast(r.msg, !r.ok);
  renderDock();
}

function revert() {
  S.draft = initialDraft();
  S.draftTouched = false;
  S.selectedPreset = null;
  renderEffects();
  renderPresets();
  renderDock();
}

function initialDraft() {
  if (S.live && S.live.mode !== PICTURE_MODE) {
    return { ...clone(S.live), custom_rgb: S.customRgb || S.live.custom_rgb || DEFAULT_RGB };
  }
  return { mode: 0, brightness: 63, speed: 3, direction: 1, color: boot.customSlot, custom_rgb: S.customRgb || DEFAULT_RGB };
}

// Calls from Python.
window.gk = {
  onStatus({ connected, state }) {
    // Status can arrive before bootstrap() returns; bootstrap carries the same state.
    if (!boot) {
      return;
    }
    S.connected = connected;
    if (state) {
      S.live = { ...state, custom_rgb: S.customRgb };
      if (!S.draftTouched) { S.draft = initialDraft(); renderEffects(); }
    }
    renderDevice();
    renderDock();
  },
  onRule({ app, preset, writes }) {
    S.writes = writes;
    S.live = { ...clone(S.presets[preset]) };
    toast(`${app} opened, switched to ${preset}`);
    board.sweep = performance.now() / 1000;
    renderDock();
  },
  setMica(on) {
    document.documentElement.classList.toggle('is-mica', Boolean(on));
  },
};

// -- live accent: the interface takes its colour from the light on screen ----------
const accentNow = [...DEFAULT_RGB];
function updateAccent(colors) {
  let r = 0, g = 0, b = 0, w = 0;
  for (const c of colors) {
    const l = c[0] + c[1] + c[2];
    r += c[0] * l; g += c[1] * l; b += c[2] * l; w += l;
  }
  let target = DEFAULT_RGB;
  if (w > 255 * 20) {
    // Push the average to a vivid, readable tone so dim or white light still gives a usable accent.
    const avg = [r / w, g / w, b / w];
    const max = Math.max(...avg), min = Math.min(...avg);
    target = max - min < 30 ? DEFAULT_RGB : avg.map(v => 70 + (v - min) / (max - min) * 185);
  }
  for (let i = 0; i < 3; i++) accentNow[i] += (target[i] - accentNow[i]) * 0.06;
  accentRgb = accentNow;
  const root = document.documentElement.style;
  root.setProperty('--accent', css(accentNow));
  root.setProperty('--accent-soft', `rgba(${accentNow.map(Math.round).join(',')},0.16)`);
}

let frame = 0, lastStage = '';
function loop(now) {
  const t = now / 1000;
  const colors = board.render(heroSpec(), t);
  if (frame++ % 6 === 0) updateAccent(colors);
  if (S.view === 'effects') drawTiles(true);
  const [title, sub] = stageText();
  if (title + sub !== lastStage) {
    lastStage = title + sub;
    $('#stageTitle').textContent = title;
    $('#stageSub').textContent = sub;
  }
  requestAnimationFrame(loop);
}

// -- start ------------------------------------------------------------------------
async function init() {
  boot = await api().bootstrap();
  document.documentElement.classList.toggle('is-mica', Boolean(boot.mica));
  S.connected = boot.connected;
  S.customRgb = boot.customRgb;
  S.live = boot.state ? { ...boot.state, custom_rgb: boot.customRgb } : null;
  S.livePicture = boot.picture;
  S.customDesigns = boot.customDesigns || {};
  S.presets = boot.presets;
  S.rules = boot.rules;
  S.rulesOn = boot.rulesOn;
  S.remap = boot.remap;
  S.mappings = boot.remap.mappings;
  S.writes = boot.writes;
  S.draft = initialDraft();

  board = new BoardView($('#board'), boot.keys);
  board.power = performance.now() / 1000;
  buildEffects();
  buildDesigns();
  renderCustomDesigns();
  buildPaint();
  bindDesignForm();
  bindPainting();
  bindPresetForm();
  bindRules();
  if (S.remap.supported) {
    bindMac();
  } else {
    $('.nav-item[data-view="mac"]').hidden = true;
    $('#ruleApp').placeholder = 'Process or app name, e.g. Steam or game.exe';
  }

  document.querySelectorAll('.nav-item').forEach(b => b.addEventListener('click', () => show(b.dataset.view)));
  $('#send').addEventListener('click', send);
  $('#revert').addEventListener('click', revert);
  $('#reconnect').addEventListener('click', async () => {
    const r = await api().reconnect();
    window.gk.onStatus(r);
    toast(r.connected ? 'Keyboard connected' : (r.error || 'Keyboard not found'), !r.connected);
  });
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && !$('#send').disabled
        && !$('#dock').classList.contains('is-hidden-actions')) send();
  });

  renderEffects();
  renderPresets();
  renderRules();
  renderDevice();
  show('effects');
  requestAnimationFrame(loop);
}

if (window.pywebview?.api) init();
else window.addEventListener('pywebviewready', init);
