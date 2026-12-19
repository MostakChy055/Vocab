import json
import os
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'quiz.sqlite3'
NOTION = 'https://api.notion.com/v1'


def db():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init():
    with db() as con:
        con.executescript('''CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS words (id TEXT PRIMARY KEY, word TEXT NOT NULL, meaning TEXT NOT NULL, synonym TEXT NOT NULL, usage TEXT NOT NULL, favorite INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0, last_correct INTEGER, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS accepted_answers (word_id TEXT NOT NULL, answer TEXT NOT NULL, PRIMARY KEY (word_id, answer), FOREIGN KEY (word_id) REFERENCES words(id));
        CREATE TABLE IF NOT EXISTS accepted_word_answers (word_id TEXT NOT NULL, answer TEXT NOT NULL, PRIMARY KEY (word_id, answer), FOREIGN KEY (word_id) REFERENCES words(id));
        ''')


def notion(path, token):
    req = urllib.request.Request(NOTION + path, headers={'Authorization': 'Bearer ' + token, 'Notion-Version': '2022-06-28'})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        try: message = json.load(e).get('message', 'Notion request failed')
        except (ValueError, OSError): message = 'Notion request failed'
        raise ValueError(f'Notion: {message}') from e
    except urllib.error.URLError as e:
        raise ValueError('Could not reach Notion. Check your connection.') from e


def children(block, token):
    out, cursor = [], None
    while True:
        query = '?page_size=100' + ('&start_cursor=' + urllib.parse.quote(cursor) if cursor else '')
        data = notion('/blocks/' + block + '/children' + query, token)
        out.extend(data['results'])
        if not data.get('has_more'): return out
        cursor = data['next_cursor']


def cell_text(cell):
    return ''.join(part.get('plain_text', '') for part in cell).strip()


def page_id(value):
    matches = re.findall(r'[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}', value)
    if not matches: raise ValueError('Enter a valid Notion page URL or page ID.')
    return matches[-1].replace('-', '').lower()


def tables(page, token):
    found = []
    # Search nested content blocks too; child pages are separate pages and are not traversed.
    pending = [page]
    while pending:
        for block in children(pending.pop(), token):
            typ = block.get('type')
            if typ == 'table':
                rows = children(block['id'], token)
                if not rows: continue
                header = [cell_text(c).lower() for c in rows[0]['table_row']['cells']]
                if all(name in header for name in ('word', 'synonym', 'usage')):
                    found.append((block['id'], header, rows))
            elif block.get('has_children') and typ not in ('child_page', 'child_database'):
                pending.append(block['id'])
    return found


def sync(data):
    token = data.get('token', '').strip()
    page = page_id(data.get('page', ''))
    if not token: raise ValueError('Enter your Notion integration token.')
    found = tables(page, token)
    if not found: raise ValueError('No table with Word, Synonym and Usage headers was found on this page.')
    selected = data.get('table_id')
    if len(found) > 1 and not selected:
        return {'tables': [{'id': ident, 'preview': ', '.join(cell_text(row['table_row']['cells'][head.index('word')]).split('\n')[0] for row in rows[1:4]) or 'Empty table'} for ident, head, rows in found]}
    match = next((table for table in found if table[0] == selected), None) if selected else found[0]
    if not match: raise ValueError('Selected table was not found. Please choose again.')
    ident, header, rows = match
    parsed, skipped = [], 0
    for row in rows[1:]:
        cells = row.get('table_row', {}).get('cells', [])
        if len(cells) <= max(header.index(n) for n in ('word', 'synonym', 'usage')):
            skipped += 1; continue
        first = cell_text(cells[header.index('word')])
        lines = first.split('\n', 1)
        if len(lines) < 2 or not lines[0].strip() or not lines[1].strip(' \t\r\n•·-'):
            skipped += 1; continue
        parsed.append((row['id'], lines[0].strip(), lines[1].strip().lstrip('•·-').strip(), cell_text(cells[header.index('synonym')]), cell_text(cells[header.index('usage')])))
    if not parsed: raise ValueError('No complete word and meaning pairs found. Check that each Word cell has the word on its first line and the meaning on the next line.')
    with db() as con:
        # Do not deactivate skipped rows: a parsing issue should never erase the user's words.
        ids = [row['id'] for row in rows[1:]]
        existing = con.execute('SELECT id FROM words').fetchall()
        for row in existing:
            if row['id'] not in ids: con.execute('UPDATE words SET active=0 WHERE id=?', (row['id'],))
        for item in parsed:
            con.execute('''INSERT INTO words(id,word,meaning,synonym,usage,active) VALUES(?,?,?,?,?,1)
                ON CONFLICT(id) DO UPDATE SET word=excluded.word, meaning=excluded.meaning, synonym=excluded.synonym, usage=excluded.usage, active=1''', item)
        for key, val in [('page', page), ('token', token), ('table_id', ident)]:
            con.execute('INSERT OR REPLACE INTO settings VALUES (?,?)', (key,val))
    return {'imported': len(parsed), 'skipped': skipped}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def reply(self, code, obj, content='application/json; charset=utf-8'):
        body = json.dumps(obj).encode() if content.startswith('application/json') else obj
        self.send_response(code); self.send_header('Content-Type', content); self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == '/api/words':
            with db() as con:
                words = [dict(row) for row in con.execute('SELECT * FROM words WHERE active=1 ORDER BY word COLLATE NOCASE')]
                answers = con.execute('SELECT word_id, answer FROM accepted_answers').fetchall()
                word_answers = con.execute('SELECT word_id, answer FROM accepted_word_answers').fetchall()
                for word in words: word['accepted_answers'] = [row['answer'] for row in answers if row['word_id'] == word['id']]
                for word in words: word['accepted_word_answers'] = [row['answer'] for row in word_answers if row['word_id'] == word['id']]
            self.reply(200, words)
        elif self.path == '/api/settings':
            with db() as con:
                s = dict(con.execute('SELECT key,value FROM settings').fetchall())
            self.reply(200, {'page': s.get('page',''), 'has_token': bool(s.get('token'))})
        elif self.path in ('/', '/app.js', '/style.css'):
            name = 'index.html' if self.path == '/' else self.path[1:]
            content = {'index.html':'text/html', 'app.js':'text/javascript', 'style.css':'text/css'}[name] + '; charset=utf-8'
            self.reply(200, (ROOT / 'static' / name).read_bytes(), content)
        else: self.reply(404, {'error':'Not found'})
    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length > 100000: raise ValueError('Request too large.')
            data = json.loads(self.rfile.read(length) or b'{}')
            if self.path == '/api/sync':
                with db() as con: s = dict(con.execute('SELECT key,value FROM settings').fetchall())
                data['token'] = data.get('token') or s.get('token','')
                if not data.get('table_id') and data.get('page','').replace('-','') == s.get('page',''): data['table_id'] = s.get('table_id')
                result = sync(data)
            elif self.path == '/api/favorite':
                with db() as con: con.execute('UPDATE words SET favorite=? WHERE id=?', (int(bool(data['favorite'])), data['id']))
                result = {'ok':True}
            elif self.path == '/api/result':
                with db() as con: con.execute('UPDATE words SET attempts=attempts+1,last_correct=? WHERE id=?', (int(bool(data['correct'])),data['id']))
                result = {'ok':True}
            elif self.path == '/api/review':
                items = data['results']
                if not isinstance(items, list): raise ValueError('Invalid review results.')
                direction = data.get('direction', 'meaning')
                if direction not in ('meaning', 'word'): raise ValueError('Invalid quiz direction.')
                with db() as con:
                    for item in items:
                        answer = item['answer'].strip()
                        if not answer or not isinstance(item['correct'], bool): raise ValueError('Invalid review result.')
                        con.execute('UPDATE words SET last_correct=? WHERE id=?', (int(item['correct']), item['id']))
                        if item['correct']:
                            table = 'accepted_answers' if direction == 'meaning' else 'accepted_word_answers'
                            con.execute(f'INSERT OR IGNORE INTO {table} (word_id, answer) VALUES (?, ?)', (item['id'], answer))
                result = {'ok':True}
            elif self.path == '/api/correct':
                with db() as con: con.execute('UPDATE words SET last_correct=? WHERE id=?', (int(bool(data['correct'])),data['id']))
                result = {'ok':True}
            else: return self.reply(404, {'error':'Not found'})
            self.reply(200, result)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e: self.reply(400, {'error':str(e)})
        except Exception: self.reply(500, {'error':'An unexpected error occurred.'})

if __name__ == '__main__':
    init()
    os.chmod(DB, 0o600)
    print('Quiz is running at http://127.0.0.1:8000', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8000), Handler).serve_forever()
