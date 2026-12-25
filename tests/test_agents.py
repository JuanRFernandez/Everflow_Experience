"""What an AI assistant or agent reads to plan a trip with a traveller: llms.txt (how to request a proposal, what happens
next), /api/catalog.json (every choice of the enquiry form, with its value, page and enquiry link) and the schema.org
data of the stay pages (a Hotel or LodgingBusiness, or the list of a collection's houses), in every language and with
no price. The way an agent takes is tried end to end: from llms.txt to the catalog, a link built from its values, the
form filled in, in Portuguese, and the message it opens.
python -X utf8 test_agents.py <repo root>"""
import datetime
import functools
import html
import http.server
import json
import os
import re
import sys
import threading
from urllib.parse import quote, unquote

from playwright.sync_api import sync_playwright

ROOT = sys.argv[1]
SITE = os.path.join(ROOT, '_site')
fails = []
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import build  # noqa: E402

YEAR = datetime.date.today().year + 1  # a winter ahead, inside the three years the form allows
SUBMIT = '#enquiry button[type=submit]'
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass


httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=SITE))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{httpd.server_address[1]}'


def check(cond, what):
    print(('ok    ' if cond else 'FAIL  ') + what)
    if not cond:
        fails.append(what)


def read(rel):
    with open(os.path.join(SITE, rel), encoding='utf-8') as f:
        return f.read()


def keys(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from keys(v)
    elif isinstance(x, list):
        for v in x:
            yield from keys(v)


# ---------------------------------------------------------------- llms.txt: how to request a proposal
summary = read('llms.txt')
heads = re.findall(r'^## (.+)$', summary, re.M)
check(heads[:3] == ['Request a proposal', 'What happens next', 'From Brazil and Argentina'],
      f'llms.txt: "Request a proposal" and "What happens next" come first ({heads[:3]})')
ask = summary.split('## Request a proposal', 1)[1].split('## What happens next', 1)[0]
check('We publish no prices' in ask and 'opens the traveller\'s own e-mail app or WhatsApp' in ask, 'llms.txt: no prices, and the traveller sends the message')
check('[The catalog](https://everflowexperience.com/api/catalog.json)' in ask, 'llms.txt links the catalog')
check(all(f'  - `{k}`: ' in ask for k in list(build.ENQUIRY_QUERY) + list(build.ENQUIRY_HASH)), 'llms.txt lists every key of the link, and those after #')
check(f'- {build.ENQUIRY_ENCODING}' in ask and '%2B' in build.ENQUIRY_ENCODING and '%26' in build.ENQUIRY_ENCODING,
      'llms.txt: every value percent-encoded (+ and & included)')
check(not re.search(r'date_(?:from|to)=\d', build.ENQUIRY_EXAMPLE), 'the example link has no fixed date that could go stale')
check(ask.index('never in the query') < ask.index('`name`: ') and ask.index('`reply`: ') < ask.index('never in the query'),
      'llms.txt: the contact keys are those after #')
nxt = summary.split('## What happens next', 1)[1].split('##', 1)[0]
check('A person reads every enquiry' in nxt and 'within one working day' in nxt and 'within 24 hours' in nxt,
      'llms.txt: what happens next (a person reads it, one working day, a first proposal within 24 hours)')
for lang, said in (('', 'A person reads every enquiry'), ('es/', 'Una persona lee cada consulta'),
                   ('pt/', 'Uma pessoa lê cada consulta'), ('de/', 'Jede Anfrage liest ein Mensch')):
    faq = re.findall(r'<details class="faq-item">(.*?)</details>', read(lang + 'index.html'), re.S)
    check(any(said in html.unescape(x) for x in faq), f'/{lang}: the questions on the home page say it too, so llms.txt says no more than the site ("{said}")')
example = re.search(r'A link fills the form in: `([^`]+)`', ask)
check(example and example.group(1) == build.SITE['url'] + build.ENQUIRY_EXAMPLE, 'llms.txt shows the example link')
check('Disallow: /api/' not in read('robots.txt'), 'robots.txt leaves /api/ open')

# ---------------------------------------------------------------- the catalog
cat = json.loads(read('api/catalog.json'))
houses = [(s['slug'], h) for s in cat['stays'] for h in s.get('houses', [])]
check([d['slug'] for d in cat['destinations']] == [p['slug'] for p in build.PLACES], f'catalog: every destination ({len(build.PLACES)}), in the order of content/destinations.json')
check([c['slug'] for c in cat['countries']] == [c['slug'] for c in build.COUNTRIES] and all(
    f'id="{c["slug"]}"' in read('destinations/index.html') and c['url'] == f'{build.SITE["url"]}/destinations/#{c["slug"]}' and c['summary']
    and c['enquire'] == f'{build.SITE["url"]}/enquire/?destination={c["slug"]}' for c in cat['countries']),
      f'catalog: every country ({len(build.COUNTRIES)}), with its part of the destinations page and its own enquiry link')
check([s['slug'] for s in cat['stays']] == [p['slug'] for p in build.PARTNERS], f'catalog: every stay ({len(build.PARTNERS)})')
check([h['name'] for _, h in houses] == [r['name'] for p in build.PARTNERS for r in p.get('residences', [])], f'catalog: every house ({len(houses)})')
check([x['slug'] for x in cat['interests']] == [x['slug'] for x in build.EXPERIENCES] and [t['slug'] for t in cat['types']] == list(build.STAY_TYPES),
      'catalog: every activity and the three types')
check(not [k for k in keys(cat) if re.search('price|offer', k, re.I)] and not re.search(r'€|\bEUR\b|\bCHF\b', json.dumps(cat, ensure_ascii=False)),
      'catalog: no price and no offer')
laax = next(d for d in cat['destinations'] if d['slug'] == 'laax')
check(laax['types'] == ['apartment'] and laax['stays'] == ['rocksresort-laax'] and laax['country'] == 'switzerland', 'catalog: Laax has apartments, at rocksresort')
none = [d['slug'] for d in cat['destinations'] if not d['stays']]
check('zermatt' in none and all(not d['types'] for d in cat['destinations'] if not d['stays']), f'catalog: destinations without a stay listed yet ({len(none)})')
m141 = next(h for s, h in houses if h['name'] == 'Chalet 141')
check(m141['guests'] == '12–16' and m141['url'].endswith('/stay/chalets-megeve/#chalet-141')
      and m141['enquire'] == build.SITE['url'] + '/enquire/?destination=megeve&stay=chalets-megeve&house=Chalet%20141&type=chalet',
      'catalog: a house with its guests as the page writes them, its anchor and its enquiry link')
check(cat['enquiry']['required'] == ['name', 'email'] and cat['enquiry']['email'] == build.SITE['email']
      and cat['enquiry']['encoding'] == build.ENQUIRY_ENCODING, 'catalog: name and e-mail required; the site\'s address; the encoding rule')
for lang in ('', 'es/', 'pt/', 'de/'):
    form = read(lang + 'enquire/index.html')
    offered = {}
    for m in re.finditer(r'<input type="checkbox" id="[^"]+" name="([^"]+)" value="([^"]*)"', form):
        offered.setdefault(m.group(1), []).append(html.unescape(m.group(2)))
    check(sorted(offered.get('destination', [])) == sorted(x['slug'] for x in cat['destinations'] + cat['countries'])
          and sorted(offered.get('stay', [])) == sorted(s['slug'] for s in cat['stays'])
          and sorted(offered.get('house', [])) == sorted(h['name'] for _, h in houses)
          and sorted(offered.get('interest', [])) == sorted(x['slug'] for x in cat['interests'])
          and offered.get('type') == [t['slug'] for t in cat['types']],
          f'/{lang}enquire/: the form takes exactly the catalog\'s values')

# ---------------------------------------------------------------- schema.org data of the stay pages
for lang in ('', 'es/', 'pt/', 'de/'):
    code = lang.strip('/') or 'en'
    wrong = []
    for p in build.PARTNERS:
        page = read(f'{lang}stay/{p["slug"]}/index.html')
        blocks = LD.findall(page)
        if len(blocks) != 1:
            wrong.append(f'{p["slug"]}: {len(blocks)} blocks')
            continue
        data = json.loads(blocks[0])
        ids = set(re.findall(r'\bid="([^"]+)"', page))
        captions = {' '.join(html.unescape(re.sub(r'<[^>]+>', '', c)).split()) for c in re.findall(r'<figcaption[^>]*>(.*?)</figcaption>', page, re.S)}
        shown = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', page.split('<main', 1)[1].split('</main>', 1)[0])).split())
        if [k for k in keys(data) if re.search('price|offer', k, re.I)]:
            wrong.append(f'{p["slug"]}: a price or offer')
        if data.get('description') not in shown or data.get('description') != build.plain(p['lead'] if code == 'en' else build.I18N[code].get(p['lead'], '')):
            wrong.append(f'{p["slug"]}: the description is not the page\'s lead in {code}')
        if not data.get('url', '').endswith(f'{lang and "/" + lang.rstrip("/")}/stay/{p["slug"]}/'):
            wrong.append(f'{p["slug"]}: url {data.get("url")}')
        items = [x['item'] for x in data.get('itemListElement', [])]
        for x in [data] + items:
            image = x.get('image', {})
            if image and (not any(c.endswith(image['creditText']) for c in captions) or image['contentUrl'][len(build.SITE['url']):] not in page):
                wrong.append(f'{p["slug"]}: the photo {image.get("contentUrl")} or its credit "{image.get("creditText")}" is not on the page')
        if p.get('residences'):
            if data['@type'] != 'ItemList' or data['numberOfItems'] != len(p['residences']) or len(items) != len(p['residences']):
                wrong.append(f'{p["slug"]}: not the list of its {len(p["residences"])} houses')
            for x in items:
                anchor = x['url'].split('#', 1)[1]
                art = re.search(rf'<article class="card card--static" id="{re.escape(anchor)}">(.*?)</article>', page, re.S)
                said = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', art.group(1))).split()) if art else ''
                figures = [str(x['numberOfBedrooms']) if isinstance(x.get('numberOfBedrooms'), int) else '']
                figures += [str(v) for k, v in x.get('occupancy', {}).items() if k != '@type']
                if (anchor not in ids or x['@type'] not in ('House', 'Apartment') or x['description'] not in said or 'containedInPlace' in x
                        or not all(f['name'] in said for f in x.get('amenityFeature', [])) or not all(f in said for f in figures)):
                    wrong.append(f'{p["slug"]}: house {x["name"]} ({x["@type"]}, #{anchor}) says what its card does not')
        else:
            want = 'Hotel' if build.stay_types(p)[0] == 'hotel' else 'LodgingBusiness'
            if data['@type'] != want or data['containedInPlace']['url'] != f'{build.SITE["url"]}/{lang}destinations/{p["place"]}/':
                wrong.append(f'{p["slug"]}: {data["@type"]}, not {want} in its destination')
            if 'amenityFeature' in data or 'containsPlace' in data:
                wrong.append(f'{p["slug"]}: labels or figures its own page does not show')
    check(not wrong, f'/{lang}stay/: every stay page carries its schema.org data in {code}, saying only what the page shows, '
          f'with its photos and their credits ({wrong[:3]})')
lenas = json.loads(LD.findall(read('stay/apartments-las-lenas/index.html'))[0])
check(lenas['@type'] == 'LodgingBusiness' and lenas['address']['addressCountry'] == 'AR' and lenas['containedInPlace']['name'] == 'Las Leñas',
      'Atenas Building: a LodgingBusiness in Las Leñas, Argentina')
pepper = json.loads(LD.findall(read('stay/pepper-collection/index.html'))[0])
barn = next(x['item'] for x in pepper['itemListElement'] if x['item']['name'] == 'The Barn')
check(barn['occupancy'] == {'@type': 'QuantitativeValue', 'maxValue': 14} and 'floorSize' not in barn and barn['numberOfBedrooms'] == 7,
      'The Barn: up to 14 guests, 7 bedrooms; "about 1000" m² is no exact size, so none is given')
cl = json.loads(LD.findall(read('stay/chalets-megeve/index.html'))[0])
c141 = next(x['item'] for x in cl['itemListElement'] if x['item']['name'] == 'Chalet 141')
check(c141['occupancy'] == {'@type': 'QuantitativeValue', 'minValue': 12, 'maxValue': 16}
      and c141['floorSize'] == {'@type': 'QuantitativeValue', 'value': 585, 'unitCode': 'MTK'}, 'Chalet 141: 12 to 16 guests, 585 m²')
home = json.loads(LD.findall(read('index.html'))[0])
check(home['@type'] == 'TravelAgency', 'the home page still carries the TravelAgency')

# ---------------------------------------------------------------- the way an agent takes, in a browser
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get('BROWSER_CHANNEL', 'chrome') or None, headless=True)
    pg = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    mailtos = []  # Chrome reports the mailto: link of a submit as a request
    pg.on('request', lambda r: mailtos.append(r.url) if r.url.startswith('mailto:') else None)

    def ticked(name):
        return pg.eval_on_selector_all(f'#enquiry input[name="{name}"]:checked', 'els => els.map(e => e.value)')

    def places():  # the places ticked, without their countries, which come along
        return sorted(x for x in ticked('destination') if x in build.PLACE)

    r = pg.request.get(BASE + '/llms.txt')
    found = re.search(r'\[The catalog\]\(https://everflowexperience\.com(/[^)]+)\)', r.text())
    r = pg.request.get(BASE + (found.group(1) if found else '/api/catalog.json'))
    check(r.ok and r.headers.get('content-type', '').startswith('application/json'), f'the catalog llms.txt links is served as JSON ({r.headers.get("content-type")})')
    live = r.json()

    # the example of llms.txt, sent
    pg.goto(BASE + build.ENQUIRY_EXAMPLE + '#name=Ana&email=ana%40example.org')
    check(places() == ['megeve', 'zermatt'] and ticked('type') == ['chalet'] and ticked('interest') == ['ski-coaching']
          and pg.input_value('#f-adults') == '2' and pg.input_value('#f-dates') == 'late February', 'the example link of llms.txt arrives with all its choices')
    check("Zermatt: we'll propose stays that fit." in pg.inner_text('[data-stay-note]'), 'and Zermatt, without a stay listed, gets "we\'ll propose stays that fit"')
    sent = len(mailtos)
    pg.click(SUBMIT)
    check(len(mailtos) > sent and 'late February' in unquote(mailtos[-1]), 'with a name and an e-mail it can be sent as it is')

    # the encoding rule: an encoded + and & arrive whole, in the query and after #
    pg.goto(BASE + '/enquire/?adults=2&dates=Christmas%20%26%20New%20Year'
            + '#name=Maria&email=maria%2Bski%40example.org&message=Ski%20%26%20spa%2C%202%20adults%20%2B%202%20kids')
    check(pg.input_value('#f-email') == 'maria+ski@example.org' and pg.input_value('#f-message') == 'Ski & spa, 2 adults + 2 kids'
          and pg.input_value('#f-dates') == 'Christmas & New Year', 'values encoded as llms.txt says arrive whole (+, &)')

    # a link built from the catalog's values, on the Portuguese form, with the contact after #
    dest = [d for d in live['destinations'] if d['slug'] == 'lech'] + [d for d in live['destinations'] if not d['stays']][:1]
    stay = next(s for s in live['stays'] if s['destination'] == 'lech' and s.get('houses'))
    two = [h['name'] for h in stay['houses'][:2]]
    interest = live['interests'][1]
    query = (f'destination={",".join(d["slug"] for d in dest)}&type={live["types"][1]["slug"]}&stay={stay["slug"]}&'
             + '&'.join('house=' + quote(n) for n in two)
             + f'&interest={interest["slug"]}&date_from={YEAR}-02-13&date_to={YEAR}-02-20&adults=4&children=2&rooms=3&reply=whatsapp')
    contact = '#name=Ana%20Silva&email=ana%40example.org&phone=%2B55%2011%205555%200100&ages=6%2C%209&message=First%20week%20in%20the%20Alps'
    pg.goto(f'{BASE}/pt/enquire/?{query}{contact}')
    check(places() == sorted(d['slug'] for d in dest) and ticked('type') == ['chalet'] and ticked('stay') == [stay['slug']]
          and sorted(ticked('house')) == sorted(two) and ticked('interest') == [interest['slug']] and ticked('reply') == ['whatsapp'],
          f'/pt/enquire/: the link from the catalog ticks {", ".join(d["slug"] for d in dest)}, chalet, {stay["slug"]} with two houses, {interest["slug"]}, WhatsApp')
    check(all(n in pg.inner_text(f'[data-stay-card]:has(#s-{stay["slug"]})') for n in two), 'the card of the collection names the two houses')
    check(pg.input_value('#f-name') == 'Ana Silva' and pg.input_value('#f-email') == 'ana@example.org' and pg.input_value('#f-phone') == '+55 11 5555 0100'
          and pg.input_value('#f-ages') == '6, 9' and pg.input_value('#f-message') == 'First week in the Alps',
          'the contact after # fills name, e-mail, phone, ages and note')
    check('#' not in pg.url and 'Ana' not in pg.url, f'and leaves the address at once ({pg.url[len(BASE):]})')
    check(pg.input_value('#f-from') == f'{YEAR}-02-13' and pg.input_value('#f-to') == f'{YEAR}-02-20' and pg.input_value('#f-adults') == '4'
          and pg.input_value('#f-children') == '2' and pg.input_value('#f-rooms') == '3', 'dates and group')
    pg.click(SUBMIT)
    body = unquote(mailtos[-1].split('&body=', 1)[1]) if mailtos else ''
    build.LANG = 'pt'
    names = [build.tro(d['name']) for d in dest]
    build.LANG = 'en'
    check(mailtos and all(n in body for n in two + names + ['Ana Silva', '+55 11 5555 0100', '6, 9', 'First week in the Alps']),
          'the traveller\'s message names the houses, the destinations in Portuguese, the phone, the ages and the note')
    check(not errors, f'no script errors ({errors[:2]})')
    browser.close()

httpd.shutdown()
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
