"""The enquiry form sending straight to our Worker (worker/enquiry.mjs), switched off and on.

Off, as content/site.json has it until the Worker is deployed: nothing on the site names the Worker, the pages may
connect to the site only, and the privacy policy is the one published. On: the site is built again with the endpoint
set to the Worker, run by Node on a local port (tests/worker_host.mjs, a mail binding that only records); the form
sends to it in a browser, in English and Portuguese, and falls back to the e-mail app when the Worker refuses it or
cannot be reached. The Worker's answers to an agent's JSON, to every documented key, to values the catalog does not
list, to a bot, to a flood and to a mail that cannot go out are checked one by one.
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
ID = re.compile(r'EFE-\d{6}-[A-Z2-9]{4}')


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
    check('data-endpoint' not in form and 'name="trap"' not in form and 'id="mail-instead"' not in form,
          f'off: /{lang}enquire/ opens the e-mail app as before (no endpoint, no hidden field)')
check('## Send the enquiry directly' not in read('llms.txt') and 'post' not in json.loads(read('api/catalog.json'))['enquiry'],
      'off: llms.txt and the catalog offer the form link only')
policy_off = read('datenschutz.html')
check('has no server behind it' in policy_off and 'keinen Server im Hintergrund' in policy_off and 'form service' not in policy_off
      and '{{' not in policy_off, 'off: the privacy policy is the published one')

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
        with urllib.request.urlopen(urllib.request.Request(API + path, data=body, method=method, headers=h), timeout=10) as r:
            return r.status, r.headers, r.read().decode('utf-8')
    except urllib.error.HTTPError as err:
        return err.code, err.headers, err.read().decode('utf-8')


def sent():
    with urllib.request.urlopen(API + '/__sent', timeout=10) as r:
        return json.loads(r.read().decode('utf-8'))


def configure(**kw):
    call('POST', kw, path='/__env')


# ---------------------------------------------------------------- on: the site built with the endpoint set
build.SITE['enquiry'] = {'endpoint': ENDPOINT, 'confirmation': True}
try:
    out = build.render_all()
finally:
    build.SITE['enquiry'] = {'endpoint': '', 'confirmation': False}
for path, text in out.items():
    full = os.path.join(VARIANT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

for lang, send, wa, lead in (('', 'Send enquiry', 'Continue on WhatsApp', 'The form sends your enquiry straight to us'),
                             ('es/', 'Enviar consulta', 'Continuar en WhatsApp', 'El formulario nos envía tu consulta directamente'),
                             ('pt/', 'Enviar consulta', 'Continuar no WhatsApp', 'O formulário envia sua consulta diretamente'),
                             ('de/', 'Anfrage senden', 'Weiter auf WhatsApp', 'Das Formular sendet Ihre Anfrage direkt an uns')):
    form = out[lang + 'enquire/index.html']
    check(f'data-endpoint="{ENDPOINT}"' in form and f'type="submit">{send}</button>' in form and f'id="send-whatsapp">{wa}</button>' in form
          and lead in html.unescape(form) and re.search(r'<label for="f-trap">[^<]+</label><input id="f-trap" name="trap" type="text" tabindex="-1"', form)
          and 'id="mail-instead" href="mailto:' in form, f'on: /{lang}enquire/ sends to the Worker ("{send}", "{wa}", the lead says so)')
    check(policy(form) == build.CSP.replace("connect-src 'self'", f"connect-src 'self' {API}"),
          f'on: /{lang}enquire/ may connect to the Worker as well')
others = [p for p in out if p.endswith('.html') and not p.endswith('enquire/index.html')]
check(all("connect-src 'self';" in policy(out[p]) for p in others), f'on: the other {len(others)} pages may still connect to the site only')
for lang in ('', 'de/'):
    text = html.unescape(out[lang + 'datenschutz.html'])
    check('our form service at api.everflowexperience.com' in text and 'Formular-Dienst unter api.everflowexperience.com' in text
          and 'Art. 28 GDPR' in text and 'Art. 28 DSGVO' in text and 'has no server behind it' not in text
          and 'deleted 12 months after our last contact' in text and 'Löschung 12 Monate nach unserem letzten Kontakt' in text
          and 'confirmation of receipt' in text and 'Eingangsbestätigung' in text
          and 'send the enquiry straight to our form service' in text and '{{' not in text,
          f'on: /{lang}datenschutz.html describes the Worker, Cloudflare as processor, 12 months, the confirmation')
summary = out['llms.txt']
heads = re.findall(r'^## (.+)$', summary, re.M)
check(heads[:3] == ['Request a proposal', 'Send the enquiry directly', 'What happens next'], f'on: llms.txt adds "Send the enquiry directly" ({heads[:3]})')
direct = summary.split('## Send the enquiry directly', 1)[1].split('##', 1)[0]
example = json.loads(re.search(r'Example: `(\{.*\})`', direct).group(1))
documented = set(build.ENQUIRY_QUERY) | set(build.ENQUIRY_HASH) | set(build.ENQUIRY_JSON)
check(f'`POST {ENDPOINT}`' in direct and 'once the traveller has agreed' in direct and set(example) <= documented
      and example == build.enquiry_json_example() and not WORDS.search(direct),
      'on: llms.txt gives the address, the keys, the answers and an example made of documented keys')
post = json.loads(out['api/catalog.json'])['enquiry']['post']
check(post['url'] == ENDPOINT and post['example'] == example and post['keys'] == build.ENQUIRY_JSON, 'on: the catalog gives the same')
addresses = set(re.findall(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}', summary + out['api/catalog.json']))
check(all(x == build.SITE['email'] or x.endswith('@example.org') for x in addresses),
      f'on: llms.txt and the catalog hold no address but the site\'s and the made-up traveller\'s, as scripts/check.py requires ({sorted(addresses)})')

# ---------------------------------------------------------------- the Worker's answers to an agent
configure(CONFIRM='on')
status, headers, text = call('GET')
check(status == 200 and json.loads(text)['post'].endswith('/enquiry') and json.loads(text)['required'] == ['name', 'email'], 'GET /enquiry describes it')
before = len(sent())
status, _, text = call('POST', example)
answer = json.loads(text)
mails = sent()[before:]
check(status == 200 and answer['ok'] and ID.fullmatch(answer['id']) and 'A person on our team reads every enquiry' in answer['next'],
      f'the example of llms.txt is taken ({answer.get("id")}), with what happens next')
mail = mails[0] if mails else {}
check(len(mails) == 1 and mail['to'] == 'mailbox@example.org' and mail['from'] == 'info@everflowexperience.com'
      and mail['replyTo'] == 'maria@example.org' and answer.get('id', '-') in mail['subject'] and '(agent)' in mail['subject'],
      'one mail to our mailbox, from the site\'s address, Reply-To the traveller, the reference in the subject; no confirmation to an agent\'s traveller')
check(all(s in mail.get('text', '') for s in ('Example Assistant', 'Destination: Zermatt · Megève', 'Type of stay: Chalet',
                                             'Activities: Ski and snowboard coaching', 'Adults: 2', 'Dates: late February')),
      'the mail names the trip with the catalog\'s names')

cat = json.loads(out['api/catalog.json'])
stay = next(s for s in cat['stays'] if s['destination'] == 'lech' and s.get('houses'))
house = stay['houses'][0]['name']
every = {'source': 'agent', 'agent': 'Test Agent', 'lang': 'pt', 'name': 'Ana Silva', 'email': 'ana@example.org',
         'phone': '+55 11 5555 0100', 'message': 'First week in the Alps', 'ages': '6, 9', 'destination': ['lech'], 'advise': True,
         'type': 'chalet', 'house': [house], 'stay': [], 'interest': [cat['interests'][1]['slug']],
         'date_from': f'{YEAR}-02-13', 'date_to': f'{YEAR}-02-20', 'flexible': True, 'dates': 'or the week after',
         'adults': 4, 'children': '2', 'rooms': 3, 'reply': 'whatsapp'}
check(set(every) == documented, f'the next enquiry uses every documented key ({sorted(documented ^ set(every))})')
before = len(sent())
status, _, text = call('POST', every)
mail = (sent()[before:] or [{}])[0]
body = mail.get('text', '')
check(status == 200 and all(s in body for s in ('Test Agent', 'Reply in Portuguese', 'Phone: +55 11 5555 0100', 'Reply by: WhatsApp',
                                                'Not sure yet: advise me', f'{house} ({stay["name"]})', cat['interests'][1]['name'],
                                                f'Arrival: {YEAR}-02-13', f'Departure: {YEAR}-02-20', 'Dates: flexible · or the week after',
                                                'Adults: 4', 'Children: 2', "Children's ages: 6, 9", 'Rooms or bedrooms: 3', 'First week in the Alps')),
      'every documented key reaches the mail; the house brings its stay')

refused = [({**example, 'destination': 'zermatt,nowhere'}, 'destination', 'not in the catalog: nowhere'),
           ({**example, 'email': ''}, 'email', 'required'),
           ({**example, 'email': 'maria@example.org\r\nBcc: x@example.org'}, 'email', 'a valid e-mail address'),
           ({**example, 'reply': 'whatsapp'}, 'phone', 'required for a reply on WhatsApp'),
           ({**example, 'date_from': '2020-01-01'}, 'date_from', 'from today up to three years ahead'),
           ({**example, 'date_from': f'{YEAR}-02-30'}, 'date_from', 'a date as YYYY-MM-DD'),
           ({**example, 'date_from': f'{YEAR}-02-13', 'date_to': f'{YEAR}-02-01'}, 'date_to', 'not before date_from'),
           ({**example, 'children': 'two'}, 'children', 'a whole number from 0 to 999'),
           ({**example, 'name': 'x' * 201}, 'name', 'at most 200 characters'),
           ({**example, 'house': ['No Such House']}, 'house', 'not in the catalog: No Such House'),
           ({**example, 'source': 'robot'}, 'source', '"form" or "agent"')]
before = len(sent())
for data, key, said in refused:
    status, _, text = call('POST', data)
    errors = json.loads(text).get('errors', {})
    check(status == 400 and errors.get(key) == said, f'400 for a wrong {key}: "{errors.get(key)}"')
check(len(sent()) == before, 'and no mail for any of them')
status, _, text = call('POST', {**example, 'destination': 'zermatt, megeve', 'name': 'Eve\r\nBcc: x@example.org', 'message': 'a\u0000b\r\n\r\n\r\n\r\nc'})
mail = (sent()[before:] or [{}])[0]
check(status == 200 and '\n' not in mail.get('subject', '\n') and 'Eve Bcc: x@example.org' in mail.get('subject', '')
      and '\nab\n\nc\n' in mail.get('text', '') and 'Zermatt · Megève' in mail.get('text', ''),
      'a comma-separated list is taken; line breaks never reach the subject; control characters are dropped from the note')

form_like = {**example, 'source': 'form', 'page': '/enquire/', 'trap': '', 't': 5}
before = len(sent())
check(call('POST', form_like)[0] == 403, 'the form\'s source from another origin (or none): 403')
check(call('POST', {**form_like, 'trap': 'http://spam.example'}, {'Origin': BASE})[0] == 422, 'the hidden field filled in: 422')
check(call('POST', {**form_like, 't': 0}, {'Origin': BASE})[0] == 422, 'sent the moment the page opened: 422')
check(len(sent()) == before, 'and no mail for a bot')
check(call('POST', raw=b'{"name": "A"}', headers={'Content-Type': 'text/plain'})[0] == 415, 'not JSON: 415')
check(call('POST', raw=b'{"name": ')[0] == 400 and call('POST', raw=b'[1, 2]')[0] == 400, 'broken JSON or no object: 400')
check(call('POST', {**example, 'message': 'x' * 40000})[0] == 413, 'more than 32 KB: 413')
chunked = [call('POST', raw=iter([json.dumps(example).encode('utf-8')]), headers={'Transfer-Encoding': 'chunked'})[0],
           call('POST', raw=iter([b'{"message": "', b'x' * 20000, b'x' * 20000, b'"}']), headers={'Transfer-Encoding': 'chunked'})[0]]
check(chunked == [200, 413], f'a body sent in chunks, with no Content-Length, is counted as it comes ({chunked})')
check(json.loads(call('POST', {**example, 'phone': '12'})[2]).get('errors', {}).get('phone', '').startswith('a phone number'),
      'an agent gives a real phone number')
configure(limit=1000)  # the confirmation's counts start again
before = len(sent())
for email in ('ana@example.org', 'ana@example.org', 'bea@example.org'):
    status, _, text = call('POST', {**form_like, 'email': email, 'phone': 'ask me by e-mail'}, {'Origin': BASE})
to = [m['to'] for m in sent()[before:] if m['to'] != 'mailbox@example.org']
check(status == 200 and to == ['ana@example.org', 'bea@example.org'],
      f'a guest\'s own words as phone pass on the form; one confirmation a minute to an address ({to})')
status, headers, _ = call('OPTIONS', headers={'Origin': BASE, 'Access-Control-Request-Method': 'POST'})
check(status == 204 and headers.get('Access-Control-Allow-Origin') == BASE and 'POST' in headers.get('Access-Control-Allow-Methods', ''),
      'the site\'s own pages may send from a browser (CORS)')
status, headers, _ = call('OPTIONS', headers={'Origin': 'https://elsewhere.example', 'Access-Control-Request-Method': 'POST'})
check(headers.get('Access-Control-Allow-Origin') is None, 'another website may not')
configure(limit=2)
codes = [call('POST', example)[0] for _ in range(3)]
check(codes == [200, 200, 429], f'too many enquiries in a minute: 429 ({codes})')
configure(limit=1000, fail=True)
status, _, text = call('POST', example)
check(status == 502 and json.loads(text).get('write_to') == 'info@everflowexperience.com', 'a mail that cannot go out: 502, and where to write instead')
configure(fail=False)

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

    pg.goto(BASE + build.ENQUIRY_EXAMPLE + '#name=Ana&email=ana%40example.org&message=Two%20weeks%2C%20maybe')
    box = pg.eval_on_selector('#f-trap', 'el => { const r = el.getBoundingClientRect(); return [r.right, el.tabIndex, el.closest("[aria-hidden]") !== null]; }')
    check(box[0] <= 0 and box[1] == -1 and box[2], 'the hidden field is off screen, out of the tab order and hidden from screen readers')
    time.sleep(1.6)  # the Worker of the tests refuses the form within its first second
    before, mails_before = len(mailtos), len(sent())
    pg.click(SUBMIT)
    pg.locator('#form-status', has_text='EFE-').wait_for(timeout=10000)  # no string to eval: the page's policy forbids it
    new = sent()[mails_before:]
    rid = (ID.search(status_line()) or [''])[0]
    check(len(new) == 2 and rid in new[0]['subject'] and 'sent with the form on /enquire/ (English)' in new[0]['text']
          and 'Destination: Zermatt · Megève' in new[0]['text'] and 'Two weeks, maybe' in new[0]['text'] and new[0]['replyTo'] == 'ana@example.org',
          f'/enquire/: "Send enquiry" sends the trip to the Worker ({rid})')
    confirm = new[1] if len(new) == 2 else {}
    check(confirm.get('to') == 'ana@example.org' and rid in confirm.get('subject', '') and rid in confirm.get('text', '')
          and 'Ana' not in confirm.get('text', '') and 'Two weeks' not in confirm.get('text', '') and 'Thank you for your enquiry' in confirm.get('text', ''),
          'the guest gets the confirmation with the reference only, in English, never what was typed')
    check(status_line().startswith('Thank you. Your enquiry has reached us under the reference ' + rid) and len(mailtos) == before
          and pg.get_attribute(SUBMIT, 'aria-disabled') == 'true' and pg.is_hidden('#mail-fallback'),
          'the page thanks with the reference; no e-mail app opens')
    pg.click(SUBMIT, force=True)  # aria-disabled: Playwright would wait for it to be enabled
    time.sleep(0.5)
    check(len(sent()) == mails_before + 2, 'a second click sends nothing more')
    check(not console and not errors, f'no script or policy error while sending ({(console + errors)[:2]})')

    # Portuguese, WhatsApp, a collection's houses
    two = [h['name'] for h in stay['houses'][:2]]
    query = (f'destination=lech&type=chalet&stay={stay["slug"]}&' + '&'.join('house=' + quote(n) for n in two)
             + f'&date_from={YEAR}-02-13&date_to={YEAR}-02-20&adults=4&children=2&rooms=3&reply=whatsapp')
    pg.goto(f'{BASE}/pt/enquire/?{query}#name=Ana%20Silva&email=ana.silva%40example.org&phone=%2B55%2011%205555%200100&ages=6%2C%209')
    check(pg.inner_text(SUBMIT) == 'Enviar consulta' and pg.inner_text('#send-whatsapp') == 'Continuar no WhatsApp', '/pt/enquire/: the buttons in Portuguese')
    time.sleep(1.6)
    mails_before = len(sent())
    pg.click(SUBMIT)
    pg.locator('#form-status', has_text='EFE-').wait_for(timeout=10000)  # no string to eval: the page's policy forbids it
    new = sent()[mails_before:]
    body = new[0]['text'] if new else ''
    check(all(f'{n} ({stay["name"]})' in body for n in two) and '/pt/enquire/ (Portuguese)' in body and 'Reply by: WhatsApp' in body
          and "Children's ages: 6, 9" in body and f'Arrival: {YEAR}-02-13' in body and 'Phone: +55 11 5555 0100' in body,
          'the Portuguese enquiry reaches us with its houses, WhatsApp, the dates and the ages')
    check(len(new) == 2 and 'Agradecemos sua consulta' in new[1]['text'] and status_line().startswith('Obrigado. Recebemos sua consulta'),
          'the confirmation and the thanks are in Portuguese')

    # refused (too soon) and unreachable: the e-mail app is one click away
    for how, setup in (('refused', lambda: configure(MIN_SECONDS='60')), ('unreachable', lambda: pg.route(ENDPOINT, lambda r: r.abort()))):
        pg.goto(BASE + '/enquire/?destination=lech#name=Ana&email=ana%40example.org')
        setup()
        mails_before, before = len(sent()), len(mailtos)
        pg.click(SUBMIT)
        pg.wait_for_selector('#mail-fallback:not([hidden])', timeout=25000)
        href = pg.get_attribute('#mail-instead', 'href') or ''
        check(status_line() == 'We could not send your enquiry from this page. You can send it by e-mail instead.'
              and href.startswith('mailto:info@everflowexperience.com?subject=') and 'Lech' in unquote(href)
              and pg.evaluate('document.activeElement.id') == 'mail-instead' and 'Lech' in pg.input_value('#f-copy')
              and len(sent()) == mails_before and len(mailtos) == before,
              f'{how}: nothing is sent, the page says so and offers the e-mail app with the message ready')
        pg.click('#mail-instead')
        check(len(mailtos) == before + 1 and pg.get_attribute(SUBMIT, 'aria-disabled') is None, f'{how}: one click opens it; the form can be sent again')
    pg.unroute(ENDPOINT)
    configure(MIN_SECONDS='1')

    # a Worker that never answers, in a browser without AbortController: the page stops waiting after 20 seconds, and the
    # answer that comes later changes nothing
    slow = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
    slow.add_init_script('delete window.AbortController')
    held = []
    slow.route(ENDPOINT, lambda r: held.append(r) if r.request.method == 'POST' else r.fulfill(
        status=204, headers={'Access-Control-Allow-Origin': BASE, 'Access-Control-Allow-Methods': 'POST', 'Access-Control-Allow-Headers': 'Content-Type'}))
    slow.goto(BASE + '/enquire/?destination=lech#name=Ana&email=ana%40example.org')
    time.sleep(1.6)
    slow.click(SUBMIT)
    slow.wait_for_selector('#mail-fallback:not([hidden])', timeout=30000)
    waited = slow.inner_text('#form-status')
    for r in held:
        r.fulfill(status=200, headers={'Access-Control-Allow-Origin': BASE, 'Content-Type': 'application/json'},
                  body=json.dumps({'ok': True, 'id': 'EFE-261216-LATE', 'next': ''}))
    time.sleep(1)
    check(held and waited.startswith('We could not send') and slow.inner_text('#form-status') == waited
          and 'is-sent' not in (slow.get_attribute('#enquiry', 'class') or '') and slow.get_attribute(SUBMIT, 'aria-disabled') is None,
          'no answer within 20 seconds: the e-mail app is offered, and a late answer is ignored')
    slow.close()
    check(not errors, f'no script errors ({errors[:2]})')
    browser.close()

host.stdin.close()
host.wait(timeout=10)
httpd.shutdown()
shutil.rmtree(VARIANT, ignore_errors=True)
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
