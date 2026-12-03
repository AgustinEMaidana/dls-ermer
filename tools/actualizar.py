#!/usr/bin/env python3
"""Actualiza la página DLS ERMER a partir de los archivos del juego que se suben a la carpeta subir/.

Archivos que entiende (los que no estén, se saltean):
  game.pak                     jugadores, atributos, equipos            (obligatorio junto con text.pak)
  text.pak                     nombres de equipos y la fuente del juego
  playerphotos.pak             fotos de jugadores
  playerphotos_special.pak     fotos de cartas especiales
  fe.pak                       marcos de cartas y banderas (si pesa más de 25 MB, subilo partido:
                               fe.pak.part0, fe.pak.part1...  o  fe.zip.001, fe.zip.002...)
  version.txt                  opcional, una línea con el nombre de la versión, ej: "DLS 27 v170"

Uso local:  python tools/actualizar.py            (lee subir/, escribe en site/ y datos/)
"""
import glob, io, json, math, os, re, struct, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageChops
sys.path.insert(0, os.path.dirname(__file__))
from dls_lib import read_pak, ftc_image, read_xlc

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SUBIR, SITE, DATOS = (os.path.join(RAIZ, d) for d in ('subir', 'site', 'datos'))
FOTOS_CACHE = os.path.join(DATOS, 'fotos')          # una foto por jugador: {id}.webp (se guarda entre actualizaciones)
SIN_FOTO = os.path.join(DATOS, 'sin_foto.txt')      # ids que no tienen foto en ningún lado (para no volver a pedirlas)
FOTOS_WEB = 'https://media.dls-hung1001.io.vn/players/player-{id}{suf}'   # con permiso de hung1001

POS = {0:'GK',1:'LB',2:'RB',3:'CB',4:'CB',5:'CB',6:'LWB',7:'RWB',8:'DM',11:'CM',16:'RM',17:'LM',18:'AM',19:'CF',20:'LW',21:'RW',22:'SS'}
TYPE = {0:'SPE',1:'C',2:'DS25',3:'CP',4:'KO',5:'T25',6:'DS26',7:'DS',8:'WCH',9:'WW',10:'CH',11:'SP'}
RARITY = {0:'COM',1:'RAR',2:'LEG'}
NAT = {0:'es',1:'it',2:'de',3:'nl',4:'hr',5:'br',6:'ar',7:'cz',8:'pt',9:'tr',10:'fr',11:'ru',12:'cm',13:'gb-eng',14:'gb-sct',
       15:'gr',16:'gh',17:'eg',18:'uy',19:'ci',20:'mx',21:'py',22:'ng',24:'us',25:'co',26:'pl',27:'se',28:'gb-nir',29:'jp',
       30:'ma',31:'ie',32:'au',33:'cl',34:'tn',35:'sn',36:'ir',38:'kr',39:'ec',40:'gb-wls',41:'hn',42:'ve',43:'za',44:'cr',
       46:'ca',48:'jm',52:'be',53:'ch',54:'dk',55:'bg',57:'no',58:'sk',59:'il',60:'ua',61:'pe',62:'ml',63:'ro',64:'gn',65:'rs',
       66:'me',67:'ba',68:'is',69:'dz',70:'hu',71:'al',72:'cd',73:'at',74:'fi',79:'nz',80:'ge',82:'mk',86:'si',94:'ga',95:'bf',
       99:'gm',103:'cu',113:'xk',118:'pa',127:'zm',139:'id',147:'cw',179:'sr'}
NOT_CLUBS = {'Spain','Italy','Croatia','Argentina','Czechia','Portugal','France','Cameroon','England','Scotland','Greece','Ghana',
             'Egypt','Uruguay',"Côte d'Ivoire",'Paraguay','Colombia','Sweden','Japan','Morocco','Republic of Ireland','Australia',
             'Chile','Korea Republic','Honduras','Venezuela','South Africa','Costa Rica','Slovenia','Denmark','New Zealand',
             'Switzerland','Belgium','Ukraine','Romania','Norway','Austria','Hungary','Peru','DR Congo','Montenegro','Panama',
             'Indonesia','Dream FC','First Touch Utd'}
FRAMES = ['common','rare','legendary_gold','modern_classic','champions_2026','classic','dynamic_world_stars','toty2025',
          'dreamstar2025','dreamstar2026','world_cup_heroes','kickoffstars','seasonpass','cultheroes']

def log(*a): print('·', *a, flush=True)
def clean(s): return s.replace('Moy��', 'Moyà').replace('�', '')

# ---------------------------------------------------------------- archivos de entrada
def entradas():
    """Devuelve {nombre: bytes} con los archivos de subir/, uniendo los que vienen partidos."""
    files = {}
    for path in sorted(glob.glob(os.path.join(SUBIR, '*'))):
        name = os.path.basename(path)
        if name.lower().startswith('readme'): continue
        files[name] = open(path, 'rb').read()
    # fe.pak.part0, fe.pak.part1 ...  /  fe.zip.001, fe.zip.002 ...  /  cualquier .zip
    for base in {re.sub(r'\.(part\d+|\d{3})$', '', n) for n in files if re.search(r'\.(part\d+|\d{3})$', n)}:
        parts = sorted([n for n in files if n.startswith(base + '.') and re.search(r'\.(part\d+|\d{3})$', n)],
                       key=lambda n: int(re.search(r'(\d+)$', n).group(1)))
        files[base] = b''.join(files.pop(p) for p in parts)
    for n in [n for n in files if n.lower().endswith('.zip')]:
        with zipfile.ZipFile(io.BytesIO(files.pop(n))) as z:
            for info in z.infolist():
                if not info.is_dir(): files[os.path.basename(info.filename)] = z.read(info)
    return files

# ---------------------------------------------------------------- jugadores
def jugadores(game, text):
    team_names = read_xlc(text['dlsteamnames.xlc'])
    teams = game['teams.dat']; nt = struct.unpack_from('<I', teams, 8)[0]; tr = (len(teams) - 12) // nt
    tname = {struct.unpack_from('<I', teams, 12 + i * tr)[0]: None for i in range(nt)}
    tname = {t: team_names.get(f'TXT_TEAMNAMELONG_{t}', str(t)) for t in tname}
    links = game['teamplayerlinks.dat']; pos = 12; club = {}
    while pos < len(links) - 8:
        tid, c = struct.unpack_from('<II', links, pos); pos += 8
        for _ in range(c):
            pid = struct.unpack_from('<I', links, pos + 4)[0]; pos += 8
            nm = tname.get(tid, '')
            if nm not in NOT_CLUBS and 'Allstar' not in nm: club.setdefault(pid, nm)
    u = game['players.dat']; n = struct.unpack_from('<I', u, 8)[0]; R = (len(u) - 12) // n
    s16 = lambda b: b.decode('utf-16le', 'ignore').split('\x00')[0].replace('\xa0', ' ').strip()
    rows, nuevos_tipos = [], set()
    for i in range(n):
        x = u[12 + i * R:12 + (i + 1) * R]
        pid, bid, nid = struct.unpack_from('<HHH', x, 112)
        special = bid != 0xFFFF
        name = clean(s16(x[64:112]) or (s16(x[0:32]) + ' ' + s16(x[32:64])).strip())
        by, bm, bd = (struct.unpack_from('<I', x, o)[0] for o in (196, 192, 188))
        if special and x[186] not in TYPE: nuevos_tipos.add(x[186])
        rows.append([pid, bid if special else None, name, NAT.get(nid), club.get(pid) or (club.get(bid) if special else None),
                     POS.get(x[146], 'CM'), POS.get(x[147]), {0:'L', 1:'R'}.get(x[151], 'B'), x[142], x[144],
                     f'{by:04d}-{bm:02d}-{bd:02d}', RARITY.get(x[182], 'COM'),
                     TYPE.get(x[186], 'SPE') if special else RARITY.get(x[182], 'COM'),
                     struct.unpack_from('<H', x, 174)[0] or None, list(struct.unpack_from('<10H', x, 152)), nid,
                     clean(s16(x[64:112]) or s16(x[32:64]) or name), None])
    if nuevos_tipos: log('AVISO: hay tipos de carta nuevos sin nombre (se muestran como "Especial"):', sorted(nuevos_tipos))
    log(f'{len(rows)} cartas leídas')
    return rows

# ---------------------------------------------------------------- fotos
def fotos(rows, files):
    os.makedirs(FOTOS_CACHE, exist_ok=True)
    for pk in ('playerphotos.pak', 'playerphotos_special.pak'):
        if pk in files:
            n = 0
            for nm, b in read_pak(files[pk]).items():
                if nm.endswith('.webp') and b[:4] == b'RIFF':
                    open(os.path.join(FOTOS_CACHE, nm), 'wb').write(b); n += 1
            log(f'{pk}: {n} fotos')
    sin = set(open(SIN_FOTO).read().split()) if os.path.exists(SIN_FOTO) else set()
    have = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(FOTOS_CACHE, '*.webp'))}
    # foto actual según el índice de hung: si cambió (por ejemplo la nueva de DLS 27), se vuelve a bajar
    import fotos_versiones as FV
    ind = FV.indice(); reg_p = os.path.join(DATOS, 'fotos_actual.json')
    reg = json.load(open(reg_p)) if os.path.exists(reg_p) else {}
    quiere = {str(r[0]): FV.actual(ind, r[0]) for r in rows}
    viejas = [k for k, f in quiere.items() if k in have and reg.get(k, f'player-{k}') != f]
    for k in viejas: have.discard(k); sin.discard(k)
    faltan = [str(r[0]) for r in rows if (not str(r[10]).startswith('1900') or str(r[0]) in viejas) and str(r[0]) not in have and str(r[0]) not in sin]
    if faltan and os.environ.get('SIN_DESCARGAS') != '1':
        log(f'bajando {len(faltan)} fotos que faltan ...')
        def one(pid):
            pref = quiere.get(pid, f'player-{pid}')[len(f'player-{pid}'):]
            for suf in dict.fromkeys((pref, '-v122026', '')):
                for intento in range(3):
                    try:
                        req = urllib.request.Request(FOTOS_WEB.format(id=pid, suf=suf), headers={'User-Agent': 'Mozilla/5.0'})
                        with urllib.request.urlopen(req, timeout=20) as r:
                            b = r.read()
                        if b[:4] in (b'RIFF', b'\x89PNG'):
                            FV.guardar(b, os.path.join(FOTOS_CACHE, pid + '.webp')); reg[pid] = f'player-{pid}{suf}'; return True
                        break
                    except urllib.error.HTTPError as e:
                        if e.code == 404: break
                        time.sleep(2 * (intento + 1))
                    except Exception:
                        time.sleep(2 * (intento + 1))
            return False
        with ThreadPoolExecutor(int(os.environ.get('FOTOS_A_LA_VEZ', 15))) as ex:
            res = list(ex.map(one, faltan))
        sin |= {p for p, ok in zip(faltan, res) if not ok and p not in viejas}
        json.dump(reg, open(reg_p, 'w'), separators=(',', ':'), sort_keys=True)
        open(SIN_FOTO, 'w').write('\n'.join(sorted(sin, key=int)) + '\n')
        log(f'{sum(res)} fotos nuevas, {len(faltan) - sum(res)} sin foto')
    # hojas: cuadradas (256x256) y apaisadas (cartas especiales 406x307)
    out = os.path.join(SITE, 'fotos'); os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, '*.webp')): os.remove(f)
    sq, wide = [], []
    for f in glob.glob(os.path.join(FOTOS_CACHE, '*.webp')):
        pid = int(os.path.basename(f)[:-5]); im = Image.open(f)
        (wide if im.width > im.height * 1.1 else sq).append(pid)
    ref = {}
    def hojas(ids, pre, tw, th, per, cols):
        ids = sorted(ids)
        for c in range(math.ceil(len(ids) / per)):
            chunk = ids[c * per:(c + 1) * per]; nrows = math.ceil(len(chunk) / cols)
            sp = Image.new('RGBA', (cols * tw, nrows * th))
            for i, pid in enumerate(chunk):
                im = Image.open(os.path.join(FOTOS_CACHE, f'{pid}.webp')).convert('RGBA').resize((tw, th), Image.LANCZOS)
                sp.paste(im, ((i % cols) * tw, (i // cols) * th)); ref[pid] = f'{pre}{c}:{i}:{nrows}'
            sp.save(os.path.join(out, f'{pre}{c}.webp'), 'WEBP', quality=80, method=4)
    hojas(sq, 's', 160, 160, 256, 16)
    hojas(wide, 'w', 212, 160, 144, 12)
    for r in rows: r[17] = ref.get(r[0])
    log(f'{len(ref)} fotos en {len(glob.glob(os.path.join(out, "*.webp")))} hojas')

# ---------------------------------------------------------------- marcos y banderas (fe.pak)
def marcos_y_banderas(fe):
    def png(name): return ftc_image(fe[name]) if name in fe else None
    mask = png('playercard_legendary_gold_bc.ftc').split()[3]
    def alpha(im, use_mask):
        im = im.convert('RGBA'); r, g, b, a = im.split()
        if a.getextrema() == (255, 255):
            a = mask if use_mask else Image.eval(ImageChops.lighter(ImageChops.lighter(r, g), b), lambda v: 0 if v < 18 else min(255, (v - 18) * 4))
            im.putalpha(a)
        return im
    union, W, H = (55, 10, 455, 500), 320, 392
    out = os.path.join(SITE, 'cartas'); os.makedirs(out, exist_ok=True)
    def save(im, name, q=90): im.crop(union).resize((W, H), Image.LANCZOS).save(os.path.join(out, name), 'WEBP', quality=q)
    n = 0
    for tp in FRAMES:
        for suf, tag, use in (('_bc', 'bg', True), ('_border_bc', 'br', False), ('_dev_bc', 'dbg', True), ('_dev_border_bc', 'dbr', False)):
            nm = f'playercard_{tp}{suf}.ftc'
            if tp == 'dynamic_world_stars' and suf == '_border_bc': nm = 'playercard_dynamic_world_stars_04_border_bc.ftc'
            im = png(nm.replace(' ', '')) or png(nm)
            if im is not None: save(alpha(im, use), f'{tp}_{tag}.webp'); n += 1
    for lv in range(1, 8):   # bordes de las Dynamic Star según su nivel dinámico
        im = png(f'playercard_dynamic_world_stars_0{lv}_border_bc.ftc')
        if im is not None: save(alpha(im, False), f'dynamic_world_stars_br{lv}.webp'); n += 1
    if 'playercard_legendary_gold_shadow.ftc' in fe: save(png('playercard_legendary_gold_shadow.ftc'), 'shadow.webp', 80)
    if 'playercard_starbg.ftc' in fe: png('playercard_starbg.ftc').save(os.path.join(out, 'starbg.webp'), 'WEBP', quality=90)
    log(f'{n} imágenes de marcos')
    flags = {int(k[14:-4]): ftc_image(v) for k, v in fe.items() if re.fullmatch(r'country_large_\d+\.ftc', k)}
    FW, FH, cols = 48, 29, 16; ids = sorted(flags); nrows = math.ceil(len(ids) / cols)
    sp = Image.new('RGBA', (cols * FW, nrows * FH)); idx = {}
    for i, nid in enumerate(ids):
        sp.paste(flags[nid].convert('RGBA').resize((FW, FH), Image.LANCZOS), ((i % cols) * FW, (i // cols) * FH)); idx[nid] = i
    sp.save(os.path.join(SITE, 'banderas.webp'), 'WEBP', quality=90)
    json.dump({'cols': cols, 'rows': nrows, 'idx': idx}, open(os.path.join(SITE, 'banderas.json'), 'w'), separators=(',', ':'))
    log(f'{len(ids)} banderas')

# ---------------------------------------------------------------- fuente del juego (text.pak)
def fuente(text):
    import numpy as np, potrace
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.ttLib import TTFont
    b = text['gamefont.fnt']; atlas = ftc_image(text['gamefont_00.ftc']).convert('L')
    n, _, base, lh, size = struct.unpack_from('<IIIII', b, 8)
    recs = [struct.unpack_from('<HHHHHhhh', b, 34 + 24 * k) for k in range(n)]
    BASE = next((yo + h for c, x, y, w, h, xo, yo, ad in recs if c == ord('H')), base * 16); EM = size * 16; S = 4
    glyphs, adv, cmap, order = {}, {}, {}, ['.notdef']
    glyphs['.notdef'] = TTGlyphPen(None).glyph(); adv['.notdef'] = (300, 0)
    for c, x, y, w, h, xo, yo, ad in recs:
        if c == 0: continue
        name = 'space' if c == 32 else 'uni%04X' % c
        pen = TTGlyphPen(None)
        if c != 32 and w > 0 and h > 0:
            cr = atlas.crop((round(x / 16), round(y / 16), round((x + w) / 16), round((y + h) / 16)))
            if cr.width > 1 and cr.height > 1:
                big = cr.resize((cr.width * S, cr.height * S), Image.LANCZOS)
                path = potrace.Bitmap(np.array(big) <= 127).trace(turdsize=6, alphamax=1.0, opticurve=True, opttolerance=0.3)
                qp = Cu2QuPen(pen, max_err=1.0, reverse_direction=True)
                T = lambda p: (xo + p.x * 16 / S, BASE - yo - p.y * 16 / S)
                for cu in path:
                    qp.moveTo(T(cu.start_point))
                    for sg in cu.segments:
                        if sg.is_corner: qp.lineTo(T(sg.c)); qp.lineTo(T(sg.end_point))
                        else: qp.curveTo(T(sg.c1), T(sg.c2), T(sg.end_point))
                    qp.closePath()
        glyphs[name] = pen.glyph(); adv[name] = (max(ad, 0), xo); cmap[c] = name
        if name not in order: order.append(name)
    fb = FontBuilder(unitsPerEm=EM, isTTF=True)
    fb.setupGlyphOrder(order); fb.setupCharacterMap(cmap); fb.setupGlyf({k: glyphs[k] for k in order})
    fb.setupHorizontalMetrics({k: adv[k] for k in order}); fb.setupHorizontalHeader(ascent=BASE, descent=-(EM - BASE))
    fb.setupNameTable({'familyName': 'DLSGame', 'styleName': 'Regular'})
    fb.setupOS2(sTypoAscender=BASE, sTypoDescender=-(EM - BASE), usWinAscent=BASE + 60, usWinDescent=EM - BASE + 60); fb.setupPost()
    buf = io.BytesIO(); fb.save(buf); buf.seek(0)
    f = TTFont(buf); f.flavor = 'woff2'; f.save(os.path.join(SITE, 'dlsfont.woff2'))
    log(f'fuente del juego: {len(order)} letras')

# ---------------------------------------------------------------- principal
def historial(rows, nombre):
    """Guarda los atributos de las cartas base de esta versión en datos/versiones/ y arma site/historial.json
    con todas las versiones (para ver cómo cambió cada jugador). Las cartas especiales no cambian entre versiones."""
    vdir = os.path.join(DATOS, 'versiones'); os.makedirs(vdir, exist_ok=True)
    slug = re.sub(r'[^a-z0-9]+', '-', nombre.lower()).strip('-') or time.strftime('%Y-%m-%d')
    actual = {str(r[0]): [r[5], r[14]] for r in rows if r[1] is None and not str(r[10]).startswith('1900')}
    json.dump({'nombre': nombre, 'fecha': time.strftime('%Y-%m-%d'), 'cartas': actual},
              open(os.path.join(vdir, slug + '.json'), 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
    versiones = sorted((json.load(open(f, encoding='utf-8')) for f in glob.glob(os.path.join(vdir, '*.json'))), key=lambda v: v['fecha'])
    if len(versiones) > 12: versiones = versiones[-12:]
    ids = sorted({i for v in versiones for i in v['cartas']}, key=int)
    data = {i: [v['cartas'].get(i) for v in versiones] for i in ids if sum(1 for v in versiones if i in v['cartas']) >= 1}
    json.dump({'versiones': [v['nombre'] for v in versiones], 'cartas': data},
              open(os.path.join(SITE, 'historial.json'), 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
    log(f'historial: {len(versiones)} versiones')

def guardar_jugadores(rows):
    with open(os.path.join(SITE, 'players.json'), 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows) + '\n]\n')

def main():
    files = entradas()
    if not files: log('subir/ está vacía: no hay nada para actualizar'); return
    log('archivos recibidos:', ', '.join(sorted(files)))
    nombre = files['version.txt'].decode('utf-8', 'ignore').strip().splitlines()[0][:60] if 'version.txt' in files else time.strftime('Actualización %d/%m/%Y')
    nuevos = False
    if 'game.pak' in files and 'text.pak' in files:
        game, text = read_pak(files['game.pak']), read_pak(files['text.pak'])
        rows = jugadores(game, text); nuevos = True
        try: fuente(text)
        except Exception as e: log('no se pudo rehacer la fuente (se deja la anterior):', e)
    else:
        log('sin game.pak + text.pak: se mantienen los jugadores actuales')
        rows = json.load(open(os.path.join(SITE, 'players.json')))
        for r in rows:
            while len(r) < 18: r.append(None)
    if 'fe.pak' in files: marcos_y_banderas(read_pak(files['fe.pak']))
    fotos(rows, files)
    guardar_jugadores(rows)
    if nuevos:
        historial(rows, nombre)
        json.dump({'nombre': nombre}, open(os.path.join(SITE, 'version.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        log('versión:', nombre)
    for path in glob.glob(os.path.join(SUBIR, '*')):
        if not os.path.basename(path).lower().startswith('readme'): os.remove(path)
    log('listo')

if __name__ == '__main__':
    main()
