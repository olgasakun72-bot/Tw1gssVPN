# Tw1gss DPI · Español

[Русский](../README.md) · [English](README.en.md) · [Українська](README.uk.md) · [Deutsch](README.de.md) · [Polski](README.pl.md)

Tw1gss es un proxy SOCKS5 local, gratuito y experimental con motor propio, sin servidor de pago. **No es una VPN**, no oculta la IP y no garantiza el acceso ante todas las restricciones. Aún no sustituye completamente a ByeDPI.

## Descarga

Las versiones preliminares y sus sumas SHA-256 están en [Releases](https://github.com/olgasakun72-bot/Tw1gssVPN/releases). Hay compilaciones de escritorio para Windows x64, Linux x86-64 y macOS arm64 sin firmar; macOS no está notarizado. El APK para Android 8 o posterior tiene firma de depuración y es solo para pruebas. El archivo de iOS es **solo para el simulador Apple Silicon**, no es un IPA para iPhone. Las demás plataformas aún no están disponibles.

## Conexión

1. Inicia el proxy y comprueba el puerto (por defecto `1080`).
2. En una aplicación compatible con SOCKS5 configura el servidor `127.0.0.1` y ese puerto. Las demás aplicaciones no se redirigen automáticamente.
3. Prueba la página deseada. Para desconectar, detén el proxy y restaura la configuración de la aplicación.

Escritorio incluye estrategias TCP y SOCKS UDP IPv4 experimental; móvil solo admite TCP CONNECT y división opcional del primer envío. El DNS lo resuelve el sistema. Otras aplicaciones locales pueden usar el proxy sin autenticación. No es una herramienta de privacidad o seguridad; usa HTTPS. No se garantiza ningún bypass.

## Twigs e idiomas

Escritorio incluye la mascota Twigs y chat opcional mediante Ollama local; la observación está desactivada por defecto y controlar el proxy requiere confirmación. El inglés de escritorio es parcial y algunos avisos siguen en ruso. En móvil hay una pequeña prueba sin conexión para alimentar, acariciar y jugar; las reacciones se reinician al cerrar y el cuidado completo y el chat aún no están disponibles. La interfaz móvil está en español, inglés, ruso, ucraniano, alemán y polaco; otros idiomas usan inglés. Esta es una guía resumida; la documentación detallada está en [ruso](../README.md).
