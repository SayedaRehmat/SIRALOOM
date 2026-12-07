LIL="#B39BE4"; LIL2="#D6C8F5"; PLUM="#4E3277"; PLUM2="#6D4E9C"
def pattern(pid, s=14, lil=LIL, lil2=LIL2, plum=PLUM, plum2=PLUM2, bg="#F6F2FB"):
    # 2/2 twill on a 4x4 grid: lilac weft runs across, plum warp rises over it in a diagonal rhythm
    n=4; c=s/n; t=c*0.78; o=(c-t)/2; parts=[f'<rect width="{s}" height="{s}" fill="{bg}"/>']
    for j in range(n):
        parts.append(f'<rect x="0" y="{j*c+o:.3f}" width="{s}" height="{t:.3f}" fill="url(#{pid}h)"/>')
    for i in range(n):
        for j in range(n):
            if (i+j)%n in (0,1):
                parts.append(f'<rect x="{i*c+o:.3f}" y="{j*c-0.02:.3f}" width="{t:.3f}" height="{c+0.04:.3f}" rx="{t*0.18:.3f}" fill="url(#{pid}v)"/>')
    return f'''<linearGradient id="{pid}h" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{lil2}"/><stop offset=".6" stop-color="{lil}"/><stop offset="1" stop-color="{lil}"/></linearGradient>
<linearGradient id="{pid}v" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{plum2}"/><stop offset=".55" stop-color="{plum}"/><stop offset="1" stop-color="{plum}"/></linearGradient>
<pattern id="{pid}" width="{s}" height="{s}" patternUnits="userSpaceOnUse">{"".join(parts)}</pattern>'''
def wordmark(pid, size=120, s=10, weight=800, ls=".04em", text="SIRALOOM", outline=None, **kw):
    W=size*0.68*len(text)+size*0.05*len(text)
    return f'''<svg viewBox="0 0 {W:.0f} {size*1.05:.0f}" height="{size*1.05:.0f}" style="overflow:visible"><defs>{pattern(pid,s,**kw)}</defs>
<text x="0" y="{size*0.86:.0f}" font-family="Inter" font-weight="{weight}" font-size="{size}" letter-spacing="{ls}" fill="url(#{pid})" {f'stroke="{outline}" stroke-width="{size*0.008:.2f}"' if outline else ''}>{text}</text></svg>'''
