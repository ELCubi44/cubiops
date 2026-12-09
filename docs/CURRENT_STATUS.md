# Estado actual — CubiOps

## 2026-12-09 — Biblioteca privada de Steam

- Servicio independiente implementado en `private-steam/`, Python 3.12 y SQLite, puerto localhost 3031; desplegado en el VPS actual mediante SSH configurado.
- Acceso y credenciales solo en archivo local ignorado `.local/steam-private/access.txt` y `/etc/cubiops-steam/access.txt`. No publicar URL en este documento, sitemap o robots.
- Autenticación scrypt, cookie Secure/HttpOnly/SameSite, limitación de intentos, token API independiente, noindex y CSP. Steam key solo en servidor.
- Validación real: perfil ELCubi44 resuelto, 296 juegos; FF7 Remake (1462040): 63 logros, 39 desbloqueados y 24 pendientes. Prueba UI escritorio/móvil con filtros y logout correcta.
- Primera sincronización completa todavía en curso al entregar; no interpretar totales parciales como completos. Sincronización incremental cada 6 h y completa semanal.
- Comprobaciones: 4 pruebas Python, 18 pruebas existentes, lint de JS privado, check Astro y build correctos. Lint global bloqueado por 3 errores previos `Buffer` en `scripts/extract-logo.mjs`, fuera del servicio nuevo.
- No se modificaron los cambios locales previos de scripts/deploy-server.ps1 y scripts/rollback-server.ps1.
- Mantenimiento, OpenAPI, actualización y rollback: `private-steam/README.md`. No usar el deploy público para esta plataforma privada.

Última actualización: 2026-09-15

## Ahora

- Rama `main`. Web v1.6.0. Logo de Corteya: solo el símbolo, sin texto.
- Home más corta: proyectos al inicio, menos texto explicativo.
- Correo público: `contacto@cubiops.com`.

## Pendiente

- Analítica (Plausible) opcional.
- Más casos solo con permiso real.

## No hacer

- No tocar `miapi` (8080) ni Barber Shop Haf en este deploy.
- No inventar testimonios ni cifras.
