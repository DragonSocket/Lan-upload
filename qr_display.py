"""Локальное отображение QR-кодов подключения без внешних зависимостей."""

import html
import os
from pathlib import Path
import sys
import tempfile

from vendor.qrcodegen import QrCode


CONNECTION_PAGE = Path.home() / '.local/share/lan-upload/connection.html'
BORDER = 4


def terminal_qr(qr):
    """Две строки QR в одном символе, с белым фоном и тихой зоной."""
    size = qr.get_size() + BORDER * 2
    blocks = { (False, False): ' ', (True, False): '▀',
               (False, True): '▄', (True, True): '█' }
    rows = []
    for y in range(0, size, 2):
        row = ''.join(blocks[(qr.get_module(x - BORDER, y - BORDER),
                              qr.get_module(x - BORDER, y + 1 - BORDER))]
                      for x in range(size))
        rows.append('\033[30;47m' + row + '\033[0m')
    return '\n'.join(rows)


def svg_qr(qr):
    size = qr.get_size() + BORDER * 2
    modules = []
    for y in range(qr.get_size()):
        for x in range(qr.get_size()):
            if qr.get_module(x, y):
                modules.append('M{},{}h1v1h-1z'.format(x + BORDER, y + BORDER))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {0} {0}" '
            'role="img" aria-label="QR-код подключения" shape-rendering="crispEdges">'
            '<rect width="{0}" height="{0}" fill="white"/>'
            '<path fill="black" d="{1}"/></svg>').format(size, ''.join(modules))


def write_connection_page(urls, access_code):
    """Публикует QR на диске пользователя, с правами 0600."""
    cards = []
    for url in urls:
        safe_url = html.escape(url, quote=True)
        try:
            qr = QrCode.encode_text(url, QrCode.Ecc.MEDIUM)
            diagram = svg_qr(qr)
            if sys.stdout.isatty():
                print(terminal_qr(qr), flush=True)
        except ValueError:
            diagram = '<p>Ссылка слишком длинная для QR-кода.</p>'
        print(url, flush=True)
        cards.append('<article>{}<a href="{}">{}</a></article>'.format(diagram, safe_url, safe_url))
    if not cards:
        cards.append('<article>Ожидание адреса локальной сети. Откройте страницу повторно после подключения к сети.</article>')
    auth = ('Код доступа отключён.' if access_code is None else
            'Код доступа: <code>{}</code>'.format(html.escape(access_code)))
    page = '''<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Подключение к LAN Upload</title>
<style>
body {{ font: 16px system-ui,sans-serif; background:#f0f3f6; color:#222b35; max-width:900px; margin:32px auto; padding:0 20px; }}
section {{ display:flex; flex-wrap:wrap; gap:20px; }}
article {{ background:white; border:1px solid #dce3e9; border-radius:12px; padding:18px; max-width:340px; overflow-wrap:anywhere; }}
svg {{ display:block; width:100%; max-width:280px; margin:0 auto 10px; }}
a {{ color:#185d91; }} code {{ overflow-wrap:anywhere; }}
</style>
<h1>Подключение к серверу</h1><p>Отсканируйте QR-код камерой телефона или откройте ссылку.</p>
<p>{}</p><section>{}</section></html>'''.format(auth, ''.join(cards))
    CONNECTION_PAGE.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=str(CONNECTION_PAGE.parent),
                                         prefix='.connection-', delete=False) as output:
            temporary = Path(output.name)
            output.write(page)
        os.replace(str(temporary), str(CONNECTION_PAGE))
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print('QR и ссылки: {}'.format(CONNECTION_PAGE), flush=True)
