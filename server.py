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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

PAGE = r'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Передача файлов</title>
<style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:#222b35;background:#f0f3f6;line-height:1.5;--accent:#bb2838;--muted:#637080}
*{box-sizing:border-box}body{margin:0;min-height:100vh}header{background:#fff;border-bottom:1px solid #dfe5ea}header div{max-width:840px;margin:auto;padding:19px 24px;display:flex;align-items:center;gap:12px}.brand{width:13px;height:13px;border:3px solid var(--accent);border-radius:3px;transform:rotate(45deg)}header strong{font-size:15px;letter-spacing:.025em}.network{margin-left:auto;color:var(--muted);font-size:13px;display:flex;align-items:center;gap:7px}.network::before{content:"";width:7px;height:7px;border-radius:50%;background:#2e9468}
main{max-width:840px;margin:auto;padding:42px 24px 64px}h1{font-size:clamp(27px,4vw,38px);letter-spacing:-.035em;line-height:1.15;margin:0 0 9px}p{margin:0;color:var(--muted)}.panel{margin-top:25px;padding:25px;background:white;border:1px solid #dce3e9;border-radius:16px;box-shadow:0 6px 24px #1a354207}.label{font-size:13px;font-weight:650;display:block;margin-bottom:7px}input[type=password]{background:#fafbfc;border:1px solid #d6dee4;padding:11px 13px;border-radius:9px;font:inherit;color:inherit;width:100%;max-width:360px}input:focus-visible,button:focus-visible,.drop:focus-visible{outline:3px solid #c9475255;outline-offset:2px}.drop{margin-top:22px;border:2px dashed #ccd5dd;border-radius:12px;padding:34px 14px;text-align:center;background:#f8fafb;transition:.15s;cursor:pointer}body[data-require-code="0"] .drop{margin-top:0}.drop.over,.drop:hover{border-color:var(--accent);background:#fff4f4}.drop.disabled{opacity:.65;cursor:default}.upload-icon{display:block;margin:0 auto 10px;width:45px;height:45px;border-radius:11px;background:#f4e4e6;color:var(--accent);font-size:29px;line-height:45px;font-weight:600}.drop strong{display:block;font-size:16px}.drop p{font-size:13px;margin-top:6px}.browse{display:inline-block;color:var(--accent);font-weight:650}button{font:inherit;font-weight:650;cursor:pointer;border:0;border-radius:9px}button:disabled{cursor:default;opacity:.45}.send{background:var(--accent);color:white;padding:12px 20px;min-width:170px}.send:not(:disabled):hover{background:#a01b2a}.summary{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:20px}.status{color:var(--muted);font-size:13px;overflow-wrap:anywhere}.status.error{color:#a92434}.files{list-style:none;padding:0;margin:16px 0 0}.file{display:grid;grid-template-columns:38px minmax(0,1fr) auto;gap:12px;align-items:center;border-top:1px solid #e7ebef;padding:13px 0}.file-icon{background:#edf0f3;border-radius:7px;width:38px;height:42px;display:grid;place-items:center;color:#556574;font-size:22px}.name{font-weight:600;overflow-wrap:anywhere;font-size:14px}.detail{font-size:12px;color:var(--muted);overflow-wrap:anywhere}.detail.ok{color:#287b53}.detail.error{color:#b52b38}.remove{font-size:22px;background:transparent;color:#687584;line-height:1;width:32px;height:32px}.remove:hover{background:#f1f3f5}progress{display:block;width:100%;height:7px;margin-top:6px;accent-color:var(--accent)}[hidden]{display:none!important}footer{margin-top:16px;color:var(--muted);font-size:12px;text-align:center}@media(max-width:520px){main{padding:27px 15px 42px}header div{padding:15px}.panel{padding:17px}.summary{align-items:stretch;flex-direction:column}.send{width:100%}.drop{padding:28px 10px}}
</style>
</head>
<body data-require-code="__REQUIRE_CODE__">
<header><div><span class="brand" aria-hidden="true"></span><strong>Передача файлов</strong><span class="network">Локальная сеть</span></div></header>
<main>
<h1>На рабочий стол сервера</h1>
<p>Выберите файлы на своём устройстве и отправьте их на компьютер с РЕД ОС.</p>
<section class="panel" aria-label="Загрузка файлов">
<div id="access" hidden>
<label class="label" for="code">Код доступа</label>
<input id="code" type="password" autocomplete="off" placeholder="Код из терминала сервера">
</div>
<input id="picker" type="file" multiple hidden>
<div class="drop" id="drop" role="button" tabindex="0" aria-label="Выбрать файлы"><span class="upload-icon" aria-hidden="true">↑</span><strong>Перетащите файлы сюда</strong><p>или <span class="browse">выберите файлы</span> с устройства</p></div>
<ul id="files" class="files"></ul>
<div class="summary"><div id="status" class="status" role="status" aria-live="polite">Нет выбранных файлов</div><button id="send" class="send" disabled>Отправить</button></div>
</section>
<footer>Передача в одну сторону · Файлы с одинаковыми именами сохраняются отдельно</footer>
</main>
<script>
'use strict';
const picker = document.querySelector('#picker'), drop = document.querySelector('#drop');
const code = document.querySelector('#code'), list = document.querySelector('#files');
const send = document.querySelector('#send'), status = document.querySelector('#status');
let items = [], busy = false;
const requireCode = document.body.dataset.requireCode === '1';
document.querySelector('#access').hidden = !requireCode;
function readLinkCode() {
  const linkCode = new URLSearchParams(location.hash.slice(1)).get('code');
  if (linkCode && !busy) {
    if (requireCode) code.value = linkCode;
    history.replaceState(null, '', location.pathname);
  }
}
readLinkCode();
window.addEventListener('hashchange', readLinkCode);
function sizeText(n) {
  if (n < 1024) return n + ' Б';
  const units = ['КБ','МБ','ГБ','ТБ']; let i = 0; n /= 1024;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return n.toLocaleString('ru-RU',{maximumFractionDigits:1}) + ' ' + units[i];
}
function refresh() {
  list.replaceChildren();
  for (const item of items) {
    const li = document.createElement('li'); li.className = 'file';
    const icon = document.createElement('span'); icon.className='file-icon'; icon.textContent='▤'; icon.setAttribute('aria-hidden','true');
    const info = document.createElement('div');
    const name = document.createElement('div'); name.className='name'; name.textContent=item.file.name;
    const detail = document.createElement('div'); detail.className='detail ' + (item.state==='done'?'ok':item.state==='failed'?'error':'');
    detail.textContent=sizeText(item.file.size)+' · '+item.message;
    info.append(name,detail);
    if (item.state==='sending') { const progress=document.createElement('progress');progress.max=100;progress.value=item.progress;info.append(progress); }
    const remove=document.createElement('button');remove.className='remove';remove.type='button';remove.textContent='×';remove.disabled=busy;remove.setAttribute('aria-label','Убрать '+item.file.name);
    remove.onclick=()=>{items=items.filter(x=>x!==item);refresh();};
    li.append(icon,info,remove);list.append(li);
  }
  const pending=items.filter(i=>i.state!=='done');
  const completed=items.length-pending.length;
  send.disabled=busy||!pending.length;send.textContent=busy?'Передача…':pending.length?'Отправить ('+pending.length+')':'Отправить';
  picker.disabled=busy;code.disabled=busy;drop.classList.toggle('disabled',busy);
  if (busy) { status.className='status'; status.textContent='Отправлено '+completed+' из '+items.length; }
  else if (!items.length) { status.className='status'; status.textContent='Нет выбранных файлов'; }
  else if (items.some(i=>i.state==='failed')) { status.className='status error';status.textContent='Часть файлов не отправлена. Можно повторить.'; }
  else if (!pending.length) { status.className='status';status.textContent='Все файлы сохранены на рабочем столе'; }
  else { status.className='status';status.textContent=pending.length+' файлов · '+sizeText(pending.reduce((sum,i)=>sum+i.file.size,0)); }
}
function add(files) {
  if (busy) return;
  for (const file of files) items.push({file,state:'ready',message:'Готов к передаче',progress:0});
  picker.value='';refresh();
}
drop.onclick=()=>{if(!busy)picker.click();};
drop.onkeydown=e=>{if((e.key==='Enter'||e.key===' ')&&!busy){e.preventDefault();picker.click();}};
picker.onchange=()=>add(picker.files);
for (const event of ['dragenter','dragover']) drop.addEventListener(event,e=>{e.preventDefault();if(!busy)drop.classList.add('over');});
drop.ondragleave=()=>drop.classList.remove('over');
drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');add(e.dataTransfer.files);};
function upload(item) {
  return new Promise(resolve=>{
    const xhr=new XMLHttpRequest();
    xhr.open('PUT','/upload/'+encodeURIComponent(item.file.name));
    if (requireCode) xhr.setRequestHeader('X-Upload-Code',code.value.trim());
    xhr.upload.onprogress=e=>{if(e.lengthComputable&&e.total){item.progress=Math.round(100*e.loaded/e.total);item.message=item.progress+'%';refresh();}};
    xhr.onload=()=>{
      let data={};try{data=JSON.parse(xhr.responseText);}catch(e){}
      if(xhr.status===201){item.state='done';item.message=data.name===item.file.name?'Сохранён':'Сохранён как '+data.name;}
      else{item.state='failed';item.message=data.error||'Ошибка HTTP '+xhr.status;}
      resolve();
    };
    xhr.onerror=xhr.onabort=()=>{item.state='failed';item.message='Соединение прервано';resolve();};
    xhr.send(item.file);
  });
}
send.onclick=async()=>{
  if(requireCode && !/^[\x21-\x7e]+$/.test(code.value.trim())){status.className='status error';status.textContent='Введите код доступа из терминала';code.focus();return;}
  busy=true;refresh();
  for(const item of items.filter(i=>i.state!=='done')){
    item.state='sending';item.message='Отправляется';item.progress=0;refresh();
    try{await upload(item);}catch(error){item.state='failed';item.message='Не удалось начать загрузку';}
    refresh();
  }
  busy=false;refresh();
};
</script>
</body>
</html>'''.encode('utf-8')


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
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json_reply(self, code, data):
        self.reply(code, json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def do_GET(self):
        if urlsplit(self.path).path == '/':
            self.reply(200, self.server.page, 'text/html; charset=utf-8')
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
        return addresses
    except (OSError, subprocess.CalledProcessError, ValueError, IndexError):
        return []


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
        server.page = PAGE.replace(b'__REQUIRE_CODE__', b'1' if access_code is not None else b'0')
        print('Файлы сохраняются в {}'.format(directory), flush=True)
        print('Код доступа отключён.' if access_code is None else 'Код доступа: {}'.format(access_code), flush=True)
        addresses = local_addresses() if args.host == '0.0.0.0' else [args.host]
        for address in addresses or ['IP-СЕРВЕРА']:
            fragment = '#code=' + quote(access_code, safe='') if access_code is not None else ''
            print('http://{}:{}/{}'.format(address, server.server_port, fragment), flush=True)
        print('Для остановки нажмите Ctrl+C.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
