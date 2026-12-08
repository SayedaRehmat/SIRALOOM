"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

/** SIRALOOM wordmark: wide, light capitals. Used wherever the name is small. */
export function Wordmark({ size = 17, color = "var(--sl-lilac-700)" }: { size?: number; color?: string }) {
  return (
    <span className="wordmark" style={{ fontSize: size, color }} aria-label="SIRALOOM" dir="ltr">SIRALOOM</span>
  );
}

export function Brand({ href = "/" }: { href?: string; tagline?: boolean; tone?: "light" | "dark" }) {
  return <Link href={href} className="brand" aria-label="SIRALOOM"><Wordmark /></Link>;
}

// Woven band colours: rose clay, walnut, blush, travertine, taupe (heights in units).
const BANDS: Array<[number[], number]> = [[[169, 112, 107], 4], [[110, 75, 54], 1], [[230, 195, 183], 3], [[236, 230, 220], 2], [[185, 168, 156], 3]];
const mix = (a: number[], b: number[], t: number) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const rgb = (c: number[]) => `rgb(${c[0]},${c[1]},${c[2]})`;

/**
 * The SIRALOOM woven wordmark: the letters are cut from cloth whose strips pass over and under
 * fine warp threads, dyed so a zigzag runs through the name. Drawn once on a canvas.
 */
export function WovenWordmark({ width = 960, height = 150, label = "SIRALOOM" }: { width?: number; height?: number; label?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let cancelled = false;
    const draw = () => {
      const canvas = ref.current; if (!canvas || cancelled) return;
      const W = canvas.clientWidth || width, H = height, d = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = W * d; canvas.height = H * d;
      const g = canvas.getContext("2d"); if (!g) return;
      g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
      const s = Math.max(2.2, W / 420), gap = s * 0.28, warp = s * 2, unit = s * 2, period = W / 8, amp = H * 0.28;
      const cyc = BANDS.reduce((a, b) => a + b[1], 0) * unit;
      const col = (v: number) => { let r = ((v % cyc) + cyc) % cyc; for (const [c, h] of BANDS) { if (r < h * unit) return c; r -= h * unit; } return BANDS[0][0]; };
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
      g.globalCompositeOperation = "destination-in"; g.fillStyle = "#000"; g.textAlign = "center";
      const ls = 0.08; let fp = 200;
      g.font = `expanded 420 ${fp}px "Archivo Variable"`; (g as any).letterSpacing = `${fp * ls}px`;
      fp = (fp * W * 0.96) / g.measureText(label).width;
      g.font = `expanded 420 ${fp}px "Archivo Variable"`; (g as any).letterSpacing = `${fp * ls}px`;
      const m = g.measureText(label); g.fillText(label, W / 2 + (fp * ls) / 2, (H + m.actualBoundingBoxAscent) / 2);
      g.globalCompositeOperation = "source-over";
    };
    document.fonts.load('expanded 420 100px "Archivo Variable"').then(draw).catch(draw);
    window.addEventListener("resize", draw);
    return () => { cancelled = true; window.removeEventListener("resize", draw); };
  }, [width, height, label]);
  return <canvas ref={ref} className="woven-wordmark" role="img" aria-label={label} style={{ width: "100%", maxWidth: width, height }} />;
}
