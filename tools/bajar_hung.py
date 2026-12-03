"""Baja la base de datos de hung1001 (con su permiso) a datos/hung/: players.json, player_versions.json, game_versions.json."""
import json, os, time, urllib.request
RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(RAIZ, 'datos', 'hung')
URL = 'https://idluwsifdiyaobidzbbp.supabase.co/rest/v1/'
# clave pública ("anon") que usa la propia página de hung1001 para leer sus datos
KEY = os.environ.get('HUNG_KEY') or open(os.path.join(os.path.dirname(__file__), 'hung_key.txt')).read().strip()

def get(path, rng=None):
    req = urllib.request.Request(URL + path, headers={'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Accept': 'application/json',
                                                      **({'Range': rng, 'Range-Unit': 'items'} if rng else {})})
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
        except Exception as e:
            if intento == 3: raise
            time.sleep(3 * (intento + 1))

def todo(tabla, select, order, paso=1000):
    filas, i = [], 0
    while True:
        lote = get(f'{tabla}?select={select}&order={order}', f'{i}-{i + paso - 1}')
        filas += lote; i += paso
        print(f'  {tabla}: {len(filas)}', flush=True)
        if len(lote) < paso: return filas
        time.sleep(0.3)

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    json.dump(get('game_versions?select=*'), open(os.path.join(OUT, 'game_versions.json'), 'w'), ensure_ascii=False)
    json.dump(todo('players', '*', 'id'), open(os.path.join(OUT, 'players.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(todo('player_versions', 'version_key,player_id,pos,card_type,final_ovr,stats', 'version_key,player_id'),
              open(os.path.join(OUT, 'player_versions.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('listo')
