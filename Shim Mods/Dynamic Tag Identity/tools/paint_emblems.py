#!/usr/bin/env python3
"""Paint the emblems of the colonial flags: colonial_arms/textured_emblems/te_*.png.

EU5 has few of them, so they are drawn here as SVG and rendered with Inkscape, in the
style of EU5's te_coa_mexico. E holds each drawing and its size on the flag: the
textures have that size, because the renderer does not smooth a larger one. art() puts
EU5's own emblems in a drawing. wappen() takes arms from a local
collection of WappenWiki. te_pelican.png is not made here: it is cut from EU4's flag
of Louisiana.

Usage: python3 tools/paint_emblems.py   (needs Inkscape, the font EB Garamond
and the folder of WappenWiki SVGs as wappenwiki in paths.ini)
"""
import math,re,subprocess,sys,os,tempfile
from concurrent.futures import ThreadPoolExecutor
import modpaths
R,B,Y,G,W,K,BR="#8a151a","#1d417a","#dba62d","#2f6b2a","#eaeaea","#262626","#5a3518"
DG,LG,DY,LY,DR,LB,SK="#1f4a1e","#4c8a3a","#a8781a","#f0cd6a","#5f0d10","#4d7fb3","#8fb9d8"
O='stroke="#1c140c" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"'
def P(d,f,x=O): return f'<path d="{d}" fill="{f}" {x}/>'
def C(x,y,r,f,x2=O): return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" {x2}/>'
def L(d,c,w): return f'<path d="{d}" fill="none" stroke="#1c140c" stroke-width="{w+2.4}" stroke-linecap="round"/><path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>'
def T(s,t): return f'<g transform="{t}">{s}</g>'
def star(x,y,r,f,x2='',rot=0):
    p=[(x+(r if i%2==0 else r*.4)*math.sin(math.radians(36*i+rot)),y-(r if i%2==0 else r*.4)*math.cos(math.radians(36*i+rot))) for i in range(10)]
    return f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a,b in p)}" fill="{f}" {x2}/>'
def leaf(x,y,a,l,w,f,rib=DG):
    return T(P(f"M0 0 Q{l*.45} {-w} {l} 0 Q{l*.45} {w} 0 0Z",f,'stroke="#14300f" stroke-width="1.1"')+f'<path d="M1 0H{l*.85}" stroke="{rib}" stroke-width="1"/>',f"translate({x:.1f} {y:.1f}) rotate({a:.1f})")
def branch(cx,cy,r,a0,a1,n,l,w,f,berry=None,stem=BR,ry=None):
    """leaves along an arc; angles in degrees, 90 is down"""
    ry=ry or r; s="";pts=[]
    for i in range(41):
        a=math.radians(a0+(a1-a0)*i/40); pts.append((cx+r*math.cos(a),cy+ry*math.sin(a)))
    s+='<polyline points="'+" ".join(f"{x:.1f},{y:.1f}" for x,y in pts)+f'" fill="none" stroke="{stem}" stroke-width="2.6"/>'
    d=1 if a1>a0 else -1
    for i in range(n):
        t=(i+.6)/n; a=a0+(a1-a0)*t; ra=math.radians(a); x,y=cx+r*math.cos(ra),cy+ry*math.sin(ra); g=a+90*d
        s+=leaf(x,y,g-38,l,w,f)+leaf(x,y,g+38,l,w,f)
        if berry and i%2: s+=C(x,y,3.2,berry,'stroke="#1c140c" stroke-width=".9"')
    a=math.radians(a1); return s+leaf(cx+r*math.cos(a),cy+ry*math.sin(a),a1+90*d,l,w,f)
def ribbon(x,y,c,s=1):
    return T(P("M0 0C-14 -13 -26 -5 -17 3C-12 7 -4 4 0 0C14 -13 26 -5 17 3C12 7 4 4 0 0",c)+P("M-2 2L-15 19L-9 18L-6 23L2 4Z",c)+P("M2 2L15 19L9 18L6 23L-2 4Z",c)+C(0,1,4,c),f"translate({x} {y}) scale({s})")
def cap(x,y,s): return T(P("M-17 13C-20 -8 -12 -25 4 -25C18 -25 25 -15 22 -7C20 -1 13 -2 12 -7C10 0 14 6 16 13Q0 19 -17 13Z","#b01f26")+f'<path d="M12 -7Q10 -13 5 -14M-9 10Q-11 -4 -4 -14" fill="none" stroke="{DR}" stroke-width="1.8"/>'+P("M-18 10Q0 17 17 10V15Q0 22 -18 15Z",DR),f"translate({x} {y}) scale({s})")
def cannon(x,y,flip):
    c=P("M-52 -9L30 -15Q40 -14 42 -4Q40 6 30 6L-52 1Z","#6d6a5e")+P("M-56 -12h7v16h-7Z","#8b8878")+P("M-12 -13h6v18h-6Z","#8b8878")+C(46,-5,4.5,"#8b8878")+P("M-4 5L52 20L56 14L20 0Z",BR)
    c+=C(6,12,16,BR)+C(6,12,10.5,"#d9d3c4")+"".join(f'<path d="M6 12L{6+12*math.cos(a):.1f} {12+12*math.sin(a):.1f}" stroke="{BR}" stroke-width="3"/>' for a in(0,1.05,2.1,3.14,4.2,5.24))+C(6,12,3.5,BR)
    return T(c,f"translate({x} {y}) scale({-1 if flip else 1} 1)")
def pole(x,y,a,c1,c2,flip):
    return T(L("M0 60L0 -62",Y,2.6)+P("M-4 -62L0 -74L4 -62Z",W)+P("M1 -58C16 -66 26 -50 44 -58L40 -40C24 -33 16 -47 1 -40Z",c1)+P("M1 -40C16 -47 24 -33 40 -40L37 -21C24 -14 14 -28 1 -22Z",c2),f"translate({x} {y}) scale({-1 if flip else 1} 1) rotate({a})")

sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
def art(name,cols,x,y,s,flip=1):
    """One of EU5's emblems, in these colours"""
    import base64, io
    import numpy as np, coa_compose as c, coa_defs as d
    from PIL import Image
    if name.startswith("te_"): t=c.texture("textured_emblems",name)
    else:
        t=c.texture("colored_emblems",name)
        t=c.recolor(t,c.distances(t[...,:2],c.EMBLEM_SLOTS),[d.resolve_color(q,[]) for q in cols.split()],shaded=True)
    f=io.BytesIO(); Image.fromarray(c.to_bytes(t),"RGBA").resize((1152,768),Image.BICUBIC).save(f,"PNG")
    return f'<image href="data:image/png;base64,{base64.b64encode(f.getvalue()).decode()}" preserveAspectRatio="none" x="-192" y="-128" width="384" height="256" transform="translate({x} {y}) scale({s*flip} {s})"/>'
TONES={"#bc2e2e":R,"#0d6793":B,"#f2bc51":Y,"#efb73a":Y,"#f6f6f6":W,"#f2f2f2":W,"#3e933e":"#2f6b2a","#725942":"#5a4030"}
def wappen(name,part=None):
    """(image, width / height): arms by WappenWiki in EU5's colours. part: the box of an
    outlined charge in them (left, top, right, bottom), without what lies around it."""
    from PIL import Image, ImageDraw
    with open(f"{modpaths.require_dir('wappenwiki')}/{name}.svg",encoding="utf-8") as f:
        text=re.sub("#[0-9a-fA-F]{6}",lambda m:TONES.get(m[0].lower(),m[0]),f.read())
    with tempfile.TemporaryDirectory() as folder:
        with open(folder+"/a.svg","w",encoding="utf-8") as f: f.write(text)
        subprocess.run(["inkscape",folder+"/a.svg","-D","-h","3000" if part else "1100","-o",folder+"/a.png"],check=True,capture_output=True,
                       env={**os.environ,"SELF_CALL":"1","INKSCAPE_PROFILE_DIR":folder+"/p"})
        image=Image.open(folder+"/a.png").convert("RGBA")
    if part:
        w,h=image.size; image=image.crop((round(part[0]*w),round(part[1]*h),round(part[2]*w),round(part[3]*h)))
        w,h=image.size; walls=image.convert("L").point(lambda v:255 if v<45 else 0).convert("RGB"); mark=(0,255,0)
        for x,y in [(x,y) for x in range(0,w,3) for y in(0,h-1)]+[(x,y) for y in range(0,h,3) for x in(0,w-1)]:
            if walls.getpixel((x,y))==(0,0,0): ImageDraw.floodfill(walls,(x,y),mark)
        import numpy as np
        from scipy import ndimage
        parts,_=ndimage.label((np.asarray(walls)!=mark).any(axis=2)); sizes=np.bincount(parts.ravel()); sizes[0]=0
        image.putalpha(Image.fromarray(np.where(parts==sizes.argmax(),255,0).astype("uint8")))
        image=image.crop(image.getbbox())
    return image,image.size[0]/image.size[1]
def placed(found,x,y,h):
    """Its middle at x, its top at y"""
    import base64, io
    image,ratio=found; f=io.BytesIO(); image.save(f,"PNG"); w=h*ratio
    return f'<image href="data:image/png;base64,{base64.b64encode(f.getvalue()).decode()}" x="{x-w/2:.1f}" y="{y}" width="{w:.1f}" height="{h}"/>'
def shield_path(m): # the shape of WappenWiki's shields; m: distance from the edge
    l,r,t,b=118+m,266-m,68+m,246-1.25*m; h=b-t
    return f"M{l} {t}H{r}V{t+.34*h}C{r} {t+.66*h} {192+.27*(r-l)} {t+.88*h} 192 {b}C{192-.27*(r-l)} {t+.88*h} {l} {t+.66*h} {l} {t+.34*h}Z"
def rim(count,m=14):
    """Points at equal distances along the border, from the middle of the top"""
    l,r,t,b=118+m,266-m,68+m,246-1.25*m; h=b-t
    half=[(192+(r-192)*i/20,t) for i in range(21)]+[(r,t+.34*h*i/20) for i in range(1,21)]
    p=((r,t+.34*h),(r,t+.66*h),(192+.27*(r-l),t+.88*h),(192,b))
    half+=[tuple(sum(k*q[j] for k,q in zip(((1-u)**3,3*(1-u)**2*u,3*(1-u)*u*u,u**3),p)) for j in(0,1)) for u in(i/40 for i in range(1,41))]
    line=half+[(384-x,y) for x,y in half[-2::-1]]; steps=[math.dist(p,q) for p,q in zip(line,line[1:])]; total=sum(steps); out=[]
    for i in range(count):
        need=total*i/count; k=0
        while k<len(steps)-1 and need>steps[k]: need-=steps[k]; k+=1
        out.append(line[k])
    return out
def city(name,field,border,edge,charges,on_border,m=22):
    """The arms of a colonial city under the royal crown"""
    s=art("te_crown_royal.dds","",192,38,.36)
    s+=P(shield_path(0),"#1c140c")+P(shield_path(2),edge,"")+P(shield_path(6),border,O.replace("1.6","1.2"))+on_border
    if m: s+=P(shield_path(m),edge,O.replace("1.6","1.2"))+P(shield_path(m+3.5),field,"")
    E["te_arms_"+name]=f'<defs><clipPath id="f"><path d="{shield_path(m+3.5 if m else 6)}"/></clipPath></defs>{s}<g clip-path="url(#f)">{charges}</g>',.96
E={}
# --- Brazil, 1822
def ring(rx,ry,rot,w=4): return f'<g transform="rotate({rot})"><ellipse rx="{rx}" ry="{ry}" fill="none" stroke="#1c140c" stroke-width="{w+2}"/><ellipse rx="{rx}" ry="{ry}" fill="none" stroke="{Y}" stroke-width="{w}"/></g>'
sph=ring(27,27,0)+ring(10,27,20,2.6)+ring(27,9,20,2.6)+ring(27,3,-28,5)
crossc="M-5 -44H5L4 -7L44 -5V5L7 4L5 44H-5L-4 7L-44 5V-5L-7 -4Z"
br=branch(192,128,92,100,205,8,25,9,G,"#b3202a",ry=88)+branch(192,128,92,80,-25,7,30,12,LG,"#d98aa0",ry=88)
br+=P("M142 62H242V140C242 178 214 192 192 200C170 192 142 178 142 140Z",G,O.replace("1.6","2.4"))
br+=C(192,124,45,W)+C(192,124,42.5,B)+C(192,124,31,W)+C(192,124,28.5,G)
br+="".join(star(192+36.8*math.sin(math.radians(360*i/19)),124-36.8*math.cos(math.radians(360*i/19)),4.8,W) for i in range(19))
br+=T(P("M-5 -29H5L4 -5L29 -5V5L4 5L5 29H-5L-4 5L-29 5V-5L-4 -5Z","#b01f26",'stroke="#eaeaea" stroke-width="1.6"')+"","translate(192 124)")
br+=art("ce_armillary_sphere.dds","yellow yellow",192,124,.27)+ribbon(192,218,Y,1.0)+art("te_crown_royal.dds","",192,32,.36)
E["te_arms_brazil_empire"]=br,.8
# --- Brazil, 1889: the sky over Rio, with the Southern Cross in the middle
gl='<defs><clipPath id="g"><circle cx="192" cy="128" r="118"/></clipPath><path id="b" d="M70 119Q200 78 320 187"/></defs>'
gl+=C(192,128,120,"#1b3f7d",O.replace("1.6","3"))+'<g clip-path="url(#g)"><circle cx="160" cy="92" r="120" fill="#fff" opacity=".07"/>'
gl+='<path d="M60 108Q200 62 330 178" fill="none" stroke="#1c140c" stroke-width="35"/><path d="M60 108Q200 62 330 178" fill="none" stroke="#eaeaea" stroke-width="31"/>'
gl+=f'<text font-family="DejaVu Sans" font-weight="bold" font-size="17.5" fill="{G}"><textPath href="#b" startOffset="50%" text-anchor="middle">ORDEM E PROGRESSO</textPath></text>'
gl+="".join(star(x,y,r,W) for x,y,r in((232,58,10),(92,142,10),(110,160,7),(84,166,7),(118,182,9),(138,152,6),
    (192,140,8),(192,192,11),(174,162,9),(210,166,8),(201,178,5),(150,206,7),(192,226,7),(238,186,8),(252,200,7),(262,182,6),(246,216,7),(272,204,9),(228,206,6)))+"</g>"
E["te_globe_brazil"]=gl,.56
# --- Central America, 1823
ca='<defs><clipPath id="t"><path d="M192 34L302 222H82Z"/></clipPath></defs>'
ca+='<g clip-path="url(#t)"><rect width="384" height="256" fill="#a9cfe6"/>'
ca+="".join(f'<path d="M192 122L{192+200*math.sin(math.radians(a-3.5)):.0f} {122-200*math.cos(math.radians(a-3.5)):.0f}L{192+200*math.sin(math.radians(a+3.5)):.0f} {122-200*math.cos(math.radians(a+3.5)):.0f}Z" fill="{LY}"/>' for a in range(-90,91,18))
ca+="".join(f'<path d="M{192-r} 150A{r} {r} 0 0 1 {192+r} 150" fill="none" stroke="{c}" stroke-width="5"/>' for r,c in((56,"#b01f26"),(51,"#d97a1c"),(46,LY),(41,G),(36,B),(31,"#5a3a86")))
ca+=f'<rect y="158" width="384" height="70" fill="{LB}"/>'
for x,y,h in((132,190,34),(252,190,34),(160,194,46),(224,194,46),(192,198,56)):
    ca+=P(f"M{x-h*.75} {y}Q{x-h*.25} {y-h*.6} {x-5} {y-h}H{x+5}Q{x+h*.25} {y-h*.6} {x+h*.75} {y}Z",G)+f'<path d="M{x+5} {y-h}Q{x+h*.25} {y-h*.6} {x+h*.75} {y}H{x+h*.1}Z" fill="{DG}" opacity=".7"/>'
ca+=f'<rect y="188" width="384" height="40" fill="{LB}"/>'+"".join(f'<path d="M80 {y}q9 -7 18 0t18 0t18 0t18 0t18 0t18 0t18 0t18 0t18 0t18 0t18 0t18 0" fill="none" stroke="{W}" stroke-width="2.4"/>' for y in(198,209,220))
ca+='</g>'+cap(190,106,1.15)+f'<path d="M192 34L302 222H82Z" fill="none" stroke="#1c140c" stroke-width="12" stroke-linejoin="round"/><path d="M192 34L302 222H82Z" fill="none" stroke="{Y}" stroke-width="8.5" stroke-linejoin="round"/>'
E["te_arms_central_america"]=ca,.5
# --- Haiti, 1806
h="".join(pole(192+dx*k,176,a,c1,c2,k<0) for k in(1,-1) for dx,a,c1,c2 in((38,58,B,R),(28,34,B,R)))
h+=P("M70 226Q120 184 192 186Q264 184 314 226Q192 242 70 226Z",G)+P("M70 226Q192 242 314 226Q300 234 192 240Q84 234 70 226Z",DG)
h+=cannon(268,196,False)+cannon(116,196,True)
h+=art("ce_palm_tree_simple.dds","brown green",192,130,.72)+L("M192 72V28",BR,3)+cap(192,26,.95)
h+=P("M172 196H212V222H172Z",B)+P("M170 192H214V199H170Z",Y)+P("M170 219H214V226H170Z",Y)+f'<path d="M174 199L184 219L194 199L204 219L211 199" stroke="{W}" stroke-width="2" fill="none"/>'
for x,y in((86,224),(97,226),(91,216),(298,224),(287,226),(293,216)): h+=C(x,y,6,"#3d3d3d")
E["te_arms_haiti"]=h,.62
# --- Haiti, King Henry, 1811
k=art("te_crown_royal.dds","",192,38,.3)
k+=P("M132 66H252V146C252 192 220 214 192 224C164 214 132 192 132 146Z",B,O.replace("1.6","2.4"))+f'<path d="M137 71H247V146C247 188 217 208 192 218C167 208 137 188 137 146Z" fill="none" stroke="{Y}" stroke-width="3.4"/>'
k+=art("ce_greek_phoenix_rising_shield.dds","yellow orange white",192,136,.52)
E["te_arms_haiti_kingdom"]=k,.86
# --- Gran Colombia, 1821
def horn():
    s=P("M0 -4C-30 0 -62 16 -70 44C-74 62 -60 72 -50 64C-56 62 -58 54 -52 46C-42 32 -18 26 4 24Z",Y)
    s+="".join(f'<path d="M{x} {y}Q{x+4} {y+12} {x+8} {y2}" stroke="{DY}" stroke-width="2.4" fill="none"/>' for x,y,y2 in((-16,0,25),(-32,6,30),(-47,16,38),(-60,30,48)))
    for x,y,r,c in((10,-12,9,"#b01f26"),(24,-8,8,"#d9791c"),(16,4,10,"#7a2a6a"),(30,8,8,"#b01f26"),(10,18,9,LY),(24,22,8,G),(36,-2,7,LY),(37,19,6,"#7a2a6a")): s+=C(x,y,r,c)
    return leaf(20,-14,-60,26,8,G)+leaf(30,-4,-25,26,8,LG)+leaf(32,18,15,24,8,G)+leaf(18,26,60,24,8,LG)+s
co=T(horn(),"translate(122 88) scale(-1.5 1.5) rotate(-66)")+T(horn(),"translate(262 88) scale(1.5 1.5) rotate(-66)")
fas="".join(P(f"M{x} 34H{x+7}V222H{x}Z","#b9925a") for x in range(174,209,7))
fas=P("M208 52C232 40 240 60 236 88C228 78 218 78 208 82Z","#b9bdc2")+fas+"".join(P(f"M171 {y}H212V{y+7}H171Z",R) for y in(94,140,186))
bow=T(f'<path d="M-92 40Q0 -52 92 40" fill="none" stroke="#1c140c" stroke-width="8"/><path d="M-92 40Q0 -52 92 40" fill="none" stroke="{BR}" stroke-width="5"/><path d="M-92 40L92 40" stroke="{W}" stroke-width="1.8"/>',"translate(192 186)")
arr="".join(T(L("M0 62V-56",Y,3)+P("M-6 -54L0 -72L6 -54Z","#b9bdc2")+P("M-6 50L0 42L6 50V66L0 58L-6 66Z",W),f"translate(192 160) rotate({a})") for a in(-52,52))
E["te_arms_colombia"]=arr+bow+co+fas,.5
# --- California, 1846: grass
g=P("M20 150Q60 128 110 136T210 132T300 136T364 150Q340 172 192 172T20 150Z","#7a5a2c")+P("M20 148Q60 124 110 132T210 128T300 132T364 148Q300 158 192 156T20 148Z",G)
g+="".join(f'<path d="M{x} {140+abs(x-192)*.05:.0f}l-4 -13M{x} {140+abs(x-192)*.05:.0f}l1 -16M{x} {140+abs(x-192)*.05:.0f}l5 -12" stroke="{LG if x%4 else DG}" stroke-width="3"/>' for x in range(40,350,11))
E["te_grass"]=g,.8
# --- the cities of Spanish America
def around(points,name,cols,size): return "".join(art(name,cols,x,y,size) for x,y in points)
for city_name,title in(("mexico_city","Reyno De Mexico Tenuxtitlan"),("lima","Reyno Del Peru"),("mexico_empire","Mexico (1864-1867)")):
    E["te_arms_"+city_name]=(lambda title=title:art("te_crown_royal.dds","",192,38,.36)+placed(wappen(title),192,68,178)),.96 if city_name!="mexico_empire" else .7
E["te_arms_scotland"]=(lambda:placed(wappen("Scotland Paris"),192,8,240)),.62
for part,box in(("england",(.08,.004,.345,.375)),("scotland",(.665,.004,.92,.375)),("ireland",(.16,.505,.39,.83))):
    E["te_virginia_"+part]=(lambda box=box:placed(wappen("Virginia",box),192,4,248)),.44
poms=around(((172,182),(212,182)),"ce_pomegranate.dds","green red yellow",.19)
city("bogota",Y,B,Y,poms+art("ce_eagle_crowned_shield.dds","black red yellow",192,130,.38),around(rim(11),"ce_pomegranate.dds","yellow yellow yellow",.12))
city("santiago",W,B,Y,art("ce_lion_rampant_wide_holding_sword.dds","red blue black",192,148,.4),around(rim(8),"ce_scallop.dds","yellow yellow",.12))
city("buenos_aires",W,W,"#262626",art("ce_eagle_crowned_shield.dds","black red yellow",192,118,.4)+around(((152,158),(172,190),(192,216),(212,190)),"ce_eagle_crowned_shield.dds","black red yellow",.14)+art("ce_cross_fleury.dds","red red",232,158,.13),"",0)
city("havana",B,B,Y,around(((149,116),(192,116),(235,116)),"ce_castle_shield.dds","white black black",.23)+art("ce_key_in_pale_short.dds","yellow yellow",0,0,.34).replace("translate(0 0)","translate(192 178) rotate(90)"),"",0)
# --- New Netherland: the beaver in a string of wampum, 1630
wam="".join(f'<circle cx="{192+52*math.cos(i*math.pi/18):.1f}" cy="{150+56*math.sin(i*math.pi/18):.1f}" r="4.1" fill="#f0ede2" stroke="#1c140c" stroke-width="1"/>' for i in range(36))
city("new_netherland",Y,Y,"#262626",wam+art("ce_beaver_rampant.dds","brown white white",192,150,.38),"",0)
# --- text of 1775
def text(): return '<text x="192" y="140" text-anchor="middle" font-family="EB Garamond" font-weight="bold" font-size="33" letter-spacing=".4" fill="#1a1a1a" stroke="#1a1a1a" stroke-width=".8">AN APPEAL TO HEAVEN</text>'
E["te_appeal_to_heaven"]=text(),1

def paint(name, folder, out):
    from PIL import Image
    body, scale = E[name]
    body = body() if callable(body) else body
    svg, png = f"{folder}/{name}.svg", f"{folder}/{name}.png"
    with open(svg, "w") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 384 256" width="384" height="256">{body}</svg>')
    size = round(384 * scale), round(256 * scale)
    # Each run has its own profile: parallel ones disturb each other.
    subprocess.run(["inkscape", svg, "-w", str(size[0] * 4), "-o", png], check=True, capture_output=True,
                   env={**os.environ, "SELF_CALL": "1", "INKSCAPE_PROFILE_DIR": f"{folder}/{name}"})
    Image.open(png).convert("RGBa").resize(size, Image.BOX).convert("RGBA").save(f"{out}/{name}.png", optimize=True)

def main():
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "colonial_arms", "textured_emblems")
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda name: paint(name, folder, out), E))
    print(f"painted {len(E)} emblems -> {out}")

if __name__ == "__main__":
    main()
