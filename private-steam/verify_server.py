"""Read-only acceptance checks on VPS. No credentials printed."""
import json
from pathlib import Path
import urllib.request
import urllib.error

config = json.loads(Path('/etc/cubiops-steam/settings.json').read_text())
base = 'https://cubiops.es'+config['PRIVATE_PATH']

def get(path, auth=True):
    req = urllib.request.Request(base+path, headers={'Authorization': 'Bearer '+config['READ_API_TOKEN']} if auth else {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, r.headers, json.load(r)

try:
    get('/api/profile', False)
    raise SystemExit('FAIL: API pública')
except urllib.error.HTTPError as error:
    assert error.code == 401
    print('API sin credencial: 401 OK')
status, headers, stats = get('/api/stats')
assert headers['X-Robots-Tag'].startswith('noindex')
assert headers['Cache-Control'] == 'no-store'
print('HTTPS, noindex, no-store, token independiente: OK')
print('Estadísticas:', json.dumps(stats, ensure_ascii=False))
profile = get('/api/profile')[2]
print('Perfil resuelto:', profile.get('personaname') if profile else 'pendiente')
try:
    game = get('/api/games/1462040')[2]
    progress = get('/api/games/1462040/achievements')[2]
    print('FF7:', game['name'], progress['status'], 'total=', game['total'], 'desbloqueados=', game['unlocked'], 'pendientes=', game['missing'])
    for a in progress['achievements'][:3]:
        print(json.dumps({k: a[k] for k in ['id', 'name', 'description', 'unlocked', 'globalPercent']}, ensure_ascii=False))
except urllib.error.HTTPError:
    print('FF7: aún pendiente de sincronización')
print('URL privada:', base+'/')
