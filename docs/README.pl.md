# Tw1gss DPI · Polski

[Русский](../README.md) · [English](README.en.md) · [Español](README.es.md) · [Українська](README.uk.md) · [Deutsch](README.de.md)

Tw1gss to darmowe, eksperymentalne lokalne proxy SOCKS5 z własnym silnikiem, bez płatnego serwera. To **nie jest VPN**, nie ukrywa adresu IP i nie gwarantuje obejścia wszystkich ograniczeń. Nie jest jeszcze pełnym zamiennikiem ByeDPI.

## Pobieranie

Wersje próbne i sumy SHA-256 są dostępne w [Releases](https://github.com/olgasakun72-bot/Tw1gssVPN/releases). Kompilacje dla Windows x64, Linux x86-64 i macOS arm64 są niepodpisane; wersja macOS nie jest notaryzowana. APK dla Androida 8 i nowszego ma podpis debugowania i służy do testów. Plik iOS jest **tylko dla symulatora Apple Silicon**, nie jest plikiem IPA dla iPhone. Inne platformy nie są jeszcze dostępne.

## Połączenie

1. Uruchom proxy i zapamiętaj port (domyślnie `1080`).
2. W aplikacji obsługującej SOCKS5 ustaw host `127.0.0.1` i ten port. Inne aplikacje nie są przekierowywane automatycznie.
3. Sprawdź wybraną stronę. Aby się rozłączyć, zatrzymaj proxy i przywróć ustawienia aplikacji.

Na komputerze dostępne są strategie TCP i eksperymentalny SOCKS UDP IPv4; na urządzeniach mobilnych tylko TCP CONNECT i opcjonalny podział pierwszej wysyłki. DNS korzysta z systemu. Inne lokalne aplikacje mogą używać proxy bez uwierzytelnienia. Nie traktuj go jako narzędzia prywatności lub bezpieczeństwa; używaj HTTPS. Obejście blokad nie jest gwarantowane.

## Twigs i języki

Na komputerze dostępna jest kotka Twigs i opcjonalny czat z lokalnym Ollama; obserwacja jest domyślnie wyłączona, a każde sterowanie proxy wymaga potwierdzenia. Angielski interfejs na komputerze jest częściowy, niektóre komunikaty są po rosyjsku. Na urządzeniach mobilnych dostępna jest mała wersja offline: karmienie, głaskanie i zabawa; reakcje resetują się po zamknięciu, pełnej opieki i czatu jeszcze nie ma. Interfejs mobilny obsługuje polski, angielski, rosyjski, hiszpański, ukraiński i niemiecki; inne języki korzystają z angielskiego. To krótki przewodnik; szczegółowa dokumentacja jest na razie po [rosyjsku](../README.md).
