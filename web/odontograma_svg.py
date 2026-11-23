import math

INK="#10233A"; MUT="#4A5568"; TEAL="#0B7A78"; LINE="#2B3A4F"; FINE="#6B7686"
COND={
 'caries':dict(fill="#F4C7C0",stroke="#B4372A",name="Caries"),
 'obturado':dict(fill="#BFE3E0",stroke="#0B7A78",name="Obturado"),
 'endodoncia':dict(fill="#DCD1F1",stroke="#5B3E9A",name="Endodoncia"),
 'corona':dict(fill="#F6E3B4",stroke="#8A5A0B",name="Corona"),
}
def f(x): return ("%.1f"%x).rstrip('0').rstrip('.')

# (wBot, wTop, hCrown) por pieza
CROWN={'u':{1:(34,26,38),2:(28,22,34),3:(30,22,40),4:(30,24,32),5:(30,24,32),6:(46,40,28),7:(44,38,28),8:(40,34,26)},
       'l':{1:(22,18,34),2:(24,20,36),3:(28,22,42),4:(26,22,32),5:(28,24,32),6:(46,40,28),7:(44,38,28),8:(40,34,26)}}
OCC={'u':{1:(36,20),2:(30,18),3:(30,26),4:(34,30),5:(34,30),6:(48,46),7:(46,44),8:(42,40)},
     'l':{1:(24,18),2:(26,18),3:(28,26),4:(30,30),5:(32,32),6:(48,44),7:(46,42),8:(42,40)}}
NAMES={1:"incisivo central",2:"incisivo lateral",3:"canino",4:"primer premolar",5:"segundo premolar",6:"primer molar",7:"segundo molar",8:"tercer molar"}
CUSPS={1:0,2:0,3:-1,4:2,5:2,6:3,7:3,8:3}
YB=92  # borde oclusal/incisal de la corona en vista con raiz arriba

def arch(n): return 'u' if n//10 in (1,2) else 'l'
def mesial_sign(n):  # lado de pantalla donde queda el mesial (+1 derecha, -1 izquierda)
    return +1 if n//10 in (1,4) else -1

def crown_path(cx,wt,wb,yt,yb,cusps):
    L=cx-wb/2;R=cx+wb/2
    d="M%s,%s L%s,%s"%(f(cx-wt/2),f(yt),f(L),f(yb-8))
    if cusps==0:
        d+=" Q%s,%s %s,%s L%s,%s Q%s,%s %s,%s"%(f(L),f(yb),f(L+6),f(yb),f(R-6),f(yb),f(R),f(yb),f(R),f(yb-8))
    elif cusps==-1:
        d+=" L%s,%s L%s,%s L%s,%s"%(f(L+2),f(yb-10),f(cx),f(yb+1),f(R),f(yb-8))
        d=d.replace("L%s,%s L%s,%s L%s,%s"%(f(L+2),f(yb-10),f(cx),f(yb+1),f(R),f(yb-8)),"Q%s,%s %s,%s L%s,%s Q%s,%s %s,%s"%(f(L),f(yb-4),f(L+4),f(yb-9),f(cx),f(yb+1),f(R),f(yb-4),f(R),f(yb-8)))
    else:
        s=wb/cusps
        for i in range(cusps):
            x0=L+s*i
            d+=" Q%s,%s %s,%s"%(f(x0+s/2),f(yb+7),f(x0+s),f(yb-6) if i<cusps-1 else f(yb-8))
    d+=" L%s,%s Q%s,%s %s,%s Z"%(f(cx+wt/2),f(yt),f(cx),f(yt-5),f(cx-wt/2),f(yt))
    return d

def root_path(x0,x1,yt,tx,ty):
    w=x1-x0
    return ("M%s,%s C%s,%s %s,%s %s,%s C%s,%s %s,%s %s,%s Z"%
      (f(x0),f(yt+2),f(x0+1),f(yt-(yt-ty)*.45),f(tx-w*.28),f(ty+(yt-ty)*.3),f(tx),f(ty),
       f(tx+w*.28),f(ty+(yt-ty)*.3),f(x1-1),f(yt-(yt-ty)*.45),f(x1),f(yt+2)))

def roots(n,cx,wt,yt):
    a=arch(n);u=n%10
    R=[]  # (path, canal(x1,y1,x2,y2))
    if u in (6,7,8):
        if a=='u':
            L=cx-wt/2;Rr=cx+wt/2
            if u==8:
                R.append((root_path(cx-12,cx+12,yt,cx+3,8),(cx,yt,cx+3,14)))
            else:
                R.append((root_path(L,L+14,yt,cx-21,12),(L+7,yt,cx-21,18)))
                R.append((root_path(Rr-14,Rr,yt,cx+21,14),(Rr-7,yt,cx+21,20)))
                R.append((root_path(cx-9,cx+9,yt,cx+2,5),(cx,yt,cx+2,12)))
        else:
            L=cx-wt/2;Rr=cx+wt/2
            R.append((root_path(L,cx-1,yt,cx-15,8),(L+9,yt,cx-15,14)))
            R.append((root_path(cx+1,Rr,yt,cx+15,10),(Rr-9,yt,cx+15,16)))
    elif u==4 and a=='u':
        R.append((root_path(cx-wt/2,cx-1,yt,cx-9,9),(cx-5,yt,cx-9,15)))
        R.append((root_path(cx+1,cx+wt/2,yt,cx+9,11),(cx+5,yt,cx+9,17)))
    else:
        tip={1:(0,5),2:(2,5),3:(-1,3),4:(1,6),5:(1,6)}[u]
        R.append((root_path(cx-wt/2+1,cx+wt/2-1,yt,cx+tip[0],tip[1]),(cx,yt,cx+tip[0],tip[1]+7)))
    return R

def st_for(states,n):
    return states.get(n,[])
def has(stl,c): return [s for s in stl if s[0]==c]
def surf(stl,c):
    out=set()
    for s in stl:
        if s[0]==c: out|=set(s[1])
    return out

def view(n,kind,states,uid):
    """vista con raiz arriba y corona abajo (0..96). kind='ling' o 'ext'"""
    a=arch(n);u=n%10;cx=32
    wb,wt,h=CROWN[a][u];yt=YB-h
    stl=st_for(states,n)
    g=[]
    endo=has(stl,'endodoncia'); cor=has(stl,'corona')
    rfill="#FDFCF8";rstroke=LINE
    if endo: rfill=COND['endodoncia']['fill'];rstroke=COND['endodoncia']['stroke']
    for p,c in roots(n,cx,wt,yt):
        g.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>'%(p,rfill,rstroke))
        if endo:
            g.append('<path d="M%s,%s L%s,%s" stroke="%s" stroke-width="1.6" stroke-linecap="round"/>'%(f(c[0]),f(c[1]-3),f(c[2]),f(c[3]),rstroke))
    cfill="#FDFCF8";cstroke=LINE
    if cor: cfill=COND['corona']['fill'];cstroke=COND['corona']['stroke']
    cp=crown_path(cx,wt,wb,yt,YB,CUSPS[u])
    g.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>'%(cp,cfill,cstroke))
    # detalles anatomicos
    det=[]
    if u in (6,7,8):
        det.append('M%s,%s L%s,%s'%(f(cx),f(yt+6),f(cx),f(YB-9)))
        det.append('M%s,%s Q%s,%s %s,%s'%(f(cx-wt/2+4),f(yt+10),f(cx),f(yt+16),f(cx+wt/2-4),f(yt+10)))
    elif u in (4,5):
        det.append('M%s,%s L%s,%s'%(f(cx),f(yt+6),f(cx),f(YB-8)))
    elif u==3:
        det.append('M%s,%s L%s,%s'%(f(cx),f(yt+6),f(cx),f(YB-6)))
    else:
        if kind=='ling':
            det.append('M%s,%s Q%s,%s %s,%s'%(f(cx-wt/2+3),f(yt+9),f(cx),f(yt+20),f(cx+wt/2-3),f(yt+9)))
        else:
            det.append('M%s,%s L%s,%s'%(f(cx-wb/6),f(yt+8),f(cx-wb/6),f(YB-8)))
            det.append('M%s,%s L%s,%s'%(f(cx+wb/6),f(yt+8),f(cx+wb/6),f(YB-8)))
    for d in det:
        g.append('<path d="%s" fill="none" stroke="%s" stroke-width=".8" stroke-linecap="round" opacity=".75"/>'%(d,FINE))
    # parches de condicion
    ms=mesial_sign(n)
    for c,ss in stl:
        if c in ('endodoncia','corona'): continue
        k=COND[c]
        for s in ss:
            if s=='O': e=(cx,YB-5,wb*.26,4.5)
            elif s=='M': e=(cx+ms*(wb/2-6),YB-15,4.5,7)
            elif s=='D': e=(cx-ms*(wb/2-6),YB-15,4.5,7)
            elif s=='V' and kind=='ext': e=(cx,yt+(h/2),wb*.26,h*.28)
            elif s=='P' and kind=='ling': e=(cx,yt+(h/2),wb*.26,h*.28)
            else: continue
            g.append('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s" stroke="%s" stroke-width="1.2"/>'%(f(e[0]),f(e[1]),f(e[2]),f(e[3]),k['fill'],k['stroke']))
    return "".join(g)

def rrect(cx,cy,w,h,r):
    x=cx-w/2;y=cy-h/2
    return ("M%s,%s H%s Q%s,%s %s,%s V%s Q%s,%s %s,%s H%s Q%s,%s %s,%s V%s Q%s,%s %s,%s Z"%
      (f(x+r),f(y),f(x+w-r),f(x+w),f(y),f(x+w),f(y+r),f(y+h-r),f(x+w),f(y+h),f(x+w-r),f(y+h),f(x+r),f(x),f(y+h),f(x),f(y+h-r),f(y+r),f(x),f(y),f(x+r),f(y)))

def occlusal(n,cx,cy,states,uid):
    a=arch(n);u=n%10
    w,h=OCC[a][u];r=min(w,h)*.38
    wi,hi=w*.5,h*.5;ri=min(wi,hi)*.4
    stl=st_for(states,n);ms=mesial_sign(n)
    cid="oc-%s-%d"%(uid,n)
    x0,x1,y0,y1=cx-w/2,cx+w/2,cy-h/2,cy+h/2
    xi0,xi1,yi0,yi1=cx-wi/2,cx+wi/2,cy-hi/2,cy+hi/2
    polys={'V':[(x0,y0),(x1,y0),(xi1,yi0),(xi0,yi0)],
           'P':[(x0,y1),(x1,y1),(xi1,yi1),(xi0,yi1)],
           'L':[(x0,y1),(x1,y1),(xi1,yi1),(xi0,yi1)],
           'M':([(x1,y0),(x1,y1),(xi1,yi1),(xi1,yi0)] if ms>0 else [(x0,y0),(x0,y1),(xi0,yi1),(xi0,yi0)]),
           'D':([(x0,y0),(x0,y1),(xi0,yi1),(xi0,yi0)] if ms>0 else [(x1,y0),(x1,y1),(xi1,yi1),(xi1,yi0)])}
    g=['<clipPath id="%s"><path d="%s"/></clipPath>'%(cid,rrect(cx,cy,w,h,r))]
    base="#FDFCF8";basestroke=LINE
    cor=has(stl,'corona')
    if cor: base=COND['corona']['fill'];basestroke=COND['corona']['stroke']
    g.append('<path d="%s" fill="%s"/>'%(rrect(cx,cy,w,h,r),base))
    g.append('<g clip-path="url(#%s)">'%cid)
    for c,ss in stl:
        if c in ('endodoncia','corona'): continue
        k=COND[c]
        for s in ss:
            if s=='O': continue
            if s in polys:
                pts=" ".join("%s,%s"%(f(x),f(y)) for x,y in polys[s])
                g.append('<polygon points="%s" fill="%s"/>'%(pts,k['fill']))
    g.append('</g>')
    for c,ss in stl:
        if c in ('endodoncia','corona'): continue
        if 'O' in ss:
            g.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.2"/>'%(rrect(cx,cy,wi,hi,ri),COND[c]['fill'],COND[c]['stroke']))
    g.append('<path d="%s" fill="none" stroke="%s" stroke-width=".9"/>'%(rrect(cx,cy,wi,hi,ri),FINE))
    for (ax,ay),(bx,by) in [((x0+r*.35,y0+r*.35),(xi0,yi0)),((x1-r*.35,y0+r*.35),(xi1,yi0)),((x0+r*.35,y1-r*.35),(xi0,yi1)),((x1-r*.35,y1-r*.35),(xi1,yi1))]:
        g.append('<path d="M%s,%s L%s,%s" stroke="%s" stroke-width=".9" opacity=".8"/>'%(f(ax),f(ay),f(bx),f(by),FINE))
    # fisuras
    if u in (6,7,8):
        g.append('<path d="M%s,%s H%s M%s,%s V%s" stroke="%s" stroke-width=".8" opacity=".75"/>'%(f(cx-wi*.3),f(cy),f(cx+wi*.3),f(cx),f(cy-hi*.3),f(cy+hi*.3),FINE))
    elif u in (4,5):
        g.append('<path d="M%s,%s H%s" stroke="%s" stroke-width=".8" opacity=".75"/>'%(f(cx-wi*.3),f(cy),f(cx+wi*.3),FINE))
    g.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.2"/>'%(rrect(cx,cy,w,h,r),basestroke))
    return "".join(g)

COLH=260; OCY=130
def column(n,states,uid):
    """columna de una pieza: 64 x 260 con tres vistas"""
    if states.get(n)=='ausente':
        inner=ghost(n,states,uid)
        return inner
    v1=view(n,'ling',states,uid)
    v3=view(n,'ext',states,uid)
    return '<g>%s</g><g>%s</g><g transform="translate(0,260) scale(1,-1)">%s</g>'%(v1,occlusal(n,32,OCY,states,uid),v3)

def ghost(n,states,uid):
    tmp={}
    v1=view(n,'ling',tmp,uid);v3=view(n,'ext',tmp,uid)
    occ=occlusal(n,32,OCY,tmp,uid)
    return ('<g opacity=".38" stroke-dasharray="3 2">%s%s<g transform="translate(0,260) scale(1,-1)">%s</g></g>'
            '<path d="M18,116 L46,144 M46,116 L18,144" stroke="#8A94A0" stroke-width="3" stroke-linecap="round"/>')%(v1,occ,v3)

UP_L=[18,17,16,15,14,13,12,11]; UP_R=[21,22,23,24,25,26,27,28]
LO_L=[48,47,46,45,44,43,42,41]; LO_R=[31,32,33,34,35,36,37,38]


# ------------------------------------------------------------------ gráfico completo
CW = 64; GAP = 16; RAIL = 56
Y_UP = 30; Y_LO = 322
W = RAIL + 16 * CW + GAP
H = Y_LO + COLH + 34
NOMBRE_CUADRANTE = {1: 'superior derecho', 2: 'superior izquierdo', 3: 'inferior izquierdo', 4: 'inferior derecho'}


def nombre_pieza(n):
    return '%s %s' % (NAMES[n % 10].capitalize(), NOMBRE_CUADRANTE[n // 10])


def _colx(i):
    return RAIL + i * CW + (GAP if i >= 8 else 0)


def estados_desde_hallazgos(hallazgos):
    """hallazgos: iterable de (pieza_fdi, codigo_condicion, superficie) -> dict para dibujar."""
    mapa = {'oclusal': 'O', 'mesial': 'M', 'distal': 'D', 'vestibular': 'V', 'lingual': 'P'}
    out = {}
    for pieza, cond, sup in hallazgos:
        if cond == 'ausente':
            out[pieza] = 'ausente'
            continue
        if cond not in COND or out.get(pieza) == 'ausente':
            continue
        sups = ['V', 'P', 'M', 'D', 'O'] if sup == 'completa' else [mapa[sup]]
        lista = out.setdefault(pieza, [])
        for c, ss in lista:
            if c == cond:
                ss.extend(x for x in sups if x not in ss)
                break
        else:
            lista.append((cond, list(sups)))
    return out


def grafico(states, sel=None, url_pieza=None):
    """Devuelve (svg, botones_html). url_pieza(n) -> href de cada pieza."""
    s = ['<svg viewBox="0 0 %d %d" width="100%%" style="display:block" role="img" '
         'aria-label="Odontograma: 32 piezas vistas por el lado lingual, oclusal y externo" '
         'font-family="Inter,Arial,sans-serif">' % (W, H)]
    links = []
    for arc, y0, ny in (('up', Y_UP, 4), ('lo', Y_LO, Y_LO + COLH + 8)):
        fila = (UP_L + UP_R) if arc == 'up' else (LO_L + LO_R)
        for i, n in enumerate(fila):
            x = _colx(i)
            if n == sel:
                s.append('<rect x="%d" y="%d" width="%d" height="%d" rx="10" fill="#E6F2F1" stroke="%s" stroke-width="2"/>'
                         % (x - 1, y0 - 3, CW + 2, COLH + 6, TEAL))
            s.append('<g transform="translate(%d,%d)">%s</g>' % (x, y0, column(n, states, 'd')))
            on = n == sel
            s.append('<rect x="%d" y="%d" width="%d" height="22" rx="6" fill="%s" stroke="%s"/>'
                     % (x + 6, ny, CW - 12, INK if on else '#fff', INK if on else '#B8C0B8'))
            s.append('<text x="%d" y="%d" text-anchor="middle" font-size="13" font-weight="700" fill="%s">%d</text>'
                     % (x + CW / 2, ny + 16, '#fff' if on else INK, n))
            top, hh = (4, y0 + COLH - 4) if arc == 'up' else (y0, COLH + 34)
            cond = states.get(n)
            if cond == 'ausente':
                etiqueta = 'ausente'
            elif cond:
                etiqueta = ', '.join(COND[c]['name'].lower() + (' ' + ''.join(ss) if ss else '') for c, ss in cond)
            else:
                etiqueta = 'sin hallazgos'
            links.append('<a class="t" href="%s" aria-label="Diente %d, %s, %s" style="left:%s%%;top:%s%%;width:%s%%;height:%s%%"%s></a>'
                         % (url_pieza(n), n, NAMES[n % 10], etiqueta, f(x / W * 100), f(top / H * 100),
                            f(CW / W * 100), f(hh / H * 100), ' aria-current="true"' if on else ''))
    for lab, cy in (('Lingual', 48), ('Oclusal', OCY), ('Externa', 222)):
        for y0 in (Y_UP, Y_LO):
            s.append('<text x="4" y="%d" font-size="12" font-weight="600" fill="%s">%s</text>' % (y0 + cy + 4, MUT, lab))
    mid = _colx(8) - GAP / 2
    ymid = (Y_UP + COLH + Y_LO) / 2
    s.append('<path d="M%s,0 V%d" stroke="#C7CDC6" stroke-width="1.5"/>' % (f(mid), H))
    s.append('<path d="M%d,%s H%d" stroke="#C7CDC6" stroke-width="1.5"/>' % (RAIL, f(ymid), W))
    s.append('<text x="%d" y="%s" font-size="12" font-weight="600" fill="%s">Derecha del paciente</text>' % (RAIL + 4, f(ymid - 5), MUT))
    s.append('<text x="%d" y="%s" font-size="12" font-weight="600" fill="%s" text-anchor="end">Izquierda del paciente</text>' % (W - 4, f(ymid - 5), MUT))
    s.append('</svg>')
    return ''.join(s), ''.join(links)


def pieza_grande(n, states):
    return ('<svg class="nss" viewBox="0 0 64 260" width="132" role="img" aria-label="Diente %d visto desde el lado lingual, oclusal y externo" '
            'style="display:block;flex:none">%s</svg>' % (n, column(n, states, 'p')))
