"""Run as root, optionally feed the Steam key via stdin. Never prints secrets."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys

root = Path('/etc/cubiops-steam')
root.mkdir(mode=0o700, exist_ok=True)
config = root / 'settings.json'
if config.exists():
    settings = json.loads(config.read_text())
else:
    password = secrets.token_urlsafe(24)
    salt = secrets.token_hex(16)
    settings = dict(PRIVATE_PATH='/' + secrets.token_hex(24), PASSWORD_SALT=salt,
                    PASSWORD_HASH=hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex(),
                    READ_API_TOKEN=secrets.token_urlsafe(40), STEAM_DATA='/var/lib/cubiops-steam', STEAM_PORT='3031')
    access = root / 'access.txt'
    access.write_text('URL: https://cubiops.es'+settings['PRIVATE_PATH']+'/\nContraseña: '+password+'\nToken API: '+settings['READ_API_TOKEN']+'\n')
    access.chmod(0o600)
key = sys.stdin.read().strip()
if key:
    settings['STEAM_API_KEY'] = key
config.write_text(json.dumps(settings))
config.chmod(0o600)
env = root / 'service.env'
env.write_text('\n'.join(f'{k}={v}' for k, v in settings.items())+'\n')
env.chmod(0o600)
print('Configuración privada guardada.')
