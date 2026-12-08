# Geometric monoline letter centrelines on a 40-unit cap height (y: 0 top, 40 baseline).
L = {
 "S": (26, "M23 7 C20 2 5 1 4 10 C3 19 23 18 23 29 C23 38 7 40 3 33"),
 "I": (6,  "M3 0 V40"),
 "R": (24, "M3 40 V0 H13 C25 0 25 21 13 21 H3 M13 21 L22 40"),
 "A": (28, "M2 40 L14 0 L26 40 M7 26 H21"),
 "L": (20, "M3 0 V40 H19"),
 "O": (40, "M20 0 A20 20 0 1 1 19.9 0 Z"),
 "M": (34, "M3 40 V0 L17 26 L31 0 V40"),
}
def word(text="SIRALOOM", h=40, gap=7, sw=2.2, ink="#2A2633", bg="#fff", style="mono", acc="#8E7CC3", sfirst=None):
    x=0; parts=[]; 
    for i,ch in enumerate(text):
        w,d=L[ch]
        if i==0 and sfirst:
            parts.append(("RAW", x, sfirst)); x+=w+gap; continue
        parts.append((d,x,None)); x+=w+gap
    W=x-gap; pad=6
    out=[f'<svg viewBox="{-pad} {-pad} {W+2*pad} {h+2*pad}" height="{{H}}" fill="none" stroke-linecap="round" stroke-linejoin="round">']
    for d,x,raw in parts:
        if d=="RAW": out.append(f'<g transform="translate({x-4} -6) scale(0.52)">{raw}</g>'); continue
        g=f'<path d="{d}" transform="translate({x} 0)"'
        if style=="mono": out.append(f'{g} stroke="{ink}" stroke-width="{sw}"/>')
        else:  # three threads: outer pair + centre thread
            out.append(f'{g} stroke="{ink}" stroke-width="{sw*3.4}"/>')
            out.append(f'{g} stroke="{bg}" stroke-width="{sw*2.2}"/>')
            out.append(f'{g} stroke="{acc}" stroke-width="{sw*0.9}"/>')
    out.append('</svg>'); return "".join(out)

def woven_word(text="SIRALOOM", h=40, gap=8, sw=2.0, ink="#2A2633", acc="#8E7CC3", bg="#fff", ty=25):
    import math
    x=0; spans=[]
    for ch in text:
        w,d=L[ch]; spans.append((ch,x,w,d)); x+=w+gap
    W=x-gap; pad=8
    def thread(x0,x1):
        pts=[(xx, ty+1.6*math.sin(xx/9.0)) for xx in [x0+(x1-x0)*i/60 for i in range(61)]]
        return "M"+" L".join(f"{a:.2f} {b:.2f}" for a,b in pts)
    o=[f'<svg viewBox="{-pad-10} {-pad} {W+2*pad+20} {h+2*pad}" height="{{H}}" fill="none" stroke-linecap="round" stroke-linejoin="round">']
    o.append(f'<path d="{thread(-14,W+14)}" stroke="{acc}" stroke-width="{sw*0.95}"/>')
    for i,(ch,x,w,d) in enumerate(spans):
        o.append(f'<path d="{d}" transform="translate({x} 0)" stroke="{ink}" stroke-width="{sw}"/>')
    # thread passes over every other letter: redraw its segment on top with a halo
    for i,(ch,x,w,d) in enumerate(spans):
        if i%2==1:
            seg=thread(x-2,x+w+2)
            o.append(f'<path d="{seg}" stroke="{bg}" stroke-width="{sw*2.6}"/>')
            o.append(f'<path d="{seg}" stroke="{acc}" stroke-width="{sw*0.95}"/>')
    o.append('</svg>'); return "".join(o)
