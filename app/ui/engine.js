// Lighting simulation and keyboard rendering. Pure drawing: never talks to the keyboard.
'use strict';

const RAINBOW_MODES = new Set([2, 6, 7, 10, 11]);   // effects that ignore the colour
const PICTURE_MODE = 0x33;

function hsv(h, s = 1, v = 1) {
  h = ((h % 1) + 1) % 1;
  const i = Math.floor(h * 6), f = h * 6 - i;
  const p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s);
  const [r, g, b] = [[v, t, p], [q, v, p], [p, v, t], [p, q, v], [t, p, v], [v, p, q]][i % 6];
  return [r * 255, g * 255, b * 255];
}
const scale = (c, f) => [c[0] * f, c[1] * f, c[2] * f];
const rgbCss = (c, a = 1) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

// One running simulation. Each renderer owns one so their random presses differ.
class Engine {
  constructor(keys) {
    this.keys = keys.map(k => ({ ...k, cx: k.x + k.w / 2, cy: k.y + 0.5 }));
    this.ripples = [];
    this.stars = new Float64Array(keys.length);
  }

  // Pre-seed reactive effects so a single still frame still shows something.
  seed(t) {
    for (let n = 0; n < 12; n++) {
      const k = this.keys[(n * 23 + 7) % this.keys.length];
      this.ripples.push([k.cx, n % 2 ? k.cy : k.cy - 1.2, t - 0.15 - (n % 4) * 0.25]);
    }
    for (let i = 0; i < this.stars.length; i += 4) this.stars[i] = t - (i % 9) * 0.1;
  }

  // spec: {state, base} for an effect, {picture, brightness} for per-key, or null for off.
  frame(spec, t, out) {
    const ks = this.keys;
    if (!spec) { for (let i = 0; i < ks.length; i++) out[i] = [0, 0, 0]; return out; }
    if (spec.picture) {
      const f = (spec.brightness ?? 63) / 63;
      for (let i = 0; i < ks.length; i++) out[i] = scale(spec.picture[i] || [0, 0, 0], f);
      return out;
    }
    const s = spec.state, base = spec.base;
    const spd = 0.35 + 0.25 * Math.max(0, s.speed);
    const bri = Math.max(0.05, s.brightness / 63);
    const dir = s.direction ? 1 : -1;
    const m = s.mode;

    if ((m === 3 || m === 9) && Math.random() < 0.04 * spd) {
      const k = ks[(Math.random() * ks.length) | 0];
      this.ripples.push([k.cx, k.cy, t]);
    }
    if (m === 8 && Math.random() < 0.06 * spd) this.ripples.push([Math.random() * 18, -0.5, t]);
    this.ripples = this.ripples.filter(r => t - r[2] < 2.5);

    for (let i = 0; i < ks.length; i++) {
      const { cx, cy } = ks[i];
      let c;
      switch (m) {
        case 0: c = base; break;
        case 1: c = scale(base, 0.5 - 0.5 * Math.cos(t * spd * 1.5)); break;
        case 2: case 7: c = hsv(t * spd * 0.08); break;
        case 6: c = hsv(dir * cx / 18 - t * spd * 0.15); break;
        case 10: c = hsv(dir * (cx + cy) / 22 - t * spd * 0.15); break;
        case 11: c = hsv(Math.atan2(cy - 3, cx - 9) / (2 * Math.PI) + dir * t * spd * 0.12); break;
        case 5: {
          const pos = (t * spd * 2.4) % 9 - 1.3;
          const y = dir > 0 ? cy : BOARD_H - cy;
          c = scale(base, Math.max(0, 1 - Math.abs(y - pos) / 1.1));
          break;
        }
        case 4: {
          if (Math.random() < 0.01 * spd) this.stars[i] = t;
          const k = this.stars[i];
          c = scale(base, k ? Math.max(0, 1 - (t - k) * 1.2) : 0);
          break;
        }
        case 3: {
          let v = 0;
          for (const [rx, ry, rt] of this.ripples)
            if (Math.abs(cx - rx) < 0.3 && Math.abs(cy - ry) < 0.3) v = Math.max(v, 1 - (t - rt) * 0.8);
          c = scale(base, Math.max(0, v));
          break;
        }
        case 8: {
          let v = 0;
          for (const [rx, ry, rt] of this.ripples) {
            const dy = ry + (t - rt) * 3 * spd;
            if (Math.abs(cx - rx) < 0.6) v = Math.max(v, 1 - Math.abs(cy - dy));
          }
          c = scale(base, Math.max(0, v));
          break;
        }
        case 9: {
          let v = 0;
          for (const [rx, ry, rt] of this.ripples) {
            const d = Math.hypot(cx - rx, cy - ry), rad = (t - rt) * 5 * spd;
            v = Math.max(v, Math.max(0, 1 - Math.abs(d - rad)) * Math.max(0, 1 - (t - rt) / 2.5));
          }
          c = scale(base, v);
          break;
        }
        default: c = base;
      }
      out[i] = scale(c, bri);
    }
    return out;
  }
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

const BOARD_W = 18.5, BOARD_H = 6.4, PAD = 0.32;

// Big keyboard: room-light, plate, glow and keycap layers stacked in one container.
class BoardView {
  constructor(root, keys) {
    this.root = root;
    this.keys = keys;
    this.engine = new Engine(keys);
    this.colors = keys.map(() => [0, 0, 0]);
    this.layers = {};
    for (const name of ['spill', 'plate', 'glow', 'caps']) {
      const c = document.createElement('canvas');
      c.className = `layer layer-${name}`;
      root.appendChild(c);
      this.layers[name] = c;
    }
    this.legends = {};       // key index -> replacement legend (Mac keys view)
    this.marked = new Set(); // key indexes drawn with an accent ring
    this.hover = -1;
    this.sweep = null;       // start time of the "sent to keyboard" light sweep
    this.power = null;       // start time of the power-on sequence
    new ResizeObserver(() => this.resize()).observe(root);
    this.resize();
  }

  resize() {
    const r = this.root.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const dpr = window.devicePixelRatio || 1;
    this.u = Math.min(r.width / (BOARD_W + PAD * 2), r.height / (BOARD_H + PAD * 2));
    this.w = (BOARD_W + PAD * 2) * this.u;
    this.h = (BOARD_H + PAD * 2) * this.u;
    this.ox = (r.width - this.w) / 2;
    this.oy = (r.height - this.h) / 2;
    for (const [name, c] of Object.entries(this.layers)) {
      const low = name === 'spill' ? 0.25 : dpr;
      c.width = Math.round(r.width * low);
      c.height = Math.round(r.height * low);
      c.style.width = `${r.width}px`;
      c.style.height = `${r.height}px`;
      c.getContext('2d').setTransform(low, 0, 0, low, 0, 0);
    }
    this.cssW = r.width; this.cssH = r.height;
    this.drawPlate();
    this.drawCapBodies();
  }

  keyRect(k) {
    const u = this.u, g = u * 0.07;
    return [this.ox + (PAD + k.x) * u + g, this.oy + (PAD + k.y) * u + g, k.w * u - 2 * g, u - 2 * g];
  }

  keyAt(px, py) {
    for (let i = 0; i < this.keys.length; i++) {
      const [x, y, w, h] = this.keyRect(this.keys[i]);
      if (px >= x && px <= x + w && py >= y && py <= y + h) return i;
    }
    return -1;
  }

  drawPlate() {
    const ctx = this.layers.plate.getContext('2d');
    ctx.clearRect(0, 0, this.cssW, this.cssH);
    const r = this.u * 0.28;
    ctx.save();
    ctx.shadowColor = 'rgba(0,0,0,0.65)';
    ctx.shadowBlur = this.u * 1.2;
    ctx.shadowOffsetY = this.u * 0.35;
    roundRect(ctx, this.ox, this.oy, this.w, this.h, r);
    const g = ctx.createLinearGradient(0, this.oy, 0, this.oy + this.h);
    g.addColorStop(0, '#24262e');
    g.addColorStop(1, '#16171d');
    ctx.fillStyle = g;
    ctx.fill();
    ctx.restore();
    roundRect(ctx, this.ox + 0.5, this.oy + 0.5, this.w - 1, this.h - 1, r);
    ctx.strokeStyle = 'rgba(255,255,255,0.07)';
    ctx.stroke();
  }

  // Keycap bodies don't change between frames, so they are drawn once per resize.
  drawCapBodies() {
    const dpr = window.devicePixelRatio || 1;
    const off = document.createElement('canvas');
    off.width = this.layers.caps.width;
    off.height = this.layers.caps.height;
    const ctx = off.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const r = this.u * 0.12;
    for (const k of this.keys) {
      const [x, y, w, h] = this.keyRect(k);
      const side = ctx.createLinearGradient(0, y, 0, y + h);
      side.addColorStop(0, '#1d1e24');
      side.addColorStop(1, '#0c0d10');
      roundRect(ctx, x, y, w, h, r);
      ctx.fillStyle = side;
      ctx.fill();
      const inset = this.u * 0.09;
      const top = ctx.createLinearGradient(0, y, 0, y + h);
      top.addColorStop(0, '#2a2c33');
      top.addColorStop(1, '#17181d');
      roundRect(ctx, x + inset, y + inset * 0.6, w - inset * 2, h - inset * 2.1, r * 0.8);
      ctx.fillStyle = top;
      ctx.fill();
    }
    this.capBodies = off;
  }

  render(spec, t) {
    const colors = this.engine.frame(spec, t, this.colors);
    const power = this.power === null ? 1 : Math.min(1, (t - this.power) / 1.1);
    const sweepX = this.sweep === null ? null : (t - this.sweep) / 0.8 * 26 - 4;
    if (sweepX !== null && sweepX > 24) this.sweep = null;

    const lit = this.keys.map((k, i) => {
      const cx = k.x + k.w / 2;
      let c = colors[i];
      if (power < 1) c = scale(c, Math.min(1, Math.max(0, power * 22 - cx) / 3));
      if (sweepX !== null) {
        const f = Math.max(0, 1 - Math.abs(cx - sweepX) / 2.2);
        c = [c[0] + (255 - c[0]) * f * 0.85, c[1] + (255 - c[1]) * f * 0.85, c[2] + (255 - c[2]) * f * 0.85];
      }
      return c;
    });

    const glow = this.layers.glow.getContext('2d');
    const spill = this.layers.spill.getContext('2d');
    glow.clearRect(0, 0, this.cssW, this.cssH);
    spill.clearRect(0, 0, this.cssW, this.cssH);
    this.keys.forEach((k, i) => {
      const [x, y, w, h] = this.keyRect(k);
      const c = lit[i];
      if (c[0] + c[1] + c[2] < 3) return;
      glow.fillStyle = rgbCss(c);
      roundRect(glow, x - 1, y - 1, w + 2, h + 2, this.u * 0.14);
      glow.fill();
      spill.fillStyle = rgbCss(c);
      spill.fillRect(x - this.u * 0.4, y - this.u * 0.4, w + this.u * 0.8, h + this.u * 0.8);
    });

    const caps = this.layers.caps.getContext('2d');
    caps.save();
    caps.setTransform(1, 0, 0, 1, 0, 0);
    caps.clearRect(0, 0, this.layers.caps.width, this.layers.caps.height);
    caps.drawImage(this.capBodies, 0, 0);
    caps.restore();
    const fontPx = Math.max(9, this.u * 0.235);
    caps.textAlign = 'center';
    caps.textBaseline = 'middle';
    this.keys.forEach((k, i) => {
      const [x, y, w, h] = this.keyRect(k);
      const c = lit[i];
      const level = Math.max(c[0], c[1], c[2]) / 255;
      // Light leaking out under the bottom edge of the cap.
      if (level > 0.02) {
        const rim = caps.createLinearGradient(0, y + h * 0.55, 0, y + h);
        rim.addColorStop(0, rgbCss(c, 0));
        rim.addColorStop(1, rgbCss(c, 0.32 * level + 0.05));
        roundRect(caps, x, y, w, h, this.u * 0.12);
        caps.fillStyle = rim;
        caps.fill();
      }
      const legend = this.legends[i] ?? k.label;
      const dim = [62, 64, 74];
      const lc = level > 0.02 ? [Math.max(c[0], dim[0] * (1 - level)), Math.max(c[1], dim[1] * (1 - level)),
        Math.max(c[2], dim[2] * (1 - level))] : dim;
      const lx = x + w / 2, ly = y + h * 0.43;
      if (k.label === 'Space') {
        caps.fillStyle = rgbCss(lc, 0.9);
        roundRect(caps, lx - this.u * 0.55, ly + this.u * 0.12, this.u * 1.1, this.u * 0.06, this.u * 0.03);
        caps.fill();
      } else {
        const small = legend.length > 3;
        caps.font = `${this.legends[i] ? 700 : 600} ${small ? fontPx * 0.82 : fontPx}px ui-rounded, "SF Pro Rounded", system-ui`;
        caps.shadowColor = level > 0.05 ? rgbCss(c, 0.9) : 'transparent';
        caps.shadowBlur = level > 0.05 ? this.u * 0.18 : 0;
        caps.fillStyle = rgbCss(lc);
        caps.fillText(legend, lx, ly);
        caps.shadowBlur = 0;
      }
      if (this.marked.has(i) || this.hover === i) {
        roundRect(caps, x + 1, y + 1, w - 2, h - 2, this.u * 0.12);
        caps.lineWidth = this.hover === i ? 1.5 : 2;
        caps.strokeStyle = this.hover === i ? 'rgba(255,255,255,0.7)' : getAccent(0.95);
        caps.stroke();
      }
    });
    return colors;
  }
}

// Small still or animated keyboard used by effect tiles and design cards.
class MiniBoard {
  constructor(canvas, keys) {
    this.canvas = canvas;
    this.keys = keys;
    this.engine = new Engine(keys);
    this.colors = keys.map(() => [0, 0, 0]);
    const dpr = window.devicePixelRatio || 1;
    const r = canvas.getBoundingClientRect();
    canvas.width = Math.round(r.width * dpr);
    canvas.height = Math.round(r.height * dpr);
    this.ctx = canvas.getContext('2d');
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.u = Math.min(r.width / BOARD_W, r.height / BOARD_H);
    this.ox = (r.width - BOARD_W * this.u) / 2;
    this.oy = (r.height - BOARD_H * this.u) / 2;
    this.cssW = r.width; this.cssH = r.height;
  }

  draw(spec, t) {
    const colors = this.engine.frame(spec, t, this.colors);
    const ctx = this.ctx, u = this.u, g = Math.max(0.8, u * 0.1);
    ctx.clearRect(0, 0, this.cssW, this.cssH);
    this.keys.forEach((k, i) => {
      const c = colors[i];
      const lvl = Math.max(c[0], c[1], c[2]);
      ctx.fillStyle = lvl < 6 ? '#22242c' : rgbCss(c);
      roundRect(ctx, this.ox + k.x * u + g / 2, this.oy + k.y * u + g / 2, k.w * u - g, u - g, u * 0.18);
      ctx.fill();
    });
  }
}

let accentRgb = [176, 108, 255];
function getAccent(a = 1) { return rgbCss(accentRgb, a); }
