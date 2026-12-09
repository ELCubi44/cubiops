"""Root installer; patch only the cubiops.es virtual host, validate before reload."""
from pathlib import Path
import datetime
import json
import subprocess

def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)

settings = json.loads(Path('/etc/cubiops-steam/settings.json').read_text())
for path in Path('/opt/cubiops-steam/current').resolve().rglob('*'):
    path.chmod(0o755 if path.is_dir() else 0o644)
base = settings['PRIVATE_PATH']
run('id', 'cubiops-steam') if subprocess.run(['id', 'cubiops-steam'], capture_output=True).returncode == 0 else run('useradd', '--system', '--home', '/var/lib/cubiops-steam', '--shell', '/usr/sbin/nologin', 'cubiops-steam')
Path('/var/lib/cubiops-steam').mkdir(exist_ok=True)
run('chown', 'cubiops-steam:cubiops-steam', '/var/lib/cubiops-steam')
unit = '''[Unit]
Description=Private Steam library
After=network-online.target
Wants=network-online.target
[Service]
User=cubiops-steam
Group=cubiops-steam
WorkingDirectory=/opt/cubiops-steam/current
EnvironmentFile=/etc/cubiops-steam/service.env
ExecStart=/usr/bin/python3 /opt/cubiops-steam/current/app.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/cubiops-steam
UMask=0077
[Install]
WantedBy=multi-user.target
'''
Path('/etc/systemd/system/cubiops-steam.service').write_text(unit)
caddy = Path('/etc/caddy/Caddyfile')
original = caddy.read_text()
label = 'www.cubiops.com, cubiops.es, www.cubiops.es {'
startmark, endmark = '# BEGIN PRIVATE STEAM', '# END PRIVATE STEAM'
block = f'''{startmark}
cubiops.es {{
    @private path {base} {base}/*
    handle @private {{
        @bare path {base}
        redir @bare {base}/ 308
        reverse_proxy 127.0.0.1:3031
    }}
    handle {{
        redir https://cubiops.com{{uri}} 301
    }}
}}
{endmark}'''
if startmark in original:
    a = original.index(startmark)
    b = original.index(endmark) + len(endmark)
    changed = original[:a] + block + original[b:]
elif label in original:
    changed = original.replace(label, 'www.cubiops.com, www.cubiops.es {', 1)+'\n'+block+'\n'
else:
    raise SystemExit('Virtual host inesperado: no se modifica Caddy.')
backup = Path('/etc/cubiops-steam') / ('Caddyfile-'+datetime.datetime.now().strftime('%Y%m%d%H%M%S'))
backup.write_text(original)
backup.chmod(0o600)
caddy.write_text(changed)
check = subprocess.run(['caddy', 'validate', '--config', str(caddy)], capture_output=True)
if check.returncode:
    caddy.write_text(original)
    raise SystemExit('Validación fallida: configuración anterior restaurada.')
run('systemctl', 'daemon-reload')
run('systemctl', 'enable', '--now', 'cubiops-steam')
run('systemctl', 'restart', 'cubiops-steam')
run('systemctl', 'reload', 'caddy')
print('Servicio instalado; Caddy recargado sin reiniciar otras aplicaciones.')
