const P={ivory:[248,245,250], ivory2:[236,230,242], lil:[160,128,222], lil2:[184,156,234], plum:[78,45,120], plum2:[116,82,164], sage:[169,190,110], ink:[42,31,58]};
const mix=(a,b,t)=>a.map((v,i)=>Math.round(v+(b[i]-v)*t));
const rgb=c=>`rgb(${c[0]},${c[1]},${c[2]})`;
function textMask(W,H,text,font,blur){
  const c=document.createElement("canvas"); c.width=W; c.height=H; const g=c.getContext("2d");
  g.fillStyle="#000"; g.fillRect(0,0,W,H); g.filter=`blur(${blur}px)`; g.fillStyle="#fff"; g.font=font;
  g.textAlign="center"; g.textBaseline="middle"; g.fillText(text,W/2,H/2+H*0.04);
  return g.getImageData(0,0,W,H).data;
}
// Woven field: weft strips (horizontal) over thin warp threads; the name is dyed into the weave.
function weaveName(canvas,{W=1400,H=360,text="SIRALOOM",fontPx=200,wdth=125,wght=640,warp=13,strip=9,gap=2.2,dark=false,seed=7,fray=true}={}){
  const dpr=2; canvas.width=W*dpr; canvas.height=H*dpr; canvas.style.width=W+"px"; canvas.style.height=H+"px";
  const g=canvas.getContext("2d"); g.scale(dpr,dpr);
  const font=`${wght} ${fontPx}px "Archivo"`; 
  const mask=textMask(W,H,text,`font-stretch:${wdth}%; ${font}`,1.6);
  // canvas font-stretch via property
  const m2=(()=>{const c=document.createElement("canvas");c.width=W;c.height=H;const x=c.getContext("2d");x.fillStyle="#000";x.fillRect(0,0,W,H);x.filter="blur(1.0px)";x.fillStyle="#fff";x.font=`expanded ${font}`;x.textAlign="center";x.textBaseline="middle";x.fillText(text,W/2,H/2+H*0.03);return x.getImageData(0,0,W,H).data;})();
  const M=(x,y)=>{x=Math.max(0,Math.min(W-1,Math.round(x)));y=Math.max(0,Math.min(H-1,Math.round(y)));return m2[(y*W+x)*4]/255;};
  let r=seed; const rnd=()=>{r=(r*16807)%2147483647;return r/2147483647;};
  const bg=dark?[30,22,42]:[251,250,253]; g.fillStyle=rgb(bg); g.fillRect(0,0,W,H);
  const ivory=dark?[58,46,76]:P.ivory, ivory2=dark?[48,38,64]:P.ivory2;
  const rows=Math.floor(H/(strip+gap)); const top=(H-rows*(strip+gap))/2;
  for(let j=0;j<rows;j++){
    const y=top+j*(strip+gap); const x0=fray? 6+rnd()*26 : 0; const x1=fray? W-6-rnd()*26 : W;
    // strip segments between warp crossings
    for(let x=x0;x<x1;){
      const k=Math.floor(x/warp); const over=(k+j)%2===0; const segEnd=Math.min(x1,(k+1)*warp);
      const cx=(x+segEnd)/2, cy=y+strip/2; const a=Math.min(1,M(cx,cy)*1.15);
      const tx=cx/W;
      const dye=mix(mix(P.lil2,P.lil,Math.min(1,tx*1.6)),mix(P.plum2,P.plum,tx),Math.min(1,Math.max(0,(tx-0.15)*1.25)));
      const textured=((k+j)%4===0)?mix(dye,[255,255,255],0.12):dye;
      const base=(j%3===0)?ivory2:ivory; const col=mix(base,textured,a);
      // shading: lighter top edge, darker bottom (thread roundness)
      const grd=g.createLinearGradient(0,y,0,y+strip); grd.addColorStop(0,rgb(mix(col,[255,255,255],0.18))); grd.addColorStop(.55,rgb(col)); grd.addColorStop(1,rgb(mix(col,[0,0,0],0.12)));
      g.fillStyle=grd;
      if(over){ g.beginPath(); g.roundRect(x+0.4,y,segEnd-x-0.8,strip,1.8); g.fill(); }
      else { g.fillRect(x+0.4,y+0.6,segEnd-x-0.8,strip-1.2);
             // warp threads passing over: two fine lines
             const wx=k*warp+warp/2; g.fillStyle=rgb(dark?[90,76,112]:[214,206,224]); g.fillRect(wx-2.1,y-gap/2,1.3,strip+gap); g.fillRect(wx+0.8,y-gap/2,1.3,strip+gap);}
      x=segEnd;
    }
  }
}
function wideWord(el,{size=40,color="#2A1F3A",wght=560,ls=".18em"}={}){ el.innerHTML=`<span style="font-family:Archivo;font-stretch:125%;font-weight:${wght};font-size:${size}px;letter-spacing:${ls};color:${color}">SIRALOOM</span>`; }
// Brand patterns
function kilim(canvas,{W=600,H=220}={}){
  const d=2;canvas.width=W*d;canvas.height=H*d;canvas.style.width=W+"px";canvas.style.height=H+"px";const g=canvas.getContext("2d");g.scale(d,d);
  const px=6; const cols=Math.ceil(W/px), rows=Math.ceil(H/px);
  const C=[P.ivory,P.lil2,P.lil,P.plum2,P.plum,P.sage];
  for(let j=0;j<rows;j++)for(let i=0;i<cols;i++){
    const u=i%24-12, v=j%24-12, dd=Math.abs(u)+Math.abs(v);       // diamond lattice
    let c=P.ivory; if(dd<3)c=P.plum; else if(dd<5)c=P.ivory; else if(dd<7)c=P.lil; else if(dd===9||dd===10)c=P.plum2;
    if((j%24===0||j%24===23)) c=P.sage;
    g.fillStyle=rgb(c); g.fillRect(i*px,j*px,px-0.6,px-0.8);
  }
}
function ikat(canvas,{W=600,H=220}={}){
  const d=2;canvas.width=W*d;canvas.height=H*d;canvas.style.width=W+"px";canvas.style.height=H+"px";const g=canvas.getContext("2d");g.scale(d,d);
  g.fillStyle=rgb(P.plum);g.fillRect(0,0,W,H);
  for(let y=0;y<H;y+=3){ for(let x=0;x<W;x+=3){ const bx=Math.floor(x/30), by=Math.floor(y/30); const check=(bx+by)%2===0;
    const fade=Math.max(0,Math.min(1,(x-W*0.25)/(W*0.5)));
    let c= check? mix(P.lil2,P.lil,fade): mix(P.plum2,P.plum,fade);
    if(((x/3+y/3)%2)===0) c=mix(c,[255,255,255],0.10);
    g.fillStyle=rgb(c); g.fillRect(x,y,2.6,2.4);} }
}
