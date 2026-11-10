"""Presentation helpers shared by the desktop UI and tests."""
import errno
import socket
import ssl

from settings import parse_port


def brave_command(port):
    """Copyable Windows command for an isolated Brave profile (not executed)."""
    port = parse_port(port)
    return (f'cmd /c start "" "%ProgramFiles%\\BraveSoftware\\Brave-Browser\\Application\\brave.exe" '
            f'--user-data-dir="%TEMP%\\Tw1gss-Brave-{port}" '
            f'--proxy-server="socks5://127.0.0.1:{port}" --disable-quic')


def start_error_message(exc, port):
    if isinstance(exc, OSError) and (exc.errno in (errno.EADDRINUSE, 10048) or getattr(exc, 'winerror', None) == 10048):
        return (f'Порт {port} уже занят. Остановите другую программу, использующую этот порт, '
                'или выберите другой порт в настройках.')
    return str(exc)


def check_error_message(exc):
    if isinstance(exc, ssl.SSLCertVerificationError):
        return ('Не удалось проверить сертификат сайта. Проверьте дату и время Windows и цепочку '
                'сертификатов; причиной также может быть HTTPS-проверка в сети или антивирусе. '
                'Не отключайте проверку сертификатов.\n\n' + str(exc))
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return 'Превышено время ожидания. Проверьте адрес и попробуйте другую стратегию или сеть.'
    return 'Не удалось проверить сайт: ' + str(exc)
