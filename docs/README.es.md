# Tw1gss DPI · Español

[Русский](../README.md) · [English](README.en.md) · [Українська](README.uk.md) · [Deutsch](README.de.md) · [Polski](README.pl.md)

Tw1gss es un proxy SOCKS5 local, gratuito y experimental con motor propio, sin servidor de pago. **No es una VPN**, no oculta la IP y no garantiza el acceso ante todas las restricciones. Aún no sustituye completamente a ByeDPI.

## Descarga

Los archivos y las sumas SHA-256 están en [Releases](https://github.com/olgasakun72-bot/Tw1gssVPN/releases). Desde 0.4.0 las versiones son **solo para PC**: Windows x64, Linux x86-64 y macOS arm64, todas sin firmar; macOS no está notarizado. Las fuentes móviles siguen en `mobile/` y se compilan a mano con el workflow Mobile previews, pero todavía no forman parte de una versión numerada.

## Conexión

1. Inicia el proxy y comprueba el puerto (por defecto `1080`).
2. En una aplicación compatible con SOCKS5 configura el servidor `127.0.0.1` y ese puerto. Las demás aplicaciones no se redirigen automáticamente.
3. Prueba la página deseada. Para desconectar, detén el proxy y restaura la configuración de la aplicación.

Escritorio incluye estrategias TCP y SOCKS UDP IPv4 experimental; móvil solo admite TCP CONNECT y división opcional del primer envío. El DNS lo resuelve el sistema. Otras aplicaciones locales pueden usar el proxy sin autenticación. No es una herramienta de privacidad o seguridad; usa HTTPS. No se garantiza ningún bypass.

## Interfaz

Desde 0.4.0 la interfaz de escritorio es una página web (HTML/CSS/JS) dentro de un WebView del sistema; el motor de Python la sirve solo en la dirección local 127.0.0.1. La mascota ya no existe. El panel izquierdo tiene Inicio, Servidores, Ajustes y Ayuda; la cápsula superior elige el servidor y el botón redondo grande conecta.