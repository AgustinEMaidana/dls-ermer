#!/usr/bin/env python3
"""Marcos de cartas en alta resolución desde la página de hung1001 (con su permiso).

Baja los fondos y bordes (1024x1024) y los recorta para que calcen exactamente donde
estaban los marcos anteriores (el fondo de cada carta se alinea con el fondo viejo),
así no hay que tocar las posiciones del OVR, nombre, bandera, etc.
Guarda en site/cartas/ a 800x980 (el doble que antes).

Uso:  python tools/marcos_hung.py
"""
import io, os, urllib.request
from PIL import Image

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(RAIZ, 'site', 'cartas')
BASE = 'https://dls-hung1001.io.vn/dls-card-assets/'
W, H = 800, 980
# nuestro nombre -> nombre de hung
TIPOS = {'common': 'common', 'rare': 'rare', 'legendary_gold': 'legendary', 'modern_classic': 'champion',
         'champions_2026': 'champion26', 'classic': 'classic', 'dynamic_world_stars': 'dynamic', 'toty2025': 'team2025',
         'toty2026': 'team2026', 'kickoff27': 'kickoff27', 'dreamstar2025': 'dreamstar25', 'dreamstar2026': 'dreamstar26',
         'world_cup_heroes': 'world_cup_heroes', 'kickoffstars': 'kickoffstar'}
# seasonpass y cultheroes: hung los tiene en otro tamaño; las Dynamic Star por nivel son de 512 (no ganan nada): quedan las viejas
REF = 'classic'   # tipo cuyo fondo viejo era bueno para calcular el recorte


def bajar(ruta):
    req = urllib.request.Request(BASE + ruta, headers={'User-Agent': 'Mozilla/5.0'})
    return Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=60).read())).convert('RGBA')


def recorte(viejo, nuevo):
    """Caja (en la imagen de hung) que hace que el fondo nuevo caiga donde estaba el viejo."""
    ox0, oy0, ox1, oy1 = viejo.split()[3].point(lambda a: 255 if a > 128 else 0).getbbox()
    nx0, ny0, nx1, ny1 = nuevo.split()[3].point(lambda a: 255 if a > 128 else 0).getbbox()
    sx, sy = (ox1 - ox0) / (nx1 - nx0), (oy1 - oy0) / (ny1 - ny0)
    s = (sx + sy) / 2   # escala uniforme (vieja/nueva)
    x0, y0 = nx0 - ox0 / s, ny0 - oy0 / s
    return (x0, y0, x0 + viejo.width / s, y0 + viejo.height / s)


def guardar(im, caja, nombre):
    im.transform((W, H), Image.EXTENT, caja, Image.BICUBIC).save(os.path.join(OUT, nombre), 'WEBP', quality=92, alpha_quality=100, method=6)


def main():
    viejo = Image.open(os.path.join(OUT, f'{REF}_bg.webp')).convert('RGBA')
    caja = recorte(viejo, bajar(f'player_card_backgrounds/{TIPOS[REF]}_unmax.png'))
    print('recorte', [round(v, 1) for v in caja])
    for nuestro, h in TIPOS.items():
        ds = h.startswith('dreamstar')
        bg = bajar(f'player_card_backgrounds/{h}_bg.png') if ds else None
        tags = (('bg', f'player_card_backgrounds/{h}_unmax.png'), ('br', f'frames/{h}_unmax_frame.png'))
        if h != 'dynamic': tags += (('dbg', f'player_card_backgrounds/{h}_max.png'), ('dbr', f'frames/{h}_max_frame.png'))
        for tag, ruta in tags:
            im = bg if ds and tag in ('bg', 'dbg') else bajar(ruta)
            guardar(im, caja, f'{nuestro}_{tag}.webp')
        print(nuestro)


if __name__ == '__main__':
    main()
