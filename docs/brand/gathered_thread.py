import math, random
def bez(p0,p1,p2,p3,n=120):
    return [tuple((1-t)**3*a+3*(1-t)**2*t*b+3*(1-t)*t*t*c+t**3*d for a,b,c,d in zip(p0,p1,p2,p3)) for t in [i/n for i in range(n+1)]]
def centre():
    pts=bez((78,16),(64,6),(26,8),(28,30))[:-1]+bez((28,30),(30,48),(72,46),(72,68))[:-1]+bez((72,68),(72,92),(30,94),(22,80))
    # arc-length param
    L=[0]
    for a,b in zip(pts,pts[1:]): L.append(L[-1]+math.dist(a,b))
    return pts,[l/L[-1] for l in L]
def ribbon(size=96, n=9, c1="#B9A9E3", c2="#2A2633", w=1.05, gid="g", seed=4, tight=1.55, splay=4.2):
    pts,T=centre(); rnd=random.Random(seed)
    starts=[0.0+0.07*(i/(n-1)) for i in range(n)]
    out=[f'<svg viewBox="0 0 100 100" width="{size}" height="{size}" fill="none" stroke-linecap="round" stroke-linejoin="round">',
         f'<defs><linearGradient id="{gid}" x1="80" y1="8" x2="20" y2="92" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{c1}"/><stop offset=".55" stop-color="{c2}"/></linearGradient></defs>']
    for i in range(n):
        k=i-(n-1)/2; poly=[]
        for j,(p,t) in enumerate(zip(pts,T)):
            if t<starts[i]: continue
            a=pts[max(j-1,0)]; b=pts[min(j+1,len(pts)-1)]
            dx,dy=b[0]-a[0],b[1]-a[1]; L=math.hypot(dx,dy) or 1; nx,ny=-dy/L,dx/L
            sp=tight+splay*max(0,(0.2-t)/0.2)**2.2      # threads splay apart at the loose start
            poly.append((p[0]+nx*k*sp, p[1]+ny*k*sp))
        d="M"+" L".join(f"{x:.2f} {y:.2f}" for x,y in poly)
        out.append(f'<path d="{d}" stroke="url(#{gid})" stroke-width="{w}"/>')
    out.append('</svg>'); return "".join(out)
def journey(size=96, c1="#B9A9E3", c2="#2A2633", w=1.6, gid="j"):
    # one continuous thread: travels freely (the journey), then weaves itself into a small piece of cloth
    x0,x1,y0,rows,gap=46,86,34,8,4.4
    d="M8 70 C20 70 22 50 32 50 S40 64 46 34"   # free thread
    y=y0
    for r in range(rows):
        if r%2==0: d+=f" H{x1} a2.2 2.2 0 0 1 0 {gap}"
        else: d+=f" H{x0} a2.2 2.2 0 0 0 0 {gap}"
        y+=gap
    d+=f" H{x1}"
    return (f'<svg viewBox="0 0 100 100" width="{size}" height="{size}" fill="none" stroke-linecap="round" stroke-linejoin="round">'
            f'<defs><linearGradient id="{gid}" x1="8" y1="60" x2="90" y2="60" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{c1}"/><stop offset=".6" stop-color="{c2}"/></linearGradient></defs>'
            f'<path d="{d}" stroke="url(#{gid})" stroke-width="{w}"/></svg>')
