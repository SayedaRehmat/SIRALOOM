# SIRALOOM in the woven swatch style: letters made of straight warp (vertical) and
# weft (horizontal) threads that overshoot and interlace over/under at every crossing.
W,Hh,O=18,30,5.5      # letter width, height, overshoot
def letter(ch):
    w,h,o=W,Hh,O; V=[];Hs=[];D=[]   # V: (x,y0,y1)  H: (y,x0,x1)
    if ch=="S": Hs+=[(0,-o,w+o),(h/2,-o,w+o),(h,-o,w+o)]; V+=[(0,-o,h/2+o),(w,h/2-o,h+o)]
    if ch=="I": V+=[(w/2,-o,h+o)]; Hs+=[(0,w/2-6,w/2+6),(h,w/2-6,w/2+6)]
    if ch=="R": V+=[(0,-o,h+o),(w,-o,h/2+o)]; Hs+=[(0,-o,w+o),(h/2,-o,w+o)]; D=[(w*0.45,h/2,w+1,h+o)]
    if ch=="A": V+=[(0,-o,h+o),(w,-o,h+o)]; Hs+=[(0,-o,w+o),(h/2,-o,w+o)]
    if ch=="L": V+=[(0,-o,h+o)]; Hs+=[(h,-o,w+o)]
    if ch=="O": V+=[(0,-o,h+o),(w,-o,h+o)]; Hs+=[(0,-o,w+o),(h,-o,w+o)]
    if ch=="M": V+=[(0,-o,h+o),(w/2,-o,h*0.62),(w,-o,h+o)]; Hs+=[(0,-o,w+o)]
    return V,Hs,D
def word(text="SIRALOOM", gap=17, sw=1.9, ink="#2A2633", acc="#8E7CC3", accent_first=True, G=2.8, height=60):
    x=0; segs=[]; diag=[]
    for i,ch in enumerate(text):
        V,Hs,D=letter(ch); col=acc if (accent_first and i==0) else ink
        for a,b,c,d in D: diag.append((a+x,b,c+x,d,col))
        for vx,a,b in V: segs.append(("v",vx+x,a,b,col))
        for hy,a,b in Hs: segs.append(("h",hy,a+x,b+x,col))
        x+=(W if ch!="I" else W)+gap
    total=x-gap
    # crossings
    cuts={i:[] for i in range(len(segs))}
    vs=[(i,s) for i,s in enumerate(segs) if s[0]=="v"]; hs=[(i,s) for i,s in enumerate(segs) if s[0]=="h"]
    for vi,(_,vx,va,vb,_c) in vs:
        for hi,(_,hy,ha,hb,_c2) in hs:
            if ha<vx<hb and va<hy<vb:
                # over/under alternates like a plain weave
                if (round(vx/3)+round(hy/3))%2==0: cuts[hi].append(vx)   # vertical over: cut horizontal
                else: cuts[vi].append(hy)
    out=[]
    for i,s in enumerate(segs):
        c=sorted(cuts[i]); col=s[4]
        if s[0]=="v":
            _,vx,a,b,_=s; pts=[a]+[v for t in c for v in (t-G,t+G)]+[b]
            for k in range(0,len(pts),2):
                if pts[k+1]-pts[k]>1.4: out.append(f'<path d="M{vx:.2f} {pts[k]:.2f} V{pts[k+1]:.2f}" stroke="{col}" stroke-width="{sw}"/>')
        else:
            _,hy,a,b,_=s; pts=[a]+[v for t in c for v in (t-G,t+G)]+[b]
            for k in range(0,len(pts),2):
                if pts[k+1]-pts[k]>1.4: out.append(f'<path d="M{pts[k]:.2f} {hy:.2f} H{pts[k+1]:.2f}" stroke="{col}" stroke-width="{sw}"/>')
    for a,b,c,d,col in diag: out.append(f'<path d="M{a:.2f} {b:.2f} L{c:.2f} {d:.2f}" stroke="{col}" stroke-width="{sw}"/>')
    pad=6
    return f'<svg viewBox="{-O-pad} {-O-pad} {total+2*O+2*pad} {Hh+2*O+2*pad}" height="{height}" fill="none" stroke-linecap="round">{"".join(out)}</svg>'
