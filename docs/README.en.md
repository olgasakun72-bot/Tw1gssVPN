# Tw1gss DPI · English

[Русский](../README.md) · [Español](README.es.md) · [Українська](README.uk.md) · [Deutsch](README.de.md) · [Polski](README.pl.md)

Tw1gss is a free experimental local SOCKS5 proxy with its own engine and no paid server. It is **not a VPN**, does not hide your IP, and cannot guarantee access through every restriction. It is not yet a complete replacement for ByeDPI.

## Download

Get the files and SHA-256 checksums from [Releases](https://github.com/olgasakun72-bot/Tw1gssVPN/releases). Since 0.4.0 releases are **PC only**: Windows x64, Linux x86-64 and macOS arm64, all unsigned desktop builds; macOS is not notarized. The mobile sources stay in `mobile/` and are built by hand with the Mobile previews workflow, but they are not part of a numbered release yet.

## Connect

1. Start the proxy and note its port (default `1080`).
2. In a SOCKS5-capable app, configure host `127.0.0.1` and that port. Apps without SOCKS5 are not automatically redirected.
3. Check the site you want to use. Stop the proxy and restore your app settings to disconnect.

Desktop has TCP strategies and experimental IPv4 SOCKS UDP; mobile currently has TCP CONNECT and optional first-send splitting only. DNS is resolved by the operating system. The unauthenticated local proxy can be used by other local apps. Avoid treating it as a privacy or security tool; use HTTPS. None of the methods guarantees bypass.

## Version 0.5.0

- Latency is cached in `latency.json`: a restart sends no probes at all, values are refreshed at most every five minutes, and a full sweep runs at most every thirty minutes.
- State polling is adaptive (1 s while connecting, 3 s when idle, 15 s in a minimised window or in the new "Economy" mode), and pings start only while the region list is open.
- The 83-region catalogue ships inside the build (`ui/servers.json`), so our servers are always listed — even on first launch and offline. Supabase still refreshes it when reachable and never touches your own servers.
- The interface gained liquid glass panels (`backdrop-filter`), slow background glows, springy presses, staggered list rows, a progress ring around the round button and a bottom dock on narrow windows. Motion can be turned off in Settings.
- Architecture and design notes: [ARCHITECTURE.md](ARCHITECTURE.md) (Russian).

## Interface

Since 0.4.0 the desktop interface is a web page (HTML/CSS/JS) shown in a system WebView, with the Python proxy engine serving it over loopback HTTP on 127.0.0.1 only. The pet is gone. The left panel has Home, Servers, Settings and Help; the capsule at the top picks a server; the big round button connects. The partial English translation still covers only part of the window.