# Biblioteca privada Steam

Servicio independiente Python 3.12 + SQLite, sin paquetes adicionales. No pertenece al build público Astro. Datos oficiales de ISteamUser, IPlayerService e ISteamUserStats; esquemas español/inglés, progreso personal y porcentajes globales separados en caché.

## Acceso y credenciales

La URL, contraseña inicial y token están **solo** en `/etc/cubiops-steam/access.txt` (root, 0600) y la copia local ignorada `.local/steam-private/access.txt`. No publicar estos archivos. La clave Steam solo está en `/etc/cubiops-steam/settings.json` y `service.env`, protegidos con 0600. No se registra ninguna URL Steam ni ruta privada.

Para actualizar la clave de forma interactiva en el VPS: `sudoedit /etc/cubiops-steam/settings.json`, luego `python3 /opt/cubiops-steam/current/setup_server.py < /dev/null` y `systemctl restart cubiops-steam`. Para revocar el token sustituir READ_API_TOKEN por un token aleatorio nuevo en settings.json y regenerar el env de igual forma. Para cambiar contraseña, generar PASSWORD_SALT y PASSWORD_HASH con la función password_hash (scrypt); no almacenar contraseña plana en settings.json. Eliminar access.txt tras guardar el acceso en un gestor de contraseñas.

## Operación

- Servicio: `systemctl status cubiops-steam`; inicio automático y recuperación on-failure.
- Puerto: exclusivamente 127.0.0.1:3031, detrás de Caddy con TLS.
- Datos: `/var/lib/cubiops-steam/steam.sqlite`. Para backup consistente usar SQLite backup, no copiar solo el archivo mientras WAL está activo.
- Sync incremental cada 6 horas; completa semanal; prioridad FF7 y juegos recientes. Un único worker, 0.65 s mínimo entre peticiones, 3 intentos y timeout. La primera sync puede tardar decenas de minutos según la biblioteca.
- No se puede inferir progreso de datos inaccesibles. El dashboard declara la cobertura y los totales pueden ser parciales hasta completar la sincronización.
- Pruebas: `python -m unittest discover -s private-steam -v`; verificación real `ssh arsys-vps python3 /opt/cubiops-steam/current/verify_server.py`.

## Actualización y rollback

Subir app.py y web/ a una nueva carpeta bajo `/opt/cubiops-steam/releases/`. Cambiar el enlace `current` a esa versión y reiniciar **solo** cubiops-steam. Para revertir, devolver el enlace a la versión anterior y reiniciar el mismo servicio. La base SQLite y credenciales permanecen fuera del código. No ejecutar el deploy público de CubiOps para esta plataforma: reemplazaría el bloque de Caddy del dominio secundario. El instalador conserva backups de Caddy en `/etc/cubiops-steam/Caddyfile-*`; solo recarga Caddy después de validar.

## API e IA

API de solo lectura bajo la URL privada + `/api/`. OpenAPI disponible en `/api/openapi.json`, autenticado. Usar `Authorization: Bearer <READ_API_TOKEN>`; la clave Steam nunca se usa como credencial cliente. La sesión web no permite escribir en Steam; el POST de sync solo refresca la caché.

Para conectar ChatGPT mediante una integración que soporte OpenAPI y Bearer: importar el esquema autenticado y guardar exclusivamente READ_API_TOKEN como secreto de la integración. Si se usa MCP, crear un adaptador de lectura que consulte estos endpoints con ese token. No hay servidor MCP ni integración ChatGPT instalada todavía.

Documentación oficial: https://partner.steamgames.com/doc/webapi/ISteamUserStats , https://partner.steamgames.com/doc/webapi/IPlayerService , https://partner.steamgames.com/doc/webapi/ISteamUser .
