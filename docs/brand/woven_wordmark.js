// Draw SIRALOOM as bands of parallel threads. The S opens as loose threads that gather.
const LET = {
 S:[26,"M23.5 7 C20 2 5 1 4 10 C3 19 23 18 23 29 C23 38 7 40 2.5 33"],
 I:[6,"M3 0 V40"],
 R:[24,"M3 40 V0 M3 0 H13 C25 0 25 21 13 21 H3 M13 21 L22 40"],
 A:[28,"M2 40 L14 0 M14 0 L26 40 M7 26 H21"],
 L:[20,"M3 0 V40 M3 40 H19"],
 O:[40,"M20 0 A20 20 0 1 1 19.99 0"],
 M:[34,"M3 40 V0 M3 0 L17 26 M17 26 L31 0 M31 0 V40"],
};
function sample(d, step=0.35){
  const p=document.createElementNS("http://www.w3.org/2000/svg","path"); p.setAttribute("d",d);
  document.getElementById("scratch").appendChild(p);
  // split subpaths
  const subs=d.match(/M[^M]+/g); const out=[];
  for(const s of subs){ p.setAttribute("d",s); const L=p.getTotalLength(); const pts=[];
    for(let l=0;l<=L;l+=step){const q=p.getPointAtLength(l); pts.push([q.x,q.y]);}
    const q=p.getPointAtLength(L); pts.push([q.x,q.y]); out.push(pts);}
  p.remove(); return out;
}
function offset(pts,k,spacingAt){
  const res=[]; const n=pts.length;
  for(let i=0;i<n;i++){
    const a=pts[Math.max(i-1,0)], b=pts[Math.min(i+1,n-1)];
    let tx=b[0]-a[0], ty=b[1]-a[1]; const L=Math.hypot(tx,ty)||1; tx/=L; ty/=L;
    const sp=spacingAt(i/(n-1));
    res.push([pts[i][0]-ty*k*sp, pts[i][1]+tx*k*sp]);
  }
  return res;
}
function word({n=3, spacing=1.35, w=0.62, gap=8, fray=true, c1="#B9A9E3", c2="#2A2633", id="g", height=80, frayAmt=3.6, sThreads=null}={}){
  let x=0; const paths=[];
  const letters="SIRALOOM".split("");
  letters.forEach((ch,li)=>{
    const [wd,d]=LET[ch]; const nn=(li===0 && sThreads)?sThreads:n;
    for(const sub of sample(d)){
      const shifted=sub.map(([px,py])=>[px+x,py]);
      for(let t=0;t<nn;t++){
        const k=t-(nn-1)/2;
        const spAt = (li===0 && fray) ? (u=>spacing+frayAmt*Math.pow(Math.max(0,(0.22-u)/0.22),2.2)) : (u=>spacing);
        let pts=offset(shifted,k,spAt);
        if(li===0 && fray){ const start=Math.floor(pts.length*0.06*(t/(nn-1||1))); pts=pts.slice(start); }
        paths.push("M"+pts.map(p=>p[0].toFixed(2)+" "+p[1].toFixed(2)).join(" L"));
      }
    }
    x+=wd+gap;
  });
  const W=x-gap, pad=8;
  return `<svg viewBox="${-pad} ${-pad} ${W+2*pad} ${40+2*pad}" height="${height}" fill="none" stroke-linecap="round" stroke-linejoin="round">
  <defs><linearGradient id="${id}" x1="0" y1="0" x2="${W}" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="${c1}"/><stop offset=".28" stop-color="${c2}"/></linearGradient></defs>
  ${paths.map(d=>`<path d="${d}" stroke="url(#${id})" stroke-width="${w}"/>`).join("")}</svg>`;
}
function icon({id,c1,c2,size,n=5,w=0.9}){
  const [wd,d]=LET.S; const out=[];
  for(const sub of sample(d,0.3)) for(let t=0;t<n;t++){const k=t-(n-1)/2;
    let pts=offset(sub,k,u=>1.5+3.6*Math.pow(Math.max(0,(0.22-u)/0.22),2.2)); pts=pts.slice(Math.floor(pts.length*0.06*t/(n-1)));
    out.push("M"+pts.map(p=>p[0].toFixed(2)+" "+p[1].toFixed(2)).join(" L"));}
  return `<svg viewBox="-6 -6 38 52" height="${size}" fill="none" stroke-linecap="round"><defs><linearGradient id="${id}" x1="26" y1="0" x2="0" y2="40" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="${c1}"/><stop offset=".6" stop-color="${c2}"/></linearGradient></defs>${out.map(d=>`<path d="${d}" stroke="url(#${id})" stroke-width="${w}"/>`).join("")}</svg>`;
}
