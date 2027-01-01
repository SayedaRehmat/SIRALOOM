"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

/** SIRALOOM wordmark in Forum, made slightly stronger so that it reads at small sizes. */
export function Wordmark({ size = 17, color = "var(--sl-lilac-700)" }: { size?: number; color?: string }) {
  return (
    <span className="wordmark" style={{ fontSize: Math.round(size * 1.3), color }} aria-label="SIRALOOM" dir="ltr">SIRALOOM</span>
  );
}

export function Brand({ href = "/" }: { href?: string; tagline?: boolean; tone?: "light" | "dark" }) {
  return <Link href={href} className="brand" aria-label="SIRALOOM"><Wordmark /></Link>;
}

// Woven band colours: rose clay, walnut, blush, travertine, taupe (heights in units).
const BANDS: Array<[number[], number]> = [[[169, 112, 107], 4], [[110, 75, 54], 1], [[230, 195, 183], 3], [[236, 230, 220], 2], [[185, 168, 156], 3]];
/** The same cloth for the dark opening of the website: cream, blush and travertine instead of clay and walnut. */
const LIGHT_BANDS: Array<[number[], number]> = [[[245, 236, 226], 4], [[196, 148, 138], 1], [[236, 204, 192], 3], [[255, 250, 244], 2], [[222, 196, 180], 3]];
const mix = (a: number[], b: number[], t: number) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const rgb = (c: number[]) => `rgb(${c[0]},${c[1]},${c[2]})`;

/**
 * The SIRALOOM woven wordmark: the letters are cut from cloth whose strips pass over and under
 * fine warp threads, dyed so a zigzag runs through the name. Drawn once on a canvas.
 */
export function WovenWordmark({ width = 960, height = 150, label = "SIRALOOM", light = false }: { width?: number; height?: number; label?: string; light?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const bands = light ? LIGHT_BANDS : BANDS;
  useEffect(() => {
    let cancelled = false;
    const draw = () => {
      const canvas = ref.current; if (!canvas || cancelled) return;
      const W = canvas.clientWidth || width, H = height, d = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = W * d; canvas.height = H * d;
      const g = canvas.getContext("2d"); if (!g) return;
      g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
      const s = Math.max(1.4, W / 400), gap = s * 0.28, warp = s * 2, unit = s * 2, period = W / 8, amp = H * 0.28;
      const cyc = bands.reduce((a, b) => a + b[1], 0) * unit;
      const col = (v: number) => { let r = ((v % cyc) + cyc) % cyc; for (const [c, h] of bands) { if (r < h * unit) return c; r -= h * unit; } return bands[0][0]; };
      for (let y = 0, j = 0; y < H; y += s + gap, j++) {
        for (let x = 0, k = 0; x < W; x += warp, k++) {
          const tz = Math.abs((((x + warp / 2) / period) % 1) - 0.5) * 2; const c = col(y + s / 2 + amp * tz);
          if ((k + j) % 2 === 0) {
            const gr = g.createLinearGradient(0, y, 0, y + s);
            gr.addColorStop(0, rgb(mix(c, [255, 255, 255], 0.25))); gr.addColorStop(0.55, rgb(c)); gr.addColorStop(1, rgb(mix(c, [0, 0, 0], 0.18)));
            g.fillStyle = gr; g.beginPath(); g.roundRect(x + 0.4, y, warp * 2 - 0.8, s, s * 0.45); g.fill();
          } else {
            g.fillStyle = rgb(mix(c, [0, 0, 0], 0.14)); g.beginPath(); g.roundRect(x + warp * 0.32, y - gap * 0.5, warp * 0.36, s + gap, 1); g.fill();
          }
        }
      }
      // The letters are drawn on their own canvas, a little fatter than the font, so that the threads have room in the thin strokes.
      const mask = document.createElement("canvas"); mask.width = canvas.width; mask.height = canvas.height;
      const m = mask.getContext("2d"); if (!m) return;
      m.setTransform(d, 0, 0, d, 0, 0); m.textAlign = "center"; m.lineJoin = "round";
      const ls = 0.07; let fp = 200;
      const font = () => { m.font = `400 ${fp}px "Forum"`; (m as any).letterSpacing = `${fp * ls}px`; };
      font(); fp = (fp * W * 0.95) / m.measureText(label).width; font();
      const x = W / 2 + (fp * ls) / 2, y = (H + m.measureText(label).actualBoundingBoxAscent) / 2;
      m.fillText(label, x, y); m.lineWidth = fp * 0.05; m.strokeText(label, x, y);
      g.globalCompositeOperation = "destination-in"; g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(mask, 0, 0);
      g.globalCompositeOperation = "source-over";
    };
    document.fonts.load('400 100px "Forum"').then(draw).catch(draw);
    window.addEventListener("resize", draw);
    return () => { cancelled = true; window.removeEventListener("resize", draw); };
  }, [width, height, label, bands]);
  return <canvas ref={ref} className="woven-wordmark" role="img" aria-label={label} style={{ width: "100%", maxWidth: width, height }} />;
}
