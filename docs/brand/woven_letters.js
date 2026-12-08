const C={iv:[246,242,250],iv2:[233,226,242],l1:[214,198,245],l2:[178,150,232],l3:[141,108,206],p1:[104,70,158],p2:[70,40,112],p3:[44,24,72],sg:[163,186,104]};
const mix=(a,b,t)=>a.map((v,i)=>Math.round(v+(b[i]-v)*t)); const rgb=c=>`rgb(${c})`;
// motif(i,j,W,H) -> colour for woven cell (i,j)
const motifs={
 kilim:(i,j,cols,rows)=>{ const h=Math.max(5,Math.round(rows/5)); const band=Math.floor(j/h); const v=j%h;
   if(v===0) return C.sg;
   if(band%2===0){ const z=Math.abs(((i+v*2)%10)-5); return z<1.5?C.p3:(z<3?C.p1:C.l1);}
   const u=(i%10)-5, w=(v-h/2)*1.7; const d=Math.abs(u)+Math.abs(w); return d<1.5?C.p3:d<3?C.l2:d<4.5?C.p2:C.l1; },
 ikat:(i,j,cols,rows)=>{ const bx=Math.floor(i/7), by=Math.floor(j/6); const jit=Math.round(Math.sin(j*1.7+bx)*1.2); const bx2=Math.floor((i+jit)/7);
   const check=(bx2+by)%2===0; const t=i/cols; const a=check? mix(C.l1,C.l3,t*0.9):mix(C.p1,C.p3,t); return a; },
 bloom:(i,j,cols,rows)=>{ const cx=cols*0.55, cy=rows*0.5; const d=Math.hypot((i-cx)/(cols*0.55),(j-cy)/(rows*0.85));
   const t=Math.max(0.35,Math.min(1,1.25-d*1.0)); const warm=(i+j)%2? C.l2:C.l3; const deep=i/cols>0.5? C.p2:C.p1;
   return mix(C.iv, mix(warm,deep,Math.min(1,t*1.1)), Math.min(1,t*1.6)); },
};
function draw(canvas,{W=1300,H=260,motif="kilim",fontPx=230,wght=900,cell=6,ls=0.02}){
  const d=2; canvas.width=W*d; canvas.height=H*d; canvas.style.width=W+"px"; canvas.style.height=H+"px";
  const g=canvas.getContext("2d"); g.scale(d,d);
  const cols=Math.ceil(W/cell), rows=Math.ceil(H/cell); const f=motifs[motif];
  for(let j=0;j<rows;j++) for(let i=0;i<cols;i++){
    const c=f(i,j,cols,rows); const x=i*cell, y=j*cell;
    // woven stitch: slightly rounded, shaded; alternate rows offset like weft
    const grd=g.createLinearGradient(0,y,0,y+cell); grd.addColorStop(0,rgb(mix(c,[255,255,255],0.18))); grd.addColorStop(.6,rgb(c)); grd.addColorStop(1,rgb(mix(c,[0,0,0],0.16)));
    g.fillStyle=grd; g.beginPath(); g.roundRect(x+0.35+((j%2)?cell*0.5:0)-cell*0.25,y+0.45,cell-0.7,cell-0.9,cell*0.32); g.fill();
  }
  g.globalCompositeOperation="destination-in"; g.fillStyle="#000"; g.textAlign="center"; g.textBaseline="alphabetic";
  let fp=fontPx; g.font=`expanded ${wght} ${fp}px Archivo`; g.letterSpacing=(fp*ls)+"px";
  const mw=g.measureText("SIRALOOM").width; fp=fp*(W*0.96)/mw; g.font=`expanded ${wght} ${fp}px Archivo`; g.letterSpacing=(fp*ls)+"px";
  const m=g.measureText("SIRALOOM"); const capH=m.actualBoundingBoxAscent; g.fillText("SIRALOOM",W/2,(H+capH)/2); g.globalCompositeOperation="source-over";
}
