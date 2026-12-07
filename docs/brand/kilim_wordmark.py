# SIRALOOM in kilim style: angular letters (kilim weaving has no curves), each stroke a narrow
# woven band carrying a real kilim motif — zigzags, diamonds, triangles, crosses — in lilac and plum.
IV="#F7F2FB"; L1="#DCCDF5"; L2="#B79BE6"; L3="#8E6CCF"; P1="#5E3C93"; P2="#3F2468"
LET={  # polylines on a wide, short grid (h=40)
 "S":(60,[[(56,3),(14,3),(4,11),(4,15),(14,20),(46,20),(56,25),(56,29),(46,37),(4,37)]]),
 "I":(10,[[(5,3),(5,37)]]),
 "R":(58,[[(4,37),(4,3),(46,3),(54,9),(54,14),(46,20),(4,20)],[(30,20),(56,37)]]),
 "A":(62,[[(3,37),(31,3),(59,37)],[(16,25),(46,25)]]),
 "L":(52,[[(4,3),(4,37),(50,37)]]),
 "O":(62,[[(16,3),(46,3),(59,13),(59,27),(46,37),(16,37),(3,27),(3,13),(16,3)]]),
 "M":(64,[[(4,37),(4,3),(32,25),(60,3),(60,37)]]),
}
def pats(k=1.0):
    s=lambda v: f"{v*k:.3f}"
    return f'''
<pattern id="zig" width="{s(8)}" height="{s(5)}" patternUnits="userSpaceOnUse"><rect width="{s(8)}" height="{s(5)}" fill="{L1}"/>
 <polyline points="0,{s(3.6)} {s(4)},{s(1)} {s(8)},{s(3.6)}" fill="none" stroke="{P1}" stroke-width="{s(1.1)}"/>
 <polyline points="0,{s(5)} {s(4)},{s(2.4)} {s(8)},{s(5)}" fill="none" stroke="{L3}" stroke-width="{s(0.6)}"/></pattern>
<pattern id="dia" width="{s(7)}" height="{s(9)}" patternUnits="userSpaceOnUse"><rect width="{s(7)}" height="{s(9)}" fill="{IV}"/>
 <polygon points="{s(3.5)},{s(0.8)} {s(6.4)},{s(4.5)} {s(3.5)},{s(8.2)} {s(0.6)},{s(4.5)}" fill="{L2}" stroke="{P2}" stroke-width="{s(0.8)}"/>
 <polygon points="{s(3.5)},{s(3.2)} {s(4.6)},{s(4.5)} {s(3.5)},{s(5.8)} {s(2.4)},{s(4.5)}" fill="{P1}"/></pattern>
<pattern id="tri" width="{s(6)}" height="{s(6)}" patternUnits="userSpaceOnUse"><rect width="{s(6)}" height="{s(6)}" fill="{L1}"/>
 <polygon points="0,{s(6)} {s(3)},{s(1)} {s(6)},{s(6)}" fill="{P1}"/><polygon points="{s(1.6)},{s(6)} {s(3)},{s(3.6)} {s(4.4)},{s(6)}" fill="{L2}"/></pattern>
<pattern id="xx" width="{s(6)}" height="{s(6)}" patternUnits="userSpaceOnUse"><rect width="{s(6)}" height="{s(6)}" fill="{L2}"/>
 <path d="M{s(1)} {s(1)} L{s(5)} {s(5)} M{s(5)} {s(1)} L{s(1)} {s(5)}" stroke="{P2}" stroke-width="{s(0.9)}"/><circle cx="{s(3)}" cy="{s(3)}" r="{s(0.7)}" fill="{IV}"/></pattern>
<pattern id="wav" width="{s(10)}" height="{s(4)}" patternUnits="userSpaceOnUse"><rect width="{s(10)}" height="{s(4)}" fill="{IV}"/>
 <path d="M0 {s(2)} Q{s(2.5)} 0 {s(5)} {s(2)} T{s(10)} {s(2)}" fill="none" stroke="{P1}" stroke-width="{s(0.9)}"/>
 <path d="M0 {s(3.6)} Q{s(2.5)} {s(1.6)} {s(5)} {s(3.6)} T{s(10)} {s(3.6)}" fill="none" stroke="{L3}" stroke-width="{s(0.5)}"/></pattern>'''
ORDER={"S":"wav","I":"dia","R":"zig","A":"tri","L":"xx","O":"dia","M":"zig"}
def word(height=120, band=5.2, gap=9, outline=P2, fringe=True, dark=False, uid="k", order=None):
    order=order or {}
    x=0; g=[]
    for idx,ch in enumerate("SIRALOOM"):
        w,lines=LET[ch]; pat=(order.get(idx) or ORDER[ch])
        if ch=="O" and idx==6: pat="zig"
        for ln in lines:
            closed=ln[0]==ln[-1]; ln2=ln[:-1] if closed else ln; tag="polygon" if closed else "polyline"
            pts=" ".join(f"{px+x:.2f},{py:.2f}" for px,py in ln2)
            g.append(f'<{tag} points="{pts}" fill="none" stroke="{outline}" stroke-width="{band+1.1}" stroke-linejoin="miter" stroke-miterlimit="1.6" stroke-linecap="square"/>')
            g.append(f'<{tag} points="{pts}" fill="none" stroke="url(#{uid}{pat})" stroke-width="{band}" stroke-linejoin="miter" stroke-miterlimit="1.6" stroke-linecap="square"/>')
        if fringe:   # tassels under stems that reach the baseline, as on a kilim
            for ln in lines:
                for (px,py) in ln:
                    if py>=37 and ch in "IRLMA":
                        for t in range(-2,3): g.append(f'<path d="M{px+x+t*1.0:.2f} {37+band/2+0.8} v2.6" stroke="{L3}" stroke-width="0.45" stroke-linecap="round"/>')
        x+=w+gap
    W=x-gap; pad=6
    defs=pats().replace('id="',f'id="{uid}')
    return f'<svg viewBox="{-pad} {-pad} {W+2*pad} {40+2*pad+4}" height="{height}" fill="none"><defs>{defs}</defs>{"".join(g)}</svg>'
