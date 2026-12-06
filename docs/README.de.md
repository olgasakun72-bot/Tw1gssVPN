# Tw1gss DPI · Deutsch

[Русский](../README.md) · [English](README.en.md) · [Español](README.es.md) · [Українська](README.uk.md) · [Polski](README.pl.md)

Tw1gss ist ein kostenloser experimenteller lokaler SOCKS5-Proxy mit eigener Engine und ohne kostenpflichtigen Server. Er ist **kein VPN**, verbirgt die IP nicht und garantiert keine Umgehung aller Sperren. Er ist noch kein vollständiger Ersatz für ByeDPI.

## Download

Vorabversionen und SHA-256-Prüfsummen stehen unter [Releases](https://github.com/olgasakun72-bot/Tw1gssVPN/releases). Desktop-Builds für Windows x64, Linux x86-64 und macOS arm64 sind nicht signiert; macOS ist nicht notarisiert. Das APK für Android 8 oder neuer ist debug-signiert und nur zum Testen gedacht. Die iOS-Datei ist **nur für den Apple-Silicon-Simulator**, keine iPhone-IPA. Andere Plattformen sind noch nicht verfügbar.

## Verbinden

1. Proxy starten und den Port notieren (Standard `1080`).
2. In einer SOCKS5-fähigen App den Host `127.0.0.1` und diesen Port einstellen. Andere Apps werden nicht automatisch umgeleitet.
3. Die gewünschte Website testen. Zum Trennen den Proxy stoppen und die App-Einstellungen zurücksetzen.

Desktop bietet TCP-Strategien und experimentelles SOCKS-UDP für IPv4; mobil gibt es nur TCP CONNECT und optionale Aufteilung der ersten Sendung. DNS verwendet den System-Resolver. Andere lokale Apps können den Proxy ohne Anmeldung nutzen. Nicht als Datenschutz- oder Sicherheitswerkzeug verstehen; HTTPS verwenden. Keine Methode garantiert eine Umgehung.

## Oberfläche

Seit 0.4.0 ist die Desktop-Oberfläche eine Webseite (HTML/CSS/JS) in einem System-WebView; die Python-Engine liefert sie ausschließlich über die lokale Adresse 127.0.0.1. Das Haustier ist entfernt. Die linke Leiste enthält Start, Server, Einstellungen und Hilfe; die Kapsel oben wählt einen Server, der große runde Knopf verbindet.