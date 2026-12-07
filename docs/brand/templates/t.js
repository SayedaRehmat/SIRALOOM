const hex=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)); const mix=(a,b,t)=>a.map((v,i)=>Math.round(v+(b[i]-v)*t)); const rgb=c=>`rgb(${c})`;
function weave(canvas,{W,H,bands,wght=420,s=2.5,gap=0.7,warp=5,period=120,amp=44,unit=5,ls=0.08}){
  const d=2; canvas.width=W*d; canvas.height=H*d; canvas.style.width=W+"px"; canvas.style.height=H+"px"; const g=canvas.getContext("2d"); g.scale(d,d);
  const B=bands.map(([c,h])=>[hex(c),h]); const cyc=B.reduce((a,b)=>a+b[1],0)*unit;
  const col=v=>{let r=((v%cyc)+cyc)%cyc; for(const [c,h] of B){ if(r<h*unit) return c; r-=h*unit;} return B[0][0];};
  const rows=Math.ceil(H/(s+gap));
  for(let j=0;j<rows;j++){ const y=j*(s+gap);
    for(let k=0;k*warp<W;k++){ const x=k*warp; const over=(k+j)%2===0; const tz=Math.abs((((x+warp/2)/period)%1)-0.5)*2; const c=col(y+s/2+amp*tz);
      if(over){ const gr=g.createLinearGradient(0,y,0,y+s); gr.addColorStop(0,rgb(mix(c,[255,255,255],.25))); gr.addColorStop(.55,rgb(c)); gr.addColorStop(1,rgb(mix(c,[0,0,0],.18))); g.fillStyle=gr; g.beginPath(); g.roundRect(x+0.4,y,warp*2-0.8,s,s*0.45); g.fill(); }
      else { g.fillStyle=rgb(mix(c,[0,0,0],.14)); g.beginPath(); g.roundRect(x+warp*0.32,y-gap*0.5,warp*0.36,s+gap,1); g.fill(); } } }
  g.globalCompositeOperation="destination-in"; g.fillStyle="#000"; g.textAlign="center"; let fp=200;
  g.font=`expanded ${wght} ${fp}px Archivo`; g.letterSpacing=(fp*ls)+"px"; fp=fp*(W*0.96)/g.measureText("SIRALOOM").width; g.font=`expanded ${wght} ${fp}px Archivo`; g.letterSpacing=(fp*ls)+"px";
  const m=g.measureText("SIRALOOM"); g.fillText("SIRALOOM",W/2+(fp*ls)/2,(H+m.actualBoundingBoxAscent)/2); g.globalCompositeOperation="source-over";
}
