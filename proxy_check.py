"""HTTPS checks through a local SOCKS5 proxy."""
import http.client
import re
import socket
import ssl
from urllib.parse import urlsplit

HOST = "127.0.0.1"
PORT = 1080


def read_exact(sock, count):
    data = b''
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise OSError('Прокси неожиданно закрыл соединение')
        data += chunk
    return data


def check_https(url, proxy_host=HOST, proxy_port=PORT, timeout=8):
    """Send a certificate-verified HTTPS GET via SOCKS5 with remote DNS."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError('Не указан адрес для проверки')
    parts = urlsplit(url.strip())
    if (parts.scheme.lower() != 'https' or not parts.hostname or
            parts.username is not None or parts.password is not None):
        raise ValueError('Введите HTTPS-адрес без имени пользователя и пароля')
    host = parts.hostname.encode('idna')
    if not re.fullmatch(rb'[A-Za-z0-9.-]+', host):
        raise ValueError('Некорректное имя сайта')
    port = parts.port if parts.port is not None else 443
    if not 1 <= port <= 65535 or len(host) > 255:
        raise ValueError('Некорректный адрес или порт')
    path = parts.path or '/'
    if parts.query:
        path += '?' + parts.query
    if not path.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in path):
        raise ValueError('Путь должен содержать только допустимые ASCII-символы URL')
    with socket.create_connection((proxy_host, proxy_port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(b'\x05\x01\x00')
        if read_exact(sock, 2) != b'\x05\x00':
            raise OSError('Прокси не поддерживает SOCKS5 без авторизации')
        sock.sendall(b'\x05\x01\x00\x03' + bytes([len(host)]) + host + port.to_bytes(2, 'big'))
        header = read_exact(sock, 4)
        if header[:1] != b'\x05' or header[1] != 0 or header[2] != 0:
            raise OSError(f'SOCKS5: подключение отклонено (код {header[1]})')
        if header[3] == 1:
            read_exact(sock, 4)
        elif header[3] == 4:
            read_exact(sock, 16)
        elif header[3] == 3:
            read_exact(sock, read_exact(sock, 1)[0])
        else:
            raise OSError('Некорректный ответ SOCKS5')
        read_exact(sock, 2)
        with ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname) as tls:
            host_header = host.decode('ascii') + (f':{port}' if port != 443 else '')
            tls.sendall(f'GET {path} HTTP/1.1\r\nHost: {host_header}\r\nConnection: close\r\nUser-Agent: Tw1gss-DPI-check/1.0\r\n\r\n'.encode('ascii'))
            response = http.client.HTTPResponse(tls)
            response.begin()
            return response.status, response.reason
