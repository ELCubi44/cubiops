"""Single-user Steam library. Python 3.12+, standard library only."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(os.environ.get('STEAM_DATA', './data'))
BASE = os.environ.get('PRIVATE_PATH', '')
ORIGIN = 'https://cubiops.es'
LOCK = threading.Lock()
CALL_LOCK = threading.Lock()
last_call = 0.0
sessions = {}
attempts = {}
sync_state = {'running': False, 'error': None, 'updated': None}


@contextmanager
def db():
    c = sqlite3.connect(DATA / 'steam.sqlite', timeout=30)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT, updated REAL)')
    try:
        with c:
            yield c
    finally:
        c.close()


def cached(key):
    with db() as c:
        row = c.execute('SELECT value,updated FROM cache WHERE key=?', (key,)).fetchone()
    return (json.loads(row[0]), row[1]) if row else (None, 0)


def save(key, value):
    with db() as c:
        c.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)', (key, json.dumps(value), time.time()))


def steam(interface, method, version='v1', **params):
    global last_call
    key = os.environ.get('STEAM_API_KEY', '')
    if not key:
        raise RuntimeError('Falta configurar STEAM_API_KEY en el servidor.')
    # Never log request URLs: the official API requires the key as a parameter.
    query = urllib.parse.urlencode(dict(key=key, **params))
    url = f'https://api.steampowered.com/{interface}/{method}/{version}/?{query}'
    for attempt in range(3):
        with CALL_LOCK:
            time.sleep(max(0, 0.65 - (time.monotonic() - last_call)))
            last_call = time.monotonic()
        try:
            with urllib.request.urlopen(url, timeout=25) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f'Steam no permite consultar estos datos (HTTP {error.code}).') from None
        except (OSError, ValueError):
            pass
        time.sleep(2 ** attempt)
    raise RuntimeError('Steam no responde; se conservan los datos anteriores.')


def sync_game(appid, steamid):
    static, age = cached(f'schema:{appid}')
    try:
        if static is None or time.time() - age > 30 * 86400:
            en = steam('ISteamUserStats', 'GetSchemaForGame', 'v2', appid=appid, l='english').get('game', {})
            es = steam('ISteamUserStats', 'GetSchemaForGame', 'v2', appid=appid, l='spanish').get('game', {})
            if not en:
                raise RuntimeError('Steam no ha proporcionado el esquema de este juego.')
            english = {a['name']: a for a in en.get('availableGameStats', {}).get('achievements', [])}
            spanish = {a['name']: a for a in es.get('availableGameStats', {}).get('achievements', [])}
            static = [dict(a, **{k: v for k, v in spanish.get(name, {}).items() if v}) for name, a in english.items()]
            save(f'schema:{appid}', static)
        if not static:
            save(f'progress:{appid}', {'status': 'no_achievements', 'achievements': [], 'updated': time.time()})
            return
        world, world_age = cached(f'global:{appid}')
        if not world or time.time() - world_age > 7 * 86400:
            raw = steam('ISteamUserStats', 'GetGlobalAchievementPercentagesForApp', 'v2', gameid=appid)
            items = raw.get('achievementpercentages', {}).get('achievements', [])
            if isinstance(items, dict):
                items = list(items.values())
            world = {a['name']: a['percent'] for a in items if isinstance(a, dict)}
            save(f'global:{appid}', world)
        player = steam('ISteamUserStats', 'GetPlayerAchievements', steamid=steamid, appid=appid, l='spanish').get('playerstats', {})
        if not player.get('success'):
            raise RuntimeError('Progreso no disponible: comprueba la privacidad del perfil.')
        unlocked = {a['apiname']: a for a in player.get('achievements', [])}
        achievements = [dict(id=a['name'], name=a.get('displayName', a['name']), description=a.get('description') or unlocked.get(a['name'], {}).get('description', ''),
                             hidden=bool(a.get('hidden')), icon=a.get('icon', '').replace('http://', 'https://'), iconGray=a.get('icongray', '').replace('http://', 'https://'),
                             unlocked=bool(unlocked.get(a['name'], {}).get('achieved')),
                             unlockedAt=unlocked.get(a['name'], {}).get('unlocktime') or None,
                             globalPercent=float(world[a['name']]) if a['name'] in world else None) for a in static]
        save(f'progress:{appid}', {'status': 'ok', 'achievements': achievements, 'updated': time.time()})
    except (RuntimeError, ValueError, KeyError, TypeError) as error:
        old, _ = cached(f'progress:{appid}')
        save(f'progress:{appid}', dict(old or {'achievements': []}, status='unavailable', error=str(error), attempted=time.time()))


def sync(appid=None, full=False):
    if not LOCK.acquire(blocking=False):
        return
    sync_state.update(running=True, error=None)
    try:
        resolved = steam('ISteamUser', 'ResolveVanityURL', vanityurl='ELCubi44')['response']
        steamid = resolved.get('steamid')
        if not steamid:
            raise RuntimeError('No se pudo resolver el perfil ELCubi44.')
        profile = steam('ISteamUser', 'GetPlayerSummaries', 'v2', steamids=steamid)['response']['players']
        save('profile', profile[0] if profile else {})
        if appid:
            owned, _ = cached('owned')
            if appid not in [g['appid'] for g in owned or []]:
                raise RuntimeError('El juego no aparece en la biblioteca sincronizada.')
            sync_game(appid, steamid)
        else:
            owned = steam('IPlayerService', 'GetOwnedGames', steamid=steamid, include_appinfo=1, include_played_free_games=1)['response']
            if 'games' not in owned:
                raise RuntimeError('Biblioteca no disponible. Revisa la privacidad de los detalles de juegos en Steam.')
            save('owned', owned['games'])
            recent = steam('IPlayerService', 'GetRecentlyPlayedGames', steamid=steamid)['response'].get('games', [])
            save('recent', recent)
            recent_ids = {g['appid'] for g in recent}
            games = sorted(owned['games'], key=lambda g: (g['appid'] != 1462040, g['appid'] not in recent_ids, -g.get('rtime_last_played', 0)))
            for game in games:
                _, updated = cached(f"progress:{game['appid']}")
                if full or time.time() - updated > 86400 or game['appid'] in recent_ids:
                    sync_game(game['appid'], steamid)
            save('last_sync', time.time())
        sync_state['updated'] = time.time()
    except (RuntimeError, KeyError, IndexError, ValueError, TypeError):
        sync_state['error'] = 'Sincronización incompleta. Revisa la clave de Steam y la privacidad del perfil; se conserva la caché.'
    finally:
        sync_state['running'] = False
        LOCK.release()


def games():
    owned, _ = cached('owned')
    result = []
    for g in owned or []:
        p, _ = cached(f"progress:{g['appid']}")
        p = p or {'status': 'pending', 'achievements': []}
        a = p['achievements']
        total, done = len(a), sum(x['unlocked'] for x in a)
        known = p['status'] in ('ok', 'no_achievements')
        result.append(dict(g, status=p['status'], total=total if known else None, unlocked=done if known else None,
                           missing=total-done if known else None, progress=round(100*done/total, 1) if known and total else None,
                           updated=p.get('updated'), lastAchievement=max((x['unlockedAt'] or 0 for x in a), default=0),
                           cover=f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{g['appid']}/header.jpg"))
    return result


def stats():
    gs = games()
    known = [g for g in gs if g['status'] == 'ok']
    return dict(games=len(gs), hours=round(sum(g.get('playtime_forever', 0) for g in gs)/60, 1),
                unlocked=sum(g['unlocked'] for g in known), missing=sum(g['missing'] for g in known),
                completed=sum(g['progress'] == 100 for g in known),
                average=round(sum(g['progress'] for g in known)/len(known), 1) if known else None,
                coverage=len(known), unavailable=sum(g['status'] in ('pending', 'unavailable') for g in gs),
                sync=sync_state.copy(), lastSync=cached('last_sync')[0], configured=bool(os.environ.get('STEAM_API_KEY')))


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Secret path, credentials and personal data never enter request logs.

    def send(self, code, body, content_type='application/json', cookie=None):
        raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        for key, value in {'Content-Type': content_type+'; charset=utf-8', 'Cache-Control': 'no-store',
                           'X-Robots-Tag': 'noindex, nofollow, noarchive', 'Referrer-Policy': 'no-referrer',
                           'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
                           'Content-Security-Policy': "default-src 'self'; img-src 'self' https://*.steamstatic.com https://steamcdn-a.akamaihd.net https://*.steamcdn-a.akamaihd.net https://*.akamai.steamstatic.com https://avatars.steamstatic.com; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}.items():
            self.send_header(key, value)
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def session(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except Exception:
            return False
        token = cookie.get('steam_session')
        return bool(token and sessions.get(token.value, 0) > time.time())

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch()

    def dispatch(self):
        parsed = urllib.parse.urlsplit(self.path)
        if not BASE or not parsed.path.startswith(BASE+'/'):
            return self.send(404, {'error': 'No encontrado'})
        route = parsed.path[len(BASE):]
        if self.command == 'POST':
            if self.headers.get('Origin') != ORIGIN:
                return self.send(403, {'error': 'Origen no permitido'})
            if int(self.headers.get('Content-Length', 0)) > 4096:
                return self.send(413, {'error': 'Solicitud demasiado grande'})
        if route == '/login' and self.command == 'POST':
            ip = self.headers.get('X-Forwarded-For', self.client_address[0]).split(',')[0].strip()
            count, expiry = attempts.get(ip, (0, 0))
            if expiry < time.time():
                count = 0
            if count >= 5:
                return self.send(429, {'error': 'Espera 15 minutos antes de volver a intentarlo.'})
            attempts[ip] = (count+1, time.time()+900)
            try:
                data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                valid = hmac.compare_digest(password_hash(str(data.get('password', '')), os.environ['PASSWORD_SALT']), os.environ['PASSWORD_HASH'])
            except (ValueError, KeyError):
                valid = False
            if not valid:
                return self.send(401, {'error': 'Contraseña incorrecta'})
            token = secrets.token_urlsafe(32)
            sessions[token] = time.time()+12*3600
            attempts.pop(ip, None)
            return self.send(200, {'ok': True}, cookie=f'steam_session={token}; Secure; HttpOnly; SameSite=Strict; Path={BASE}/; Max-Age=43200')
        if route in ('/login', '/login.js', '/style.css') and self.command == 'GET':
            return self.asset(route)
        is_api = route.startswith('/api/')
        token = os.environ.get('READ_API_TOKEN', '')
        bearer = self.headers.get('Authorization', '').removeprefix('Bearer ')
        api_auth = bool(token and hmac.compare_digest(bearer, token))
        if not self.session() and not (is_api and self.command == 'GET' and api_auth):
            if is_api or self.command == 'POST':
                return self.send(401, {'error': 'Autenticación requerida'})
            self.send_response(303)
            self.send_header('Location', BASE+'/login')
            self.send_header('X-Robots-Tag', 'noindex, nofollow')
            self.end_headers()
            return
        if self.command == 'POST':
            if route == '/logout':
                cookie = SimpleCookie(self.headers.get('Cookie', ''))
                if cookie.get('steam_session'):
                    sessions.pop(cookie['steam_session'].value, None)
                return self.send(200, {'ok': True}, cookie=f'steam_session=; Secure; HttpOnly; SameSite=Strict; Path={BASE}/; Max-Age=0')
            if route.startswith('/sync/') and route[6:].isdigit():
                threading.Thread(target=sync, args=(int(route[6:]),), daemon=True).start()
                return self.send(202, {'ok': True})
            return self.send(405, {'error': 'Operación no permitida'})
        if is_api:
            return self.api(route, urllib.parse.parse_qs(parsed.query))
        return self.asset(route)

    def asset(self, route):
        names = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
                 '/style.css': ('style.css', 'text/css'), '/login': ('login.html', 'text/html'),
                 '/login.js': ('login.js', 'text/javascript')}
        if route not in names:
            return self.send(404, {'error': 'No encontrado'})
        name, kind = names[route]
        return self.send(200, (Path(__file__).parent/'web'/name).read_text(encoding='utf-8'), kind)

    def api(self, route, query):
        if route == '/api/profile':
            return self.send(200, cached('profile')[0])
        if route == '/api/stats':
            return self.send(200, stats())
        if route == '/api/openapi.json':
            paths = ['/profile', '/games', '/games/search', '/games/{appid}', '/games/{appid}/achievements', '/games/{appid}/achievements/missing', '/games/{appid}/achievements/completed', '/completed-games', '/stats', '/recent-achievements']
            return self.send(200, {'openapi': '3.0.3', 'info': {'title': 'Steam privado', 'version': '1.0.0'}, 'servers': [{'url': ORIGIN+BASE}], 'security': [{'bearer': []}], 'components': {'securitySchemes': {'bearer': {'type': 'http', 'scheme': 'bearer'}}}, 'paths': {'/api'+p: {'get': dict(responses={'200': {'description': 'Datos de la caché Steam'}, '401': {'description': 'Token requerido'}}, **({'parameters': [{'name': 'appid', 'in': 'path', 'required': True, 'schema': {'type': 'integer'}}]} if '{appid}' in p else {}))} for p in paths}})
        gs = games()
        if route == '/api/completed-games':
            return self.send(200, [g for g in gs if g['progress'] == 100])
        if route == '/api/recent-achievements':
            recent = []
            for g in gs:
                p, _ = cached(f"progress:{g['appid']}")
                recent.extend(dict(a, appid=g['appid'], game=g['name']) for a in (p or {}).get('achievements', []) if a['unlocked'])
            return self.send(200, sorted(recent, key=lambda a: a['unlockedAt'] or 0, reverse=True)[:30])
        if route in ('/api/games', '/api/games/search'):
            q = query.get('q', [''])[0].casefold()
            return self.send(200, [g for g in gs if q in g['name'].casefold()])
        parts = route.split('/')
        if len(parts) >= 4 and parts[2] == 'games' and parts[3].isdigit():
            appid = int(parts[3])
            game = next((g for g in gs if g['appid'] == appid), None)
            if game is None:
                return self.send(404, {'error': 'Juego no encontrado'})
            if len(parts) == 4:
                return self.send(200, game)
            if parts[4] == 'achievements':
                p, _ = cached(f'progress:{appid}')
                p = p or {'status': 'pending', 'achievements': []}
                if len(parts) == 6 and parts[5] in ('missing', 'completed'):
                    p = dict(p, achievements=[a for a in p['achievements'] if a['unlocked'] == (parts[5] == 'completed')])
                return self.send(200, p)
        self.send(404, {'error': 'No encontrado'})


def scheduler():
    while True:
        _, updated = cached('full_sync')
        full = time.time()-updated > 7*86400
        if os.environ.get('STEAM_API_KEY'):
            sync(full=full)
            if full and not sync_state['error']:
                save('full_sync', True)
        time.sleep(6*3600)


class PrivateServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # Avoid traceback request details in production logs.


if __name__ == '__main__':
    if len(BASE.strip('/')) < 32 or not os.environ.get('PASSWORD_HASH') or not os.environ.get('READ_API_TOKEN'):
        raise SystemExit('Configura ruta privada, contraseña y token antes de arrancar.')
    DATA.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=scheduler, daemon=True).start()
    PrivateServer(('127.0.0.1', int(os.environ.get('STEAM_PORT', '3031'))), Handler).serve_forever()
