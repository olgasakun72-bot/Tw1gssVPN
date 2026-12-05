# Tw1gss DPI · English

[Русский](../README.md) · [Español](README.es.md) · [Українська](README.uk.md) · [Deutsch](README.de.md) · [Polski](README.pl.md)

Tw1gss is a free experimental local SOCKS5 proxy with its own engine and no paid server. It is **not a VPN**, does not hide your IP, and cannot guarantee access through every restriction. It is not yet a complete replacement for ByeDPI.

## Download

Get preview files and SHA-256 checksums from [Releases](https://github.com/olgasakun72-bot/Tw1gssVPN/releases). Windows x64, Linux x86-64 and macOS arm64 are unsigned desktop builds; macOS is not notarized. The Android APK is debug-signed and for testing, Android 8+. The iOS file is **only for an Apple Silicon simulator**, not an iPhone IPA. Other platforms are not yet available.

## Connect

1. Start the proxy and note its port (default `1080`).
2. In a SOCKS5-capable app, configure host `127.0.0.1` and that port. Apps without SOCKS5 are not automatically redirected.
3. Check the site you want to use. Stop the proxy and restore your app settings to disconnect.

Desktop has TCP strategies and experimental IPv4 SOCKS UDP; mobile currently has TCP CONNECT and optional first-send splitting only. DNS is resolved by the operating system. The unauthenticated local proxy can be used by other local apps. Avoid treating it as a privacy or security tool; use HTTPS. None of the methods guarantees bypass.

## Twigs and languages

Desktop has the Twigs pet and optional local Ollama chat; observation is off by default and proxy control requires confirmation. The desktop English interface is partial: some notices remain Russian. Mobile has a small offline feed/pet/play preview; reactions reset on closing and full care and chat are not yet ported. Mobile interface languages: English, Russian, Spanish, Ukrainian, German and Polish; other languages fall back to English. This is a short guide; the detailed documentation is currently in [Russian](../README.md).
