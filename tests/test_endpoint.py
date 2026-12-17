"""The enquiry form sending straight to our Worker (worker/enquiry.mjs), switched off and on.

Off, as content/site.json has it until the Worker is deployed: nothing on the site names the Worker, the pages may
connect to the site only, and the privacy policy is the one published. On: the site is built again with the endpoint
set to the Worker, run by Node on a local port in front of a stand-in for our enquiry spreadsheet (tests/worker_host.mjs).
The form sends the data contract v2 to it in a browser, in English and Portuguese, and offers e-mail and WhatsApp with
the message ready whenever the enquiry is not taken. The Worker's answers to an agent's JSON, to values the catalog does
not list, to a bot, to a flood and to each answer of the spreadsheet are checked one by one.
python -X utf8 test_endpoint.py <repo root>"""
import datetime
import functools
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, unquote

from playwright.sync_api import sync_playwright

ROOT = sys.argv[1]
SITE = os.path.join(ROOT, '_site')
VARIANT = tempfile.mkdtemp(prefix='efe-endpoint-')  # the site built with the endpoint set; the assets come from _site/
fails = []
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import build  # noqa: E402

YEAR = datetime.date.today().year + 1
SUBMIT = '#enquiry button[type=submit]'
LANG_DIRS = ('', 'es/', 'pt/', 'de/')
WORDS = re.compile(r'\bbook\w*|\breserv\w*|\bpa(?:y|id)\w*|\bcommission', re.I)  # what never stands in a text for guests
ID = re.compile(r'ENQ-\d{4}-\d{4}')
KEY = 'test-relay-key-0123456789abcdef0123456789abcdef'  # the relay key of tests/worker_host.mjs
WA = build.SITE['whatsapp'][0]['number']


def check(cond, what):
    print(('ok    ' if cond else 'FAIL  ') + what)
    if not cond:
        fails.append(what)


def read(rel, folder=SITE):
    with open(os.path.join(folder, rel), encoding='utf-8') as f:
        return f.read()


def policy(text):
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', text)
    return html.unescape(m.group(1)) if m else ''


# ---------------------------------------------------------------- off: the site as it is published
generated = [os.path.join(dp, f) for dp, dirs, fs in os.walk(SITE) if 'assets' not in os.path.relpath(dp, SITE).split(os.sep)
             for f in fs if f.endswith(('.html', '.txt', '.json', '.xml'))]
named = [os.path.relpath(p, SITE) for p in generated if 'api.everflowexperience.com' in open(p, encoding='utf-8').read()]
check(not build.endpoint() and not named, f'off: no page, no llms.txt and no catalog names the Worker ({named[:3]})')
check(all("connect-src 'self';" in policy(read(p)) for p in [os.path.relpath(x, SITE) for x in generated if x.endswith('.html')]),
      'off: every page may connect to the site only')
for lang in LANG_DIRS:
    form = read(lang + 'enquire/index.html')
    check('data-endpoint' not in form and 'name="hp"' not in form and 'id="mail-instead"' not in form and 'id="wa-instead"' not in form
          and 'maxlength="3000"' not in form and 'id="g-stay-error"' not in form,
          f'off: /{lang}enquire/ opens the e-mail app as before (no endpoint, no hidden field, no limits of the spreadsheet)')
check('## Send the enquiry directly' not in read('llms.txt') and 'post' not in json.loads(read('api/catalog.json'))['enquiry'],
      'off: llms.txt and the catalog offer the form link only')
policy_off = read('datenschutz.html')
check('has no server behind it' in policy_off and 'keinen Server im Hintergrund' in policy_off and 'form service' not in policy_off
      and 'spreadsheet' not in policy_off and '{{' not in policy_off, 'off: the privacy policy is the published one')

# ---------------------------------------------------------------- the Worker, run by Node
class Overlay(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def translate_path(self, path):
        p = super().translate_path(path)
        return p if os.path.exists(p) else os.path.join(SITE, os.path.relpath(p, VARIANT))


httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Overlay, directory=VARIANT))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{httpd.server_address[1]}'
node = shutil.which('node')
host = subprocess.Popen([node or 'node', os.path.join(ROOT, 'tests', 'worker_host.mjs'), BASE], stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE, text=True) if node else None
port = host.stdout.readline().strip() if host else ''
check(port.isdigit(), f'Node runs the Worker on a local port ({node or "node is not installed"})')
if not port.isdigit():
    print(f'{len(fails)} failures')
    sys.exit(1)
API = f'http://127.0.0.1:{port}'
ENDPOINT = API + '/enquiry'


def call(method, data=None, headers=None, raw=None, path='/enquiry'):
    body = raw if raw is not None else json.dumps(data).encode('utf-8') if data is not None else None
    h = {'Content-Type': 'application/json'} if body is not None else {}
    h.update(headers or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, data=body, method=method, headers=h), timeout=30) as r:
            return r.status, r.headers, r.read().decode('utf-8')
    except urllib.error.HTTPError as err:
        return err.code, err.headers, err.read().decode('utf-8')


def relayed():
    """What reached the stand-in for the spreadsheet: {posts: [{key, type, body}], followed: [{method, length}]}."""
    with urllib.request.urlopen(API + '/__relayed', timeout=10) as r:
        return json.loads(r.read().decode('utf-8'))


def posts():
    return relayed()['posts']


def configure(**kw):
    call('POST', kw, path='/__env')


# ---------------------------------------------------------------- on: the site built with the endpoint set
build.SITE['enquiry'] = {'endpoint': ENDPOINT}
try:
    out = build.render_all()
finally:
    build.SITE['enquiry'] = {'endpoint': ''}
for path, text in out.items():
    full = os.path.join(VARIANT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

for lang, send, wa, lead in (('', 'Send enquiry', 'Continue on WhatsApp', 'The form sends your enquiry straight to our team'),
                             ('es/', 'Enviar consulta', 'Continuar en WhatsApp', 'El formulario envía tu consulta directamente a nuestro equipo'),
                             ('pt/', 'Enviar consulta', 'Continuar no WhatsApp', 'O formulário envia sua consulta diretamente para a nossa equipe'),
                             ('de/', 'Anfrage senden', 'Weiter auf WhatsApp', 'Das Formular sendet Ihre Anfrage direkt an unser Team')):
    form = out[lang + 'enquire/index.html']
    check(f'data-endpoint="{ENDPOINT}"' in form and f'type="submit">{send}</button>' in form and f'id="send-whatsapp">{wa}</button>' in form
          and lead in html.unescape(form) and 'nothing is stored' not in form
          and re.search(r'<label for="f-hp">[^<]+</label><input id="f-hp" name="hp" type="text" tabindex="-1"', form)
          and 'id="mail-instead" href="mailto:' in form and f'id="wa-instead" href="https://wa.me/{WA}"' in form,
          f'on: /{lang}enquire/ sends to the Worker ("{send}", "{wa}", the lead says so); e-mail and WhatsApp stand ready')
    check(all(f'name="{n}" type="{t}" maxlength="{m}"' in form for n, t, m in (('name', 'text', 100), ('email', 'email', 254),
                                                                                 ('phone', 'tel', 40), ('dates', 'text', 140), ('ages', 'text', 60)))
          and 'rows="5" maxlength="3000"' in form and 'id="g-destination-error"' in form and 'id="g-stay-error"' in form,
          f'on: /{lang}enquire/ takes what the spreadsheet takes')
    check(policy(form) == build.CSP.replace("connect-src 'self'", f"connect-src 'self' {API}"),
          f'on: /{lang}enquire/ may connect to the Worker as well')
others = [p for p in out if p.endswith('.html') and not p.endswith('enquire/index.html')]
check(all("connect-src 'self';" in policy(out[p]) for p in others), f'on: the other {len(others)} pages may still connect to the site only')
for lang in ('', 'de/'):
    text = html.unescape(out[lang + 'datenschutz.html'])
    check('our form service at api.everflowexperience.com' in text and 'Formular-Dienst unter api.everflowexperience.com' in text
          and 'our enquiry spreadsheet in Google Workspace' in text and 'Anfragetabelle in Google Workspace' in text
          and 'Cloudflare and Google process the data on our behalf as our processors (Art. 28 GDPR)' in text
          and 'Cloudflare und Google verarbeiten die Daten in unserem Auftrag als Auftragsverarbeiter (Art. 28 DSGVO)' in text
          and 'confirmation of receipt by email' in text and 'Eingangsbestätigung' in text
          and 'from your own email program or on WhatsApp instead' in text and 'oder über WhatsApp zu senden' in text
          and 'deleted 12 months after our last contact' in text and 'Löschung 12 Monate nach unserem letzten Kontakt' in text
          and 'send the enquiry straight to our form service' in text and 'has no server behind it' not in text and '{{' not in text,
          f'on: /{lang}datenschutz.html describes the Worker and the spreadsheet as processors, the confirmation, 12 months')
summary = out['llms.txt']
heads = re.findall(r'^## (.+)$', summary, re.M)
check(heads[:3] == ['Request a proposal', 'Send the enquiry directly', 'What happens next'], f'on: llms.txt adds "Send the enquiry directly" ({heads[:3]})')
direct = summary.split('## Send the enquiry directly', 1)[1].split('##', 1)[0]
example = json.loads(re.search(r'Example: `(\{.*\})`', direct).group(1))
check(f'`POST {ENDPOINT}`' in direct and 'once the traveller has agreed' in direct and 'data contract v2' in direct
      and all(f'  - `{k}`: ' in direct for k in build.ENQUIRY_V2) and set(example) <= set(build.ENQUIRY_V2) and example['v'] == 2
      and example == build.enquiry_json_example() and 'ENQ-2026-0001' in direct and not WORDS.search(direct),
      'on: llms.txt gives the address, every key of the contract v2, the answers and an example made of documented keys')
post = json.loads(out['api/catalog.json'])['enquiry']['post']
check(post['url'] == ENDPOINT and post['example'] == example and post['keys'] == build.ENQUIRY_V2 and post['version'] == 2,
      'on: the catalog gives the same')
addresses = set(re.findall(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}', summary + out['api/catalog.json']))
check(all(x == build.SITE['email'] or x.endswith('@example.org') for x in addresses),
      f'on: llms.txt and the catalog hold no address but the site\'s and the made-up traveller\'s, as scripts/check.py requires ({sorted(addresses)})')

# ---------------------------------------------------------------- the Worker's answers
status, headers, text = call('GET')
about = json.loads(text)
check(status == 200 and about['post'].endswith('/enquiry') and about['v'] == 2 and about['ready'] is True,
      'GET /enquiry describes it, ready to pass enquiries on')
before = len(posts())
raw = json.dumps(example).encode('utf-8')
status, _, text = call('POST', raw=raw)
answer = json.loads(text)
seen = relayed()
new = seen['posts'][before:]
check(status == 200 and answer.get('ok') is True and ID.fullmatch(answer.get('id', '')) and set(answer) == {'ok', 'id'},
      f'the example of llms.txt is taken, with the spreadsheet\'s reference ({answer.get("id")})')
check(len(new) == 1 and new[0]['body'] == raw.decode('utf-8') and new[0]['type'] == 'text/plain;charset=utf-8' and new[0]['key'] == KEY
      and seen['followed'][-1] == {'method': 'GET', 'length': 0},
      'it reaches the spreadsheet once, as text, with the relay key; the redirect is followed as GET')
odd = ('{ "v":2,  "source" : "agent", "agent":{"name":"Ünï Agent"},\n "name":"Zoë \\u00c9", "email":"zoe@example.org", '
       '"adults":1, "message":"Olá\\nmundo", "extra": [1, 2]}').encode('utf-8')
before = len(posts())
status, _, _ = call('POST', raw=odd, headers={'Content-Type': 'text/plain;charset=UTF-8'})
check(status == 200 and posts()[before:][0]['body'] == odd.decode('utf-8'),
      'the body reaches the spreadsheet untouched: spacing, escapes, unknown keys and all (sent as text/plain too)')

cat = json.loads(out['api/catalog.json'])
coll = next(s for s in cat['stays'] if s['destination'] == 'lech' and s.get('houses'))
plain_stay = next(s for s in cat['stays'] if not s.get('houses'))
house = coll['houses'][0]['name']
status, _, _ = call('POST', {**example, 'stays': [{'stay': coll['slug'], 'house': house}, {'stay': plain_stay['slug']}]})
check(status == 200, 'a house with its stay, and a stay alone, are taken')

for said, code, error in (('error:busy', 503, 'busy'), ('error:server_error', 502, 'server_error'),
                          ('error:invalid_field:adults', 400, 'invalid_field:adults'), ('error:missing_contact', 400, 'missing_contact'),
                          ('error:invalid_dates', 400, 'invalid_dates'), ('html', 502, 'unavailable'), ('down', 502, 'unavailable')):
    configure(answer=said)
    before = len(posts())
    status, _, text = call('POST', example)
    check(status == code and json.loads(text) == {'ok': False, 'error': error} and len(posts()) == before + 1,
          f'the spreadsheet answers {said}: {code} {error}')
configure(answer='ok', RELAY_KEY='x' * 40)
status, _, text = call('POST', example)
check(status == 502 and json.loads(text)['error'] == 'forbidden', 'a key the spreadsheet does not know: 502 forbidden')
configure(RELAY_KEY=KEY, EXEC_URL='https://example.org/macros/s/TEST/exec')
before = len(posts())
status, _, text = call('POST', example)
check(status == 502 and json.loads(text)['error'] == 'unavailable' and len(posts()) == before
      and json.loads(call('GET')[2])['ready'] is False, 'an address that is not a web app\'s: nothing leaves the Worker, and GET says so')
configure(EXEC_URL='https://script.google.com/macros/s/TEST/exec')

form_like = {**example, 'source': 'web', 'source_page': '/enquire/', 'hp': '', 't': 5}
del form_like['agent']
refused = [({**example, 'destinations': ['zermatt', 'nowhere']}, {}, 'invalid_field:destinations'),
           ({**example, 'destinations': 'zermatt'}, {}, 'invalid_field:destinations'),
           ({**example, 'stay_types': ['castle']}, {}, 'invalid_field:stay_types'),
           ({**example, 'interests': ['nowhere']}, {}, 'invalid_field:interests'),
           ({**example, 'stays': [{'stay': 'nowhere'}]}, {}, 'invalid_field:stays'),
           ({**example, 'stays': [{'stay': coll['slug'], 'house': 'No Such House'}]}, {}, 'invalid_field:stays'),
           ({**example, 'stays': [{'stay': plain_stay['slug'], 'house': house}]}, {}, 'invalid_field:stays'),
           ({**example, 'stays': [coll['slug']]}, {}, 'invalid_field:stays'),
           ({k: v for k, v in example.items() if k != 'v'}, {}, 'unsupported_version'),
           ({**example, 'v': '2'}, {}, 'unsupported_version'),
           ({**example, 'source': 'robot'}, {}, 'invalid_field:source'),
           ({**example, 'message': 'x' * 20001}, {}, 'too_large'),
           (example, {'Origin': 'https://elsewhere.example'}, 'wrong_origin'),
           (example, {'Content-Type': 'application/x-www-form-urlencoded'}, 'unsupported_media_type'),
           (form_like, {}, 'wrong_origin'),
           ({**form_like, 'hp': 'http://spam.example'}, {'Origin': BASE}, 'rejected'),
           ({k: v for k, v in form_like.items() if k != 'hp'}, {'Origin': BASE}, 'rejected'),
           ({**form_like, 't': 1}, {'Origin': BASE}, 'rejected'),
           ({**form_like, 't': '5'}, {'Origin': BASE}, 'rejected')]
before = len(posts())
for data, extra, error in refused:
    status, _, text = call('POST', data, extra)
    check(status == 400 and json.loads(text) == {'ok': False, 'error': error}, f'400 {error} ({json.dumps(data)[:60]}…, {extra or "no header"})')
for raw_body in (b'{"v": ', b'[1, 2]', b'\xff\xfe{}', b'\xef\xbb\xbf' + json.dumps(example).encode('utf-8')):
    status, _, text = call('POST', raw=raw_body)
    check(status == 400 and json.loads(text)['error'] == 'invalid_json', f'400 invalid_json for {raw_body[:12]!r}')
chunked = [call('POST', raw=iter([json.dumps(example).encode('utf-8')]), headers={'Transfer-Encoding': 'chunked'})[0],
           call('POST', raw=iter([b'{"message": "', b'x' * 50000, b'x' * 50000, b'"}']), headers={'Transfer-Encoding': 'chunked'})]
check(len(posts()) == before + 1, 'nothing of it reaches the spreadsheet, but the one good body sent in chunks')
check(chunked[0] == 200 and chunked[1][0] == 400 and json.loads(chunked[1][2])['error'] == 'too_large',
      'a body sent in chunks, with no Content-Length, is counted as it comes')
status, _, text = call('POST', form_like, {'Origin': BASE})
check(status == 200, 'the form\'s source, from the site, with the field left empty and a few seconds on the page: taken')
status, headers, _ = call('OPTIONS', headers={'Origin': BASE, 'Access-Control-Request-Method': 'POST'})
check(status == 204 and headers.get('Access-Control-Allow-Origin') == BASE and 'POST' in headers.get('Access-Control-Allow-Methods', ''),
      'the site\'s own pages may send from a browser (CORS)')
status, headers, _ = call('OPTIONS', headers={'Origin': 'https://elsewhere.example', 'Access-Control-Request-Method': 'POST'})
check(headers.get('Access-Control-Allow-Origin') is None, 'another website may not')
configure(limit=2)
answers = [call('POST', example) for _ in range(3)]
check([a[0] for a in answers] == [200, 200, 429] and json.loads(answers[2][2]) == {'ok': False, 'error': 'too_many'}
      and answers[2][1].get('Retry-After') == '60', f'too many enquiries in a minute: 429 too_many ({[a[0] for a in answers]})')
configure(limit=1000)

# ---------------------------------------------------------------- on: the form in a browser
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get('BROWSER_CHANNEL', 'chrome') or None, headless=True)
    pg = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
    errors, console = [], []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
    mailtos = []
    pg.on('request', lambda r: mailtos.append(r.url) if r.url.startswith('mailto:') else None)

    def status_line():
        return pg.inner_text('#form-status')

    def send(url, contact='#name=Ana&email=ana%40example.org'):
        """Opens the form, waits past the form's own check of the seconds, sends it; what reached the spreadsheet."""
        pg.goto('about:blank')  # a fresh page: an address that differs only after # would not load again
        pg.goto(BASE + url + contact)
        time.sleep(1.6)  # the Worker of the tests refuses the form within its first second
        before = len(posts())
        pg.click(SUBMIT)
        return before

    before = send(build.ENQUIRY_EXAMPLE, '#name=Ana&email=ana%40example.org&message=Two%20weeks%2C%20maybe')
    box = pg.eval_on_selector('#f-hp', 'el => { const r = el.getBoundingClientRect(); return [r.right, el.tabIndex, el.closest("[aria-hidden]") !== null]; }')
    check(box[0] <= 0 and box[1] == -1 and box[2], 'the hidden field is off screen, out of the tab order and hidden from screen readers')
    pg.locator('#form-status', has_text='ENQ-').wait_for(timeout=10000)  # no string to eval: the page's policy forbids it
    new = posts()[before:]
    sent = json.loads(new[0]['body']) if new else {}
    rid = (ID.search(status_line()) or [''])[0]
    want = {'v': 2, 'source': 'web', 'lang': 'en', 'source_page': '/enquire/', 'name': 'Ana', 'email': 'ana@example.org', 'phone': '',
            'reply_via': 'email', 'destinations': ['zermatt', 'megeve'], 'open_to_suggestions': False, 'stay_types': ['chalet'],
            'stays': [], 'interests': ['ski-coaching'], 'dates_flexible': False, 'dates_text': 'late February', 'adults': 2,
            'message': 'Two weeks, maybe', 'hp': ''}
    check(len(new) == 1 and {k: v for k, v in sent.items() if k != 't'} == want and 1.5 <= sent.get('t', 0) < 30,
          f'/enquire/: "Send enquiry" sends the trip in the contract v2, nothing more ({sorted(set(sent) ^ set(want) ^ {"t"})})')
    check(status_line().startswith('Thank you. Your enquiry has reached us under the reference ' + rid) and rid and len(mailtos) == 0
          and pg.get_attribute(SUBMIT, 'aria-disabled') == 'true' and pg.is_hidden('#mail-fallback'),
          f'the page thanks with the spreadsheet\'s reference ({rid}); no e-mail app opens')
    pg.click(SUBMIT, force=True)  # aria-disabled: Playwright would wait for it to be enabled
    time.sleep(0.5)
    check(len(posts()) == before + 1, 'a second click sends nothing more')
    check(not console and not errors, f'no script or policy error while sending ({(console + errors)[:2]})')

    # Portuguese, WhatsApp, a collection's houses
    two = [h['name'] for h in coll['houses'][:2]]
    query = (f'destination=lech&type=chalet&stay={coll["slug"]}&' + '&'.join('house=' + quote(n) for n in two)
             + f'&date_from={YEAR}-02-13&date_to={YEAR}-02-20&adults=4&children=2&rooms=3&reply=whatsapp')
    pg.goto(f'{BASE}/pt/enquire/?{query}#name=Ana%20Silva&email=ana.silva%40example.org&phone=%2B55%2011%205555%200100&ages=6%2C%209')
    check(pg.inner_text(SUBMIT) == 'Enviar consulta' and pg.inner_text('#send-whatsapp') == 'Continuar no WhatsApp', '/pt/enquire/: the buttons in Portuguese')
    time.sleep(1.6)
    before = len(posts())
    pg.click(SUBMIT)
    pg.locator('#form-status', has_text='ENQ-').wait_for(timeout=10000)
    sent = json.loads(posts()[before]['body'])
    check(sent['stays'] == [{'stay': coll['slug'], 'house': n} for n in two] and sent['lang'] == 'pt' and sent['source_page'] == '/pt/enquire/'
          and sent['reply_via'] == 'whatsapp' and sent['phone'] == '+55 11 5555 0100' and sent['children_ages'] == '6, 9'
          and (sent['adults'], sent['children'], sent['rooms']) == (4, 2, 3)
          and (sent['date_from'], sent['date_to']) == (f'{YEAR}-02-13', f'{YEAR}-02-20') and sent['dates_text'] == '',
          'the Portuguese enquiry carries its houses with their stay, WhatsApp, the dates, the group and the ages')
    check(status_line().startswith('Obrigado. Recebemos sua consulta'), 'the thanks are in Portuguese')

    # what the spreadsheet does not take as dates or numbers goes in words, or not at all
    before = send(f'/enquire/?destination=lech&date_from={YEAR}-02-13&dates=Easter&adults=0&rooms=0')
    pg.locator('#form-status', has_text='ENQ-').wait_for(timeout=10000)
    sent = json.loads(posts()[before]['body'])
    check('date_from' not in sent and sent['dates_text'].startswith('Easter · Arrival: ') and str(YEAR) in sent['dates_text']
          and 'adults' not in sent and 'rooms' not in sent, f'one date alone goes in words; no adults or rooms is not given ({sent["dates_text"]})')

    # the spreadsheet's limits, said on the page before anything is sent
    seven = [s['slug'] for s in cat['stays']][:7]
    for what, url, contact, field, said in (
            ('a phone number in words', '/enquire/?destination=lech', '#name=Ana&email=ana%40example.org&phone=call%20me%20at%206',
             'f-phone', 'Please enter the phone number in digits, with the country code.'),
            ('an address the spreadsheet does not take', '/enquire/?destination=lech', "#name=Ana&email=o'neil%40example.org",
             'f-email', 'Please enter a valid e-mail address.'),
            ('seven stays', '/enquire/?stay=' + ','.join(seven), '#name=Ana&email=ana%40example.org', 'g-stay', 'Please choose at most 6.')):
        before = send(url, contact)
        time.sleep(0.5)
        focused = pg.evaluate('document.activeElement.name || document.activeElement.id')
        check(len(posts()) == before and pg.inner_text(f'#{field}-error') == said and status_line().startswith('Please check: ')
              and focused in (field, 'stay', field.replace('f-', '')), f'{what}: said by the field, nothing sent ({focused})')

    # not taken, whatever the reason: e-mail and WhatsApp are one click away, with the message ready
    for how, setup, reached in (('refused by the Worker', lambda: configure(MIN_SECONDS='60'), 0),
                                ('refused by the spreadsheet', lambda: configure(answer='error:invalid_field:adults'), 1),
                                ('unreachable', lambda: pg.route(ENDPOINT, lambda r: r.abort()), 0)):
        pg.goto('about:blank')
        pg.goto(BASE + '/enquire/?destination=lech#name=Ana&email=ana%40example.org')
        setup()
        time.sleep(1.6)
        before, opened = len(posts()), len(mailtos)
        pg.click(SUBMIT)
        pg.wait_for_selector('#mail-fallback:not([hidden])', timeout=25000)
        mail = pg.get_attribute('#mail-instead', 'href') or ''
        wa = pg.get_attribute('#wa-instead', 'href') or ''
        check(status_line() == 'We could not send your enquiry from this page. You can send it by e-mail or on WhatsApp instead, with the message ready.'
              and mail.startswith('mailto:info@everflowexperience.com?subject=') and 'Lech' in unquote(mail)
              and wa.startswith(f'https://wa.me/{WA}?text=') and 'Lech' in unquote(wa) and 'ana@example.org' in unquote(wa)
              and pg.evaluate('document.activeElement.id') == 'mail-instead' and 'Lech' in pg.input_value('#f-copy')
              and len(posts()) == before + reached and len(mailtos) == opened,
              f'{how}: the page says so and offers e-mail and WhatsApp with the message ready')
        pg.click('#mail-instead')
        check(len(mailtos) == opened + 1 and pg.get_attribute(SUBMIT, 'aria-disabled') is None, f'{how}: one click opens the e-mail app; the form can be sent again')
        configure(MIN_SECONDS='1', answer='ok')
    pg.unroute(ENDPOINT)

    # a Worker that never answers, in a browser without AbortController: the page stops waiting after 30 seconds, and the
    # answer that comes later changes nothing
    slow = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
    slow.add_init_script('delete window.AbortController')
    held = []
    slow.route(ENDPOINT, lambda r: held.append(r) if r.request.method == 'POST' else r.fulfill(
        status=204, headers={'Access-Control-Allow-Origin': BASE, 'Access-Control-Allow-Methods': 'POST', 'Access-Control-Allow-Headers': 'Content-Type'}))
    slow.goto(BASE + '/enquire/?destination=lech#name=Ana&email=ana%40example.org')
    time.sleep(1.6)
    slow.click(SUBMIT)
    slow.wait_for_selector('#mail-fallback:not([hidden])', timeout=40000)
    waited = slow.inner_text('#form-status')
    for r in held:
        r.fulfill(status=200, headers={'Access-Control-Allow-Origin': BASE, 'Content-Type': 'application/json'},
                  body=json.dumps({'ok': True, 'id': 'ENQ-2026-9999'}))
    time.sleep(1)
    check(held and waited.startswith('We could not send') and slow.inner_text('#form-status') == waited
          and 'is-sent' not in (slow.get_attribute('#enquiry', 'class') or '') and slow.get_attribute(SUBMIT, 'aria-disabled') is None,
          'no answer within 30 seconds: e-mail and WhatsApp are offered, and a late answer is ignored')
    slow.close()
    check(not errors, f'no script errors ({errors[:2]})')
    browser.close()

host.stdin.close()
host.wait(timeout=10)
httpd.shutdown()
shutil.rmtree(VARIANT, ignore_errors=True)
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
