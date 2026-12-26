#!/usr/bin/env python3
"""Односторонняя передача файлов на рабочий стол через локальную сеть."""

import argparse
import hmac
import ipaddress
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from qr_display import write_connection_page

WEB_DIR = Path(__file__).resolve().parent / 'web'



def desktop_dir():
    try:
        result = subprocess.run(['xdg-user-dir', 'DESKTOP'], check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                universal_newlines=True)
        directory = Path(result.stdout.strip())
        if directory.is_absolute() and directory != Path.home():
            return directory
    except (OSError, subprocess.CalledProcessError):
        pass
    for name in ('Рабочий стол', 'Desktop'):
        directory = Path.home() / name
        if directory.is_dir():
            return directory
    return Path.home() / 'Desktop'


def upload_name(path):
    name = unquote(path[len('/upload/'):], errors='strict')
    if (name in ('', '.', '..') or '/' in name or '\\' in name
            or any(ord(char) < 32 or ord(char) == 127 for char in name)
            or len(name.encode('utf-8')) > 255):
        raise ValueError('Недопустимое имя файла')
    return name


def publish_file(temp, directory, name):
    original = Path(name)
    target = directory / name
    for number in range(10000):
        try:
            os.link(str(temp), str(target))
            return target.name
        except FileExistsError:
            suffix = original.suffix.encode('utf-8')[:100].decode('utf-8', errors='ignore')
            marker = ' ({})'.format(number + 1) + suffix
            length = 255 - len(marker.encode('utf-8'))
            stem = original.stem.encode('utf-8')[:length].decode('utf-8', errors='ignore')
            target = directory / (stem + marker)
    raise OSError('Слишком много файлов с одинаковым именем')


class UploadHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(120)

    def reply(self, code, data, content_type='application/json; charset=utf-8'):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json_reply(self, code, data):
        self.reply(code, json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in self.server.assets:
            data, content_type = self.server.assets[path]
            self.reply(200, data, content_type)
        else:
            self.json_reply(404, {'error': 'Страница не найдена'})

    def do_PUT(self):
        if self.server.code is not None and not hmac.compare_digest(
                self.headers.get('X-Upload-Code', '').encode('utf-8'),
                self.server.code.encode('utf-8')):
            self.json_reply(403, {'error': 'Неверный код доступа'})
            return
        path = urlsplit(self.path).path
        if not path.startswith('/upload/'):
            self.json_reply(404, {'error': 'Страница не найдена'})
            return
        try:
            name = upload_name(path)
            lengths = self.headers.get_all('Content-Length') or []
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or self.headers.get('Transfer-Encoding'):
                raise ValueError('Неверный размер файла')
            size = int(lengths[0])
        except ValueError as exc:
            self.json_reply(400, {'error': str(exc)})
            return
        directory = self.server.directory
        if size > shutil.disk_usage(str(directory)).free - 64 * 1024 * 1024:
            self.json_reply(507, {'error': 'Недостаточно свободного места на диске'})
            return

        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=str(directory), prefix='.lan-upload-', delete=False) as output:
                temp = Path(output.name)
                remaining = size
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise OSError('Соединение прервано')
                    output.write(chunk)
                    remaining -= len(chunk)
            saved = publish_file(temp, directory, name)
        except (OSError, TimeoutError) as exc:
            self.log_error('Ошибка передачи: %s', exc)
            try:
                self.json_reply(500, {'error': 'Ошибка сохранения файла'})
            except OSError:
                pass
            return
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        try:
            self.json_reply(201, {'name': saved, 'size': size})
        except OSError:
            pass


def local_addresses():
    try:
        result = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'scope', 'global'],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                universal_newlines=True, check=True)
        addresses = []
        for line in result.stdout.splitlines():
            fields = line.split()
            address = fields[fields.index('inet') + 1].split('/')[0]
            if ipaddress.ip_address(address).is_private:
                addresses.append(address)
        return sorted(set(addresses))
    except (OSError, subprocess.CalledProcessError, ValueError, IndexError):
        return []


def connection_urls(host, port, access_code):
    addresses = local_addresses() if host == '0.0.0.0' else [host]
    fragment = '#code=' + quote(access_code, safe='') if access_code is not None else ''
    return ['http://{}:{}/{}'.format(address, port, fragment) for address in addresses]


def announce_connections(urls, access_code):
    try:
        write_connection_page(urls, access_code)
    except OSError as exc:
        print('Не удалось сохранить локальную страницу QR: {}'.format(exc), flush=True)
        for url in urls:
            print(url, flush=True)
    if not urls:
        print('Ожидание IP-адреса локальной сети.', flush=True)


def watch_connections(stop, host, port, access_code, previous):
    while not stop.wait(5):
        urls = connection_urls(host, port, access_code)
        if urls != previous:
            announce_connections(urls, access_code)
            previous = urls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='0.0.0.0', help='IP сетевого интерфейса сервера')
    parser.add_argument('--port', type=int, default=8080, help='HTTP-порт (по умолчанию 8080)')
    parser.add_argument('--desktop', type=Path, default=None, help='Путь к рабочему столу, если автоопределение не подходит')
    parser.add_argument('--require-code', action='store_true', help='Включить случайный код доступа')
    parser.add_argument('--code', default=None, help='Включить постоянный код доступа')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Запустите от обычного пользователя рабочего стола, без sudo.')
    directory = (args.desktop if args.desktop else desktop_dir()).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    access_code = args.code
    if args.require_code and access_code is None:
        access_code = secrets.token_urlsafe(12)
    if access_code is not None and (not access_code or not access_code.isascii()
                                    or any(ord(c) < 33 or ord(c) > 126 for c in access_code)):
        parser.error('Код доступа должен состоять из печатных ASCII-символов без пробелов.')
    with ThreadingHTTPServer((args.host, args.port), UploadHandler) as server:
        server.directory = directory
        server.code = access_code
        server.assets = {
            '/': ((WEB_DIR / 'index.html').read_bytes().replace(
                b'__REQUIRE_CODE__', b'1' if access_code is not None else b'0'), 'text/html; charset=utf-8'),
            '/style.css': ((WEB_DIR / 'style.css').read_bytes(), 'text/css; charset=utf-8'),
            '/app.js': ((WEB_DIR / 'app.js').read_bytes(), 'application/javascript; charset=utf-8'),
        }
        print('Файлы сохраняются в {}'.format(directory), flush=True)
        print('Код доступа отключён.' if access_code is None else 'Код доступа: {}'.format(access_code), flush=True)
        urls = connection_urls(args.host, server.server_port, access_code)
        announce_connections(urls, access_code)
        stop = threading.Event()
        watcher = threading.Thread(target=watch_connections,
                                   args=(stop, args.host, server.server_port, access_code, urls),
                                   daemon=True)
        watcher.start()
        print('Для остановки нажмите Ctrl+C.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            watcher.join()


if __name__ == '__main__':
    main()
