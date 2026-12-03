#!/usr/bin/env python3
"""Convierte la base de hung1001 (datos/hung/, bajada con tools/bajar_hung.py) al formato de la página:
site/players.json, site/historial.json, site/version.json y completa las fotos que falten.

Formato de cada jugador en players.json:
[id, idBase, nombre, país ISO, club, pos, pos2, pie, altura, peso, nacimiento, rareza, tipo, año, [10 atributos x10],
 id nacionalidad (banderas), nombre de la placa, foto, OVR final, en venta (1/0), retirada (1/0), nivel dinámico]
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import actualizar as A
import fotos_versiones as FV

H = os.path.join(A.DATOS, 'hung')
TIPOS = {'classic': 'C', 'dynamicstar': 'DS', 'champion': 'CP', 'champion26': 'WW', 'team2025': 'T25', 'team2026': 'T26',
         'kickoff': 'KO', 'kickoff27': 'KOS', 'dreamstar25': 'DS25', 'dreamstar26': 'DS26', 'world_cup_heroes': 'WCH',
         'seasonpass': 'SP', 'cultheroes': 'CH'}
FOOT = {'Right': 'R', 'Left': 'L', 'Both': 'B'}

def placa(g):  # hung guarda el nombre de la placa como texto o como {'n': 'Nombre'}
    if isinstance(g, dict): g = g.get('n')
    return str(g).strip() if g else ''

def rareza(ovr): return 'COM' if ovr <= 69 else 'RAR' if ovr <= 79 else 'LEG'
def s10(st, gk=False):
    g = lambda k: int(st.get(k) or 0)
    return [g('acc'), g('spe'), g('sta'), g('str'), g('tac'), g('con'), g('sho'), g('pas'), g('gkr'), g('gkp') or g('gkh')]
def vorden(key):  # "v122026" -> 202612
    return int(key[3:7]) * 100 + int(key[1:3])

# jugador -> equipo en el juego (club antes que selección), sacado de teamplayerlinks.dat de game.pak
_eq = os.path.join(os.path.dirname(__file__), 'equipos_juego.json')
EQ_JUEGO = json.load(open(_eq, encoding='utf-8')) if os.path.exists(_eq) else {}

def main():
    FV.actualizar_indice()
    P = json.load(open(os.path.join(H, 'players.json'), encoding='utf-8'))
    V = json.load(open(os.path.join(H, 'player_versions.json'), encoding='utf-8'))
    G = {g['key']: g for g in json.load(open(os.path.join(H, 'game_versions.json'), encoding='utf-8'))}
    # país ISO -> id de bandera del juego (sale de la base extraída del juego)
    cc2nid = {}
    for code, nid in A.NAT.items(): cc2nid.setdefault(nid, code)
    cc2nid = {v: k for k, v in A.NAT.items()}
    # cartas especiales -> carta base: mismo nombre y fecha de nacimiento
    clave = lambda p: (p.get('fname') or '', p.get('lname') or '', p.get('birth_year'), p.get('birth_month'), p.get('birth_day'))
    base_de = {clave(p): p['id'] for p in P if p['card_type'] == 'normal'}
    # si falta la fecha (pasa en cartas nuevas): mismo nombre y año de nacimiento
    nom = lambda p: (p.get('fname') or '', p.get('lname') or '')
    base_nom = {}
    for q in sorted((q for q in P if q['card_type'] == 'normal'), key=lambda q: (bool(q.get('retired')), -q['id'])):
        base_nom.setdefault(nom(q) + (q.get('birth_year'),), q['id'])     # la más nueva que siga en el juego
    pais_cc = {q.get('country'): q.get('flag_code') for q in P if q.get('flag_code')}
    rows = []
    for p in P:
        tipo = p['card_type']; especial = tipo != 'normal'
        fo = p.get('final_ovr') or p.get('rating') or 0
        nombre = ' '.join(str(x) for x in (p.get('fname'), p.get('lname')) if x).strip() or str(p.get('name') or '')
        nac = f"{p.get('birth_year') or 1900:04d}-{p.get('birth_month') or 1:02d}-{p.get('birth_day') or 1:02d}"
        if p.get('hidden'): nac = '1900-01-01'          # la página oculta estos por defecto
        cc = (p.get('flag_code') or pais_cc.get(p.get('country')) or '').lower() or None
        club = p.get('team_name') if p.get('team_name') not in (None, '', 'Free Agent') else None
        if not club and p.get('squads'): club = p['squads'][0]   # sin club: el equipo donde está en el juego (por ejemplo su selección)
        if not club: club = EQ_JUEGO.get(str(p['id']))   # equipos sacados de game.pak (club o selección)
        rows.append([p['id'], (base_de.get(clave(p)) or base_nom.get(nom(p) + (p.get('birth_year'),))) if especial else None, nombre, cc, club, p.get('pos') or 'CM', p.get('sec_pos'),
                     FOOT.get(p.get('foot'), 'R'), p.get('height'), p.get('weight'), nac,
                     'LEG' if especial else rareza(fo), TIPOS.get(tipo, 'SPE') if especial else rareza(fo),
                     int(p['year']) if especial and str(p.get('year') or '').isdigit() else None,
                     s10(p.get('stats') or {}, p.get('pos') == 'GK'), cc2nid.get(cc), placa(p.get('game_name')) or str(p.get('lname') or nombre),
                     None, fo, None if p.get('on_market') is None else int(bool(p['on_market'])), int(bool(p.get('retired'))), p.get('dynamic_level')])
    # a varias cartas especiales hung no les guarda el país: se toma de la carta base
    por_id = {r[0]: r for r in rows}
    for r in rows:
        b = por_id.get(r[1])
        if b and not r[3]: r[3], r[15] = b[3], b[15]
        if b and r[15] is None: r[15] = b[15]
        if b and not r[4]: r[4] = b[4]          # club de la carta base
    A.log(f'{len(rows)} cartas de hung1001')
    A.fotos(rows, {})
    A.guardar_jugadores(rows)
    # historial: todas las versiones, solo cartas base
    claves = sorted({v['version_key'] for v in V}, key=vorden)
    ix = {k: i for i, k in enumerate(claves)}
    nombres = [G.get(k, {}).get('label', k).replace('(', '· ').replace(')', '').strip() for k in claves]
    nombres = [f"{n.split('· ')[1]} · {n.split(' ')[0]}" if '· ' in n else n for n in nombres]
    base = [v for v in V if v.get('card_type') in (None, 'normal')]
    # foto de cada carta en cada versión vieja (igual que hung): ref de hoja, 0 = silueta, nada = la foto actual
    cpv = {}
    for v in base:
        if v['version_key'] != claves[-1]: cpv.setdefault(v['version_key'], []).append(v['player_id'])
    fotos_v = FV.preparar(cpv, A.log)
    cartas = {}
    for v in base:
        fila = cartas.setdefault(str(v['player_id']), [None] * len(claves))
        celda = [v.get('pos') or 'CM', s10(v.get('stats') or {}), v.get('final_ovr')]
        f = fotos_v.get((v['player_id'], v['version_key']))
        if f is not None: celda.append(f)
        fila[ix[v['version_key']]] = celda
    json.dump({'versiones': nombres, 'claves': claves, 'cartas': cartas}, open(os.path.join(A.SITE, 'historial.json'), 'w', encoding='utf-8'),
              separators=(',', ':'), ensure_ascii=False)
    actual = nombres[-1]
    json.dump({'nombre': actual, 'versiones': nombres, 'claves': claves}, open(os.path.join(A.SITE, 'version.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    A.log(f'historial: {len(claves)} versiones ({nombres[0]} … {actual})')

if __name__ == '__main__':
    main()
