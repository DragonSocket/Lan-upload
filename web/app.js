'use strict';

const picker = document.querySelector('#picker');
const drop = document.querySelector('#drop');
const code = document.querySelector('#code');
const list = document.querySelector('#files');
const send = document.querySelector('#send');
const status = document.querySelector('#status');
const themeToggle = document.querySelector('#theme-toggle');
const requireCode = document.body.dataset.requireCode === '1';
let items = [];
let busy = false;

document.querySelector('#access').hidden = !requireCode;

function setTheme(theme) {
  const dark = theme === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  themeToggle.setAttribute('aria-pressed', String(dark));
  const label = dark ? 'Светлая тема' : 'Тёмная тема';
  themeToggle.setAttribute('aria-label', label);
  themeToggle.title = label;
  themeToggle.textContent = dark ? '☀ ' : '☾ ';
  const text = document.createElement('span');
  text.textContent = label;
  themeToggle.append(text);
}

try {
  setTheme(localStorage.getItem('lan-upload-theme'));
} catch (error) {
  setTheme('light');
}

themeToggle.addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  setTheme(theme);
  try {
    localStorage.setItem('lan-upload-theme', theme);
  } catch (error) {
    // Переключатель работает и при отключённом локальном хранилище.
  }
});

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
  const units = ['КБ', 'МБ', 'ГБ', 'ТБ'];
  let i = 0;
  n /= 1024;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i++;
  }
  return n.toLocaleString('ru-RU', {maximumFractionDigits: 1}) + ' ' + units[i];
}

function refresh() {
  list.replaceChildren();
  for (const item of items) {
    const li = document.createElement('li');
    li.className = 'file';
    const icon = document.createElement('span');
    icon.className = 'file-icon';
    icon.textContent = '▤';
    icon.setAttribute('aria-hidden', 'true');

    const info = document.createElement('div');
    const name = document.createElement('div');
    name.className = 'name';
    name.textContent = item.file.name;
    const detail = document.createElement('div');
    detail.className = 'detail';
    if (item.state === 'done') detail.classList.add('ok');
    if (item.state === 'failed') detail.classList.add('error');
    detail.textContent = sizeText(item.file.size) + ' · ' + item.message;
    info.append(name, detail);
    if (item.state === 'sending') {
      const progress = document.createElement('progress');
      progress.max = 100;
      progress.value = item.progress;
      info.append(progress);
    }

    const remove = document.createElement('button');
    remove.className = 'remove';
    remove.type = 'button';
    remove.textContent = '×';
    remove.disabled = busy;
    remove.setAttribute('aria-label', 'Убрать ' + item.file.name);
    remove.onclick = () => {
      items = items.filter(x => x !== item);
      refresh();
    };
    li.append(icon, info, remove);
    list.append(li);
  }

  const pending = items.filter(item => item.state !== 'done');
  const completed = items.length - pending.length;
  send.disabled = busy || !pending.length;
  send.textContent = busy ? 'Передача…' : pending.length ? 'Отправить (' + pending.length + ')' : 'Отправить';
  picker.disabled = busy;
  code.disabled = busy;
  drop.classList.toggle('disabled', busy);
  status.className = 'status';
  if (busy) {
    status.textContent = 'Отправлено ' + completed + ' из ' + items.length;
  } else if (!items.length) {
    status.textContent = 'Нет выбранных файлов';
  } else if (items.some(item => item.state === 'failed')) {
    status.classList.add('error');
    status.textContent = 'Часть файлов не отправлена. Можно повторить.';
  } else if (!pending.length) {
    status.textContent = 'Все файлы сохранены на рабочем столе';
  } else {
    status.textContent = pending.length + ' файлов · ' + sizeText(pending.reduce((sum, item) => sum + item.file.size, 0));
  }
}

function add(files) {
  if (busy) return;
  for (const file of files) {
    items.push({file, state: 'ready', message: 'Готов к передаче', progress: 0});
  }
  picker.value = '';
  refresh();
}

drop.onclick = () => { if (!busy) picker.click(); };
drop.onkeydown = event => {
  if ((event.key === 'Enter' || event.key === ' ') && !busy) {
    event.preventDefault();
    picker.click();
  }
};
picker.onchange = () => add(picker.files);
for (const event of ['dragenter', 'dragover']) {
  drop.addEventListener(event, e => {
    e.preventDefault();
    if (!busy) drop.classList.add('over');
  });
}
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove('over');
  add(event.dataTransfer.files);
};

function upload(item) {
  return new Promise(resolve => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', '/upload/' + encodeURIComponent(item.file.name));
    if (requireCode) xhr.setRequestHeader('X-Upload-Code', code.value.trim());
    xhr.upload.onprogress = event => {
      if (event.lengthComputable && event.total) {
        item.progress = Math.round(100 * event.loaded / event.total);
        item.message = item.progress + '%';
        refresh();
      }
    };
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText); } catch (error) {}
      if (xhr.status === 201) {
        item.state = 'done';
        item.message = data.name === item.file.name ? 'Сохранён' : 'Сохранён как ' + data.name;
      } else {
        item.state = 'failed';
        item.message = data.error || 'Ошибка HTTP ' + xhr.status;
      }
      resolve();
    };
    xhr.onerror = xhr.onabort = () => {
      item.state = 'failed';
      item.message = 'Соединение прервано';
      resolve();
    };
    xhr.send(item.file);
  });
}

send.onclick = async () => {
  if (requireCode && !/^[\x21-\x7e]+$/.test(code.value.trim())) {
    status.className = 'status error';
    status.textContent = 'Введите код доступа из терминала';
    code.focus();
    return;
  }
  busy = true;
  refresh();
  for (const item of items.filter(i => i.state !== 'done')) {
    item.state = 'sending';
    item.message = 'Отправляется';
    item.progress = 0;
    refresh();
    try {
      await upload(item);
    } catch (error) {
      item.state = 'failed';
      item.message = 'Не удалось начать загрузку';
    }
    refresh();
  }
  busy = false;
  refresh();
};
