#!/usr/bin/env python3
"""Fotos por versión, igual que dls-hung1001 (con su permiso).

hung tiene un índice (tools/fotos_hung.json) con tres partes:
  current : id -> archivo de la foto actual (por ejemplo la nueva de DLS 27)
  versions: versión -> ids que tienen una foto propia en esa versión (player-{id}-{versión})
  same    : versión -> {sufijo: ids} que reusan la foto de otra versión
Este módulo resuelve qué foto lleva cada carta en cada versión, baja las que falten y arma
hojas de fotos en site/fotos/ver/ (solo se agregan hojas nuevas; las viejas no cambian).
"""
import json, math, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
INDICE = os.path.join(RAIZ, 'tools', 'fotos_hung.json')
CACHE = os.path.join(RAIZ, 'datos', 'fotos_ver')          # no se sube (se puede volver a bajar)
SALIDA = os.path.join(RAIZ, 'site', 'fotos', 'ver')
MAPA = os.path.join(SALIDA, 'mapa.json')                  # archivo -> "hoja:índice:filas"
WEB = 'https://media.dls-hung1001.io.vn/players/'
SIN_FOTO_VIEJA = {'v122016', 'v112017', 'v112018', 'v112020', 'v112021', 'v112022', 'v112023'}  # sin foto -> silueta
ALIAS = {'v122024': 'v062025', 'v022025': 'v062025', 'v022023': 'v112022', 'v122025': 'v052026'}

def indice():
    return json.load(open(INDICE, encoding='utf-8'))

def actualizar_indice():
    """Lee el índice de fotos desde la página de hung (está dentro de su código). Si falla, queda el guardado."""
    try:
        ua = {'User-Agent': 'Mozilla/5.0'}
        html = urllib.request.urlopen(urllib.request.Request('https://dls-hung1001.io.vn/', headers=ua), timeout=30).read().decode()
        for js in sorted(set(re.findall(r'/_next/static/chunks/[\w\-.]+\.js', html))):
            s = urllib.request.urlopen(urllib.request.Request('https://dls-hung1001.io.vn' + js, headers=ua), timeout=30).read().decode()
            i = s.find('{"current":')
            if i < 0: continue
            d = json.JSONDecoder().raw_decode(s, i)[0]
            if {'current', 'versions', 'same'} <= d.keys() and len(d['current']) > 100:
                json.dump(d, open(INDICE, 'w', encoding='utf-8'), separators=(',', ':'))
                print(f'índice de fotos de hung: {len(d["current"])} actuales, {len(d["versions"])} versiones')
                return d
    except Exception as e:
        print('no se pudo leer el índice de fotos de hung:', e)
    return indice()

def actual(d, pid):
    """Archivo de la foto actual de una carta."""
    return d['current'].get(str(pid), f'player-{pid}')

def de_version(d, pid, v):
    """Archivo de la foto de una carta en una versión vieja: nombre, 0 (silueta) o None (la foto actual)."""
    for suf, ids in (d['same'].get(v) or {}).items():
        if pid in ids: return f'player-{pid}' + (f'-{suf}' if suf else '')
    if pid in (d['versions'].get(v) or ()): return f'player-{pid}-{v}'
    if v in ALIAS: return de_version(d, pid, ALIAS[v])
    if v in SIN_FOTO_VIEJA: return 0
    if str(pid) in d['current']: return f'player-{pid}'
    return None

def guardar(b, ruta):
    """Guarda la foto como .webp (algunas fotos viejas de hung vienen en PNG)."""
    if b[:4] == b'RIFF': open(ruta, 'wb').write(b)
    else:
        import io
        Image.open(io.BytesIO(b)).save(ruta, 'WEBP', quality=90, method=4)

def bajar(nombres, carpeta, log=print):
    os.makedirs(carpeta, exist_ok=True)
    faltan = [n for n in nombres if not os.path.exists(os.path.join(carpeta, n + '.webp'))]
    if not faltan: return set()
    log(f'bajando {len(faltan)} fotos de hung ...')
    malas, hechas = set(), [0]
    def una(n):
        for intento in range(3):
            try:
                req = urllib.request.Request(WEB + n, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=20) as r: b = r.read()
                if b[:4] == b'RIFF' or b[:4] == b'\x89PNG':
                    guardar(b, os.path.join(carpeta, n + '.webp'))
                    hechas[0] += 1
                    if hechas[0] % 1000 == 0: log(f'  {hechas[0]}/{len(faltan)}')
                    return
                break
            except urllib.error.HTTPError as e:
                if e.code == 404: break
                time.sleep(2 * (intento + 1))
            except Exception:
                time.sleep(2 * (intento + 1))
        malas.add(n)
    with ThreadPoolExecutor(int(os.environ.get('FOTOS_A_LA_VEZ', 15))) as ex: list(ex.map(una, faltan))
    log(f'{hechas[0]} bajadas, {len(malas)} no están')
    return malas

def hojas_nuevas(nombres, log=print):
    """Agrega a site/fotos/ver/ las fotos que todavía no están en ninguna hoja. Devuelve el mapa completo."""
    os.makedirs(SALIDA, exist_ok=True)
    mapa = json.load(open(MAPA)) if os.path.exists(MAPA) else {}
    nuevas = sorted(n for n in nombres if n not in mapa and os.path.exists(os.path.join(CACHE, n + '.webp')))
    if not nuevas: return mapa
    sq, wide = [], []
    for n in nuevas:
        im = Image.open(os.path.join(CACHE, n + '.webp'))
        (wide if im.width > im.height * 1.1 else sq).append(n)
    usadas = {r.split(':')[0].split('/')[-1] for r in mapa.values()}
    def armar(lista, pre, tw, th, per, cols):
        k = 0
        for c in range(math.ceil(len(lista) / per)):
            while f'{pre}{k}' in usadas: k += 1
            chunk = lista[c * per:(c + 1) * per]; filas = math.ceil(len(chunk) / cols)
            sp = Image.new('RGBA', (cols * tw, filas * th))
            for i, n in enumerate(chunk):
                im = Image.open(os.path.join(CACHE, n + '.webp')).convert('RGBA').resize((tw, th), Image.LANCZOS)
                sp.paste(im, ((i % cols) * tw, (i // cols) * th)); mapa[n] = f'ver/{pre}{k}:{i}:{filas}'
            sp.save(os.path.join(SALIDA, f'{pre}{k}.webp'), 'WEBP', quality=75, method=4)
            usadas.add(f'{pre}{k}')
    armar(sq, 's', 128, 128, 256, 16)
    armar(wide, 'w', 170, 128, 144, 12)
    json.dump(mapa, open(MAPA, 'w'), separators=(',', ':'))
    log(f'fotos por versión: {len(nuevas)} nuevas, {len(mapa)} en total')
    return mapa

def preparar(cartas_por_version, log=print):
    """cartas_por_version: {versión: [ids]}. Devuelve {(id, versión): ref | 0} para las que no usan la foto actual."""
    d = indice()
    quiere = {}
    for v, ids in cartas_por_version.items():
        for pid in ids:
            f = de_version(d, pid, v)
            if f is not None: quiere[(pid, v)] = f
    nombres = {f for f in quiere.values() if f}
    mapa = json.load(open(MAPA)) if os.path.exists(MAPA) else {}
    if os.environ.get('SIN_DESCARGAS') != '1':
        bajar([n for n in nombres if n not in mapa], CACHE, log)
        mapa = hojas_nuevas(nombres, log)
    return {k: (mapa.get(f) if f else 0) for k, f in quiere.items() if f == 0 or f in mapa}

if __name__ == '__main__':
    actualizar_indice()
