import json
T=[
 ("1 · Color View","Lavender grey, plum, mauve and dusty rose",{"bg":"#F4F1F2","surface":"#FFFFFF","ink":"#3D2C37","primary":"#6E5263","second":"#A7A3B5","muted":"#7E7078"},
  [("Lavender grey","#A7A3B5"),("Plum","#6E5263"),("Mauve","#9D8389"),("Stone","#DCD6D5"),("Dusty rose","#B9868F")],
  [["#6E5263",4],["#B9868F",2],["#A7A3B5",3],["#DCD6D5",2],["#9D8389",3]]),
 ("2 · Clay and Travertine","Rose clay, blush, travertine and walnut",{"bg":"#F5F0EA","surface":"#FFFFFF","ink":"#3E2A20","primary":"#A9706B","second":"#6E4B36","muted":"#80695E"},
  [("Rose clay","#A9706B"),("Blush","#E6C3B7"),("Travertine","#ECE6DC"),("Taupe","#B9A89C"),("Walnut","#6E4B36")],
  [["#A9706B",4],["#6E4B36",1],["#E6C3B7",3],["#ECE6DC",2],["#B9A89C",3]]),
 ("3 · Winter Berry","Aubergine, mauve grey, mist blue and mocha",{"bg":"#F2F2F3","surface":"#FFFFFF","ink":"#231F27","primary":"#5E4E64","second":"#9C7A62","muted":"#6F6870"},
  [("Night","#231F27"),("Aubergine","#5E4E64"),("Mauve grey","#B5ABB4"),("Mist blue","#C3CBD0"),("Mocha","#9C7A62")],
  [["#5E4E64",4],["#231F27",1],["#B5ABB4",3],["#C3CBD0",3],["#9C7A62",1]]),
 ("4 · Crafted Tints","Mauve, sand, soft grey and cocoa",{"bg":"#F4F1EF","surface":"#FFFFFF","ink":"#3F3029","primary":"#7D6150","second":"#C2A6AE","muted":"#7E726C"},
  [("Chalk","#E6E1DF"),("Mauve","#C2A6AE"),("Sand","#D6BBA4"),("Soft grey","#BCB6B2"),("Cocoa","#7D6150")],
  [["#7D6150",3],["#C2A6AE",3],["#D6BBA4",3],["#BCB6B2",2],["#E6E1DF",2]]),
 ("5 · Peach, Aubergine, Olive","Muted peach 70% · deep aubergine 20% · dusty olive 10%",{"bg":"#F3E9E3","surface":"#FBF6F3","ink":"#2E2633","primary":"#4F4254","second":"#7C8463","muted":"#6E6470"},
  [("Muted peach","#D7C3B8"),("Deep aubergine","#4F4254"),("Dusty olive","#7C8463")],
  [["#4F4254",4],["#D7C3B8",4],["#7C8463",2],["#E8DCD4",2]]),
 ("6 · Warm Gift","Peach, taupe, mauve, sand and grey",{"bg":"#F6F1EA","surface":"#FFFFFF","ink":"#3A2E2C","primary":"#8C6670","second":"#9C8C7E","muted":"#7A6E68"},
  [("Peach","#E5BFA6"),("Taupe","#9C8C7E"),("Mauve","#8C6670"),("Sand","#CDBBA4"),("Grey","#A6A4A6")],
  [["#8C6670",4],["#E5BFA6",3],["#9C8C7E",2],["#CDBBA4",3],["#A6A4A6",2]]),
]
for n,(title,sub,th,sw,bands) in enumerate(T,1):
    sws="".join(f'<div style="flex:1;background:{c};padding:12px;font:500 12px Inter;display:flex;align-items:flex-end;color:{"#fff" if sum(int(c[i:i+2],16) for i in (1,3,5))<380 else th["ink"]}">{nm}<br>{c}</div>' for nm,c in sw)
    html=f'''<html><head><style>@font-face{{font-family:Archivo;src:url(archivo.woff2);font-stretch:62% 125%;font-weight:100 900}}@font-face{{font-family:Inter;src:url(inter-latin-wght-normal.woff2);font-weight:100 900}}
body{{margin:0;background:{th["bg"]};width:1400px;font-family:Inter;color:{th["ink"]}}}</style></head><body>
<div style="padding:44px 90px 0;display:flex;justify-content:space-between;align-items:flex-end"><div><div style="font:600 11px Inter;letter-spacing:.16em;color:{th["primary"]}">TEMPLATE {title.upper()}</div><div style="font:400 15px Inter;color:{th["muted"]};margin-top:8px">{sub}</div></div></div>
<div style="margin:26px 90px 0;background:{th["surface"]};border-radius:18px;overflow:hidden;box-shadow:0 20px 50px -30px rgba(0,0,0,.25)">
 <div style="height:70px;display:flex;align-items:center;justify-content:space-between;padding:0 40px;border-bottom:1px solid {th["bg"]}">
  <span style="font-family:Archivo;font-stretch:125%;font-weight:400;font-size:18px;letter-spacing:.24em;color:{th["primary"]}">SIRALOOM</span>
  <div style="display:flex;gap:34px;font:400 14px Inter;color:{th["muted"]}"><span>Platform</span><span>Germline</span><span>Laboratories</span><span>Company</span></div>
  <div style="display:flex;gap:10px"><span style="border:1px solid {th["second"]};padding:9px 16px;border-radius:8px;font:500 13px Inter">Sign in</span><span style="background:{th["primary"]};color:#fff;padding:9px 16px;border-radius:8px;font:500 13px Inter">Request a demo</span></div></div>
 <div style="padding:64px 40px 20px;display:flex;justify-content:center"><canvas id="c"></canvas></div>
 <div style="padding:10px 40px 56px;text-align:center"><div style="font:400 30px/1.25 Inter;letter-spacing:-.01em;max-width:760px;margin:0 auto">Every thread of genomic work, woven into one record.</div>
  <div style="display:flex;gap:12px;justify-content:center;margin-top:26px"><span style="background:{th["primary"]};color:#fff;padding:12px 20px;border-radius:8px;font:500 14px Inter">Request a demo</span><span style="border:1px solid {th["second"]};padding:12px 20px;border-radius:8px;font:500 14px Inter">Explore the platform</span></div></div></div>
<div style="display:flex;margin:26px 90px 44px;border-radius:12px;overflow:hidden;height:96px">{sws}</div>
<script src="t.js"></script><script>document.fonts.load('expanded 420 200px Archivo').then(()=>{{weave(document.getElementById("c"),{{W:1080,H:170,bands:{json.dumps(bands)}}});document.title="ready";}});</script></body></html>'''
    open(f"t{n}.html","w").write(html)
