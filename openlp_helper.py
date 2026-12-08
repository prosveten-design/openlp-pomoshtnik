"""Помощник за OpenLP 2.4.x: приема песен от Песнарка Про (телефон/таблет) и я записва в базата на OpenLP,
защото дистанционното API на OpenLP 2.4 не може да ДОБАВЯ песни (само да търси/пуска съществуващи).

Пуска се на компютъра, на който е OpenLP:   python openlp_song_helper.py [--db ПЪТ\\songs.sqlite] [--port 4318]
Приема:  POST /add_image?name=ИМЕ (тяло = JPEG/PNG байтове) -> записва в плъгина Изображения; id = пълен път за /api/images/live
         POST /add_song   {"title": "...", "lyrics": "куплет\\n...\\n\\nприпев..."}   (куплетите са разделени с празен ред)
         GET  /ping
Прави: резервно копие на базата (веднъж на ден), после ЕДИН INSERT. Нищо не трие и не променя. Ако песен със същото
заглавие вече има, не добавя нова (връща "exists").
Приема заявки само от локалната мрежа (192.168.x.x, 10.x.x.x, 172.16-31.x.x, 127.0.0.1).
"""
import argparse, datetime, ipaddress, json, os, re, shutil, sqlite3, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

DEFAULT_DB = os.path.join(os.environ.get('APPDATA', ''), 'openlp', 'data', 'songs', 'songs.sqlite')
PUNCT = re.compile(r'[^\w\s]', re.UNICODE)
WS = re.compile(r'\s+')
LOCK = threading.Lock()


def clean(s: str) -> str:
    """Като clean_string в OpenLP: без пунктуация, малки букви, един интервал."""
    return WS.sub(' ', PUNCT.sub('', s)).strip().lower()


def build_lyrics_xml(lyrics: str) -> str:
    sections = [x.strip('\n') for x in re.split(r'\n\s*\n', lyrics.replace('\r\n', '\n').strip()) if x.strip()]
    verses = []
    for i, sec in enumerate(sections, 1):
        sec = sec.replace(']]>', ']] >')
        verses.append('<verse label="%d" type="v"><![CDATA[%s]]></verse>' % (i, sec))
    return "<?xml version='1.0' encoding='UTF-8'?>\n<song version=\"1.0\"><lyrics>" + ''.join(verses) + '</lyrics></song>'


def backup_once(db_path: str) -> str:
    d = os.path.join(os.path.dirname(db_path), '_pomoshtnik-kopie')
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, 'songs-%s.sqlite' % datetime.date.today().strftime('%Y%m%d'))
    if not os.path.exists(dst):
        src = sqlite3.connect(db_path, timeout=10)
        try:
            out = sqlite3.connect(dst)
            with out:
                src.backup(out)          # сигурно копие дори при пусната OpenLP
            out.close()
        finally:
            src.close()
    return dst


def add_song(db_path: str, title: str, lyrics: str) -> dict:
    title = WS.sub(' ', title).strip()
    if not title or not lyrics.strip():
        return {'status': 'error', 'message': 'празно заглавие или текст'}
    if len(title) > 250 or len(lyrics) > 60000:
        return {'status': 'error', 'message': 'твърде дълго'}
    with LOCK:
        backup_once(db_path)
        con = sqlite3.connect(db_path, timeout=15)
        try:
            st = clean(title)
            row = con.execute("select id from songs where search_title = ? or search_title like ? or search_title like ?",
                              (st, st + '@%', '%@' + st)).fetchone()
            if row:
                return {'status': 'exists', 'id': row[0]}
            now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            with con:
                cur = con.execute(
                    "insert into songs (title, alternate_title, lyrics, verse_order, copyright, comments, ccli_number, theme_name,"
                    " search_title, search_lyrics, create_date, last_modified, \"temporary\") values (?,?,?,?,?,?,?,?,?,?,?,?,0)",
                    (title, '', build_lyrics_xml(lyrics), '', '', 'Добавена от Песнарка Про', '', None, st, clean(lyrics), now, now))
            return {'status': 'added', 'id': cur.lastrowid}
        finally:
            con.close()


IMG_DB = os.path.join(os.environ.get('APPDATA', ''), 'openlp', 'data', 'images', 'images.sqlite')
IMG_DIR = os.path.join(os.environ.get('APPDATA', ''), 'openlp', 'data', 'images', 'ot-telefon')


def add_image(data: bytes, name: str) -> dict:
    """Записва картинка от телефона в папка и я регистрира в базата на плъгина "Изображения" на OpenLP."""
    if not data or len(data) > 30_000_000:
        return {'status': 'error', 'message': 'размер'}
    is_jpg = data[:3] == bytes([0xFF, 0xD8, 0xFF])
    is_png = data[:4] == bytes([0x89, 0x50, 0x4E, 0x47])
    if not (is_jpg or is_png):
        return {'status': 'error', 'message': 'само JPEG/PNG'}
    ext = '.png' if is_png else '.jpg'
    base = re.sub(r'[^\w\-]+', '_', os.path.splitext(name)[0], flags=re.UNICODE).strip('_')[:40] or 'kartinka'
    os.makedirs(IMG_DIR, exist_ok=True)
    fn = os.path.join(IMG_DIR, '%s-%s%s' % (base, datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')[:21], ext))
    with LOCK:
        with open(fn, 'wb') as f:
            f.write(data)
        if os.path.exists(IMG_DB):
            d = os.path.join(os.path.dirname(IMG_DB), '_pomoshtnik-kopie'); os.makedirs(d, exist_ok=True)
            dst = os.path.join(d, 'images-%s.sqlite' % datetime.date.today().strftime('%Y%m%d'))
            if not os.path.exists(dst):
                a = sqlite3.connect(IMG_DB, timeout=10); b = sqlite3.connect(dst); a.backup(b); b.close(); a.close()
        con = sqlite3.connect(IMG_DB, timeout=15)
        try:
            with con:
                cur = con.execute("insert into image_filenames (group_id, filename) values (?,?)", (0, fn))   # 0 = без група; NULL срива OpenLP 2.4
            return {'status': 'added', 'id': fn, 'rowid': cur.lastrowid}
        finally:
            con.close()


def repair_images() -> int:
    """Поправя записи от по-стара версия на помощника (group_id NULL -> OpenLP 2.4 се срива при пускане)."""
    if not os.path.exists(IMG_DB):
        return 0
    con = sqlite3.connect(IMG_DB, timeout=15)
    try:
        with con:
            return con.execute("update image_filenames set group_id = 0 where group_id is null").rowcount
    finally:
        con.close()


def make_handler(db_path):
    class H(BaseHTTPRequestHandler):
        def _ok(self):
            try:
                ip = ipaddress.ip_address(self.client_address[0])
                return ip.is_private or ip.is_loopback
            except Exception:
                return False

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(code); self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            if not self._ok(): return self._send(403, {'status': 'forbidden'})
            if self.path.startswith('/ping'): return self._send(200, {'status': 'ok', 'db': os.path.exists(db_path)})
            self._send(404, {'status': 'not found'})

        def do_POST(self):
            if not self._ok(): return self._send(403, {'status': 'forbidden'})
            if self.path.startswith('/add_image'):
                try:
                    n = int(self.headers.get('Content-Length', '0'))
                    if n <= 0 or n > 30_000_000: return self._send(400, {'status': 'error', 'message': 'размер'})
                    nm = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('name', ['kartinka'])[0])
                    res = add_image(self.rfile.read(n), nm)
                    print(datetime.datetime.now().strftime('%H:%M:%S'), self.client_address[0], 'картинка', res.get('status'), flush=True)
                    return self._send(200, res)
                except Exception as e:
                    print('ГРЕШКА:', e, flush=True); return self._send(500, {'status': 'error', 'message': str(e)[:120]})
            if not self.path.startswith('/add_song'): return self._send(404, {'status': 'not found'})
            try:
                n = int(self.headers.get('Content-Length', '0'))
                if n <= 0 or n > 200000: return self._send(400, {'status': 'error', 'message': 'размер'})
                data = json.loads(self.rfile.read(n).decode('utf-8'))
                res = add_song(db_path, str(data.get('title', '')), str(data.get('lyrics', '')))
                print(datetime.datetime.now().strftime('%H:%M:%S'), self.client_address[0], res, repr(str(data.get('title', ''))[:40]), flush=True)
                self._send(200, res)
            except Exception as e:
                print('ГРЕШКА:', e, flush=True)
                self._send(500, {'status': 'error', 'message': str(e)[:120]})

        def log_message(self, *a):
            pass
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=DEFAULT_DB); ap.add_argument('--port', type=int, default=4318)
    a = ap.parse_args()
    if not os.path.exists(a.db):
        print('Не намирам базата с песни:', a.db, '\nУкажи пътя с --db'); sys.exit(1)
    print('Помощник за OpenLP: слуша на порт', a.port, '| база:', a.db, '\nНе затваряй този прозорец, докато ползваш Песнарка Про с OpenLP.', flush=True)
    try:
        if repair_images():
            print('Поправени са картинки в базата на OpenLP. Ако OpenLP даде грешка, пусни го отново.', flush=True)
    except Exception as e:
        print('Картинките не можаха да се проверят:', e, flush=True)
    ThreadingHTTPServer(('0.0.0.0', a.port), make_handler(a.db)).serve_forever()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
