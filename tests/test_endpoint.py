"""The enquiry form sending straight to our Worker (worker/enquiry.mjs), switched off and on.

Off, as content/site.json keeps it until the Worker is deployed: the site is built here with the endpoint empty,
whatever content/site.json says. Nothing on it names the Worker, the pages may connect to the site only, and the
privacy policy is the one published. On: the site is built again with the endpoint set to the Worker, run by Node on a
local port in front of a stand-in for our enquiry spreadsheet (tests/worker_host.mjs). The form sends the data contract
v2 to it in a browser, in English, Spanish and Portuguese, says on the page what the spreadsheet would refuse, and
offers e-mail and WhatsApp with the message ready whenever the enquiry is not taken. The Worker's answers to an agent's
JSON, to values the catalog does not list (and to a stay published after the Worker read it, to reads of the catalog
that come late, hang or end out of order, and to a clock set back), to a bot, to a flood, to each answer of the
spreadsheet and to one that comes too late are checked one by one.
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

from playwright.sync_api import expect, sync_playwright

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
NOT_SENT = 'We could not send your enquiry from this page. You can send it by e-mail or on WhatsApp instead, with the message ready.'
LONG = 'The message was too long for some e-mail apps, so it was shortened there. The full message is below, ready to copy.'
MAIL = f'Your e-mail app should open with the message ready. Send it from there. If nothing opens, write to {build.SITE["email"]}.'
WA_SAID = 'WhatsApp should open with the message ready. Send it from there.'
COPIED = 'Message copied'
# what the spreadsheet's validateEnquiry_ refuses an agent's enquiry without: "v": 2, "source": "agent", agent.name, the
# traveller's name and an e-mail (the traveller's, or agent.contact_email); adults may be left out
REQUIRED = {'v', 'source', 'agent', 'name', 'email'}
# the texts of the privacy policy that stand only while the form sends to the Worker (3.1, 3.4 and 9)
DIRECT_TEXTS = ('the service behind our enquiry form', 'der Dienst hinter unserem Anfrageformular', 'form service', 'Formular-Dienst',
                'spreadsheet', 'Anfragetabelle', 'confirmation of receipt', 'Eingangsbestätigung', 'send the enquiry straight',
                'die Anfrage direkt', 'after our last contact', 'nach unserem letzten Kontakt', '{{')


def check(cond, what):
    print(('ok    ' if cond else 'FAIL  ') + what)
    if not cond:
        fails.append(what)


def policy(text):
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', text)
    return html.unescape(m.group(1)) if m else ''


def privacy_line(form):
    """The line under the buttons of the form, as it reads: what happens on a click, what the details are for."""
    m = re.search(r'<p class="small">((?:(?!</p>).)*<a href="[^"]*datenschutz\.html#(?:enquiry-form|anfrageformular)">(?:(?!</p>).)*)</p>', form)
    return html.unescape(re.sub(r'<[^>]+>', '', m.group(1))) if m else ''


def built(point):
    """The pages, llms.txt and the catalog as the build writes them, with the form's endpoint set to `point` ('': off),
    whatever content/site.json says."""
    saved = build.SITE.get('enquiry')
    build.SITE['enquiry'] = {'endpoint': point}
    try:
        return build.render_all()
    finally:
        if saved is None:
            del build.SITE['enquiry']
        else:
            build.SITE['enquiry'] = saved


def described_as(locator, text):
    """True when a screen reader reads `text` as the element's description."""
    try:
        expect(locator).to_have_accessible_description(text, timeout=3000)
        return True
    except AssertionError:
        return False


# ---------------------------------------------------------------- off: the site built with the endpoint empty
off = built('')
named = sorted(p for p, text in off.items() if 'api.everflowexperience.com' in text)
check(not named, f'off: no page, no llms.txt and no catalog names the Worker ({named[:3]})')
pages = [p for p in off if p.endswith('.html')]
check(all("connect-src 'self';" in policy(off[p]) for p in pages), f'off: every page may connect to the site only ({len(pages)} pages)')
opens = {'': 'Your e-mail app or WhatsApp opens with the message ready. We use your details only to answer you: ',
         'es/': 'Se abre tu aplicación de correo o WhatsApp con el mensaje listo. Usamos tus datos solo para responderte: ',
         'pt/': 'Seu aplicativo de e-mail ou o WhatsApp abre com a mensagem pronta. Usamos seus dados apenas para responder a você: ',
         'de/': 'Ihre E-Mail-App oder WhatsApp öffnet sich mit der fertigen Nachricht. Wir verwenden Ihre Daten nur, um Ihnen zu antworten: '}
for lang in LANG_DIRS:
    form = off[lang + 'enquire/index.html']
    check('data-endpoint' not in form and 'name="hp"' not in form and 'id="mail-instead"' not in form and 'id="wa-instead"' not in form
          and 'maxlength="3000"' not in form and 'maxlength="128"' not in form and 'id="g-stay-error"' not in form
          and 'aria-describedby="g-destination-error"' not in form and 'aria-describedby="g-stay-error"' not in form,
          f'off: /{lang}enquire/ opens the e-mail app as before (no endpoint, no hidden field, no limits or group errors of the spreadsheet)')
    check(privacy_line(form).startswith(opens[lang]), f'off: /{lang}enquire/ says under the buttons that an app opens, and what the details are for ({privacy_line(form)[:80]})')
check('## Send the enquiry directly' not in off['llms.txt'] and 'post' not in json.loads(off['api/catalog.json'])['enquiry'],
      'off: llms.txt and the catalog offer the form link only')
for lang in ('', 'de/'):
    text = html.unescape(off[lang + 'datenschutz.html'])
    found = [x for x in DIRECT_TEXTS if x in text]
    # the sentence may go on: the visitor's list (another pull request) adds where the stays are kept
    check('The enquiry form on this website has no server behind it.' in text and 'Nothing is stored on the website itself' in text
          and 'Das Anfrageformular dieser Website hat keinen Server im Hintergrund.' in text
          and 'Auf der Website selbst wird nichts gespeichert' in text and not found,
          f'off: /{lang}datenschutz.html has the published 3.4 (the form has no server behind it) and none of the texts for the Worker ({found})')

# ---------------------------------------------------------------- the Worker, run by Node
catalog_reads = []  # the Worker's requests for the catalog, with their query: ?fresh=… is a read past the caches
fresh_fails = threading.Event()  # while it is set, a read past the caches gets a server error
# how the site answers the Worker's next reads of the catalog: 'usual', a body for the usual reads in place of the
# file, as Cloudflare's cache may hand out an older copy; 'slow_usual', seconds the next usual read waits (once),
# after 'skip' usual reads that do not; 'slow_fresh', seconds every read past the caches waits
answering = {'usual': None, 'slow_usual': 0.0, 'skip': 0, 'slow_fresh': 0.0}
answering_lock = threading.Lock()


class Overlay(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def do_GET(self):
        if self.path.startswith('/api/catalog.json'):
            catalog_reads.append(self.path)
            past = self.path.startswith('/api/catalog.json?fresh=')
            if fresh_fails.is_set() and past:
                self.send_error(500)
                return
            with answering_lock:
                if past:
                    wait = answering['slow_fresh']
                elif answering['skip']:
                    answering['skip'] -= 1
                    wait = 0.0
                else:
                    wait = answering['slow_usual']
                    answering['slow_usual'] = 0.0
                older = None if past else answering['usual']
            time.sleep(wait)
            if older is not None:
                body = older.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        super().do_GET()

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
out = built(ENDPOINT)
for path, text in out.items():
    full = os.path.join(VARIANT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

for lang, send, wa in (('', 'Send enquiry', 'Continue on WhatsApp'), ('es/', 'Enviar consulta', 'Continuar en WhatsApp'),
                       ('pt/', 'Enviar consulta', 'Continuar no WhatsApp'), ('de/', 'Anfrage senden', 'Weiter auf WhatsApp')):
    form = out[lang + 'enquire/index.html']
    check(f'data-endpoint="{ENDPOINT}"' in form and f'type="submit">{send}</button>' in form and f'id="send-whatsapp">{wa}</button>' in form
          and privacy_line(form) == privacy_line(off[lang + 'enquire/index.html']).split('. ', 1)[1]
          and re.search(r'<label for="f-hp">[^<]+</label><input id="f-hp" name="hp" type="text" tabindex="-1"', form)
          and 'id="mail-instead" href="mailto:' in form and f'id="wa-instead" href="https://wa.me/{WA}"' in form,
          f'on: /{lang}enquire/ sends to the Worker ("{send}", "{wa}"); e-mail and WhatsApp stand ready, and the line under the buttons no longer says that an app opens')
    check(all(f'name="{n}" type="{t}" maxlength="{m}"' in form for n, t, m in (('name', 'text', 100), ('email', 'email', 254),
                                                                                 ('phone', 'tel', 40), ('dates', 'text', 128), ('ages', 'text', 60)))
          and 'rows="3" maxlength="3000"' in form and 'id="g-destination-error"' in form and 'id="g-stay-error"' in form,
          f'on: /{lang}enquire/ takes what the spreadsheet takes')
    check('id="g-destination" aria-describedby="g-destination-error"' in form and 'id="g-stay" aria-describedby="g-stay-error"' in form,
          f'on: /{lang}enquire/: the destinations and the stays name their own error, read with the group')
    check(policy(form) == build.CSP.replace("connect-src 'self'", f"connect-src 'self' {API}"),
          f'on: /{lang}enquire/ may connect to the Worker as well')
others = [p for p in out if p.endswith('.html') and not p.endswith('enquire/index.html')]
check(all("connect-src 'self';" in policy(out[p]) for p in others), f'on: the other {len(others)} pages may still connect to the site only')
for lang in ('', 'de/'):
    text = html.unescape(out[lang + 'datenschutz.html'])
    hosting = re.findall(r'<h3>3\.1 .*?(?=<h3>3\.2 )', text, re.S)  # 3.1 in English, then in German
    check(len(hosting) == 2 and all('Cloudflare, Inc.' in h for h in hosting)
          and 'the service behind our enquiry form, see section 3.4' in hosting[0]
          and 'der Dienst hinter unserem Anfrageformular, siehe Abschnitt 3.4' in hosting[1],
          f'on: /{lang}datenschutz.html: 3.1 names Cloudflare as the service behind the enquiry form')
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
# true only once the spreadsheet's DRY_RUN is off (docs/ENQUIRY_ENDPOINT.md, step 7): this check changes with it
confirms = '"contact_email": where our confirmation goes when the traveller gives no e-mail'
check(confirms in direct and confirms in json.loads(out['api/catalog.json'])['enquiry']['post']['keys']['agent'],
      'on: llms.txt and the catalog say where our confirmation goes when an agent gives agent.contact_email')
enquiry = json.loads(out['api/catalog.json'])['enquiry']
post = enquiry['post']
check(post['url'] == ENDPOINT and post['example'] == example and post['keys'] == build.ENQUIRY_V2 and post['version'] == 2,
      'on: the catalog gives the same')
said = {k for k, v in build.ENQUIRY_V2.items() if 'required' in v}
check(said == REQUIRED and build.ENQUIRY_V2['name'].startswith("the traveller's name (required)")
      and 'required unless agent.contact_email is given' in build.ENQUIRY_V2['email'] and 'leave it out' in build.ENQUIRY_V2['adults']
      and enquiry['required'] == ['name', 'email'],
      f'on: the contract v2 calls required only what the spreadsheet requires; adults may be left out ({sorted(said ^ REQUIRED)})')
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
status, _, _ = call('POST', {**example, 'destinations': ['austria', 'megeve']})
check(status == 200, 'a country, for anywhere in it, is taken as a destination')

# a stay published after the Worker read the catalog, even a copy read a second ago (Cloudflare's cache may hand it an
# older one): a value the copy does not know has the catalog read again past both caches (?fresh=), at most once a
# minute, a failed read included. The clock of tests/worker_host.mjs moves on instead of the test waiting.
served = os.path.join(VARIANT, 'api', 'catalog.json')
newcomer = {**plain_stay, 'slug': 'just-published', 'name': 'Just Published'}
just = {**example, 'stays': [{'stay': 'just-published'}]}
nowhere = {**example, 'stays': [{'stay': 'nowhere'}]}


def refused(answer):
    return answer[0] == 400 and json.loads(answer[2])['error'] == 'invalid_field:stays'


configure(advance=301)  # past the copy's five minutes and past the last read beyond the caches
reads = len(catalog_reads)
status, _, _ = call('POST', example)
check(status == 200 and catalog_reads[reads:] == ['/api/catalog.json'], f'after five minutes the Worker reads the catalog anew ({catalog_reads[reads:]})')
with open(served, 'w', encoding='utf-8', newline='\n') as f:
    f.write(json.dumps({**cat, 'stays': cat['stays'] + [newcomer]}, ensure_ascii=False, indent=1) + '\n')
reads = len(catalog_reads)
kept = relayed()['kept']
status, _, _ = call('POST', just)
fresh = catalog_reads[reads:]
check(status == 200 and len(fresh) == 1 and fresh[0].startswith('/api/catalog.json?fresh='),
      f'a stay published after the Worker read the catalog a second ago: it reads it again past the caches and takes the stay at once ({fresh})')
check(relayed()['kept'] == kept + 1,
      "that read is handed to waitUntil: on Cloudflare it goes on, and ends the others' wait, when its visitor has gone")
check(refused(call('POST', nowhere)) and len(catalog_reads) == reads + 1,
      'a stay the catalog does not list is refused, and the catalog is not read again within the minute')
check(relayed()['kept'] == kept + 1, 'an enquiry that reads nothing past the caches hands nothing to waitUntil')
configure(advance=61)
check(refused(call('POST', nowhere)) and len(catalog_reads) == reads + 2 and catalog_reads[-1].startswith('/api/catalog.json?fresh='),
      'a minute on, the catalog is read once more, and that stay is still refused')
fresh_fails.set()
configure(advance=61)
first, second = call('POST', nowhere), call('POST', nowhere)
check(refused(first) and refused(second) and len(catalog_reads) == reads + 3 and catalog_reads[-1].startswith('/api/catalog.json?fresh='),
      'the site fails the read past the caches: the Worker decides with its own copy, and does not try again within the minute')
configure(advance=61)
check(refused(call('POST', nowhere)) and len(catalog_reads) == reads + 4 and catalog_reads[-1].startswith('/api/catalog.json?fresh='),
      'a minute on, it tries once more')
fresh_fails.clear()
asked = relayed()['catalog']
past = [r for r in asked if r['query'].startswith('?fresh=')]
usual = [r for r in asked if not r['query']]
check(past and usual and all(r['cf'] is None for r in past) and all(r['cf'] == {'cacheTtl': 300, 'cacheEverything': True} for r in usual),
      f'the usual reads ask Cloudflare to keep the catalog five minutes; a read past the caches asks for nothing ({len(usual)} usual, {len(past)} past)')


def kinds(reads):
    return ['past' if r.startswith('/api/catalog.json?fresh=') else 'usual' for r in reads]


got = {}


def ask(key, data):
    got[key] = call('POST', data)[0]


# Cloudflare's cache does not list the stay just published yet; two enquiries name it, the second while the catalog
# is read past the caches for the first: both wait for that one read, and both are taken
answering.update(usual=out['api/catalog.json'], slow_fresh=1.0)
configure(advance=301)
reads = len(catalog_reads)
pair = [threading.Thread(target=ask, args=(k, just)) for k in ('first', 'second')]
pair[0].start()
time.sleep(0.4)
pair[1].start()
for t in pair:
    t.join()
check(got == {'first': 200, 'second': 200} and kinds(catalog_reads[reads:]).count('past') == 1,
      f'two enquiries name a stay just published, the second while the catalog is read past the caches for the first: both wait '
      f'for that one read, and both are taken ({got}, {kinds(catalog_reads[reads:])})')
answering.update(slow_fresh=0.0)

# a read that started earlier and ends later never replaces a newer copy: while a slow usual read for one enquiry is on
# its way, another reads the catalog itself, past the caches as well, and the stay it names stays known afterwards
got.clear()
configure(advance=301)
answering.update(slow_usual=1.5)
reads = len(catalog_reads)
slow_one = threading.Thread(target=ask, args=('slow', example))
slow_one.start()
time.sleep(0.4)
ask('meanwhile', just)
slow_one.join()
ask('after', just)
check(got == {'slow': 200, 'meanwhile': 200, 'after': 200} and kinds(catalog_reads[reads:]) == ['usual', 'usual', 'past'],
      f'a slow read of the catalog that ends after a newer one leaves the newer copy: the stay just published stays known '
      f'({got}, {kinds(catalog_reads[reads:])})')

# a usual read may bring Cloudflare's copy, up to five minutes old, even when it starts after a read past the caches:
# the copy read past the caches is kept, whether the usual read ends before it or after it. For enquiry A the copy has
# run out, and its read takes five minutes by the clock (jump), so that when C comes, 0.4 seconds after the read past
# the caches started for A, C's copy has run out as well and C reads the catalog the usual way. A's read past the caches
# takes a second or more: C comes well before it ends
for case, slow in (('ends first', {'slow_fresh': 1.2}), ('ends last', {'slow_fresh': 1.0, 'skip': 1, 'slow_usual': 1.5})):
    got.clear()
    answering.update(slow)
    configure(advance=301, jump=301)
    reads = len(catalog_reads)
    first = threading.Thread(target=ask, args=('A', just))
    first.start()
    time.sleep(0.4)
    ask('C', example)
    first.join()
    ask('D', just)
    check(got == {'A': 200, 'C': 200, 'D': 200} and kinds(catalog_reads[reads:]) == ['usual', 'past', 'usual'],
          f'a usual read that starts after a read past the caches and {case}: the copy read past the caches is kept, for '
          f'the enquiry that asked for it and the next ({got}, {kinds(catalog_reads[reads:])})')
    answering.update(slow_fresh=0.0, skip=0, slow_usual=0.0)
answering.update(usual=None)

# a read that hangs counts as failed after two seconds: the copy decides
configure(advance=301)
answering.update(slow_usual=6.0)
started = time.monotonic()
status, _, _ = call('POST', example)
took = time.monotonic() - started
check(status == 200 and took < 4, f'a usual read of the catalog that hangs: after two seconds the old copy decides, and the enquiry is taken ({took:.1f} s)')
configure(advance=61)
answering.update(slow_fresh=6.0)
reads = len(catalog_reads)
got.clear()
started = time.monotonic()
first = threading.Thread(target=ask, args=('first', nowhere))
first.start()
time.sleep(0.4)
waited = time.monotonic()
ask('second', nowhere)
waited = time.monotonic() - waited
first.join()
took = time.monotonic() - started
check(got == {'first': 400, 'second': 400} and took < 4 and waited < 3 and kinds(catalog_reads[reads:]).count('past') == 1,
      f'a read past the caches that hangs: after two seconds the copy decides, also for the enquiry that waited for it '
      f'({took:.1f} s, {waited:.1f} s, {kinds(catalog_reads[reads:])})')
answering.update(slow_fresh=0.0)


def gone(data):
    """Sends an enquiry and goes after a second without its answer, as a visitor may."""
    try:
        urllib.request.urlopen(urllib.request.Request(ENDPOINT, data=json.dumps(data).encode('utf-8'), method='POST',
                                                      headers={'Content-Type': 'application/json'}), timeout=1)
    except OSError:
        pass


# a read past the caches that never ends (on Cloudflare, one whose request was cancelled though it was handed to
# waitUntil): the enquiries after it wait for it no longer than such a read may take, and a minute on the catalog is
# read past the caches again
configure(advance=61, stuck=1)
asked = len(relayed()['catalog'])
gone(nowhere)
started = time.monotonic()
second = call('POST', nowhere)
waited = time.monotonic() - started
configure(advance=61)
third = call('POST', nowhere)
past = [r['query'][:7] for r in relayed()['catalog'][asked:]]  # the Worker's requests: the one that never ends included
check(refused(second) and waited < 2.4 and refused(third) and past == ['?fresh=', '?fresh='],
      f'a read past the caches that never ends: the next enquiry waits for it no longer than such a read may take, and a '
      f'minute on the catalog is read past the caches again ({waited:.1f} s, {past})')

# the clock set back: a copy, and a read past the caches, dated ahead of it hold nothing off. A stay published since
# the copy was read is known at once: the copy is read again, and the new one takes its place
later = {**plain_stay, 'slug': 'published-later', 'name': 'Published Later'}
with open(served, 'w', encoding='utf-8', newline='\n') as f:
    f.write(json.dumps({**cat, 'stays': cat['stays'] + [newcomer, later]}, ensure_ascii=False, indent=1) + '\n')
configure(advance=-600)
reads = len(catalog_reads)
status, _, _ = call('POST', {**example, 'stays': [{'stay': 'published-later'}]})
check(status == 200 and kinds(catalog_reads[reads:]) == ['usual'],
      f'the clock set back ten minutes: the Worker reads the catalog anew, and that copy takes the place of the one dated '
      f'ahead of the clock ({status}, {kinds(catalog_reads[reads:])})')
reads = len(catalog_reads)
check(refused(call('POST', nowhere)) and kinds(catalog_reads[reads:]) == ['past'],
      f'and it reads the catalog past the caches for a value it does not know, though its last such read is dated ahead '
      f'of the clock ({kinds(catalog_reads[reads:])})')
check(refused(call('POST', nowhere)) and len(catalog_reads) == reads + 1, 'then, within the minute, it reads it no more')
configure(advance=600)

# the clock set back while a read past the caches is on its way, so that another may start meanwhile: the end of the
# first does not end the wait for the second. A reads past the caches, slowly; the clock goes back ten minutes; B
# reads past the caches as well; A's read ends; C names the same stay as both, and waits for B's read
answering.update(usual=out['api/catalog.json'], slow_fresh=1.6)
configure(advance=301)
got.clear()
reads = len(catalog_reads)
first = threading.Thread(target=ask, args=('A', just))
first.start()
time.sleep(0.3)
configure(advance=-600)
time.sleep(0.6)
second = threading.Thread(target=ask, args=('B', just))
second.start()
time.sleep(1.1)  # A's read has ended, 1.6 seconds after it started; B's ends 0.5 seconds from now
ask('C', just)
first.join()
second.join()
configure(advance=600)
answering.update(usual=None, slow_fresh=0.0)
check(got == {'A': 200, 'B': 200, 'C': 200} and kinds(catalog_reads[reads:]) == ['usual', 'past', 'usual', 'past', 'usual'],
      f'the clock set back while a read past the caches is on its way, and a second one started: when the first ends, an '
      f'enquiry still waits for the second ({got}, {kinds(catalog_reads[reads:])})')
with open(served, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out['api/catalog.json'])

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
# the catalog read for 26 seconds (by the clock), then a slow spreadsheet: it still has its 25 seconds, as the time
# the catalog took is bounded on its own, and an enquiry it has stored is never answered as not sent
configure(advance=301, jump=26, delay=3000)
before = len(posts())
started = time.monotonic()
status, _, text = call('POST', example)
took = time.monotonic() - started
configure(delay=0)
check(status == 200 and json.loads(text)['ok'] is True and len(posts()) == before + 1 and 2.9 < took < 6,
      f'the catalog took 26 seconds by the clock, the spreadsheet 3: the spreadsheet still has its 25 seconds, and its answer comes through ({took:.1f} s)')
# a spreadsheet that answers after the Worker's 25 seconds: the Worker stops waiting and answers unavailable. The
# Worker host cuts the wait to one second (its only timer of 25 seconds); the spreadsheet answers after three
configure(cut=1000, delay=3000)
before = len(posts())
started = time.monotonic()
status, _, text = call('POST', example)
took = time.monotonic() - started
configure(cut=0, delay=0)
check(status == 502 and json.loads(text) == {'ok': False, 'error': 'unavailable'} and len(posts()) == before + 1 and 0.9 < took < 2.5,
      f'a spreadsheet that answers after the Worker\'s 25 seconds (cut here to one): 502 unavailable, the enquiry having '
      f'reached it once ({took:.1f} s)')
time.sleep(2.2)  # the stand-in's three seconds end, with no one waiting for its answer


def number(pattern, text):
    """The number a pattern finds in a text, digit separators allowed; None when it finds none."""
    m = re.search(pattern, text, re.M)
    return int(m.group(1).replace('_', '')) if m else None


# the form waits longer than the Worker can take: the spreadsheet's wait, a usual read of the catalog, then a read past
# the caches or the wait for another's (50 looks, 50 ms apart), with seconds to spare; the guide says the same
with open(os.path.join(ROOT, 'worker', 'enquiry.mjs'), encoding='utf-8') as f:
    worker_code = f.read()
with open(os.path.join(ROOT, 'assets', 'js', 'everflow.js'), encoding='utf-8') as f:
    page_code = f.read()
with open(os.path.join(ROOT, 'docs', 'ENQUIRY_ENDPOINT.md'), encoding='utf-8') as f:
    guide = ' '.join(f.read().split())
spreadsheet, catalog_wait = number(r'^const WAIT = ([\d_]+);', worker_code), number(r'^const READ_WAIT = ([\d_]+);', worker_code)
looks = re.search(r'reading\(\) && (\w+) < ([\d_]+); \1 \+= 1\) await pause\(([\d_]+)\)', worker_code)
form_waits = [int(x.replace('_', '')) for x in re.findall(r'if \(mine === attempt\) \{ attempt\+\+; failed\(\); \} \}, ([\d_]+)\);', page_code)]
check(spreadsheet == 25000 and catalog_wait is not None and looks is not None and form_waits == [35000]
      and spreadsheet + catalog_wait + max(catalog_wait, int(looks[2].replace('_', '')) * int(looks[3].replace('_', ''))) + 3000 <= form_waits[0]
      and 'The Worker waits at most 25 seconds for the spreadsheet, and takes at most about 30 in all, the catalog included. '
          'The form waits 35, so the Worker\'s answer always comes first.' in guide,
      f'the form waits 35 seconds, more than the Worker can take, as the guide says ({spreadsheet}, {catalog_wait}, {form_waits})')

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
    pg.context.route('https://wa.me/**', lambda r: r.abort())  # a WhatsApp link the test follows goes nowhere
    errors, console = [], []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
    mailtos = []
    pg.on('request', lambda r: mailtos.append(r.url) if r.url.startswith('mailto:') else None)

    def status_line():
        return pg.inner_text('#form-status')

    def count_sent():
        """Counts the event the page dispatches on the form once the enquiry is taken: window.sentEvents; what it says
        was sent: window.sentDetail."""
        pg.eval_on_selector('#enquiry', "form => { window.sentEvents = 0; window.sentDetail = null; form.addEventListener("
                                        "'everflow:sent', ev => { window.sentEvents += 1; window.sentDetail = ev.detail; }); }")

    def open_form(url, contact='#name=Ana&email=ana%40example.org'):
        """Opens the form (a fresh page: an address that differs only after # would not load again) and waits past
        the form's own check of the seconds; the Worker of the tests refuses the form within its first second."""
        pg.goto('about:blank')
        pg.goto(BASE + url + contact)
        count_sent()
        time.sleep(1.6)

    def send(url, contact='#name=Ana&email=ana%40example.org'):
        """Opens the form and sends it; returns how many enquiries had reached the spreadsheet before."""
        open_form(url, contact)
        before = len(posts())
        pg.click(SUBMIT)
        return before

    def taken(before):
        """Waits up to 10 seconds for the thanks; the enquiry that reached the spreadsheet ({} when none did)."""
        for _ in range(100):  # no wait_for_function: the page's policy forbids a string to eval
            if 'ENQ-' in status_line():
                break
            pg.wait_for_timeout(100)
        new = posts()[before:]
        return json.loads(new[0]['body']) if new else {}

    before = send(build.ENQUIRY_EXAMPLE, '#name=Ana&email=ana%40example.org&message=Two%20weeks%2C%20maybe')
    box = pg.eval_on_selector('#f-hp', 'el => { const r = el.getBoundingClientRect(); return [r.right, el.tabIndex, el.closest("[aria-hidden]") !== null]; }')
    check(box[0] <= 0 and box[1] == -1 and box[2], 'the hidden field is off screen, out of the tab order and hidden from screen readers')
    sent = taken(before)
    new = posts()[before:]
    rid = (ID.search(status_line()) or [''])[0]
    want = {'v': 2, 'source': 'web', 'lang': 'en', 'source_page': '/enquire/', 'name': 'Ana', 'email': 'ana@example.org', 'phone': '',
            'reply_via': 'email', 'destinations': ['megeve', 'zermatt'], 'open_to_suggestions': False, 'stay_types': ['chalet'],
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
    check(pg.evaluate('window.sentEvents') == 1, 'the form is told once that the enquiry was taken (the event everflow:sent)')
    check(pg.evaluate('window.sentDetail') == {'stays': [], 'destinations': ['megeve', 'zermatt']},
          f'the event says which stays and destinations were sent ({pg.evaluate("window.sentDetail")})')
    check(not console and not errors, f'no script or policy error while sending ({(console + errors)[:2]})')

    # a country chosen, no place of it: the country is sent as a whole
    open_form('/enquire/')
    pg.click('label[for="d-switzerland"]')
    before = len(posts())
    pg.click(SUBMIT)
    sent = taken(before)
    check(sent.get('destinations') == ['switzerland'] and pg.evaluate('window.sentDetail') == {'stays': [], 'destinations': ['switzerland']},
          f'a country chosen, no place of it: the country is sent ({sent.get("destinations")})')

    # Portuguese, WhatsApp, a collection's houses
    two = [h['name'] for h in coll['houses'][:2]]
    query = (f'destination=lech&type=chalet&stay={coll["slug"]}&' + '&'.join('house=' + quote(n) for n in two)
             + f'&date_from={YEAR}-02-13&date_to={YEAR}-02-20&adults=4&children=2&rooms=3&reply=whatsapp')
    pg.goto(f'{BASE}/pt/enquire/?{query}#name=Ana%20Silva&email=ana.silva%40example.org&phone=%2B55%2011%205555%200100&ages=6%2C%209')
    check(pg.inner_text(SUBMIT) == 'Enviar consulta' and pg.inner_text('#send-whatsapp') == 'Continuar no WhatsApp', '/pt/enquire/: the buttons in Portuguese')
    count_sent()
    time.sleep(1.6)
    before = len(posts())
    pg.click(SUBMIT)
    sent = taken(before)
    check(pg.evaluate('window.sentDetail') == {'stays': [{'stay': coll['slug'], 'house': n} for n in two], 'destinations': ['lech']},
          'the event says which houses were sent, each with its stay')
    check(sent.get('stays') == [{'stay': coll['slug'], 'house': n} for n in two] and sent.get('lang') == 'pt'
          and sent.get('source_page') == '/pt/enquire/' and sent.get('reply_via') == 'whatsapp' and sent.get('phone') == '+55 11 5555 0100'
          and sent.get('children_ages') == '6, 9' and (sent.get('adults'), sent.get('children'), sent.get('rooms')) == (4, 2, 3)
          and (sent.get('date_from'), sent.get('date_to')) == (f'{YEAR}-02-13', f'{YEAR}-02-20') and sent.get('dates_text') == '',
          'the Portuguese enquiry carries its houses with their stay, WhatsApp, the dates, the group and the ages')
    check(status_line().startswith('Obrigado. Recebemos sua consulta'), 'the thanks are in Portuguese')

    # what the spreadsheet does not take as dates or numbers goes in words, or not at all
    sent = taken(send(f'/enquire/?destination=lech&date_from={YEAR}-02-13&dates=Easter&adults=0&rooms=0'))
    words = sent.get('dates_text', '')
    check(sent and 'date_from' not in sent and words.startswith('Easter · Arrival: ') and str(YEAR) in words
          and 'adults' not in sent and 'rooms' not in sent, f'one date alone goes in words; no adults or rooms is not given ({words})')
    # the longest dates in words, in Spanish: with the 128 characters of the field, within the spreadsheet's 200
    sent = taken(send(f'/es/enquire/?destination=lech&date_from={YEAR}-09-30&date_to={YEAR + 1}-09-30&dates=' + 'x' * 200))
    words = sent.get('dates_text', '')
    check(words == 'x' * 128 + f' · Llegada: 30 de septiembre de {YEAR} · Salida: 30 de septiembre de {YEAR + 1}' and len(words) <= 200,
          f'the dates field and both dates in words fit the spreadsheet ({len(words)} characters)')
    # the most the spreadsheet takes
    sent = taken(send('/enquire/?destination=lech&adults=50&children=20&rooms=30'))
    check((sent.get('adults'), sent.get('children'), sent.get('rooms')) == (50, 20, 30), '50 adults, 20 children and 30 rooms are sent')
    # a number copied from Apple Contacts comes wrapped in direction marks; a no-break space reads as a space
    open_form('/enquire/?destination=lech&reply=whatsapp')
    pg.fill('#f-phone', chr(0x202D) + '+49' + chr(0xA0) + '170 1234567' + chr(0x202C))
    before = len(posts())
    pg.click(SUBMIT)
    sent = taken(before)
    check(sent.get('phone') == '+49 170 1234567' and pg.input_value('#f-phone') == '+49 170 1234567',
          'a phone number in direction marks, with a no-break space: cleaned as the spreadsheet cleans it, in the field and in the enquiry')

    # the spreadsheet's limits, said on the page before anything is sent
    seven = [s['slug'] for s in cat['stays']][:7]
    for what, url, contact, field, said in (
            ('a phone number in words', '/enquire/?destination=lech', '#name=Ana&email=ana%40example.org&phone=call%20me%20at%206',
             'f-phone', 'Please enter the phone number in digits, with the country code.'),
            ('an address the spreadsheet does not take', '/enquire/?destination=lech', "#name=Ana&email=o'neil%40example.org",
             'f-email', 'Please enter a valid e-mail address.'),
            ('51 adults', '/enquire/?destination=lech&adults=51', '#name=Ana&email=ana%40example.org', 'f-adults', 'Please enter a number up to 50.'),
            ('21 children', '/enquire/?destination=lech&children=21', '#name=Ana&email=ana%40example.org', 'f-children',
             'Please enter a number up to 20.'),
            ('31 rooms', '/enquire/?destination=lech&rooms=31', '#name=Ana&email=ana%40example.org', 'f-rooms', 'Please enter a number up to 30.'),
            ('seven destinations', '/enquire/?destination=' + ','.join(d['slug'] for d in cat['destinations'][:7]),
             '#name=Ana&email=ana%40example.org', 'g-destination', 'Please choose at most 6.'),
            ('seven stays', '/enquire/?stay=' + ','.join(seven), '#name=Ana&email=ana%40example.org', 'g-stay', 'Please choose at most 6.')):
        before = send(url, contact)
        time.sleep(0.5)
        focused = pg.evaluate('document.activeElement.name || document.activeElement.id')
        check(len(posts()) == before and pg.inner_text(f'#{field}-error') == said and status_line().startswith('Please check: ')
              and focused in (field, field.replace('f-', '').replace('g-', '')), f'{what}: said by the field, nothing sent ({focused})')
        if field.startswith('g-'):
            check(described_as(pg.locator(f'#{field}'), said), f'{what}: a screen reader reads the error with the group')
            # another field changed by hand leaves the group's error; a script that unticks a box of the group and says
            # so with a change event on the form itself (the visitor's list does) takes it away, as an untick by hand does
            pg.click('#f-flexible')
            kept = pg.is_visible(f'#{field}-error') and pg.get_attribute(f'#{field}', 'aria-invalid') == 'true'
            pg.evaluate("""(id) => { document.querySelector('#' + id + ' input:checked').checked = false;
                                     document.getElementById('enquiry').dispatchEvent(new Event('change')); }""", field)
            check(kept and pg.is_hidden(f'#{field}-error') and pg.text_content(f'#{field}-error') == ''
                  and pg.get_attribute(f'#{field}', 'aria-invalid') == 'false',
                  f'{what}: the error stays when another field changes, and goes when a script unticks one and says so with a '
                  f'change event on the form')

    # not taken, whatever the reason: e-mail and WhatsApp are one click away, with the message ready
    for how, setup, reached in (('refused by the Worker', lambda: configure(MIN_SECONDS='60'), 0),
                                ('refused by the spreadsheet', lambda: configure(answer='error:invalid_field:adults'), 1),
                                ('unreachable', lambda: pg.route(ENDPOINT, lambda r: r.abort()), 0)):
        pg.goto('about:blank')
        pg.goto(BASE + '/enquire/?destination=lech#name=Ana&email=ana%40example.org')
        count_sent()
        setup()
        time.sleep(1.6)
        before, opened = len(posts()), len(mailtos)
        pg.click(SUBMIT)
        pg.wait_for_selector('#mail-fallback:not([hidden])', timeout=25000)
        mail = pg.get_attribute('#mail-instead', 'href') or ''
        wa = pg.get_attribute('#wa-instead', 'href') or ''
        check(status_line() == NOT_SENT
              and mail.startswith('mailto:info@everflowexperience.com?subject=') and 'Lech' in unquote(mail)
              and wa.startswith(f'https://wa.me/{WA}?text=') and 'Lech' in unquote(wa) and 'ana@example.org' in unquote(wa)
              and pg.evaluate('document.activeElement.id') == 'mail-instead' and 'Lech' in pg.input_value('#f-copy')
              and len(posts()) == before + reached and len(mailtos) == opened,
              f'{how}: the page says so and offers e-mail and WhatsApp with the message ready')
        check(pg.evaluate('window.sentEvents') == 0, f'{how}: the form is not told that the enquiry was taken')
        pg.click('#mail-instead')
        check(len(mailtos) == opened + 1 and pg.get_attribute(SUBMIT, 'aria-disabled') is None, f'{how}: one click opens the e-mail app; the form can be sent again')
        configure(MIN_SECONDS='1', answer='ok')
    pg.unroute(ENDPOINT)

    # not taken while the guest is elsewhere, or typing: the focus stays where the guest put it, and moves on only if
    # the guest has done nothing since sending, from where the enquiry was sent (the button, or a field Enter was
    # pressed in) or from nowhere (Safari leaves no focus on a clicked button)
    waiting = []

    def hold(route):  # the enquiry waits here until the test lets it fail
        if route.request.method == 'POST':
            waiting.append(route)
        else:
            route.continue_()

    def by_enter():
        pg.focus('#f-name')
        pg.keyboard.press('Enter')

    def attempt(start, move):
        """Sends the form with start(), does move() while the enquiry is on its way, then lets it fail; True when the
        enquiry was on its way."""
        waiting.clear()
        start()
        for _ in range(200):
            if waiting:
                break
            pg.wait_for_timeout(50)
        move()
        for r in waiting:
            r.abort()
        for _ in range(200):
            if status_line() == NOT_SENT:
                break
            pg.wait_for_timeout(50)
        return bool(waiting)

    for where, start, move, focus in (('in the note', lambda: pg.click(SUBMIT), lambda: pg.focus('#f-message'), 'f-message'),
                                      ('nowhere', lambda: pg.click(SUBMIT), lambda: pg.evaluate('document.activeElement.blur()'), 'mail-instead'),
                                      ('still in the name field, sent there with Enter', by_enter, lambda: None, 'mail-instead'),
                                      ('still in the name field, sent there with Enter, Control pressed alone (as to stop a screen '
                                       'reader speaking)', by_enter, lambda: pg.keyboard.press('Control'), 'mail-instead'),
                                      ('in the name field, sent there with Enter, the guest moving the cursor', by_enter,
                                       lambda: pg.keyboard.press('ArrowLeft'), 'f-name'),
                                      ('in the name field, sent there with Enter, the guest typing on', by_enter,
                                       lambda: pg.keyboard.type(' Smith'), 'f-name')):
        pg.route(ENDPOINT, hold)
        open_form('/enquire/?destination=lech')
        held = attempt(start, move)
        check(held and status_line() == NOT_SENT and pg.is_visible('#mail-fallback') and pg.evaluate('document.activeElement.id') == focus,
              f'not taken while the focus is {where}: the focus is then on {focus}')
        pg.unroute(ENDPOINT)
    typed = pg.input_value('#f-name')
    check(typed.endswith(' Smith') and typed in unquote(pg.get_attribute('#mail-instead', 'href') or ''),
          f'what the guest typed meanwhile is in the e-mail ready to send ({typed})')
    pg.route(ENDPOINT, hold)
    held = attempt(lambda: pg.keyboard.press('Enter'), lambda: None)
    check(held and pg.evaluate('document.activeElement.id') == 'mail-instead',
          'sent again with Enter from there, and left alone this time: the focus moves on to the e-mail link')
    pg.unroute(ENDPOINT)

    # not taken, with a note too long for an e-mail app: the page says so as well, and the copy box holds all of it
    configure(answer='error:busy')
    note = ('A long note about the trip. ' * 80).strip()
    open_form('/enquire/?destination=lech', '#name=Ana&email=ana%40example.org&message=' + quote(note))
    pg.click(SUBMIT)
    pg.wait_for_selector('#mail-fallback:not([hidden])', timeout=10000)
    mail = pg.get_attribute('#mail-instead', 'href') or ''
    check(status_line() == NOT_SENT + ' ' + LONG and note in pg.input_value('#f-copy') and len(mail) <= 1800 and note not in unquote(mail),
          f'a note too long for an e-mail app: not taken, the page says it was shortened there; the copy box holds it ({len(mail)} characters)')

    # after a failure the guest changes the form: the copy box and both links follow, a link at the latest when clicked;
    # the status line says when the note becomes too long for an e-mail app, and stops saying it when it is short again
    open_form('/enquire/?destination=lech')
    pg.click(SUBMIT)
    pg.wait_for_selector('#mail-fallback:not([hidden])', timeout=10000)
    pg.fill('#f-message', note)
    grown = status_line()
    pg.fill('#f-message', 'Two weeks in March')
    check(grown == NOT_SENT + ' ' + LONG and status_line() == NOT_SENT,
          'after a failure, a note made too long for an e-mail app: the page says so, and no more once the note is short again')
    pg.click('label[for="d-switzerland"]')
    pg.check('#d-zermatt')
    copy, mail, wa = pg.input_value('#f-copy'), unquote(pg.get_attribute('#mail-instead', 'href')), unquote(pg.get_attribute('#wa-instead', 'href'))
    check(all('Two weeks in March' in x and 'Zermatt' in x for x in (copy, mail, wa)),
          'after a failure, a note and a destination added: the copy box and both links carry them')
    # another part of the page (the visitor's list) changes the form, then says so with a change event on the form itself
    pg.eval_on_selector('#enquiry', "form => { form.querySelector('#d-megeve').checked = true; form.dispatchEvent(new Event('change')); }")
    copy, mail, wa = pg.input_value('#f-copy'), unquote(pg.get_attribute('#mail-instead', 'href')), unquote(pg.get_attribute('#wa-instead', 'href'))
    check(all('Megève' in x for x in (copy, mail, wa)),
          'after a failure, a destination ticked by a script that then says so with a change event on the form: the copy box and both links carry it')
    pg.eval_on_selector('#f-message', "el => { el.value = 'Set by an assistant'; }")  # no input event, as a script may do it
    pg.evaluate("() => document.addEventListener('click', ev => { if (ev.target.closest('#wa-instead')) ev.preventDefault(); }, true)")
    opened = len(mailtos)
    pg.click('#mail-instead')
    pg.click('#wa-instead')
    check(len(mailtos) == opened + 1 and 'Set by an assistant' in unquote(mailtos[-1])
          and 'Set by an assistant' in unquote(pg.get_attribute('#wa-instead', 'href')),
          'a note changed by a script: each link is built again when it is clicked')
    # the status line says something else meanwhile (the message was copied): a click on the e-mail link says what
    # happens, and that the message was shortened there; the copy box holds the long note a script has set
    pg.click('#copy-message')
    for _ in range(60):
        if status_line() == COPIED:
            break
        pg.wait_for_timeout(50)
    copied = status_line()
    pg.eval_on_selector('#f-message', '(el, note) => { el.value = note; }', note)  # no input event
    opened = len(mailtos)
    pg.click('#mail-instead')
    check(copied == COPIED and status_line() == MAIL + ' ' + LONG and len(mailtos) == opened + 1 and note not in unquote(mailtos[-1]),
          f'after "{copied}", a long note set by a script: a click on the e-mail link says it was shortened there ({status_line()[-40:]})')
    check(note in pg.input_value('#f-copy'), 'and the copy box holds the whole note')
    pg.click('#wa-instead')
    check(status_line() == WA_SAID, 'a click on the WhatsApp link says what happens, too')
    pg.eval_on_selector('#f-message', "el => { el.value = 'Copied as it is now'; }")  # no input event
    pg.click('#copy-message')
    check('Copied as it is now' in pg.input_value('#f-copy') and note not in pg.input_value('#f-copy'),
          '"Copy message" copies the form as it is now, a note a script has set included')
    configure(answer='ok')

    # a Worker that never answers, in a browser without AbortController: the page stops waiting after 35 seconds, when
    # the Worker, which takes at most about 30, would have answered, and the answer that comes later changes nothing
    slow = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
    slow.add_init_script('delete window.AbortController')
    held = []
    slow.route(ENDPOINT, lambda r: held.append(r) if r.request.method == 'POST' else r.fulfill(
        status=204, headers={'Access-Control-Allow-Origin': BASE, 'Access-Control-Allow-Methods': 'POST', 'Access-Control-Allow-Headers': 'Content-Type'}))
    slow.goto(BASE + '/enquire/?destination=lech#name=Ana&email=ana%40example.org')
    time.sleep(1.6)
    started = time.monotonic()
    slow.click(SUBMIT)
    slow.wait_for_selector('#mail-fallback:not([hidden])', timeout=45000)
    gave_up = time.monotonic() - started
    waited = slow.inner_text('#form-status')
    for r in held:
        r.fulfill(status=200, headers={'Access-Control-Allow-Origin': BASE, 'Content-Type': 'application/json'},
                  body=json.dumps({'ok': True, 'id': 'ENQ-2026-9999'}))
    time.sleep(1)
    check(held and 34.5 <= gave_up < 40 and waited.startswith('We could not send') and slow.inner_text('#form-status') == waited
          and 'is-sent' not in (slow.get_attribute('#enquiry', 'class') or '') and slow.get_attribute(SUBMIT, 'aria-disabled') is None,
          f'no answer within 35 seconds: e-mail and WhatsApp are offered, and a late answer is ignored ({gave_up:.1f} s)')
    slow.close()
    check(not errors, f'no script errors ({errors[:2]})')
    browser.close()

host.stdin.close()
host.wait(timeout=10)
httpd.shutdown()
shutil.rmtree(VARIANT, ignore_errors=True)
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
