"""Browser checks for the enquiry form: the choices (destinations, types with "on request", stays and their houses,
activities), dates, group and reply channel; the link in (several values per key, the contact after #) and out (the
address keeps the trip); every enquiry link of the site; the checks; the message in EN, ES, PT and DE; time zones; no
script; forced colours. Also the stay labels, Atenas Building, Interalpen 5,400 m², the FAQ, the hero note,
experiences without a status, the SVG wordmark, members without a photo and the guests' words.
python -X utf8 test_enquiry.py <repo root>"""
import datetime
import functools
import glob
import html
import http.server
import json
import os
import re
import sys
import threading
from urllib.parse import parse_qs, quote, unquote, urlparse

from playwright.sync_api import sync_playwright

ROOT = sys.argv[1]
fails = []
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import build  # noqa: E402

PARTNERS = build.PARTNERS
HOUSES = [r['name'] for p in PARTNERS for r in p.get('residences', [])]
LECH = sorted(p['slug'] for p in PARTNERS if p['place'] == 'lech')
SEEFELD = sorted(p['slug'] for p in PARTNERS if p['place'] == 'seefeld')
MEGEVE_HOUSES = len(build.PARTNER['chalets-megeve']['residences'])
YEAR = datetime.date.today().year + 1  # a winter ahead, inside the three years the form allows
SUBMIT = '#enquiry button[type=submit]'
NOT_SAID = re.compile(r'\breserv\w*|\b(?:pre|pré-?)?p[aá]g(?!in|od|an[aoi]|es?\b)\w*|\bcomisi(?:ón|ones)\b|\bcomiss(?:ão|ões)\b', re.I)  # as scripts/check.py


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass


httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=os.path.join(ROOT, '_site')))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{httpd.server_address[1]}'


def check(cond, what):
    print(('ok    ' if cond else 'FAIL  ') + what)
    if not cond:
        fails.append(what)


# ---------------------------------------------------------------- Python-level: rendering with content the site does not have yet
sample = {'quote': 'A week we still talk about.', 'name': 'Marina', 'country': 'Brazil', 'trip': 'A family week in Megève', 'season': 'February 2026'}
build.LANG = 'en'
build.PAGES['testimonials'] = [sample]
home = build.home()
enq = build.enquire_page()
check('id="guests"' in home and 'A week we still talk about.' in home and 'Marina, Brazil · A family week in Megève, February 2026' in home,
      'with a testimonial, the home shows the guests\' section with the quote and the attribution')
check(home.index('id="team"') < home.index('id="guests"') < home.index('id="guides"'), 'the guests\' section sits between the team and the guides')
check('quote--aside' in enq and 'Marina, Brazil</figcaption>' in enq, 'the enquiry aside shows the first quote with name and country only')
build.PAGES['testimonials'] = []
check('id="guests"' not in build.home() and 'quote--aside' not in build.enquire_page(), 'without testimonials nothing of it is rendered')
photo = build.TEAM[1].pop('photo')
about = build.about_page()
check('member member--text' in about and about.count('class="portrait"') == len(build.TEAM) - 1, 'a member without a photo: no <img>, the text takes the row')
build.TEAM[1]['photo'] = photo
juan_photo = build.TEAM[0].pop('photo')
h2 = build.home()
check('class="wrap">' in h2.split('id="team"')[1][:60] and 'split-media' not in h2.split('id="team"')[1].split('</section>')[0],
      'home: without the founder\'s photo the team section has no empty media column')
check('member--lead member--text' in build.about_page(), 'about: the founder without a photo gets the text layout')
build.TEAM[0]['photo'] = juan_photo
try:
    build.PAGES['testimonials'] = [{'quote': 'x', 'name': 'Y'}]
    build.validate()
    check(False, 'validate accepts a testimonial without country, trip and season')
except build.BuildError as err:
    check('country' in str(err) and 'season' in str(err), 'validate names the missing fields of a testimonial')
build.PAGES['testimonials'] = []
build.validate()
data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', build.home(), re.S).group(1))
check(data.get('founder', {}).get('name') == 'Juan Rodrigo Fernandez' and data.get('knowsLanguage') == ['en', 'es', 'pt', 'de'], 'JSON-LD names the founder and the four languages')
for broken, what, says in ((lambda: build.PARTNER['chalets-megeve']['residences'][0].update(name='Chalet 141, Megève'), 'a comma', 'no comma'),
                           (lambda: build.PARTNER['chalets-courchevel']['residences'][0].update(name='Chalet 141'), 'the name of a house in another collection',
                            'another collection has a house of the same name'),
                           (lambda: build.PARTNER['chalets-courchevel']['residences'][0].update(name='Chalet-141'), 'the id of a house in another collection',
                            'is taken by a house of another collection')):
    saved = {s: [dict(r) for r in build.PARTNER[s]['residences']] for s in ('chalets-megeve', 'chalets-courchevel')}
    broken()
    try:
        build.validate()
        check(False, f'validate accepts a house with {what}')
    except build.BuildError as err:
        check(says in str(err), f'validate refuses a house with {what} (the link and the form could not tell them apart)')
    for s, rs in saved.items():
        build.PARTNER[s]['residences'][:] = rs
build.validate()

for lang in ('es', 'pt'):
    for name in ('index.html', 'destinations/lech/index.html', 'destinations/las-lenas/index.html'):
        text = open(os.path.join(ROOT, '_site', lang, name), encoding='utf-8').read()
        check(not NOT_SAID.search(text.split('<main')[1]), f'/{lang}/{name}: no reserva, pago or comisión')

# every enquiry link the site has: each must arrive with all its choices
LINKS = set()
for path in glob.glob(os.path.join(ROOT, '_site', '**', '*.html'), recursive=True):
    for m in re.finditer(r'href="/(?:(?:es|pt|de)/)?enquire/\?([^"#]*)"', open(path, encoding='utf-8').read()):
        LINKS.add(html.unescape(m.group(1)))


def values(pg, name, only=''):
    return pg.eval_on_selector_all(f'#enquiry input[name="{name}"]{only}', 'els => els.map(e => e.value)')


def ticked(pg, name):
    return values(pg, name, ':checked')


def shown(pg, name):  # the choices a visitor can see
    return pg.eval_on_selector_all(f'#enquiry input[name="{name}"]', 'els => els.filter(e => e.offsetParent !== null).map(e => e.value)')


def status(pg):
    return pg.inner_text('#form-status').strip()


def focus(pg):
    return pg.evaluate('document.activeElement.id')


def query(pg):  # the address, once the form has written it (it waits 250 ms)
    pg.wait_for_timeout(400)
    return parse_qs(urlparse(pg.url).query)


def offers(pg):
    return pg.eval_on_selector_all('#type-offer li', 'els => els.map(e => e.textContent)')


def whatsapp_text(pg, fill=True):
    if fill:
        pg.fill('#f-name', 'Test Guest')
        pg.fill('#f-email', 'guest@example.org')
    pg.evaluate('window.__opened = []; window.open = function (u) { window.__opened.push(u); return null; }')
    pg.click('#send-whatsapp')
    url = pg.evaluate('window.__opened.filter(Boolean)[0] || ""')
    return unquote(parse_qs(urlparse(url).query).get('text', [''])[0])


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get('BROWSER_CHANNEL', 'chrome') or None, headless=True)
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    mailtos = []  # Chrome reports the mailto: link of a submit as a request
    pg.on('request', lambda r: mailtos.append(r.url) if r.url.startswith('mailto:') else None)

    # 1. fresh: every choice is a named checkbox with its slug, the stays wait
    pg.goto(BASE + '/enquire/')
    check(sorted(values(pg, 'destination')) == sorted(p['slug'] for p in build.PLACES), f'fresh: a choice for every destination ({len(build.PLACES)}), valued by slug')
    check(values(pg, 'type') == ['hotel', 'chalet', 'apartment'], 'fresh: the three types')
    check(sorted(values(pg, 'stay')) == sorted(p['slug'] for p in PARTNERS), f'fresh: a choice for every stay ({len(PARTNERS)})')
    check(sorted(values(pg, 'interest')) == sorted(x['slug'] for x in build.EXPERIENCES), f'fresh: a choice for every activity ({len(build.EXPERIENCES)})')
    check(sorted(values(pg, 'house')) == sorted(HOUSES), f'fresh: a choice for every house ({len(HOUSES)}), valued by its name')
    unnamed = pg.evaluate('[...document.querySelectorAll("#enquiry input, #enquiry select, #enquiry textarea:not([readonly])")].filter(e => !e.name).map(e => e.id)')
    check(unnamed == [], f'every control of the form has a name (the copy box is read-only) ({unnamed})')
    check(shown(pg, 'stay') == [] and shown(pg, 'house') == [] and pg.is_visible('[data-stay-hint]'), 'fresh: the stays wait for a destination or a type, with a hint')
    check(pg.inner_text('[data-show-all] button').strip() == f'Show all {len(PARTNERS)} stays', 'fresh: "Show all N stays"')
    check(status(pg) == '' and not pg.is_visible('#type-offer') and not pg.is_visible('[data-stay-note]') and pg.locator('#enquiry .on-request:visible').count() == 0,
          'fresh: no status line, no offers, no notes, no "on request"')
    check(not pg.is_visible('#f-ages') and pg.locator('#enquiry .req').count() == 2 and pg.is_visible('.form-legend'), 'fresh: no ages field; name and e-mail marked, with the legend')
    check(ticked(pg, 'reply') == ['email'] and pg.get_attribute('#f-phone', 'aria-required') == 'false', 'fresh: the reply by e-mail, the phone optional')
    labels = pg.eval_on_selector_all('#enquiry input[name="stay"]', 'els => els.map(e => document.querySelector(`label[for="${e.id}"]`).textContent)')
    for want in ('Kempinski Palace Engelberg', 'Chalets in Megève', 'Alpin Resort Sacher Seefeld', 'Hotel Vier Jahreszeiten Kempinski München',
                 'rocksresort, Laax', 'Rote Wand Gourmet Hotel, Lech am Arlberg', 'Interalpen-Hotel Tyrol, Seefeld in Tirol', 'Atenas Building, Las Leñas',
                 'pepper-collection, Lech am Arlberg', 'Hotel & Chalet Aurelio, Lech am Arlberg'):
        check(want in labels, f'label: "{want}"')
    check(not any(x.count('Engelberg') > 1 or x.count('Seefeld') > 1 or x.count('München') > 1 or x.count('Megève') > 1 for x in labels), 'no label repeats its place')

    # 2. destinations -> stays
    pg.check('#d-lech')
    check(sorted(shown(pg, 'stay')) == LECH, f'Lech: its {len(LECH)} stays ({shown(pg, "stay")})')
    check(status(pg) == f'{len(LECH)} stays fit your choices.', f'the status line counts them ({status(pg)})')
    check(not pg.is_visible('[data-show-all]') and not pg.is_visible('[data-stay-hint]'), 'the hint and the button go')
    check(pg.eval_on_selector_all('[data-stay-list] [data-country]', 'els => els.filter(e => !e.hidden).length') == 1, 'only the country with stays keeps its group')
    pg.check('#d-seefeld')
    check(sorted(shown(pg, 'stay')) == sorted(LECH + SEEFELD), 'Lech and Seefeld: the stays of both')
    pg.uncheck('#d-lech')
    check(sorted(shown(pg, 'stay')) == SEEFELD, 'Lech let go: Seefeld\'s stays only')
    pg.uncheck('#d-seefeld')
    check(shown(pg, 'stay') == [] and pg.is_visible('[data-show-all]') and status(pg) == '', 'nothing chosen: the list closes again')
    pg.check('#d-laax')
    check(shown(pg, 'stay') == ['rocksresort-laax'] and status(pg) == '1 stay fits your choices.', f'Laax: one stay ({status(pg)})')

    # 3. destinations without a listed stay
    pg.goto(BASE + '/enquire/')
    pg.check('#d-zermatt')
    note = "Zermatt: we'll propose stays that fit."
    check(pg.inner_text('[data-stay-note]').strip() == note and status(pg) == note and shown(pg, 'stay') == [], 'Zermatt: the note, no stays')
    check(pg.locator('#enquiry .on-request:visible').count() == 0 and not pg.is_visible('#type-offer'), 'Zermatt: every type open, nothing "on request"')
    pg.check('#d-gstaad')
    bare = [pg.inner_text(f'label[for="d-{s}"]').strip() for s in ticked(pg, 'destination')]
    check(pg.inner_text('[data-stay-note]').strip() == f"{bare[0]} and {bare[1]}: we'll propose stays that fit.", f'two of them: one note naming both ({bare})')
    pg.check('#d-lech')
    check(sorted(shown(pg, 'stay')) == LECH and 'Zermatt' in pg.inner_text('[data-stay-note]') and status(pg) == f'{len(LECH)} stays fit your choices.',
          'with Lech: its stays, and the note stays')

    # 4. types: what the chosen destinations lack stays open, marked "on request", with a line on what there is
    pg.goto(BASE + '/enquire/?destination=laax,megeve&type=hotel')
    check(sorted(offers(pg)) == ['In Laax we currently work with: apartments.', 'In Megève we currently work with: chalets and apartments.'], f'Laax and Megève: what we work with there ({offers(pg)})')
    check(pg.is_visible('label[for="t-hotel"] .on-request') and not pg.is_visible('label[for="t-chalet"] .on-request') and not pg.is_visible('label[for="t-apartment"] .on-request'),
          'Laax and Megève: Hotel "on request", chalet and apartment not')
    check(ticked(pg, 'type') == ['hotel'] and pg.get_attribute('#g-type', 'aria-describedby') == 'type-offer', 'a type "on request" stays chosen; the offer lines describe the group')
    nothing = "Nothing we list fits these choices yet: we'll propose stays that fit."
    check(pg.inner_text('[data-stay-note]').strip() == nothing and shown(pg, 'stay') == [], 'with hotel: nothing fits, the note says so')
    pg.uncheck('#t-hotel')
    check(sorted(shown(pg, 'stay')) == sorted(p['slug'] for p in PARTNERS if p['place'] in ('laax', 'megeve')) and not pg.is_visible('[data-stay-note]'), 'hotel let go: the stays of Laax and Megève')
    pg.check('#t-chalet')
    check(shown(pg, 'stay') == ['chalets-megeve'], 'chalet: the chalets of Megève only')
    pg.goto(BASE + '/enquire/?destination=lech')
    check(pg.locator('#enquiry .on-request:visible').count() == 0 and not pg.is_visible('#type-offer'), 'Lech has all three: no "on request", no offer line')
    pg.goto(BASE + '/enquire/?destination=laax&stay=rote-wand')
    check(pg.is_visible('label[for="t-chalet"] .on-request') and not pg.is_visible('label[for="t-hotel"] .on-request') and 'rote-wand' in shown(pg, 'stay'),
          'a chosen stay brings its types: Laax with Rote Wand leaves only chalet "on request"')

    # 5. stays and their houses
    pg.goto(BASE + '/enquire/')
    pg.click('[data-show-all] button')
    check(len(shown(pg, 'stay')) == len(PARTNERS) and focus(pg).startswith('s-'), f'"Show all": every stay, the focus on the first ({focus(pg)})')
    pg.check('#s-chalets-megeve')
    toggle = '.house-toggle[aria-controls="houses-chalets-megeve"]'
    check(pg.is_visible(toggle) and pg.inner_text(toggle).strip() == f'Choose a house ({MEGEVE_HOUSES})' and pg.get_attribute(toggle, 'aria-expanded') == 'false' and shown(pg, 'house') == [],
          f'Chalets in Megève: "Choose a house ({MEGEVE_HOUSES})", closed')
    pg.click(toggle)
    check(pg.get_attribute(toggle, 'aria-expanded') == 'true' and len(shown(pg, 'house')) == MEGEVE_HOUSES, f'opened: its {MEGEVE_HOUSES} houses')
    pg.check('#t-apartment')
    check(shown(pg, 'house') == ['Lodge Elan', 'Lodge Manou'] and ticked(pg, 'stay') == ['chalets-megeve'], f'apartment: the two lodges, the collection kept ({shown(pg, "house")})')
    check(pg.inner_text(toggle).strip() == 'Choose a house (2)', f'the button counts the houses the type leaves ({pg.inner_text(toggle)})')
    pg.uncheck('#t-apartment')
    pg.check('#t-hotel')
    check(not pg.is_visible(toggle) and shown(pg, 'house') == [] and ticked(pg, 'stay') == ['chalets-megeve'], 'hotel: no house is left, so the button goes; the collection stays')
    pg.uncheck('#t-hotel')
    pg.check('#t-apartment')
    pg.check('#enquiry input[name="house"][value="Lodge Elan"]')
    pg.uncheck('#s-chalets-megeve')
    check(ticked(pg, 'house') == [] and not pg.is_visible(toggle) and shown(pg, 'house') == [], 'the collection let go takes its house and its list with it')
    pg.goto(BASE + '/enquire/')
    pg.click('[data-show-all] button')
    pg.check('#s-rote-wand')
    pg.check('#t-chalet')
    check('rote-wand' in shown(pg, 'stay') and 'kempinski-engelberg' not in shown(pg, 'stay'), 'a chosen stay that does not fit the type stays in the list')
    pg.uncheck('#s-rote-wand')
    check('rote-wand' in shown(pg, 'stay') and focus(pg) == 's-rote-wand', 'unticked, it stays where it was, with the focus')
    pg.check('#t-apartment')
    check('rote-wand' not in shown(pg, 'stay'), 'the next change of type lets it go')
    pg.goto(BASE + '/enquire/')
    pg.check('#d-laax')
    pg.check('#s-rocksresort-laax')
    pg.uncheck('#d-laax')
    pg.focus('#s-rocksresort-laax')
    pg.keyboard.press('Space')
    check(ticked(pg, 'stay') == [] and focus(pg) == 's-rocksresort-laax' and 'rocksresort-laax' in shown(pg, 'stay'),
          f'the last stay unticked from the keyboard: the list stays, and the focus with it ({focus(pg)})')
    pg.goto(BASE + '/enquire/')
    chip = pg.locator('#d-laax >> xpath=..')
    h = chip.bounding_box()['height']
    states = []
    for x, y in ((3, 3), (3, h - 3), (30, 3), (30, h - 3)):  # the corners and the edges around the box
        chip.click(position={'x': x, 'y': y})
        states.append(pg.is_checked('#d-laax'))
    check(states == [True, False, True, False], f'every point inside a chip ticks it ({states})')
    pg.goto(BASE + '/enquire/?house=Skyfall')
    check(ticked(pg, 'stay') == ['pepper-collection'] and ticked(pg, 'house') == ['Skyfall'] and 'Skyfall' in shown(pg, 'house'),
          'a house in the link brings its collection, with the houses open')
    pg.uncheck('#enquiry input[name="house"][value="Skyfall"]')
    pg.check('#enquiry input[name="house"][value="The Barn"]')
    check(ticked(pg, 'stay') == ['pepper-collection'] and ticked(pg, 'house') == ['The Barn'], 'another house of it: the collection stays chosen')

    # 6. the links of the site
    pg.goto(BASE + '/stay/chalets-megeve/')
    link = pg.get_attribute('#chalet-cham-louka .card-enquire', 'href')
    pg.goto(BASE + link)
    check(ticked(pg, 'destination') == ['megeve'] and ticked(pg, 'stay') == ['chalets-megeve'] and ticked(pg, 'type') == ['chalet']
          and ticked(pg, 'house') == ["Chalet Cham Lou'Ka"], f'the link of Chalet Cham Lou\'Ka ticks the four choices ({link})')
    check(len(shown(pg, 'house')) == 20 and pg.inner_text('.house-toggle[aria-controls="houses-chalets-megeve"]').strip() == 'Choose a house (20)',
          'the 20 chalets of the collection show (type chalet), and the button says 20')
    text = whatsapp_text(pg)
    check("Where to stay: Chalet Cham Lou'Ka (Chalets in Megève)" in text and 'Type of stay: Chalet' in text and 'Destination: Megève' in text,
          'the WhatsApp message names house and collection, type and destination')
    lost = []
    for q in sorted(LINKS):
        pg.goto(f'{BASE}/enquire/?{q}')
        want = parse_qs(q)
        for key in ('destination', 'type', 'stay', 'interest', 'house'):
            have = ticked(pg, key)
            for item in want.get(key, []):
                for v in ([item] if key == 'house' else item.split(',')):
                    if v not in have:
                        lost.append(f'{q} → {key}={v}')
    check(len(LINKS) > 20 and not lost, f'every enquiry link of the site ({len(LINKS)}) arrives with all its choices ({lost[:3]})')

    # 7. the link in: several values per key; what the form does not know is left out
    pg.goto(f'{BASE}/enquire/?destination=zermatt,megeve&type=chalet&interest=ski-coaching&adults=2&date_from={YEAR}-02-06')
    check(sorted(ticked(pg, 'destination')) == ['megeve', 'zermatt'] and ticked(pg, 'type') == ['chalet'] and ticked(pg, 'interest') == ['ski-coaching']
          and pg.input_value('#f-adults') == '2' and pg.input_value('#f-from') == f'{YEAR}-02-06', 'the documented example fills the form')
    pg.goto(BASE + '/enquire/?destination=zermatt&destination=megeve&interest=ski-coaching,summer')
    check(sorted(ticked(pg, 'destination')) == ['megeve', 'zermatt'] and sorted(ticked(pg, 'interest')) == ['ski-coaching', 'summer'], 'repeated keys and commas both work')
    pg.goto(BASE + '/enquire/?destination=nowhere&type=castle&stay=x&house=x&adults=many&date_from=tomorrow&reply=pigeon')
    check(all(ticked(pg, k) == [] for k in ('destination', 'type', 'stay', 'house')) and pg.input_value('#f-adults') == '' and pg.input_value('#f-from') == ''
          and ticked(pg, 'reply') == ['email'], 'unknown values are ignored')
    check(query(pg) == {}, f'and they leave the address ({pg.url})')
    pg.goto(BASE + '/enquire/?destination=lech#name=Ana%20Silva&email=ana%40example.org&phone=%2B55%2011%2099999-0000&message=Hola')
    check(pg.input_value('#f-name') == 'Ana Silva' and pg.input_value('#f-email') == 'ana@example.org' and pg.input_value('#f-phone') == '+55 11 99999-0000'
          and pg.input_value('#f-message') == 'Hola', 'the contact after # fills the form')
    check('#' not in pg.url and 'Ana' not in pg.url and ticked(pg, 'destination') == ['lech'], f'and leaves the address at once ({pg.url})')
    pg.goto(BASE + '/enquire/?children=2&ages=4')
    check(pg.input_value('#f-ages') == '', 'children\'s ages in the query are ignored (that part reaches the server)')
    pg.goto(BASE + '/enquire/?children=2#ages=6%2C%209')
    check(pg.input_value('#f-ages') == '6, 9' and pg.is_visible('#f-ages') and '#' not in pg.url, 'after # they fill the field and leave the address')

    # 8. the link out: the address keeps the trip, never the contact or free text; the language menu follows
    pg.goto(BASE + '/enquire/')
    for box in ('#d-lech', '#t-hotel', '#s-rote-wand', '#i-ski-coaching', '#f-flexible', '#f-advise', '#r-whatsapp'):
        pg.check(box)
    pg.fill('#f-from', f'{YEAR}-02-06')
    pg.fill('#f-to', f'{YEAR}-02-13')
    for sel, v in (('#f-adults', '2'), ('#f-children', '1'), ('#f-ages', '7'), ('#f-rooms', '2'), ('#f-dates', 'Carnival'), ('#f-name', 'Ana'),
                   ('#f-email', 'ana@example.org'), ('#f-phone', '+55 11'), ('#f-message', 'secret')):
        pg.fill(sel, v)
    q = query(pg)
    check(q == {'destination': ['lech'], 'type': ['hotel'], 'stay': ['rote-wand'], 'interest': ['ski-coaching'], 'advise': ['1'], 'date_from': [f'{YEAR}-02-06'],
                'date_to': [f'{YEAR}-02-13'], 'flexible': ['1'], 'adults': ['2'], 'children': ['1'], 'rooms': ['2'], 'reply': ['whatsapp']}, f'the address keeps the trip ({q})')
    check(not re.search(r'Ana|example|Carnival|secret|ages|%2B55', pg.url), 'never the contact, the free texts or the ages')
    langs = pg.eval_on_selector_all('.lang-list a', 'els => els.map(e => e.getAttribute("href"))')
    search = urlparse(pg.url).query
    check(langs == [f'/enquire/?{search}', f'/es/enquire/?{search}', f'/pt/enquire/?{search}', f'/de/enquire/?{search}'], 'the language menu carries the choices')
    pg.reload()
    check(ticked(pg, 'stay') == ['rote-wand'] and pg.input_value('#f-adults') == '2' and ticked(pg, 'reply') == ['whatsapp'], 'a reload keeps them')
    pg.goto(BASE + langs[2])
    check(ticked(pg, 'stay') == ['rote-wand'] and ticked(pg, 'interest') == ['ski-coaching'] and pg.input_value('#f-to') == f'{YEAR}-02-13', 'so does the Portuguese page')

    # 9. the checks: in page order, the status names them, the focus goes to the first
    pg.goto(BASE + '/enquire/')
    pg.click(SUBMIT)
    check(status(pg) == 'Please check: Name and E-mail.' and focus(pg) == 'f-name', f'empty: name and e-mail ({status(pg)})')
    check(pg.get_attribute('#f-name', 'aria-invalid') == 'true' and pg.get_attribute('#f-email', 'aria-invalid') == 'true'
          and pg.inner_text('#f-name-error').strip() == 'Please enter your name.', 'both flagged, each with its message')
    pg.fill('#f-adults', 'two')
    pg.fill('#f-name', 'Ana')
    check(pg.get_attribute('#f-name', 'aria-invalid') == 'false' and not pg.is_visible('#f-name-error'), 'typing clears the flag')
    pg.click(SUBMIT)
    check(status(pg) == 'Please check: Adults and E-mail.' and focus(pg) == 'f-adults' and pg.inner_text('#f-adults-error').strip() == 'Please enter a number.',
          f'a word for a number: flagged first, in page order ({status(pg)})')
    pg.fill('#f-adults', '2')
    pg.fill('#f-email', 'ana@example.org')
    pg.check('#r-whatsapp')
    check(pg.get_attribute('#f-phone', 'aria-required') == 'true', 'reply on WhatsApp: the phone is required')
    pg.click(SUBMIT)
    check(status(pg) == 'Please check: Phone.' and focus(pg) == 'f-phone' and pg.inner_text('#f-phone-error').strip() == 'Please enter your phone number: we reply on WhatsApp.',
          f'by e-mail without the number: flagged ({status(pg)})')
    text = whatsapp_text(pg, fill=False)
    check('Reply by: WhatsApp' in text, 'sent on WhatsApp, the number comes with it: the message goes')
    pg.check('#r-email')
    check(pg.get_attribute('#f-phone', 'aria-required') == 'false' and pg.get_attribute('#f-phone', 'aria-invalid') == 'false', 'reply by e-mail: the phone optional again, its flag gone')
    pg.fill('#f-from', f'{YEAR}-02-13')
    pg.fill('#f-to', f'{YEAR}-02-06')
    pg.click(SUBMIT)
    check(status(pg) == 'Please check: Departure.' and focus(pg) == 'f-to' and pg.inner_text('#f-to-error').strip() == 'The departure is before the arrival.',
          f'departure before arrival ({status(pg)})')
    pg.fill('#f-from', f'{YEAR}-02-01')
    check(pg.get_attribute('#f-to', 'aria-invalid') == 'false' and not pg.is_visible('#f-to-error'), 'a new arrival clears the departure\'s order error')
    pg.fill('#f-from', f'{YEAR - 2}-02-01')
    pg.fill('#f-to', f'{YEAR + 3}-02-01')
    pg.click(SUBMIT)
    check(status(pg) == 'Please check: Arrival and Departure.' and pg.inner_text('#f-from-error').strip() == 'Please choose a date within the next three years.'
          and pg.inner_text('#f-to-error').strip() == 'Please choose a date within the next three years.', f'a past arrival, a departure too far ahead ({status(pg)})')
    pg.fill('#f-from', f'{YEAR}-02-01')
    pg.fill('#f-to', f'{YEAR}-02-20')
    pg.fill('#f-children', '2')
    check(pg.is_visible('#f-ages'), 'children: the ages field appears')
    pg.fill('#f-children', '0')
    check(not pg.is_visible('#f-ages'), 'no children: it goes')
    pg.click(SUBMIT)
    check(status(pg).startswith('Your e-mail app should open') and 'shortened' not in status(pg) and pg.is_visible('#mail-fallback'), 'all fine: the mail app, and the copy box')
    body = unquote(mailtos[-1].split('&body=')[1]) if mailtos else ''
    check(mailtos and mailtos[-1].startswith('mailto:info@everflowexperience.com?subject=Trip%20enquiry%3A%20Ana&body=')
          and body.split('\r\n')[:3] == ['Name: Ana', 'E-mail: ana@example.org', 'Reply by: E-mail'] and f'Departure: February 20, {YEAR}' in body,
          'the mailto: link carries the message, its lines ending in CRLF')
    long_note = ('Long note. ' * 300).strip()
    pg.fill('#f-message', long_note)
    pg.click(SUBMIT)
    check('shortened' in status(pg) and long_note in pg.input_value('#f-copy'), 'a long note: shortened for the mail app, whole in the copy box')
    check(len(mailtos[-1]) <= 1800 and 'Long%20note' not in mailtos[-1] and 'Departure' in unquote(mailtos[-1]), 'the link stays within 1,800 characters: the note waits in the copy box')
    many = [(s, r['name']) for s in ('chalets-megeve', 'chalets-courchevel') for r in build.PARTNER[s]['residences']]
    pg.goto(f'{BASE}/enquire/?destination=megeve,courchevel&adults=4&children=2&rooms=3&date_from={YEAR}-02-06&date_to={YEAR}-02-13&'
            + '&'.join('house=' + quote(n) for _, n in many) + '#ages=6%2C%209&name=Ana&email=ana%40example.org')
    pg.click(SUBMIT)
    body = unquote(mailtos[-1].split('&body=')[1]).split('\r\n')
    where = [x for x in body if x.startswith('Where to stay: ')]
    check(len(mailtos[-1]) <= 1800 and where and where[0].endswith(' …') and 'Adults: 4' in body and 'Children: 2' in body and "Children's ages: 6, 9" in body
          and 'Rooms or bedrooms: 3' in body and f'Arrival: February 6, {YEAR}' in body, f'{len(many)} houses: the long line is cut, dates and group stay ({len(mailtos[-1])} characters)')
    check(all(n in pg.input_value('#f-copy') for _, n in many), 'and the copy box has every house')
    kb = browser.new_context(locale='en-US')
    pk = kb.new_page()
    pk.goto(BASE + '/enquire/')
    pk.focus('#f-from')
    pk.keyboard.type(f'0606{YEAR}')  # day and month alike: the same date in either order of the fields
    pk.focus('#f-to')
    pk.keyboard.type(f'0707{YEAR}')
    check(pk.input_value('#f-from') == f'{YEAR}-06-06' and pk.input_value('#f-to') == f'{YEAR}-07-07', f'dates typed on the keyboard keep their year ({pk.input_value("#f-from")}, {pk.input_value("#f-to")})')
    kb.close()

    # 10. the whole message, in order
    pg.goto(f'{BASE}/enquire/?destination=megeve&type=chalet&house=Chalet%20141&interest=ski-coaching&date_from={YEAR}-02-06&date_to={YEAR}-02-13&flexible=1'
            '&adults=2&children=2&rooms=3&reply=whatsapp#name=Ana%20Silva&email=ana%40example.org&phone=%2B55%2011%2099999-0000&message=Hello')
    pg.fill('#f-ages', '6, 9')
    pg.fill('#f-dates', 'Carnival week')
    coaching = pg.inner_text('label[for="i-ski-coaching"]').strip()
    text = whatsapp_text(pg, fill=False)
    want = ['Name: Ana Silva', 'E-mail: ana@example.org', 'Phone: +55 11 99999-0000', 'Reply by: WhatsApp', 'Destination: Megève', 'Type of stay: Chalet',
            'Where to stay: Chalet 141 (Chalets in Megève)', f'Activities: {coaching}', f'Arrival: February 6, {YEAR}', f'Departure: February 13, {YEAR}',
            'Dates: My dates are flexible · Carnival week', 'Adults: 2', 'Children: 2', "Children's ages: 6, 9", 'Rooms or bedrooms: 3', '', 'Hello', '', 'Page: /enquire/ (en)']
    check(text.split('\n') == want, f'the whole message, in order ({text!r})')
    pg.goto(BASE + '/enquire/')
    pg.evaluate('document.getElementById("h-chalet-141").checked = true')
    check('Where to stay: Chalet 141 (Chalets in Megève)' in whatsapp_text(pg), 'a house ticked by a script, without a click, still counts')
    pg.goto(BASE + '/enquire/?advise=1&destination=lech&stay=rote-wand')
    text = whatsapp_text(pg)
    check('Destination: Lech am Arlberg · Not sure yet: advise me' in text and 'Where to stay: Rote Wand Gourmet Hotel, Lech am Arlberg' in text and 'Type of stay' not in text,
          'advice wanted: said with the destination; a stay without a house by its name')
    for tz in ('America/Sao_Paulo', 'Pacific/Kiritimati', 'Pacific/Pago_Pago'):
        c = browser.new_context(timezone_id=tz)
        p = c.new_page()
        p.goto(f'{BASE}/enquire/?date_from={YEAR}-02-06')
        local = p.evaluate('(() => { const d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); })()')
        text = whatsapp_text(p)
        check(f'Arrival: February 6, {YEAR}' in text and p.get_attribute('#f-from', 'min') == local, f'{tz}: the date stays the date; the earliest is today there ({local})')
        c.close()

    # 11. Spanish, Portuguese and German
    for lang, stay_line, dest_line, page_word, on_request, laax, nothing_here, fix, one_fits, atenas in (
            ('es', 'Dónde hospedarse: Chalet 141 (Chalets en Megève)', 'Destino: Megève', 'Página', 'a consultar', 'En Laax trabajamos por ahora con: departamentos.',
             'Por ahora ninguno de nuestros alojamientos coincide con esta selección: te propondremos alojamientos adecuados.', 'Revisa: Nombre y Correo electrónico.',
             '1 alojamiento coincide con tu selección.', 'Edificio Atenas, Las Leñas'),
            ('pt', 'Onde se hospedar: Chalet 141 (Chalés em Megève)', 'Destino: Megève', 'Página', 'sob consulta', 'Em Laax, trabalhamos no momento com: apartamentos.',
             'Por enquanto, nenhuma das acomodações que listamos corresponde a essas escolhas: vamos sugerir acomodações adequadas.', 'Verifique: Nome e E-mail.',
             '1 acomodação corresponde às suas escolhas.', 'Edifício Atenas, Las Leñas'),
            ('de', 'Unterkünfte: Chalet 141 (Chalets in Megève)', 'Reiseziel: Megève', 'Seite', 'auf Anfrage', 'In Laax arbeiten wir derzeit mit diesen Unterkünften: Apartments.',
             'Bislang passt keine unserer Unterkünfte zu dieser Auswahl: Wir schlagen Ihnen passende Unterkünfte vor.', 'Bitte prüfen Sie: Name und E-Mail.',
             '1 Unterkunft passt zu Ihrer Auswahl.', 'Atenas-Gebäude, Las Leñas')):
        pg.goto(f'{BASE}/{lang}/enquire/?destination=megeve&stay=chalets-megeve&house=Chalet%20141&type=chalet')
        check(ticked(pg, 'house') == ['Chalet 141'] and len(shown(pg, 'house')) == 20, f'/{lang}/: Chalet 141 among the 20 chalets')
        text = whatsapp_text(pg)
        check(stay_line in text and dest_line in text and f'{page_word}: /{lang}/enquire/ ({lang})' in text, f'/{lang}/: the message in the page\'s language ({text[:160]!r})')
        check(pg.inner_text('label[for="s-apartments-las-lenas"]').strip() == atenas, f'/{lang}/: the stay is "{atenas}"')
        pg.goto(f'{BASE}/{lang}/enquire/?destination=laax,megeve&type=hotel')
        check(pg.is_visible('label[for="t-hotel"] .on-request') and on_request in pg.inner_text('label[for="t-hotel"]'), f'/{lang}/: Hotel "{on_request}"')
        check(laax in offers(pg) and pg.inner_text('[data-stay-note]').strip() == nothing_here, f'/{lang}/: the offer line and the note ({offers(pg)})')
        pg.goto(f'{BASE}/{lang}/enquire/')
        pg.check('#d-laax')
        check(status(pg) == one_fits, f'/{lang}/: the status line ({status(pg)})')
        pg.click(SUBMIT)
        check(status(pg) == fix and focus(pg) == 'f-name', f'/{lang}/: the checks ({status(pg)})')
        if lang != 'de':
            check(not NOT_SAID.search(pg.content().split('<main')[1]), f'/{lang}/enquire/: no reserva, pago or comisión in the markup')
    pg.goto(f'{BASE}/es/enquire/?destination=zermatt,innsbruck')
    check(pg.inner_text('[data-stay-note]').strip() == 'Innsbruck y Zermatt: te propondremos alojamientos adecuados.', f'the places in the order of the page ({pg.inner_text("[data-stay-note]")})')
    # Innsbruck leads the places without a stay of ours (Austria comes first); moved after Zermatt, it shows the "e"
    pg.goto(f'{BASE}/es/enquire/')
    pg.evaluate("() => document.getElementById('d-zermatt').parentNode.after(document.getElementById('d-innsbruck').parentNode)")
    pg.check('#d-zermatt')
    pg.check('#d-innsbruck')
    check(pg.inner_text('[data-stay-note]').strip() == 'Zermatt e Innsbruck: te propondremos alojamientos adecuados.', f'Spanish says "e" before the sound i ({pg.inner_text("[data-stay-note]")})')
    pg.goto(f'{BASE}/es/enquire/?destination=innsbruck,cortina')
    check(pg.inner_text('[data-stay-note]').strip().startswith("Innsbruck y Cortina d'Ampezzo:"), f'and "y" elsewhere ({pg.inner_text("[data-stay-note]")})')
    check(not errors, f'no script errors ({errors[:2]})')

    # 12. without the script: every choice shows, the noscript note leads to e-mail and WhatsApp
    nojs = browser.new_context(java_script_enabled=False, viewport={'width': 1280, 'height': 900})
    p2 = nojs.new_page()
    p2.goto(BASE + '/enquire/')
    check(len(shown(p2, 'stay')) == len(PARTNERS) and len(shown(p2, 'house')) == len(HOUSES), f'no script: all {len(PARTNERS)} stays and {len(HOUSES)} houses show')
    check(p2.is_visible('#f-ages') and not p2.is_visible('.house-toggle') and not p2.is_visible('[data-show-all]') and not p2.is_visible('#enquiry .actions'),
          'no script: the ages field shows; no toggles, no "Show all", no send buttons')
    check(p2.is_visible('noscript p') or 'needs JavaScript' in p2.inner_text('#enquiry'), 'no script: the note says how to write instead')
    nojs.close()

    # 13. forced colours: a chosen pick keeps a stronger border
    forced = browser.new_context(viewport={'width': 1280, 'height': 900}, forced_colors='active')
    pf = forced.new_page()
    pf.goto(BASE + '/enquire/?destination=lech')
    widths = pf.evaluate('["#d-lech", "#d-zermatt"].map(s => getComputedStyle(document.querySelector(s).parentNode).borderTopWidth)')
    check(widths[0] == '2px' and widths[1] != '2px', f'forced colours: the chosen pick stands out ({widths})')
    forced.close()

    # 14. Atenas Building, Interalpen, FAQ, hero note, experiences, logo (English)
    pg.goto(BASE + '/stay/apartments-las-lenas/')
    check(pg.inner_text('h1').strip() == 'Atenas Building', 'the stay page is "Atenas Building"')
    check('Edificio' not in pg.inner_text('main'), 'no "Edificio" on the English page')
    pg.goto(BASE + '/stay/interalpen-tyrol/')
    body = pg.inner_text('main')
    check('5,400 m²' in body and '5,300' not in body, 'Interalpen: more than 5,400 m²')
    pg.goto(BASE + '/guides/chalet-or-hotel/')
    check('5,400 m²' in pg.inner_text('main'), 'the guide says 5,400 m² too')
    pg.goto(BASE + '/')
    check(pg.locator('.faq-item').count() == 13, f'home: 13 questions ({pg.locator(".faq-item").count()})')
    qs = pg.eval_on_selector_all('.faq-item summary', 'els => els.map(e => e.textContent)')
    check('How fast do you answer?' in qs and 'Why plan the stay through you rather than directly with the hotel?' in qs, 'the new questions are there')
    check('A first proposal within 24 hours' in pg.locator('#faq').evaluate('e => e.textContent'), 'the FAQ promises a first proposal within 24 hours')
    check(pg.inner_text('.hero-note').startswith('Hosted by Juan Rodrigo Fernandez, a former member of the Argentinian National Ski Team.'), 'the hero note')
    check('By request' not in pg.inner_text('main') and 'Available now' not in pg.inner_text('main'), 'home: no "By request"')
    logo = pg.evaluate('(() => { const i = document.querySelector(".brand img"); return [i.getAttribute("src"), i.naturalWidth > 0, i.getBoundingClientRect().height]; })()')
    check(logo[0] == '/assets/img/brand/wordmark-ink.svg' and logo[1] and 40 < logo[2] < 44, f'the header wordmark is the SVG and renders ({logo})')
    flogo = pg.evaluate('(() => { const i = document.querySelector(".footer-brand img"); return [i.getAttribute("src"), i.naturalWidth > 0]; })()')
    check(flogo == ['/assets/img/brand/wordmark-white.svg', True], f'the footer wordmark is the white SVG ({flogo})')
    check(pg.locator('#guests').count() == 0, 'no guests\' section while there are no testimonials')
    marks = pg.evaluate('''() => { const f = document.createElement("figure"); f.className = "quote"; f.innerHTML = "<blockquote><p>x</p></blockquote>";
        document.body.appendChild(f); const p = f.querySelector("p");
        return [getComputedStyle(p, "::before").content, getComputedStyle(p, "::after").content]; }''')
    check(marks == ['"“"', '"”"'], f'a quote gets curly quotation marks from the stylesheet ({marks})')
    forced = browser.new_context(viewport={'width': 1280, 'height': 900}, forced_colors='active')
    pf = forced.new_page()
    pf.goto(BASE + '/')
    plates = pf.evaluate('[".brand img", ".footer-brand img"].map(s => getComputedStyle(document.querySelector(s)).backgroundColor)')
    check(plates == ['rgb(244, 240, 232)', 'rgb(23, 20, 15)'], f'forced colours: the wordmarks keep their plates ({plates})')
    forced.close()
    pg.goto(BASE + '/experiences/')
    check('By request' not in pg.inner_text('main') and pg.locator('.feature-meta .step-num').count() == 8, 'experiences: the numbers stay, the status is gone')
    pg.goto(BASE + '/enquire/')
    check('first proposal within 24 hours' in pg.inner_text('.page-head'), 'the enquiry lead promises the answer time')
    pg.goto(BASE + '/about/')
    check(pg.locator('.member img.portrait').count() == 6 and pg.locator('.member--text').count() == 0, 'about: the six members keep their photos')

    # 15. Spanish and Portuguese pages besides the form
    for lang, atenas in (('es', 'Edificio Atenas'), ('pt', 'Edifício Atenas')):
        pg.goto(f'{BASE}/{lang}/destinations/las-lenas/')
        check(pg.inner_text('#stay .card-title') == atenas, f'/{lang}/destinations/las-lenas/: the card is "{atenas}"')
        hidden = pg.eval_on_selector('#stay .card-enquire .visually-hidden', 'e => e.textContent')
        check(atenas in hidden, f'/{lang}/: the button names the building in the page\'s language ({hidden.strip()})')
        pg.goto(f'{BASE}/{lang}/')
        check(pg.locator('.faq-item').count() == 13 and pg.locator('.hero-note').count() == 1, f'/{lang}/: 13 questions and the hero note')
        check('A pedido' not in pg.inner_text('main') and 'Ya disponible' not in pg.inner_text('main') and 'Já disponível' not in pg.inner_text('main'), f'/{lang}/: no status on the experiences')
        pg.goto(f'{BASE}/{lang}/destinations/seefeld/')
        check('5.400 m²' in pg.inner_text('main'), f'/{lang}/: Interalpen 5.400 m² on the Seefeld page')

    # 16. the lightbox button still carries the house
    pg.goto(BASE + '/stay/chalets-megeve/')
    pg.click('#chalet-141 .photo-open >> nth=0')
    h = pg.get_attribute('.lightbox-enquire', 'href')
    check('house=Chalet%20141' in h and 'type=chalet' in h, f'the full-screen button opens the enquiry for the house ({h})')
    pg.keyboard.press('Escape')

    # 17. widths
    for w in (320, 360, 390, 768, 1024, 1280, 1440):
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p3 = c.new_page()
        for path in ['/', '/es/', '/pt/', '/enquire/', '/es/enquire/', '/pt/enquire/', '/de/enquire/', '/enquire/?destination=megeve&stay=chalets-megeve&type=chalet',
                     '/enquire/?destination=zermatt,laax,megeve&type=hotel&house=Chalet%20141&children=2', '/about/', '/experiences/', '/stay/apartments-las-lenas/']:
            p3.goto(BASE + path)
            over = p3.evaluate('document.documentElement.scrollWidth - window.innerWidth')
            if over > 0:
                check(False, f'{path} at {w}px scrolls sideways by {over}px')
        c.close()
    print('widths checked')
    browser.close()

httpd.shutdown()
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
