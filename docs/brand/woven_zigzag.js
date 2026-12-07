const P={wine:[91,30,45],wine2:[128,52,70],blue:[150,170,201],blue2:[196,208,227],stone:[226,219,211],brass:[184,149,90],marble:[247,244,241]};
const mix=(a,b,t)=>a.map((v,i)=>Math.round(v+(b[i]-v)*t)); const rgb=c=>`rgb(${c})`;
const BANDS=[[P.wine,4],[P.brass,1],[P.blue,3],[P.stone,3],[P.blue2,2]];  // colour, height in units
const UNIT=7; const CYCLE=BANDS.reduce((a,b)=>a+b[1],0)*UNIT;
function bandColour(v){ let r=((v%CYCLE)+CYCLE)%CYCLE; for(const [c,h] of BANDS){ if(r<h*UNIT) return c; r-=h*UNIT;} return BANDS[0][0]; }
function zig(x,y,period,amp,band){ const t=Math.abs(((x/period)%1+1)%1-0.5)*2; return Math.floor((y+amp*t)/band); }
function draw(canvas,{W=1300,H=230,wght=600,s=3.6,gap=0.9,warp=7,period=150,amp=60,band=13,bg=null,ls=0.06}={}){
  const d=2; canvas.width=W*d; canvas.height=H*d; canvas.style.width=W+"px"; canvas.style.height=H+"px";
  const g=canvas.getContext("2d"); g.scale(d,d);
  const rows=Math.ceil(H/(s+gap));
  for(let j=0;j<rows;j++){ const y=j*(s+gap);
    for(let k=0;k*warp<W;k++){ const x=k*warp; const over=(k+j)%2===0;
      const tz=Math.abs(((((x+warp/2)/period)%1)+1)%1-0.5)*2; const c=bandColour(y+s/2+amp*tz);
      if(over){ const gr=g.createLinearGradient(0,y,0,y+s); gr.addColorStop(0,rgb(mix(c,[255,255,255],.22))); gr.addColorStop(.55,rgb(c)); gr.addColorStop(1,rgb(mix(c,[0,0,0],.18)));
        g.fillStyle=gr; g.beginPath(); g.roundRect(x+0.5,y,warp*2-1,s,s*0.45); g.fill(); }
      else { // warp thread crossing over the weft: a fine vertical thread in the same colour family, darker
        const gr=g.createLinearGradient(x,0,x+warp,0); const w2=mix(c,[0,0,0],.08); gr.addColorStop(0,rgb(mix(w2,[0,0,0],.15))); gr.addColorStop(.5,rgb(mix(w2,[255,255,255],.12))); gr.addColorStop(1,rgb(mix(w2,[0,0,0],.15)));
        g.fillStyle=gr; g.beginPath(); g.roundRect(x+warp*0.3,y-gap*0.6,warp*0.4,s+gap*1.2,1.5); g.fill(); }
    }
  }
  g.globalCompositeOperation="destination-in"; g.fillStyle="#000"; g.textAlign="center"; g.textBaseline="alphabetic";
  let fp=200; g.font=`expanded ${wght} ${fp}px Archivo`; g.letterSpacing=(fp*ls)+"px";
  fp=fp*(W*0.97)/g.measureText("SIRALOOM").width; g.font=`expanded ${wght} ${fp}px Archivo`; g.letterSpacing=(fp*ls)+"px";
  const m=g.measureText("SIRALOOM"); g.fillText("SIRALOOM",W/2+(fp*ls)/2,(H+m.actualBoundingBoxAscent)/2);
  g.globalCompositeOperation="source-over";
}
