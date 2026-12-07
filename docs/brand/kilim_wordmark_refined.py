import math
GROUND="#E8DCF8"; EDGE="#B49BE6"; MOTIF="#4A2C73"; FILL="#CDB8F2"; LINE="#3B2160"
B=4.6  # band width (thin letters on a 40-unit cap height)
c=6    # chamfer
LET={
 "S":(56,[[(54,3),(3+c,3),(3,3+c),(3,20-c/2),(3+c,20),(53-c,20),(53,20+c/2),(53,37-c),(53-c,37),(2,37)]]),
 "I":(8,[[(4,3),(4,37)]]),
 "R":(54,[[(4,37),(4,3),(50-c,3),(50,3+c),(50,20-c),(50-c,20),(4,20)],[(30,20),(52,37)]]),
 "A":(60,[[(3,37),(30,3),(57,37)],[(14.5,24.5),(45.5,24.5)]]),
 "L":(48,[[(4,3),(4,37),(47,37)]]),
 "O":(60,[[(3+c,3),(57-c,3),(57,3+c),(57,37-c),(57-c,37),(3+c,37),(3,37-c),(3,3+c),(3+c,3)]]),
 "M":(64,[[(4,37),(4,3),(32,27),(60,3),(60,37)]]),
}
MOTIFS={"S":"zig","I":"dia","R":"zig","A":"dia","L":"zig","O1":"dia","O2":"zig","M":"dia"}
def motif_defs(uid,kind,theta,ox,oy):
    h=B/2; tr=f'translate({ox:.3f} {oy:.3f}) rotate({theta:.4f})'
    if kind=="zig":
        p=4.2; a=1.25
        return (f'<pattern id="{uid}" width="{p}" height="{B}" patternUnits="userSpaceOnUse" patternTransform="{tr} translate(0 {-h})">'
                f'<rect width="{p}" height="{B}" fill="{GROUND}"/>'
                f'<path d="M0 {0.55} H{p} M0 {B-0.55} H{p}" stroke="{EDGE}" stroke-width="0.32"/>'
                f'<polyline points="0,{h+a} {p/2},{h-a} {p},{h+a}" fill="none" stroke="{MOTIF}" stroke-width="0.5" stroke-linejoin="miter"/></pattern>')
    p=4.4; dh=1.55; dw=1.75
    return (f'<pattern id="{uid}" width="{p}" height="{B}" patternUnits="userSpaceOnUse" patternTransform="{tr} translate(0 {-h})">'
            f'<rect width="{p}" height="{B}" fill="{GROUND}"/>'
            f'<path d="M0 {0.55} H{p} M0 {B-0.55} H{p}" stroke="{EDGE}" stroke-width="0.32"/>'
            f'<polygon points="{p/2},{h-dh} {p/2+dw},{h} {p/2},{h+dh} {p/2-dw},{h}" fill="{FILL}" stroke="{MOTIF}" stroke-width="0.42"/>'
            f'<polygon points="{p/2},{h-0.55} {p/2+0.6},{h} {p/2},{h+0.55} {p/2-0.6},{h}" fill="{MOTIF}"/></pattern>')
def offset_pts(pts, closed):
    n=len(pts); L=[];R=[]
    def nrm(a,b):
        dx,dy=b[0]-a[0],b[1]-a[1]; l=math.hypot(dx,dy); return (-dy/l,dx/l)
    for i,p in enumerate(pts):
        if closed:
            a=pts[i-1]; b=pts[(i+1)%n]; n1=nrm(a,p); n2=nrm(p,b)
        else:
            if i==0: n1=n2=nrm(p,pts[1])
            elif i==n-1: n1=n2=nrm(pts[i-1],p)
            else: n1=nrm(pts[i-1],p); n2=nrm(p,pts[i+1])
        mx,my=n1[0]+n2[0],n1[1]+n2[1]; ml=math.hypot(mx,my) or 1; mx,my=mx/ml,my/ml
        cos=mx*n1[0]+my*n1[1]; k=(B/2)/max(cos,0.35)
        L.append((p[0]+mx*k,p[1]+my*k)); R.append((p[0]-mx*k,p[1]-my*k))
    return L,R
def word(height=120, uid="w", gap=13, line=LINE, dark=False):
    out=[]; defs=[]; x=0; oi=0
    for idx,ch in enumerate("SIRALOOM"):
        w,lines=LET[ch]
        key="O1" if (ch=="O" and oi==0) else ("O2" if ch=="O" else ch)
        if ch=="O": oi+=1
        kind=MOTIFS[key]
        for li,ln in enumerate(lines):
            pts=[(px+x,py) for px,py in ln]; closed=pts[0]==pts[-1]
            if closed: pts=pts[:-1]
            Lp,Rp=offset_pts(pts,closed)
            n=len(pts); segs=range(n if closed else n-1)
            # thin outer border: draw the outline polygon of the whole stroke
            ring=Lp+Rp[::-1] if not closed else None
            for s in segs:
                a,b=pts[s],pts[(s+1)%n]; th=math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))
                pid=f"{uid}{idx}{li}{s}"; defs.append(motif_defs(pid,kind,th,a[0],a[1]))
                quad=[Lp[s],Lp[(s+1)%n],Rp[(s+1)%n],Rp[s]]
                out.append(f'<polygon points="{" ".join(f"{u:.3f},{v:.3f}" for u,v in quad)}" fill="url(#{pid})" stroke="{GROUND}" stroke-width="0.12"/>')
            if closed:
                out.append(f'<polygon points="{" ".join(f"{u:.3f},{v:.3f}" for u,v in Lp)}" fill="none" stroke="{line}" stroke-width="0.5" stroke-linejoin="miter"/>')
                out.append(f'<polygon points="{" ".join(f"{u:.3f},{v:.3f}" for u,v in Rp)}" fill="none" stroke="{line}" stroke-width="0.5" stroke-linejoin="miter"/>')
            else:
                out.append(f'<polygon points="{" ".join(f"{u:.3f},{v:.3f}" for u,v in ring)}" fill="none" stroke="{line}" stroke-width="0.5" stroke-linejoin="miter"/>')
        x+=w+gap
    W=x-gap; pad=4
    return f'<svg viewBox="{-pad} {-pad} {W+2*pad} {40+2*pad}" height="{height}"><defs>{"".join(defs)}</defs>{"".join(out)}</svg>'
