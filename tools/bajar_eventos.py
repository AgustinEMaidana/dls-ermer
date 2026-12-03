#!/usr/bin/env python3
"""Eventos de DLS desde la página de hung1001 (con su permiso): pases de temporada, torneos, drafts y Classic.

Lee los datos que trae la página /season de hung, guarda site/eventos.json y baja los logos a site/eventos/.
Si algo falla, deja el eventos.json que ya había.
"""
import json, os, re, sys, time, urllib.request

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SITE = os.path.join(RAIZ, 'site')
LOGOS = os.path.join(SITE, 'eventos')
UA = {'User-Agent': 'Mozilla/5.0'}

def bajar(url, timeout=40):
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r: return r.read()
        except Exception:
            if intento == 2: raise
            time.sleep(3 * (intento + 1))

def datos_de_la_pagina():
    html = bajar('https://dls-hung1001.io.vn/season').decode('utf-8')
    partes = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
    txt = ''.join(json.loads('"' + p + '"') for p in partes)
    dec, out = json.JSONDecoder(), {}
    for clave in ('seasons', 'events', 'drafts', 'classicTours'):
        i = txt.find(f'"{clave}":[')
        if i < 0: raise ValueError(f'no encontré {clave}')
        out[clave] = dec.raw_decode(txt, txt.find('[', i))[0]
    return out

def logo(url, carpeta=LOGOS):
    """Baja un logo una sola vez y devuelve la ruta relativa para la página."""
    if not url: return None
    nombre = re.sub(r'[^\w.\-]', '_', url.split('media.dls-hung1001.io.vn/')[-1].replace('/', '_'))
    if '.' not in nombre[-5:]: nombre += '.png'
    ruta = os.path.join(carpeta, nombre)
    if not os.path.exists(ruta):
        try:
            b = bajar(url, 20)
            if len(b) > 100: open(ruta, 'wb').write(b)
        except Exception as e:
            print('  sin logo', url, e); return None
    return 'eventos/' + nombre

def nombres(d): return {k: d.get(k) for k in ('es', 'en') if d and d.get(k)}

def costo(e):
    """Monedas para entrar: teamFees de los torneos o entryCost de los drafts (que viene como objetos)."""
    v = e.get('teamFees') or e.get('entryCost') or []
    if not isinstance(v, list): v = [v]
    out = []
    for c in v:
        n = c.get('price') if isinstance(c, dict) else c
        if isinstance(n, (int, float)) and n > 0 and n not in out: out.append(n)
    return out

def torneo(e):
    return {
        'id': e['id'], 'n': nombres(e.get('names')), 'tn': nombres(e.get('typeNames')),
        'ini': e.get('startsAt'), 'fin': e.get('endsAt'), 'logo': logo(e.get('logoUrl')),
        'formato': (e.get('format') or {}).get('kind'), 'medallas': e.get('medalBasis'), 'pasos': e.get('medalSteps'),
        'propio': bool(e.get('ownTeam')), 'azar': bool(e.get('randomTeam')),
        'equipos': [{'id': t['id'], 'n': t['name'], 'logo': logo(f"https://media.dls-hung1001.io.vn/teams/team-{t['id']}")} for t in e.get('teams') or []],
        'draft': e.get('draft'), 'costo': costo(e), 'compra': any(isinstance(c, dict) and c.get('iap') for c in (e.get('entryCost') or [])) if isinstance(e.get('entryCost'), list) else False,
        'xp': e.get('xpScale'), 'vidas': e.get('lives'), 'reglas': e.get('rules'),
        'premios': e.get('rewards'), 'partido': e.get('matchRewards'),
    }

def main():
    os.makedirs(LOGOS, exist_ok=True)
    try:
        d = datos_de_la_pagina()
    except Exception as e:
        print('no se pudieron leer los eventos de hung:', e); return
    out = {
        'actualizado': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'pases': [{'id': s['id'], 'n': nombres(s.get('names')) or {'en': s.get('name')}, 'niveles': s.get('tiers'),
                   'ini': s.get('start'), 'fin': s.get('end'), 'logo': logo(s.get('logoUrl')),
                   'c1': s.get('colorTop'), 'c2': s.get('colorBottom'), 'tx': s.get('textColor'), 'premios': s.get('rewardCount')}
                  for s in d['seasons']],
        'torneos': [torneo(e) for e in d['events']],
        'drafts': [torneo(e) for e in d['drafts']],
        'classic': [{'id': c['id'], 'n': c.get('name'), 'ini': c.get('startsAt'), 'fin': c.get('endsAt'), 'logo': logo(c.get('logoUrl')),
                     'jugadores': c.get('players') or [], 'niveles': c.get('tiers') or [], 'puntos': c.get('matchPoints') or []}
                    for c in d['classicTours']],
    }
    json.dump(out, open(os.path.join(SITE, 'eventos.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f"eventos: {len(out['pases'])} pases, {len(out['torneos'])} torneos, {len(out['drafts'])} drafts, {len(out['classic'])} classic")

if __name__ == '__main__':
    main()
