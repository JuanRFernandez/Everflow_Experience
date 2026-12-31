"""Browser checks for the enquiry form: four short steps. The choices (the country first, then its places; types; the
stays as small cards that open over the form: photos, or the houses of a collection), dates, group and reply channel; what
waits until it is asked for (the activities, the dates in words, the ages, the phone); the link in (several values per key,
the contact after #) and out (the address keeps the trip); every enquiry link of the site; the checks; the message in EN,
ES, PT and DE; time zones; no script; forced colours; the look (a tile per country with its flag, a photo per place, the
trip so far beside the questions, not on a phone). Also the stay labels, Atenas Building, Interalpen 5,400 m², the FAQ,
the hero note, experiences without a status, the SVG wordmark, members without a photo and the guests' words.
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
COUNTRY = {p['slug']: p['country'] for p in build.PLACES}
IN = {c['slug']: [p['slug'] for p in build.places_in(c['slug'])] for c in build.COUNTRIES}  # the places of each country


def stays_in(country):
    return sorted(p['slug'] for p in PARTNERS if COUNTRY[p['place']] == country)


MEGEVE_HOUSES = len(build.PARTNER['chalets-megeve']['residences'])
COLLECTIONS = [p['slug'] for p in PARTNERS if p.get('residences')]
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


# ---------------------------------------------------------------- Python-level: what a stay has, and content the site does not have yet
has = {(r or p)['name']: (build.amenities(p, r), (r or p).get('features') or []) for p, r in build.stays()}
wrong = {n: x for n, (x, feats) in has.items() if not 3 <= len(x) <= 8 or len(set(x)) != len(x) or not all(any(build.FEATURE_SAID[f].search(s) for s in x) for f in feats)}
check(not wrong, f'every stay says what it has in three to eight labels, each once, its must-haves among them ({wrong})')
check(has['Chalet 141'][0] == ['10 min walk to the slopes', 'Indoor pool', 'Hammam', 'Hot tub', 'Gym'] and has['Chalet Whymper'][0] == ['3 min walk to the slopes', 'Indoor pool', 'Sauna', 'Gym'],
      f'a house: the way to the slopes, its labels, and a must-have that no label names ({has["Chalet 141"][0]}, {has["Chalet Whymper"][0]})')
sample = {'quote': 'A week we still talk about.', 'name': 'Marina', 'country': 'Brazil', 'trip': 'A family week in Megève', 'season': 'February 2026'}
build.LANG = 'en'
build.PAGES['testimonials'] = [sample]
home = build.home()
enq = build.enquire_page()
check('id="guests"' in home and 'A week we still talk about.' in home and 'Marina, Brazil · A family week in Megève, February 2026' in home,
      'with a testimonial, the home shows the guests\' section with the quote and the attribution')
check(home.index('id="team"') < home.index('id="guests"') < home.index('id="guides"'), 'the guests\' section sits between the host and the guides')
check('quote--aside' in enq and 'Marina, Brazil</figcaption>' in enq, 'the enquiry aside shows the first quote with name and country only')
build.PAGES['testimonials'] = []
check('id="guests"' not in build.home() and 'quote--aside' not in build.enquire_page(), 'without testimonials nothing of it is rendered')
about = build.about_page()
check(len(build.TEAM) == 1 and about.count('<article class="member') == about.count('class="portrait"') == 1 and 'class="members"' not in about,
      'about: the host alone, with no empty grid below')
build.TEAM.append({'name': 'Ana Sample', 'role': 'Host', 'bio': ['A second host.']})
about = build.about_page()
check('class="members"' in about and 'member member--text' in about and 'Ana Sample' in about and about.count('class="portrait"') == 1,
      'about: a second entry follows the host; without a photo there is no <img>, and the text takes the row')
build.TEAM.pop()
juan_photo = build.TEAM[0].pop('photo')
h2 = build.home()
check('class="wrap">' in h2.split('id="team"')[1][:60] and 'split-media' not in h2.split('id="team"')[1].split('</section>')[0],
      'home: without the host\'s photo the section has no empty media column')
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
for holder, key, says in ((build.PLACE['zermatt'], 'image', 'place zermatt: it needs its photo'), (build.FLAGS, 'italy', 'country italy: add its flag')):
    saved = holder.pop(key)
    try:
        build.validate()
        check(False, f'validate accepts a place or a country without what the form shows ({says})')
    except build.BuildError as err:
        check(says in str(err), f'validate names what the form would lack: {says}')
    holder[key] = saved
variants = build.variants
build.variants = lambda base, *more: [v for v in variants(base, *more) if v[0] > 400]
try:
    build.validate()
    check(False, 'validate accepts a photo that also shows small without its 400 px file')
except build.BuildError as err:
    lacking = str(err).count('it also shows small and has no 400 px file')
    check(lacking == len(build.PLACES) + sum(1 for p in PARTNERS for x in [p] + p.get('residences', []) if x.get('photos')),
          f'validate asks for the 400 px file of every place, stay and house the form shows small ({lacking})')
build.variants = variants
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


def places_in(pg):  # the places ticked, without their countries, which come along
    return [x for x in ticked(pg, 'destination') if x not in IN]


def shown(pg, name):  # the choices a visitor can see
    return pg.eval_on_selector_all(f'#enquiry input[name="{name}"]', 'els => els.filter(e => e.offsetParent !== null).map(e => e.value)')


def tile(country):  # the tile of a country, its checkbox in it
    return f'label[for="d-{country}"]'


def open_country(pg, country):  # its places show, unless they do already
    if pg.is_hidden(f'#d-country-{country}'):
        pg.click(tile(country))


def tick(pg, *places):  # each place among the photos of its country
    for place in places:
        open_country(pg, COUNTRY[place])
        pg.check(f'#d-{place}')


def held(pg, country):  # what the tile of a country says it holds, or has chosen
    return pg.inner_text(tile(country) + ' .country-held')


def said(pg):  # the lines above the stays: how many fit, and the places without a stay of ours
    return pg.eval_on_selector_all('[data-stay-note] p', 'els => els.map(e => e.textContent)')


def card(slug):  # the small card of a stay
    return f'[data-stay-card]:has(#s-{slug})'


def opener(slug):  # the link that opens a stay over the form
    return card(slug) + ' .stay-open'


def houses(pg, slug):  # the houses the sheet of a collection shows, open or not
    return pg.eval_on_selector_all(f'#houses-{slug} [data-stay-card]', 'els => els.filter(e => !e.hidden).map(e => e.querySelector("input").value)')


def offered(pg, slug):  # how many of them the card of the collection announces
    return pg.text_content(card(slug) + ' .stay-open-label')


def status(pg):
    return pg.inner_text('#form-status').strip()


def focus(pg):
    return pg.evaluate('document.activeElement.id')


def query(pg):  # the address, once the form has written it (it waits 250 ms)
    pg.wait_for_timeout(400)
    return parse_qs(urlparse(pg.url).query)


def until(pg, done, seconds=2):  # a state the page reaches by itself (a smooth scroll, a timer)
    for _ in range(int(seconds * 20)):
        if done():
            return True
        pg.wait_for_timeout(50)
    return done()


def goto_without_stays(pg, address, country):
    """The enquiry page at this address, served as it would be if none of our stays were in the country."""
    with open(os.path.join(ROOT, '_site', *urlparse(address).path.strip('/').split('/'), 'index.html'), encoding='utf-8') as f:
        page = f.read()
    for slug in stays_in(country):
        page, taken = re.subn(rf'<li class="stay-pick"(?:(?!</li>).)*? id="s-{slug}"(?:(?!</li>).)*</li>', '', page, flags=re.S)
        check(taken == 1, f'{address}: the card of {slug} is taken out')
    for slug in [country, *IN[country]]:
        page = re.sub(rf'( id="d-{slug}"[^>]* data-types=")[^"]*"', r'\1"', page)
    pg.route(BASE + address, lambda r: r.fulfill(body=page, content_type='text/html; charset=utf-8'))
    pg.goto(BASE + address)
    pg.unroute(BASE + address)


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
    check(sorted(values(pg, 'destination')) == sorted([*COUNTRY, *IN]), f'fresh: a choice for every destination ({len(COUNTRY)}) and for every country ({len(IN)}), valued by slug')
    check(shown(pg, 'destination') == list(IN) and ticked(pg, 'destination') == [], 'fresh: a box for every country, none ticked; no place shows yet')
    check(values(pg, 'type') == ['hotel', 'chalet', 'apartment'], 'fresh: the three types')
    check(sorted(values(pg, 'stay')) == sorted(p['slug'] for p in PARTNERS), f'fresh: a choice for every stay ({len(PARTNERS)})')
    check(sorted(values(pg, 'interest')) == sorted(x['slug'] for x in build.EXPERIENCES), f'fresh: a choice for every activity ({len(build.EXPERIENCES)})')
    check(sorted(values(pg, 'house')) == sorted(HOUSES), f'fresh: a choice for every house ({len(HOUSES)}), valued by its name')
    unnamed = pg.evaluate('[...document.querySelectorAll("#enquiry input, #enquiry select, #enquiry textarea:not([readonly])")].filter(e => !e.name).map(e => e.id)')
    check(unnamed == [], f'every control of the form has a name (the copy box is read-only) ({unnamed})')
    check(shown(pg, 'stay') == [] and shown(pg, 'house') == [] and pg.is_hidden('[data-stay-list]') and said(pg) == [] and status(pg) == '',
          'fresh: the stays wait for a destination or a type; no line, no status')
    check(not any(pg.is_visible(x) for x in ('#f-ages', '#f-dates', '#f-phone', '#i-ski-coaching')) and pg.locator('#enquiry .req').count() == 2,
          'fresh: the ages, the dates in words, the phone and the activities wait; name and e-mail marked')
    check(pg.inner_text('.more summary').split() == ['Ski', 'coaching', 'and', 'activities', 'optional'], f'fresh: the activities in one line, "optional" ({pg.inner_text(".more summary")!r})')
    asks = pg.evaluate("""() => [...document.querySelectorAll('#enquiry .field :is(input, textarea)')].filter(e => e.offsetParent && !e.closest('#mail-fallback')).map(e => e.name)""")
    check(asks == ['date_from', 'date_to', 'adults', 'children', 'rooms', 'name', 'email', 'message'], f'fresh: eight fields to type in, no more ({asks})')
    check(ticked(pg, 'reply') == ['email'] and pg.get_attribute('#f-phone', 'aria-required') == 'false', 'fresh: the reply by e-mail, the phone optional')
    labels = pg.eval_on_selector_all('#enquiry input[name="stay"]', 'els => els.map(e => e.dataset.name)')
    for want in ('Kempinski Palace Engelberg', 'Chalets in Megève', 'Alpin Resort Sacher Seefeld', 'Hotel Vier Jahreszeiten Kempinski München',
                 'rocksresort, Laax', 'Rote Wand Gourmet Hotel, Lech am Arlberg', 'Interalpen-Hotel Tyrol, Seefeld in Tirol', 'Atenas Building, Las Leñas',
                 'pepper-collection, Lech am Arlberg', 'Hotel & Chalet Aurelio, Lech am Arlberg'):
        check(want in labels, f'label: "{want}"')
    check(not any(x.count('Engelberg') > 1 or x.count('Seefeld') > 1 or x.count('München') > 1 or x.count('Megève') > 1 for x in labels), 'no label repeats its place')

    # 2. destinations -> stays
    tick(pg, 'lech')
    check(sorted(shown(pg, 'stay')) == LECH, f'Lech: its {len(LECH)} stays ({shown(pg, "stay")})')
    check(said(pg) == [f'{len(LECH)} stays fit your choices.'] and status(pg) == '', f'the line above them counts them ({said(pg)})')
    tick(pg, 'seefeld')
    check(sorted(shown(pg, 'stay')) == sorted(LECH + SEEFELD), 'Lech and Seefeld: the stays of both')
    pg.uncheck('#d-lech')
    check(sorted(shown(pg, 'stay')) == SEEFELD, 'Lech let go: Seefeld\'s stays only')
    pg.uncheck('#d-seefeld')
    check(sorted(shown(pg, 'stay')) == stays_in('austria') and said(pg) == [f'{len(stays_in("austria"))} stays fit your choices.'],
          f'no place chosen, Austria still ticked: the stays of the whole country ({said(pg)})')
    pg.click(tile('austria'))
    check(shown(pg, 'stay') == [] and pg.is_hidden('[data-stay-list]') and said(pg) == [], 'Austria let go: nothing chosen, the list closes again')
    tick(pg, 'laax')
    check(shown(pg, 'stay') == ['rocksresort-laax'] and said(pg) == ['1 stay fits your choices.'], f'Laax: one stay ({said(pg)})')

    # 2b. the country first: one touch on it is a choice already; a place ticked narrows it, and several countries go together
    def where(p=pg):
        return p.text_content('[data-trip-where]')

    def places(p=pg):  # the places whose photos show
        return [x for x in shown(p, 'destination') if x not in IN]

    pg.goto(BASE + '/enquire/')
    pg.click(tile('france'))
    check(where() == 'France' and query(pg) == {'destination': ['france']} and places() == IN['france'] and ticked(pg, 'destination') == ['france'],
          f'France ticked: its places show, and as long as none is chosen France counts as a whole ({where()}, {pg.url})')
    check('Destination: France' in whatsapp_text(pg).split('\n'), 'the message says so')
    NAMED = '() => [...document.querySelectorAll("#g-destination .country:not([hidden]) > legend")].map(e => e.offsetWidth > 1)'
    check(pg.evaluate(NAMED) == [False], 'one country: its photos need no name of their own, the tile above says it')
    pg.click(tile('switzerland'))
    check(where() == 'France, Switzerland' and places() == IN['france'] + IN['switzerland'] and pg.evaluate(NAMED) == [True, True],
          f'Switzerland ticked too: both count, the photos of each under its name ({where()})')
    pg.check('#d-zermatt')
    check(where() == 'France, Zermatt' and held(pg, 'switzerland') == '1 chosen' and held(pg, 'france') == '2 places', f'Zermatt chosen: the place instead of its country, whose tile counts it ({where()})')
    pg.click(tile('france'))
    pg.click(tile('italy'))
    check(where() == 'Zermatt, Italy' and query(pg) == {'destination': ['zermatt,italy']} and places() == IN['switzerland'] + IN['italy'], f'France let go, Italy ticked ({where()})')
    pg.check('#d-cortina')
    check(where() == "Zermatt, Cortina d'Ampezzo" and held(pg, 'italy') == '1 chosen', f'a place of Italy instead of the whole country ({where()})')
    pg.uncheck('#d-cortina')
    check(where() == 'Zermatt, Italy' and held(pg, 'italy') == f"{len(IN['italy'])} places", f'let go again: the whole country, as before ({where()})')
    pg.reload()
    check(where() == 'Zermatt, Italy' and places() == IN['switzerland'] + IN['italy'] and held(pg, 'switzerland') == '1 chosen', f'a reload keeps both, their photos in view ({where()})')
    pg.click(tile('switzerland'))
    check(where() == 'Italy' and ticked(pg, 'destination') == ['italy'] and held(pg, 'switzerland') == '5 places', f'a country let go takes its place with it ({ticked(pg, "destination")})')
    pg.click(tile('italy'))
    check(where() == 'Not chosen yet' and query(pg) == {} and places() == [], f'everything let go: nothing chosen ({where()}, {pg.url})')
    pg.check('#f-advise')
    check(where() == 'Not sure yet' and query(pg) == {'advise': ['1']}, f'"Not sure yet" is a choice of its own ({where()}, {pg.url})')
    pg.click(tile('germany'))
    check(where() == 'Germany' and query(pg) == {'destination': ['germany']} and pg.is_hidden('#f-advise') and not pg.is_checked('#f-advise'),
          f'a country chosen is the answer: "Not sure yet" goes ({where()})')
    pg.click('label[for="s-kempinski-berchtesgaden"]')
    check(where() == 'Germany' and ticked(pg, 'stay') == ['kempinski-berchtesgaden'], 'a stay of the country leaves the country as it is')
    pg.click(tile('germany'))
    check(pg.is_visible('#f-advise') and where() == 'Not chosen yet' and shown(pg, 'stay') == ['kempinski-berchtesgaden'], 'Germany let go: "Not sure yet" is back; of the stays only the one chosen')
    pg.goto(BASE + '/enquire/?destination=lech&advise=1')
    check(where() == 'Lech am Arlberg, Not sure yet', f'a link may bring both ({where()})')
    pg.focus('#f-advise')
    pg.keyboard.press('Space')
    check(where() == 'Lech am Arlberg' and focus(pg) == 'f-advise' and pg.is_visible('#f-advise'), 'unticked from the keyboard, it stays while the focus is on it')
    pg.keyboard.press('Space')
    check(where() == 'Not sure yet' and ticked(pg, 'destination') == [] and places() == [], f'ticked by hand, it lets the countries go ({where()})')
    pg.goto(BASE + '/enquire/?destination=italy')
    check(ticked(pg, 'destination') == ['italy'] and places() == IN['italy'] and sorted(shown(pg, 'stay')) == stays_in('italy'),
          f'a link with a country: ticked, its photos and its stays in view ({shown(pg, "stay")})')
    # every country has a stay of ours now, so the page is served without Italy's
    goto_without_stays(pg, '/enquire/?destination=italy', 'italy')
    check(ticked(pg, 'destination') == ['italy'] and places() == IN['italy'] and shown(pg, 'stay') == [] and said(pg) == ["Italy: we'll propose stays that fit."],
          f'a country without a stay of ours: the line says so ({said(pg)})')
    pg.goto(BASE + '/enquire/?destination=austria,lech,megeve')
    check(where() == 'Lech am Arlberg, Megève' and query(pg) == {'destination': ['lech,megeve']}, f'a link with a country and a place of it: the place narrows it ({where()})')
    pg.goto(BASE + '/enquire/')
    pg.focus('#d-austria')
    pg.keyboard.press('Enter')
    check(where() == 'Austria' and status(pg) == '' and focus(pg) == 'd-austria', 'Enter on a tile ticks it, as Space does, and does not send the form')
    pg.keyboard.press('Space')
    check(where() == 'Not chosen yet', 'and Space unticks it')

    # 3. destinations without a listed stay
    pg.goto(BASE + '/enquire/')
    tick(pg, 'zermatt')
    check(said(pg) == ["Zermatt: we'll propose stays that fit."] and pg.is_hidden('[data-stay-list]'), f'Zermatt: the line, no stays ({said(pg)})')
    tick(pg, 'garmisch-partenkirchen')
    bare = [pg.get_attribute(f'#d-{x}', 'data-name') for x in ticked(pg, 'destination') if x not in IN]
    check(said(pg) == [f"{bare[0]} and {bare[1]}: we'll propose stays that fit."], f'two of them: one line naming both ({bare})')
    tick(pg, 'lech')
    check(sorted(shown(pg, 'stay')) == LECH and said(pg) == [f'{len(LECH)} stays fit your choices.', f"{bare[0]} and {bare[1]}: we'll propose stays that fit."],
          f'with Lech: its stays, and the line stays ({said(pg)})')

    # 4. types
    pg.goto(BASE + '/enquire/?destination=laax,megeve&type=hotel')
    check(ticked(pg, 'type') == ['hotel'] and said(pg) == ["Nothing we list fits these choices yet: we'll propose stays that fit."] and shown(pg, 'stay') == [],
          f'Laax and Megève with hotel: nothing fits, and the line says so ({said(pg)})')
    pg.uncheck('#t-hotel')
    check(sorted(shown(pg, 'stay')) == sorted(p['slug'] for p in PARTNERS if p['place'] in ('laax', 'megeve')) and said(pg) == ['2 stays fit your choices.'], 'hotel let go: the stays of Laax and Megève')
    pg.check('#t-chalet')
    check(shown(pg, 'stay') == ['chalets-megeve'], 'chalet: the chalets of Megève only')
    pg.goto(BASE + '/enquire/')
    pg.check('#t-chalet')
    check(sorted(shown(pg, 'stay')) == sorted(p['slug'] for p in PARTNERS if 'chalet' in build.stay_types(p)), 'a type alone: every stay that has it')

    # 5. the stays as small cards: what each says, and that it opens over the form
    pg.goto(BASE + '/enquire/?destination=austria')
    cards = pg.evaluate("""() => [...document.querySelectorAll("[data-stay-list] > [data-stay-card]")].filter(e => !e.hidden).map(e => ({
        slug: e.querySelector("input").value, name: e.querySelector(".stay-pick-name").textContent, meta: e.querySelector(".stay-pick-meta").textContent,
        photo: !!e.querySelector("figure img"), credit: (e.querySelector("figcaption") || {}).textContent || "", opens: e.querySelector(".stay-open").firstChild.textContent,
        box: e.querySelector(".pick label").innerText.trim()}))""")
    want = [{'slug': p['slug'], 'name': build.tro(p['name']), 'meta': f'{p["kind"]} · {build.PLACE[p["place"]]["name"]}', 'photo': bool(p.get('photos')),
             'credit': build.credit_text(p['photos'][0].get('credit', p['credit'])) if p.get('photos') else '',
             'opens': f'See {len(p["residences"])} options' if p.get('residences') else 'See photos' if p.get('photos') else 'See details'}
            for p in PARTNERS if COUNTRY[p['place']] == 'austria']
    check([{k: v for k, v in c.items() if k != 'box'} for c in cards] == want, f'each stay with its photo and credit, its name, kind and place, and what a touch opens ({cards})')
    check(all(c['box'].startswith('Add') and not c['box'].startswith('Added') for c in cards), f'under it one box, "Add" ({[c["box"] for c in cards]})')
    pg.click('label[for="s-rote-wand"]')
    check(ticked(pg, 'stay') == ['rote-wand'] and pg.is_visible('label[for="s-rote-wand"] .pick-added') and pg.is_hidden('label[for="s-rote-wand"] .pick-add'), 'taken, it says "Added"')
    loaded = pg.evaluate("""async () => { const imgs = [...document.querySelectorAll("[data-stay-list] img")].filter(i => i.offsetParent);
        imgs.forEach(i => { i.loading = "eager"; }); await Promise.all(imgs.map(i => i.decode().catch(() => null))); return imgs.map(i => i.naturalWidth > 0 && i.alt === ""); }""")
    check(loaded and all(loaded), f'the photos load, as decoration: the name stands beside them ({loaded})')

    # 5a. a hotel opens its photos over the form: the cover at once, the others from its page
    count = '.lightbox-count'
    photos = len(build.PARTNER['rote-wand']['photos'])
    pg.goto(BASE + '/enquire/?destination=lech')
    top = pg.locator(card('rote-wand') + ' .stay-pick-top')
    size = top.bounding_box()
    dead = []
    for x in (4, size['width'] / 2, size['width'] - 4):
        for y in (4, size['height'] / 3, size['height'] * 2 / 3, size['height'] - 4):  # the photo to its corners, the name and the line under it
            top.click(position={'x': x, 'y': y}, force=True)
            if pg.is_hidden('.lightbox'):
                dead.append((round(x), round(y)))
            else:
                pg.keyboard.press('Escape')
    check(not dead and ticked(pg, 'stay') == [], f'every point of the photo and of the name opens the stay, and takes nothing ({dead})')
    pg.click(opener('rote-wand'))
    check(pg.is_visible('.lightbox') and pg.inner_text('.lightbox-title') == 'Rote Wand Gourmet Hotel' and pg.inner_text('.lightbox-facts') == 'Hotel · Lech am Arlberg'
          and 'Rote Wand' in pg.inner_text('.lightbox figcaption') and pg.inner_text(count) == f'01 / {photos:02}', f'its photos open large, with its name and the credit ({pg.inner_text(count)})')
    check(until(pg, lambda: pg.get_attribute('.lightbox-next', 'aria-disabled') == 'false'), 'the other photos arrive')
    listed = pg.locator('.lightbox-has li')
    check(pg.is_visible('.lightbox-has') and listed.all_inner_texts() == ['Gondola to Lech Zürs', 'Heated indoor and outdoor pool', '1,500 m² spa', 'Known for its cooking', 'Ski rental in the hotel', 'Family suites'],
          f'under them, what the hotel has ({listed.all_inner_texts()})')
    first = pg.get_attribute('.lightbox-figure img', 'src')
    pg.click('.lightbox-next')
    check(pg.inner_text(count) == f'02 / {photos:02}' and pg.get_attribute('.lightbox-figure img', 'src') != first and '/stays/rote-wand/' in pg.get_attribute('.lightbox-figure img', 'src')
          and pg.get_attribute('.lightbox-figure img', 'alt') and 'Rote Wand' in pg.inner_text('.lightbox figcaption'), f'the next one, with its description and its credit ({pg.inner_text(count)})')
    check(pg.is_hidden('a.lightbox-enquire') and pg.inner_text('.lightbox-take') == 'Add to my enquiry', 'under it "Add to my enquiry"')
    more = pg.locator('.lightbox-details')
    check(more.get_attribute('href').endswith('/stay/rote-wand/') and more.get_attribute('target') == '_blank' and more.text_content() == 'See details: Rote Wand Gourmet Hotel (opens in a new tab)',
          f'and its page, in a tab of its own ({more.text_content()})')
    pg.click('.lightbox-take')
    check(ticked(pg, 'stay') == ['rote-wand'] and pg.inner_text('.lightbox-take') == '✓ In my enquiry', 'taken from there: the box of the form is ticked')
    pg.keyboard.press('Escape')
    check(pg.is_hidden('.lightbox') and pg.evaluate('document.activeElement.className') == 'stay-open' and query(pg) == {'destination': ['lech'], 'stay': ['rote-wand']},
          f'closed: the focus back on the stay, every choice as it was ({pg.url})')
    pg.click(opener('rote-wand'))
    pg.click('.lightbox-take')
    pg.click('.lightbox-close')
    check(ticked(pg, 'stay') == [] and pg.is_hidden('.lightbox'), 'and let go again there')
    pg.route('**/stay/aurelio-lech/', lambda r: r.abort())
    pg.click(opener('aurelio-lech'))
    check(until(pg, lambda: pg.inner_text(count) == '' and pg.is_visible('.lightbox-figure img')) and pg.get_attribute('.lightbox-next', 'aria-disabled') == 'true',
          'its page cannot be read: the cover stays, and nothing promises more')  # the cover may arrive after the page has failed
    pg.keyboard.press('Escape')
    pg.unroute('**/stay/aurelio-lech/')
    # a stay without a photo: every stay has photos now, so the page is served with the card the build writes for one without
    shown_card, bare_card = build.stay_pick(build.PARTNER['rote-wand']), build.stay_pick(dict(build.PARTNER['rote-wand'], photos=[]))
    with open(os.path.join(ROOT, '_site', 'enquire', 'index.html'), encoding='utf-8') as f:
        form_page = f.read()
    check(form_page.count(shown_card) == 1, 'the card of the Rote Wand stands once on the page, as the build writes it')
    pg.route('**/enquire/?destination=lech', lambda r: r.fulfill(body=form_page.replace(shown_card, bare_card), content_type='text/html; charset=utf-8'))
    pg.goto(BASE + '/enquire/?destination=lech')
    pg.unroute('**/enquire/?destination=lech')
    check(pg.locator(card('rote-wand') + ' img').count() == 0 and pg.inner_text(opener('rote-wand') + ' .stay-open-label') == 'See details', 'a stay without a photo: "See details"')
    with ctx.expect_page() as new_tab:
        pg.click(opener('rote-wand'))
    check(until(pg, lambda: urlparse(new_tab.value.url).path == '/stay/rote-wand/', 10) and pg.locator('dialog[open]').count() == 0,  # a new tab is an empty page at first
          f'and it opens its page, in a tab of its own ({new_tab.value.url})')
    new_tab.value.close()

    # 5b. a collection opens the sheet of its houses
    pg.goto(BASE + '/enquire/?destination=megeve')
    sheet = '#houses-chalets-megeve'
    check(offered(pg, 'chalets-megeve') == f'See {MEGEVE_HOUSES} options' and shown(pg, 'house') == [], f'Chalets in Megève: "See {MEGEVE_HOUSES} options", closed')
    pg.click(opener('chalets-megeve'))
    check(pg.is_visible(sheet) and len(shown(pg, 'house')) == MEGEVE_HOUSES and pg.inner_text(sheet + ' h3') == 'Chalets in Megève', f'opened: its {MEGEVE_HOUSES} houses')
    lines = pg.evaluate("""() => [...document.querySelectorAll("#houses-chalets-megeve [data-stay-card]")].map(e => [e.querySelector(".stay-pick-name").textContent,
        !!e.querySelector("figure img"), /guests|bedrooms/.test(e.querySelector(".stay-pick-meta").textContent), e.querySelector("figcaption").textContent])""")
    check([x[0] for x in lines] == [r['name'] for r in build.PARTNER['chalets-megeve']['residences']] and all(x[1] and x[2] and x[3] for x in lines),
          'each house with its photo, its credit, and how many it takes')
    check(pg.inner_text(sheet + ' [data-stay-card]:has(#h-chalet-141) .stay-pick-meta') == '12–16 guests · 7 bedrooms', 'Chalet 141: guests and bedrooms')
    pg.click('label[for="h-chalet-141"]')
    check(ticked(pg, 'house') == ['Chalet 141'] and ticked(pg, 'stay') == ['chalets-megeve'] and pg.inner_text(sheet + ' [data-sheet-count]') == '1 chosen', 'a house taken brings its collection; the sheet counts it')
    pg.click(sheet + ' [data-stay-card]:has(#h-chalet-141) .stay-open')
    check(until(pg, lambda: pg.get_attribute('.lightbox-next', 'aria-disabled') == 'false') and pg.inner_text(count) == f'01 / {len(build.PARTNER["chalets-megeve"]["residences"][0]["photos"]):02}'
          and pg.inner_text('.lightbox-title') == 'Chalet 141' and pg.inner_text('.lightbox-facts') == '12–16 guests · 7 bedrooms' and listed.all_inner_texts() == has['Chalet 141'][0],
          f'the photos of the house, over the sheet, with its size and what it has ({pg.inner_text(".lightbox-facts")}, {listed.all_inner_texts()})')
    pg.click('.lightbox-next')
    own = {ph['name'] for ph in build.PARTNER['chalets-megeve']['residences'][0]['photos']}
    check(any(f'/{n}-' in pg.get_attribute('.lightbox-figure img', 'src') for n in own), 'its own photos, not those of another house')
    pg.keyboard.press('Escape')
    check(pg.is_hidden('.lightbox') and pg.is_visible(sheet), 'Escape closes the photos; the sheet stays')
    pg.click(sheet + ' .button[data-sheet-close]')
    check(pg.is_hidden(sheet) and pg.evaluate('document.activeElement.dataset.opens') == 'houses-chalets-megeve' and pg.inner_text(card('chalets-megeve') + ' [data-houses]') == 'Chalet 141',
          '"Done": back on the card, which names the house')
    pg.click(opener('chalets-megeve'))
    pg.focus('#h-chalet-alexandra')
    pg.keyboard.press('Enter')
    check(ticked(pg, 'house') == ['Chalet 141', 'Chalet Alexandra'] and pg.is_visible(sheet) and status(pg) == '', 'Enter on a box in the sheet takes the house; it does not send the form')
    pg.keyboard.press('Escape')
    check(pg.is_hidden(sheet), 'Escape closes the sheet')
    pg.click(opener('chalets-megeve'))
    pg.mouse.click(5, 5)
    check(pg.is_hidden(sheet), 'and so does a click beside it')
    with ctx.expect_page() as new_tab:
        pg.click(opener('chalets-megeve'), modifiers=['ControlOrMeta'])
    check(until(pg, lambda: urlparse(new_tab.value.url).path == '/stay/chalets-megeve/', 10) and pg.is_hidden(sheet),
          f'a click that asks for a new tab gets the page of the collection ({new_tab.value.url})')
    new_tab.value.close()
    pg.check('#t-apartment')
    check(offered(pg, 'chalets-megeve') == 'See 4 options' and sorted(houses(pg, 'chalets-megeve')) == ['Chalet 141', 'Chalet Alexandra', 'Lodge Elan', 'Lodge Manou'],
          f'apartment: the two lodges, and the houses taken before ({houses(pg, "chalets-megeve")})')
    pg.click('label[for="s-chalets-megeve"]')
    check(ticked(pg, 'stay') == ticked(pg, 'house') == [] and pg.is_hidden(card('chalets-megeve') + ' [data-houses]'), 'the collection let go takes its houses with it')
    pg.goto(BASE + '/enquire/?destination=megeve&type=apartment')
    check(offered(pg, 'chalets-megeve') == 'See 2 options' and houses(pg, 'chalets-megeve') == ['Lodge Elan', 'Lodge Manou'], f'apartment: the two lodges ({houses(pg, "chalets-megeve")})')
    pg.click('label[for="s-chalets-megeve"]')
    pg.uncheck('#t-apartment')
    pg.check('#t-hotel')
    check(ticked(pg, 'stay') == ['chalets-megeve'] and len(houses(pg, 'chalets-megeve')) == MEGEVE_HOUSES, 'hotel: no house is one; the collection stays, with all its houses to see')

    # 5c. what is chosen stays; every point of a tile and of a photo ticks it; a house in the link
    pg.goto(BASE + '/enquire/?destination=austria')
    pg.click('label[for="s-rote-wand"]')
    pg.check('#t-chalet')
    check('rote-wand' in shown(pg, 'stay') and 'interalpen-tyrol' not in shown(pg, 'stay'), 'a chosen stay that does not fit the type stays in the list')
    pg.focus('#s-rote-wand')
    pg.keyboard.press('Space')
    check('rote-wand' in shown(pg, 'stay') and focus(pg) == 's-rote-wand' and ticked(pg, 'stay') == [], 'unticked, it stays where it was, with the focus')
    pg.check('#t-apartment')
    check('rote-wand' not in shown(pg, 'stay'), 'the next change of type lets it go')
    pg.goto(BASE + '/enquire/')
    tick(pg, 'laax')
    pg.click('label[for="s-rocksresort-laax"]')
    pg.click(tile('switzerland'))
    check(shown(pg, 'stay') == ['rocksresort-laax'] and said(pg) == [], 'the country let go: the stay chosen stays, alone')
    pg.focus('#s-rocksresort-laax')
    pg.keyboard.press('Space')
    check(ticked(pg, 'stay') == [] and focus(pg) == 's-rocksresort-laax' and 'rocksresort-laax' in shown(pg, 'stay'),
          f'the last stay unticked from the keyboard: the list stays, and the focus with it ({focus(pg)})')
    pg.goto(BASE + '/enquire/')
    for box, what in (('#d-switzerland', 'a tile'), ('#d-laax', 'a photo')):
        if box == '#d-laax':
            open_country(pg, 'switzerland')
        chip = pg.locator(f'{box} >> xpath=..')
        h = chip.bounding_box()['height']
        states = []
        for x, y in ((3, 3), (3, h - 3), (30, 3), (30, h - 3)):  # the corners and the edges
            chip.click(position={'x': x, 'y': y})
            states.append(pg.is_checked(box))
        check(states == [True, False, True, False], f'every point inside {what} ticks it ({states})')
    pg.goto(BASE + '/enquire/?house=Skyfall')
    check(ticked(pg, 'stay') == ['pepper-collection'] and ticked(pg, 'house') == ['Skyfall'] and pg.inner_text(card('pepper-collection') + ' [data-houses]') == 'Skyfall',
          'a house in the link brings its collection, whose card names it')
    pg.click(opener('pepper-collection'))
    pg.click('label[for="h-skyfall"]')
    pg.click('label[for="h-the-barn"]')
    check(ticked(pg, 'stay') == ['pepper-collection'] and ticked(pg, 'house') == ['The Barn'], 'another house of it: the collection stays chosen')

    # 6. the links of the site
    pg.goto(BASE + '/stay/chalets-megeve/')
    link = pg.get_attribute('#chalet-cham-louka .card-enquire', 'href')
    pg.goto(BASE + link)
    check(places_in(pg) == ['megeve'] and ticked(pg, 'stay') == ['chalets-megeve'] and ticked(pg, 'type') == ['chalet']
          and ticked(pg, 'house') == ["Chalet Cham Lou'Ka"], f'the link of Chalet Cham Lou\'Ka ticks the four choices ({link})')
    check(len(houses(pg, 'chalets-megeve')) == 20 and offered(pg, 'chalets-megeve') == 'See 20 options', 'its card offers the 20 chalets of the collection (type chalet)')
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
    check(sorted(places_in(pg)) == ['megeve', 'zermatt'] and ticked(pg, 'type') == ['chalet'] and ticked(pg, 'interest') == ['ski-coaching']
          and pg.input_value('#f-adults') == '2' and pg.input_value('#f-from') == f'{YEAR}-02-06', 'the documented example fills the form')
    pg.goto(BASE + '/enquire/?destination=zermatt&destination=megeve&interest=ski-coaching,summer')
    check(sorted(places_in(pg)) == ['megeve', 'zermatt'] and sorted(ticked(pg, 'interest')) == ['ski-coaching', 'summer'], 'repeated keys and commas both work')
    pg.goto(BASE + '/enquire/?destination=nowhere&type=castle&stay=x&house=x&adults=many&date_from=tomorrow&reply=pigeon')
    check(all(ticked(pg, k) == [] for k in ('destination', 'type', 'stay', 'house')) and pg.input_value('#f-adults') == '' and pg.input_value('#f-from') == ''
          and ticked(pg, 'reply') == ['email'], 'unknown values are ignored')
    check(query(pg) == {}, f'and they leave the address ({pg.url})')
    pg.goto(BASE + '/enquire/?destination=lech#name=Ana%20Silva&email=ana%40example.org&phone=%2B55%2011%2099999-0000&message=Hola')
    check(pg.input_value('#f-name') == 'Ana Silva' and pg.input_value('#f-email') == 'ana@example.org' and pg.input_value('#f-phone') == '+55 11 99999-0000'
          and pg.input_value('#f-message') == 'Hola' and pg.is_visible('#f-phone'), 'the contact after # fills the form, and the phone shows')
    check('#' not in pg.url and 'Ana' not in pg.url and places_in(pg) == ['lech'], f'and leaves the address at once ({pg.url})')
    pg.goto(BASE + '/enquire/?children=2&ages=4')
    check(pg.input_value('#f-ages') == '', 'children\'s ages in the query are ignored (that part reaches the server)')
    pg.goto(BASE + '/enquire/?children=2#ages=6%2C%209')
    check(pg.input_value('#f-ages') == '6, 9' and pg.is_visible('#f-ages') and '#' not in pg.url, 'after # they fill the field and leave the address')
    pg.goto(BASE + '/enquire/?interest=summer&dates=Easter')
    check(pg.is_visible('#i-summer') and pg.inner_text('.more-held') == '1 chosen' and pg.input_value('#f-dates') == 'Easter' and pg.is_visible('#f-dates'),
          'an activity and dates in words from the link are seen, though both are folded up otherwise')

    # a first visit, nothing in the cache, whose link brings a place: Chrome 134 to 147 left what is inside a box with
    # container-type undrawn in about one load of ten, and "Where to?" was empty (the note in everflow.css)
    first = browser.new_context(viewport={'width': 390, 'height': 844})
    first.route('**/no-such-file', lambda r: r.abort())  # with a route set, Playwright turns the cache off
    vp = first.new_page()
    empty = 0
    for i in range(40):
        vp.goto('about:blank')
        vp.goto(BASE + '/enquire/?destination=' + ('lech' if i % 2 else 'megeve,zermatt&type=chalet'))
        empty += not vp.eval_on_selector_all('#g-destination .country-tab', 'els => els.length && els.every(e => e.offsetHeight > 0)')
    check(empty == 0, f'a link that brings a place, opened 40 times for the first time: the countries are always there ({empty} times not)')
    first.close()

    # 8. the link out: the address keeps the trip, never the contact or free text; the language menu follows
    pg.goto(BASE + '/enquire/')
    pg.click(tile('austria'))
    pg.click('.more summary')
    for box in ('#d-lech', '#t-hotel', '#s-rote-wand', '#i-ski-coaching', '#f-flexible', '#r-whatsapp'):
        pg.check(box)
    check(pg.inner_text('.more-held') == '1 chosen', 'the line of the activities counts them')
    pg.fill('#f-from', f'{YEAR}-02-06')
    pg.fill('#f-to', f'{YEAR}-02-13')
    for sel, v in (('#f-adults', '2'), ('#f-children', '1'), ('#f-ages', '7'), ('#f-rooms', '2'), ('#f-dates', 'Carnival'), ('#f-name', 'Ana'),
                   ('#f-email', 'ana@example.org'), ('#f-phone', '+55 11'), ('#f-message', 'secret')):
        pg.fill(sel, v)
    q = query(pg)
    check(q == {'destination': ['lech'], 'type': ['hotel'], 'stay': ['rote-wand'], 'interest': ['ski-coaching'], 'date_from': [f'{YEAR}-02-06'],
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
    check(pg.get_attribute('#f-phone', 'aria-required') == 'true' and pg.is_visible('#f-phone'), 'reply on WhatsApp: the phone shows, and is required')
    pg.click(SUBMIT)
    check(status(pg) == 'Please check: Phone.' and focus(pg) == 'f-phone' and pg.inner_text('#f-phone-error').strip() == 'Please enter your phone number: we reply on WhatsApp.',
          f'by e-mail without the number: flagged ({status(pg)})')
    text = whatsapp_text(pg, fill=False)
    check('Reply by: WhatsApp' in text, 'sent on WhatsApp, the number comes with it: the message goes')
    pg.check('#r-email')
    check(pg.get_attribute('#f-phone', 'aria-required') == 'false' and pg.get_attribute('#f-phone', 'aria-invalid') == 'false' and pg.is_hidden('#f-phone'), 'reply by e-mail: the phone goes, and its flag with it')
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
          and 'Rooms: 3' in body and f'Arrival: February 6, {YEAR}' in body, f'{len(many)} houses: the long line is cut, dates and group stay ({len(mailtos[-1])} characters)')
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
    coaching = pg.text_content('label[for="i-ski-coaching"]').strip()
    text = whatsapp_text(pg, fill=False)
    want = ['Name: Ana Silva', 'E-mail: ana@example.org', 'Phone: +55 11 99999-0000', 'Reply by: WhatsApp', 'Destination: Megève', 'Type of stay: Chalet',
            'Where to stay: Chalet 141 (Chalets in Megève)', f'Activities: {coaching}', f'Arrival: February 6, {YEAR}', f'Departure: February 13, {YEAR}',
            'Dates: My dates are flexible · Carnival week', 'Adults: 2', 'Children: 2', "Children's ages: 6, 9", 'Rooms: 3', '', 'Hello', '', 'Page: /enquire/ (en)']
    check(text.split('\n') == want, f'the whole message, in order ({text!r})')
    pg.goto(BASE + '/enquire/')
    pg.evaluate('document.getElementById("h-chalet-141").checked = true')
    check('Where to stay: Chalet 141 (Chalets in Megève)' in whatsapp_text(pg), 'a house ticked by a script, without a click, still counts')
    pg.goto(BASE + '/enquire/?advise=1&destination=lech&stay=rote-wand')
    text = whatsapp_text(pg)
    check('Destination: Lech am Arlberg · Not sure yet' in text and 'Where to stay: Rote Wand Gourmet Hotel, Lech am Arlberg' in text and 'Type of stay' not in text,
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
    for lang, stay_line, dest_line, page_word, nothing_here, fix, one_fits, atenas, words in (
            ('es', 'Dónde hospedarse: Chalet 141 (Chalets en Megève)', 'Destino: Megève', 'Página',
             'Por ahora ninguno de nuestros alojamientos coincide con esta selección: te propondremos alojamientos adecuados.', 'Revisa: Nombre y Correo electrónico.',
             '1 alojamiento coincide con tu selección.', 'Edificio Atenas, Las Leñas', ['Agregar', 'Ver 22 opciones', 'Ver fotos', 'Piscina cubierta', 'Agregar a mi consulta', 'Ver detalles', 'Cerrar']),
            ('pt', 'Onde se hospedar: Chalet 141 (Chalés em Megève)', 'Destino: Megève', 'Página',
             'Por enquanto, nenhuma das acomodações que listamos corresponde a essas escolhas: vamos sugerir acomodações adequadas.', 'Verifique: Nome e E-mail.',
             '1 acomodação corresponde às suas escolhas.', 'Edifício Atenas, Las Leñas', ['Adicionar', 'Ver 22 opções', 'Ver fotos', 'Piscina coberta', 'Adicionar à minha consulta', 'Ver detalhes', 'Fechar']),
            ('de', 'Unterkünfte: Chalet 141 (Chalets in Megève)', 'Reiseziel: Megève', 'Seite',
             'Bislang passt keine unserer Unterkünfte zu dieser Auswahl: Wir schlagen Ihnen passende Unterkünfte vor.', 'Bitte prüfen Sie: Name und E-Mail.',
             '1 Unterkunft passt zu Ihrer Auswahl.', 'Atenas-Gebäude, Las Leñas', ['Hinzufügen', '22 Optionen ansehen', 'Fotos ansehen', 'Hallenbad', 'Zu meiner Anfrage hinzufügen', 'Details ansehen', 'Schließen'])):
        pg.goto(f'{BASE}/{lang}/enquire/?destination=megeve&stay=chalets-megeve&house=Chalet%20141&type=chalet')
        check(ticked(pg, 'house') == ['Chalet 141'] and len(houses(pg, 'chalets-megeve')) == 20, f'/{lang}/: Chalet 141 among the 20 chalets')
        text = whatsapp_text(pg)
        check(stay_line in text and dest_line in text and f'{page_word}: /{lang}/enquire/ ({lang})' in text, f'/{lang}/: the message in the page\'s language ({text[:160]!r})')
        check(pg.get_attribute('#s-apartments-las-lenas', 'data-name') == atenas, f'/{lang}/: the stay is "{atenas}"')
        pg.goto(f'{BASE}/{lang}/enquire/?destination=megeve')
        found = [pg.inner_text('label[for="s-chalets-megeve"] .pick-add'), offered(pg, 'chalets-megeve')]
        pg.click(opener('chalets-megeve'))
        found.append(pg.inner_text('#houses-chalets-megeve .stay-open-label >> nth=0'))
        pg.click('#houses-chalets-megeve .stay-open >> nth=0')
        found += [pg.inner_text('.lightbox-has li >> nth=1'), pg.inner_text('.lightbox-take'), pg.locator('.lightbox-details').evaluate('e => e.firstChild.textContent'), pg.get_attribute('.lightbox-close', 'aria-label')]
        check(found == words and pg.get_attribute('.lightbox-details', 'href').endswith(f'/{lang}/stay/chalets-megeve/#chalet-141'), f'/{lang}/: the cards, the sheet and the photos speak the language of the page ({found})')
        check(until(pg, lambda: pg.get_attribute('.lightbox-next', 'aria-disabled') == 'false'), f'/{lang}/: and the photos come from its own page')
        pg.goto(f'{BASE}/{lang}/enquire/?destination=laax,megeve&type=hotel')
        check(said(pg) == [nothing_here], f'/{lang}/: nothing fits, in its language ({said(pg)})')
        pg.goto(f'{BASE}/{lang}/enquire/')
        tick(pg, 'laax')
        check(said(pg) == [one_fits], f'/{lang}/: the line that counts the stays ({said(pg)})')
        pg.click(SUBMIT)
        check(status(pg) == fix and focus(pg) == 'f-name', f'/{lang}/: the checks ({status(pg)})')
        if lang != 'de':
            check(not NOT_SAID.search(pg.content().split('<main')[1]), f'/{lang}/enquire/: no reserva, pago or comisión in the markup')
    pg.goto(f'{BASE}/es/enquire/?destination=zermatt,innsbruck')
    check(said(pg) == ['Innsbruck y Zermatt: te propondremos alojamientos adecuados.'], f'the places in the order of the page ({said(pg)})')
    # Austria comes first, and Innsbruck with it; moved after Zermatt, it shows the "e", as Italy does after Zermatt
    pg.goto(f'{BASE}/es/enquire/')
    pg.evaluate("() => document.getElementById('d-zermatt').parentNode.after(document.getElementById('d-innsbruck').parentNode)")
    pg.click(tile('switzerland'))
    pg.check('#d-zermatt')
    pg.check('#d-innsbruck')
    check(said(pg) == ['Zermatt e Innsbruck: te propondremos alojamientos adecuados.'], f'Spanish says "e" before the sound i ({said(pg)})')
    goto_without_stays(pg, '/es/enquire/?destination=zermatt,italy', 'italy')
    check(said(pg) == ['Zermatt e Italia: te propondremos alojamientos adecuados.'] and pg.text_content('[data-trip-where]') == 'Zermatt, Italia', f'a whole country by its name in Spanish ({said(pg)})')
    pg.goto(f'{BASE}/es/enquire/?destination=innsbruck,garmisch-partenkirchen')
    check(said(pg) == ['Innsbruck y Garmisch-Partenkirchen: te propondremos alojamientos adecuados.'], f'and "y" elsewhere ({said(pg)})')
    check(not errors, f'no script errors ({errors[:2]})')

    # 12. without the script: every choice shows, the noscript note leads to e-mail and WhatsApp
    nojs = browser.new_context(java_script_enabled=False, viewport={'width': 1280, 'height': 900})
    p2 = nojs.new_page()
    p2.goto(BASE + '/enquire/')
    check(len(shown(p2, 'stay')) == len(PARTNERS) and len(shown(p2, 'house')) == len(HOUSES), f'no script: all {len(PARTNERS)} stays and {len(HOUSES)} houses show')
    check(all(p2.is_visible(x) for x in ('#f-ages', '#f-dates', '#f-phone')) and p2.is_visible('.more summary') and not p2.is_visible('#enquiry .actions')
          and p2.locator('[data-house-sheet] button:visible').count() == 0, 'no script: every field shows; no send buttons, nor those of the sheets')
    check(p2.is_visible('noscript p') or 'needs JavaScript' in p2.inner_text('#enquiry'), 'no script: the note says how to write instead')
    named = p2.eval_on_selector_all('#g-destination .country > legend', 'els => els.map(e => e.offsetWidth > 1)')
    check(not p2.is_visible('[data-trip]') and p2.locator('#g-destination .place-pick:visible').count() == len(COUNTRY) and named == [True] * len(IN)
          and sorted(shown(p2, 'destination')) == sorted([*COUNTRY, *IN]), f'no script: no trip card (the script fills it); every country shows its places under its name, all {len(COUNTRY)} with their photo')
    tracks = p2.evaluate('getComputedStyle(document.getElementById("enquiry")).gridTemplateColumns')
    check(len(tracks.split()) == 1, f'no script: the form takes the whole width, no empty column for the card ({tracks})')
    nojs.close()

    # 13. forced colours: a chosen pick keeps a stronger border
    forced = browser.new_context(viewport={'width': 1280, 'height': 900}, forced_colors='active')
    pf = forced.new_page()
    pf.goto(BASE + '/enquire/?destination=lech,italy')
    widths = pf.evaluate('["#d-lech", "#d-kitzbuehel", "#d-italy", "#d-austria", "#d-france"].map(s => getComputedStyle(document.querySelector(s).parentNode).borderTopWidth)')
    check([w == '2px' for w in widths] == [True, False, True, True, False], f'forced colours: a chosen photo and a chosen country stand out ({widths})')
    pf.click('label[for="s-rote-wand"]')
    widths = pf.evaluate('["rote-wand", "aurelio-lech"].map(s => getComputedStyle(document.querySelector("#s-" + s).closest("li")).borderTopWidth)')
    check(widths[0] == '2px' and widths[1] != '2px', f'forced colours: so does a chosen stay ({widths})')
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
    check(pg.text_content('.hero-note') == 'Your host: Juan Rodrigo Fernandez, German state-certified ski instructor and former member of the '
          'Argentinian National Ski Team. Hosted in English, Spanish, Portuguese and German.', 'the hero note: the host and the four languages')
    check('By request' not in pg.inner_text('main') and 'Available now' not in pg.inner_text('main'), 'home: no "By request"')
    logo = pg.evaluate('(() => { const i = document.querySelector(".brand img"); return [i.getAttribute("src"), i.naturalWidth > 0, i.getBoundingClientRect().height]; })()')
    check(logo[0] == '/assets/img/brand/wordmark-ink.svg' and logo[1] and 40 < logo[2] < 44, f'the header wordmark is the SVG and renders ({logo})')
    FLOGO = '(() => { const i = document.querySelector(".footer-brand img"); return [i.getAttribute("src"), i.naturalWidth > 0]; })()'
    pg.locator('.footer-brand img').scroll_into_view_if_needed()  # it loads when it comes near the screen
    until(pg, lambda: pg.evaluate(FLOGO)[1])
    flogo = pg.evaluate(FLOGO)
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
    lead = pg.inner_text('.page-head .lead')
    check('first proposal within 24 hours' in lead and len(lead) <= 60, f'the enquiry says in one line what it takes and when we answer ({lead})')
    small = browser.new_context(viewport={'width': 360, 'height': 740}, is_mobile=True, has_touch=True)
    ps = small.new_page()
    for lang in ('', '/es', '/pt', '/de'):
        ps.goto(f'{BASE}{lang}/enquire/')
        last = ps.evaluate('Math.round([...document.querySelectorAll("#g-destination .country-tab")].pop().getBoundingClientRect().bottom)')
        whole = ps.evaluate('Math.round(document.querySelector("#enquiry").getBoundingClientRect().height)')
        check(last <= 740 and whole <= 2000, f'{lang or "/en"}, a small phone: every country on the first screen, the whole form in less than three ({last}, {whole})')
    small.close()
    pg.goto(BASE + '/about/')
    check(pg.locator('.member').count() == pg.locator('.member img.portrait').count() == 1, 'about: the host alone, with his photo')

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

    # 17. the look: four numbered steps, the countries and their places in photos, the trip so far beside them (not on a phone)
    pg.goto(BASE + '/enquire/')
    titles = pg.eval_on_selector_all('#enquiry .step-title', 'els => els.filter(e => e.offsetParent !== null).map(e => e.textContent.trim())')
    check(titles == ['Where to?', 'Where to stay', 'When and who', 'Your details'], f'four steps, in order ({titles})')
    marks = pg.eval_on_selector_all('#enquiry .step-title', 'els => els.map(e => e.tagName + "|" + getComputedStyle(e).counterIncrement + "|" + getComputedStyle(e, "::before").content)')
    check(len(marks) == 4 and all(m.startswith('H2|step 1|') and 'counter(step' in m for m in marks), f'each step a heading, numbered by the stylesheet ({marks[:2]})')
    names = pg.eval_on_selector_all('#enquiry fieldset.choice[id]', 'els => els.map(e => e.id + ":" + e.querySelector("legend").textContent.trim())')
    check(names == ['g-destination:Destination', 'g-type:Type of stay', 'g-stay:Where to stay', 'g-when:When', 'g-group:Who is travelling',
                    'g-interest:What would you like to do?', 'g-details:Your details'], f'the names of the groups, which the checks report ({names})')
    groups = pg.evaluate('''() => [...document.querySelectorAll("#g-destination .country-tab")].map(b => {
        const i = b.querySelector("input"), box = document.getElementById(i.dataset.panel), all = q => [...box.querySelectorAll(q)];
        return {name: b.querySelector(".country-name").textContent, held: b.querySelector(".country-held").textContent, flag: !!b.querySelector("svg.flag path"),
                value: i.value, whole: i.dataset.places, follows: b.nextElementSibling === box && box.hidden, legend: box.querySelector("legend").textContent,
                places: all("input").map(x => x.value), photos: all(".place-pick img").length, credits: all(".credit-line").length}; })''')
    want = [{'name': c['name'], 'held': '1 place' if len(IN[c['slug']]) == 1 else f'{len(IN[c["slug"]])} places', 'flag': True, 'value': c['slug'], 'whole': ' '.join(IN[c['slug']]),
             'follows': True, 'legend': c['name'], 'places': IN[c['slug']], 'photos': len(IN[c['slug']]), 'credits': 1} for c in build.COUNTRIES]
    check(groups == want and sum(g['photos'] for g in groups) == len(build.PLACES), 'the country first: a tile for each, with its flag and how many places it has, itself the choice; behind it '
          f'a photo for every place and one credit line, nothing else ({[(g["name"], g["held"], g["photos"]) for g in groups]})')
    check(pg.is_visible('#g-destination #f-advise') and not pg.evaluate('!!document.querySelector("#f-advise").closest(".country")')
          and pg.locator('#g-destination .pick').count() == 1, '"Not sure yet" below them, once')
    loaded = pg.evaluate('''async () => { const imgs = [...document.querySelectorAll("#g-destination .place-pick img")];
        imgs.forEach(i => { i.loading = "eager"; }); await Promise.all(imgs.map(i => i.decode().catch(() => null)));
        return imgs.map(i => i.naturalWidth > 0 && i.alt === ""); }''')
    check(len(loaded) == len(build.PLACES) and all(loaded), f'every place has a photo that loads, as decoration: the name is the label ({loaded})')
    empty = pg.eval_on_selector_all('[data-trip] dd', 'els => els.map(e => e.textContent + (e.classList.contains("is-empty") ? "|empty" : ""))')
    check(pg.is_visible('[data-trip]') and pg.inner_text('#trip-title') == 'Your trip so far' and empty == ['Not chosen yet|empty'] * 5, f'the trip so far: five lines, nothing chosen yet ({empty})')

    def trip(p):
        return p.eval_on_selector_all('[data-trip] dd', 'els => els.map(e => e.textContent)')

    control = ['Lech am Arlberg, Megève', 'Chalet', 'Ski and snowboard coaching, Culinary and wine', 'Flexible dates', '6 adults, 4 children']
    tick(pg, 'lech', 'megeve')
    pg.click('.more summary')
    for sel in ('#t-chalet', '#i-ski-coaching', '#i-culinary-and-wine', '#f-flexible'):
        pg.check(sel)
    pg.fill('#f-adults', '6')
    pg.fill('#f-children', '4')
    check(trip(pg) == control and pg.locator('[data-trip] dd.is-empty').count() == 0, f'the control: the card repeats every choice ({trip(pg)})')
    q = query(pg)
    check(q.get('destination') == ['lech,megeve'] and q.get('interest') == ['ski-coaching,culinary-and-wine'] and q.get('adults') == ['6'] and q.get('children') == ['4'],
          f'the address keeps the choices as before ({q})')
    pg.fill('#f-ages', '4, 6, 9, 12')
    text = whatsapp_text(pg)
    check(all(x in text.split('\n') for x in ('Destination: Lech am Arlberg · Megève', 'Type of stay: Chalet', 'Activities: Ski and snowboard coaching · Culinary and wine',
                                              'Dates: My dates are flexible', 'Adults: 6', 'Children: 4')), f'the message as before ({text!r})')
    pg.goto(BASE + '/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4')
    check(trip(pg) == control, 'the same choices by link: the same card')
    lay = pg.evaluate('''() => { const r = s => document.querySelector(s).getBoundingClientRect(), c = r("[data-trip]");
        return {left: c.left, main: r(".form-main").right, top: c.top, first: r(".form-main").top, aside: r(".enquire-aside").top, form: r("#enquiry").bottom,
                position: getComputedStyle(document.querySelector("[data-trip]")).position}; }''')
    check(lay['position'] == 'sticky' and lay['left'] >= lay['main'] and abs(lay['top'] - lay['first']) < 2, f'1280 px: the card beside the questions, level with their first line ({lay})')
    check(lay['aside'] >= lay['form'], f'1280 px: "Or write to us directly" below the form ({lay})')
    pg.locator('#g-details').scroll_into_view_if_needed()
    seen = pg.evaluate('''() => { const c = document.querySelector("[data-trip]").getBoundingClientRect();
        return [Math.round(c.top - document.querySelector(".site-header").getBoundingClientRect().bottom), Math.round(innerHeight - c.bottom)]; }''')
    check(seen[0] >= 0 and seen[1] >= 0, f'1280 px: at "Your details" the card is still in view, below the header ({seen})')
    pg.evaluate('window.scrollTo({top: document.getElementById("g-interest").getBoundingClientRect().top + scrollY - 120, behavior: "instant"})')
    pg.wait_for_timeout(200)  # the page scrolls smoothly by default: start from where it stands
    box = pg.locator('[data-trip]').bounding_box()
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    before = pg.evaluate('scrollY')
    pg.mouse.wheel(0, 600)
    check(until(pg, lambda: pg.evaluate('scrollY') > before + 300), f'the wheel over the card scrolls the page ({before} -> {pg.evaluate("scrollY")})')
    pg.focus('#d-austria')
    order = []
    for _ in range(len(IN['austria'])):
        pg.keyboard.press('Tab')
        order.append(focus(pg))
    check(order == [f'd-{s}' for s in IN['austria']], f'Tab goes from the tile of a country into its photos ({order})')
    pg.click(tile('austria'))
    pg.click(tile('france'))
    check(trip(pg)[0] == 'Not chosen yet' and pg.locator('[data-trip-where].is-empty').count() == 1, 'both countries let go: "Not chosen yet" again')
    pg.goto(f'{BASE}/enquire/?advise=1&destination=megeve&type=chalet&house=Chalet%20141&date_from={YEAR}-02-06&date_to={YEAR}-02-13&dates=Carnival%20week&adults=1&children=1')
    want = ['Megève, Not sure yet', 'Chalet · Chalet 141', 'Not chosen yet', f'February 6, {YEAR} – February 13, {YEAR} · Carnival week', '1 adult, 1 child']
    check(trip(pg) == want, f'a house, dates and one of each: the card says so ({trip(pg)})')
    pg.goto(f'{BASE}/enquire/?date_to={YEAR}-02-13')
    alone = trip(pg)[3]
    pg.goto(f'{BASE}/enquire/?date_from={YEAR}-02-06')
    check([alone, trip(pg)[3]] == [f'– February 13, {YEAR}', f'February 6, {YEAR} –'], f'one date alone keeps its side of the dash ({alone}, {trip(pg)[3]})')
    pg.goto(BASE + '/enquire/?destination=lech,seefeld&stay=rote-wand,interalpen-tyrol')
    check(sorted(trip(pg)[1].split('; ')) == ['Interalpen-Hotel Tyrol, Seefeld in Tirol', 'Rote Wand Gourmet Hotel, Lech am Arlberg'],
          f'stays without houses: their labels, a semicolon between them, as each has a comma of its own ({trip(pg)[1]})')
    many = '&'.join('house=' + quote(r['name']) for s in ('chalets-megeve', 'chalets-courchevel') for r in build.PARTNER[s]['residences'])
    pg.goto(f'{BASE}/enquire/?destination=megeve,courchevel&type=chalet,apartment&{many}')
    pg.locator('#g-details').scroll_into_view_if_needed()
    tall = pg.evaluate('''() => { const c = document.querySelector("[data-trip]").getBoundingClientRect();
        return [Math.round(c.top - document.querySelector(".site-header").getBoundingClientRect().bottom), Math.round(innerHeight - c.bottom)]; }''')
    check(tall[0] >= 0 and tall[1] >= 0 and 'Chalet 141' in pg.text_content('[data-trip-stay]'), f'every house chosen: the card still fits the window, the whole list for a screen reader ({tall})')
    heavy = (f'/enquire/?destination=lech,courchevel,laax,engelberg,megeve,kitzbuehel,seefeld,munich&advise=1&type=hotel,chalet,apartment&{many}'
             f'&interest=ski-coaching,heli-and-backcountry,private-guiding,culinary-and-wine,wellness-and-spa,summer&date_from={YEAR}-02-06&date_to={YEAR}-02-13&flexible=1'
             '&adults=12&children=4')
    for size in ((1366, 650), (1280, 720), (1440, 900)):
        c = browser.new_context(viewport={'width': size[0], 'height': size[1]})
        p = c.new_page()
        p.goto(BASE + heavy)
        p.fill('#f-dates', 'Carnival week, or the week after if the snow is better then')
        p.locator('#g-details').scroll_into_view_if_needed()
        fit = p.evaluate('''() => { const c = document.querySelector("[data-trip]"), r = c.getBoundingClientRect();
            return [getComputedStyle(c).position, c.scrollHeight - c.clientHeight, Math.round(innerHeight - r.bottom)]; }''')
        check(fit[0] == 'sticky' and fit[1] <= 1 and fit[2] >= 0, f'{size[0]}x{size[1]}, everything chosen: the card follows the form and shows every line whole ({fit})')
        c.close()
    c = browser.new_context(viewport={'width': 1280, 'height': 560})
    p = c.new_page()
    p.goto(BASE + heavy)
    check(p.evaluate('getComputedStyle(document.querySelector("[data-trip]")).position') == 'static', 'a window too low for the card: it stays at the top, beside the questions')
    c.close()
    # the countries, their photos and the stays at every width: rows that fit, names that fit, photos of one height side by side
    ROWS = """els => { const r = {}; els.filter(e => e.offsetParent).forEach(e => { const y = Math.round(e.getBoundingClientRect().top); r[y] = (r[y] || 0) + 1; });
        return Object.keys(r).sort((a, b) => a - b).map(k => r[k]); }"""
    CUT = """() => [...document.querySelectorAll("#g-destination .country-name, #g-destination .country-held, #g-destination .place-pick-name, #g-type label, [data-stay-list] .stay-pick-name, [data-stay-list] .pick-add")].filter(e => {
        const text = document.createRange(); text.selectNodeContents(e);
        return e.offsetParent && text.getBoundingClientRect().right > (e.closest(".pick") || e.parentNode).getBoundingClientRect().right - 4; }).map(e => e.textContent)"""
    HEIGHTS = 'els => [...new Set(els.filter(e => e.offsetParent).map(e => Math.round(e.getBoundingClientRect().height)))]'
    PHONE = {1: [1], 2: [2], 3: [3], 4: [2, 2], 5: [3, 2]}  # photos in a row on a phone
    TWO = {1: [1], 2: [2], 3: [2, 1], 4: [2, 2], 5: [2, 2, 1]}  # on the narrowest
    # (900 px, a tablet: the card beside them leaves the questions little more than half the width)
    for w, tabs, photo_rows, stay_row in ((1440, [6], None, 3), (1280, [6], None, 3), (1024, [3, 3], None, 3), (900, [3, 3], PHONE, 2), (768, [6], None, 3), (412, [3, 3], PHONE, 2),
                                          (390, [3, 3], PHONE, 2), (360, [3, 3], PHONE, 2), (320, [2, 2, 2], TWO, 2)):
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p = c.new_page()
        for lang in ('', '/es', '/pt', '/de'):
            p.goto(f'{BASE}{lang}/enquire/')
            rows = p.eval_on_selector_all('#g-destination .country-tab', ROWS)
            types = p.eval_on_selector_all('#g-type .pick', ROWS)
            check(rows == tabs and (types == [3] or w == 320), f'{w} px{lang}: the countries in even rows, the three types in one ({rows}, {types})')
            for country, there in IN.items():
                p.click(tile(country))
                n = len(there)
                rows = p.eval_on_selector_all('#g-destination .place-pick', ROWS)
                want = photo_rows[n] if photo_rows else [n]
                heights = p.eval_on_selector_all('#g-destination .place-pick img', HEIGHTS)
                stays = p.eval_on_selector_all('[data-stay-list] > .stay-pick', ROWS)
                full = len(stays_in(country))
                cut = p.evaluate(CUT)
                over = p.evaluate('document.documentElement.scrollWidth - innerWidth')
                if rows != want or cut or over > 0 or len(heights) != 1 or stays != [stay_row] * (full // stay_row) + [full % stay_row] * (full % stay_row > 0):
                    check(False, f'{w} px{lang}, {country}: its photos in rows of {want} ({rows}), of one height ({heights}); its {full} stays {stay_row} in a row ({stays}); '
                          f'every name whole ({cut}), nothing wider than the screen ({over})')
                p.click(tile(country))
        c.close()
    print('the countries, the photos and the stays at every width checked')
    # nothing of the photos is loaded until a country is opened, and then only its own
    phone = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pp = phone.new_page()
    photos = []
    pp.on('request', lambda r: photos.append(r.url.rsplit('/', 1)[1]) if '/img/destinations/' in r.url else None)
    pp.goto(BASE + '/enquire/')
    pp.wait_for_load_state('networkidle')
    early = list(photos)
    pp.locator(tile('france')).tap()
    until(pp, lambda: len(photos) >= 2)
    pp.wait_for_load_state('networkidle')
    check(early == [] and sorted(x.rsplit('-', 1)[0] for x in photos) == ['courchevel', 'megeve'], f'phone: no photo is loaded before a country is opened, then those of its places ({early}, {photos})')
    SEEN = """c => { const r = e => e.getBoundingClientRect(); const box = document.getElementById("d-country-" + c), top = r(document.querySelector(".site-header")).bottom;
        return [r(document.querySelector("#g-destination .country-tab")).top - top, r(box).top - top, innerHeight - r([...box.querySelectorAll(".place-pick")].pop()).bottom].map(Math.round); }"""
    for country in ('argentina', 'switzerland'):  # the last tile of the second row, and the country with the most photos
        pp.locator(tile('france' if country == 'argentina' else 'argentina')).tap()  # the one before goes
        pp.locator(tile(country)).tap()
        until(pp, lambda c=country: min(pp.evaluate(SEEN, c)) >= 0)
        pp.wait_for_timeout(300)
        seen = pp.evaluate(SEEN, country)
        check(min(seen) >= 0, f'phone: {country} opens with the countries still in view under the header, and all its photos whole ({seen})')
    pp.locator(tile('austria')).tap()
    until(pp, lambda: pp.evaluate(SEEN, 'switzerland')[2] >= 0)
    pp.wait_for_timeout(300)
    seen = pp.evaluate(SEEN, 'austria')
    check(seen[1] >= 0, f'phone: a second country: its photos come into view, their name under the header ({seen})')
    TILE = 'c => getComputedStyle(document.querySelector(`label[for="d-${c}"]`)).borderTopColor'
    pp.locator(tile('austria')).tap()
    check(pp.evaluate(TILE, 'austria') == pp.evaluate(TILE, 'germany'), 'phone: a tile let go looks like the others again, though the finger was there last')
    phone.close()
    phone = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=3, is_mobile=True, has_touch=True)
    pp = phone.new_page()
    photos = []
    pp.on('request', lambda r: photos.append(r.url.rsplit('/', 1)[1]) if '/img/destinations/' in r.url or '/img/stays/' in r.url else None)
    pp.goto(BASE + '/enquire/?destination=france,austria')
    pp.locator('#g-details').scroll_into_view_if_needed()
    pp.wait_for_load_state('networkidle')
    check(photos and all(x.endswith('-400.webp') for x in photos), f'phone, at the sharpest screen: small files only, so the photos are there at once ({len(photos)}, {[x for x in photos if not x.endswith("-400.webp")]})')
    pp.locator(opener('chalets-megeve')).tap()
    pp.wait_for_timeout(300)
    box = pp.locator('#houses-chalets-megeve').bounding_box()
    check(box['x'] == 0 and box['width'] == 390 and abs(box['y'] + box['height'] - 844) < 2 and box['height'] <= 844 * .93, f'phone: the sheet comes up from the bottom, as wide as the screen ({box})')
    check(pp.eval_on_selector_all('#houses-chalets-megeve .stay-pick', ROWS)[0] == 2, 'phone: its houses two in a row')
    pp.locator('#houses-chalets-megeve .stay-open >> nth=1').tap()
    FIT = """() => { const d = document.querySelector(".lightbox"); return [d.scrollWidth - innerWidth, ...[".lightbox-title", ".lightbox-close", ".lightbox-figure img", ".lightbox-prev", ".lightbox-next", ".lightbox-take", ".lightbox-details"]
        .map(q => { const r = d.querySelector(q).getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight; })]; }"""
    until(pp, lambda: pp.evaluate('document.querySelector(".lightbox-figure img").naturalWidth') > 0)
    fit = pp.evaluate(FIT)
    check(fit == [0] + [True] * 7, f'phone: the photos of a house fit the screen, with everything around them ({fit})')
    clear = pp.evaluate("""() => { const c = document.querySelector(".lightbox-close").getBoundingClientRect(), t = document.createRange();
        t.selectNodeContents(document.querySelector(".lightbox-facts")); return [...t.getClientRects()].every(r => r.right <= c.left || r.top >= c.bottom); }""")
    check(clear, 'phone: its facts keep clear of the close button')
    phone.close()
    for w, h in ((390, 844), (360, 640), (320, 568)):  # the longest list in its longest words
        phone = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pp = phone.new_page()
        pp.goto(BASE + '/pt/enquire/?destination=engelberg')
        pp.locator(opener('kempinski-engelberg')).tap()
        until(pp, lambda p=pp: p.evaluate('document.querySelector(".lightbox-figure img").naturalWidth') > 0)
        fit = pp.evaluate(FIT)
        stack = pp.evaluate('''() => { const r = q => document.querySelector(".lightbox " + q).getBoundingClientRect(), i = document.querySelector(".lightbox img"), p = r("img");
            return {order: p.bottom <= r("figcaption").top && r("figcaption").bottom <= r(".lightbox-has").top && r(".lightbox-has").bottom <= r(".lightbox-details").top,
                    apart: Math.round(r(".lightbox-take").top - r(".lightbox-details").bottom),
                    inside: [...document.querySelectorAll(".lightbox-has li")].every(e => { const b = e.getBoundingClientRect(); return b.left >= 0 && b.right <= innerWidth; }),
                    whole: Math.abs(p.width / p.height - i.naturalWidth / i.naturalHeight) < .02, tall: p.height / innerHeight}; }''')
        check(fit == [0] + [True] * 7 and stack['order'] and stack['inside'] and stack['whole'] and stack['tall'] > .25 and pp.locator('.lightbox-has li').count() == 7,
              f'phone, {w} x {h}: the photo, its credit, all the hotel has and its page, one under the other, nothing cut ({stack}, {fit})')
        check(stack['apart'] >= 20, f'phone, {w} x {h}: "See details" stands well apart from "Add to my enquiry" ({stack["apart"]} px)')
        phone.close()
    for w, h in ((844, 390), (568, 320)):
        phone = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pp = phone.new_page()
        pp.goto(BASE + '/de/enquire/?destination=france')
        pp.locator(opener('chalets-megeve')).tap()
        pp.locator('#houses-chalets-megeve .stay-open >> nth=1').tap()
        until(pp, lambda p=pp: p.evaluate('document.querySelector(".lightbox-figure img").naturalWidth') > 0)
        fit, tall = pp.evaluate(FIT), pp.evaluate('document.querySelector(".lightbox-figure img").getBoundingClientRect().height / innerHeight')
        apart = pp.evaluate('document.querySelector(".lightbox-take").getBoundingClientRect().left - document.querySelector(".lightbox-details").getBoundingClientRect().right')
        check(fit == [0] + [True] * 7 and tall > .5 and apart >= 20 and pp.is_hidden('.lightbox-has'), f'a phone held sideways, {w} x {h}: the photo takes more than half the height, with everything around it but the list ({tall:.2f}, {apart:.0f} px, {fit})')
        phone.close()
    phone = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pp = phone.new_page()
    pp.goto(BASE + '/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4')
    order = pp.evaluate('''() => { const r = s => document.querySelector(s).getBoundingClientRect();
        return {actions: r("#enquiry .actions").bottom, privacy: r(".form-end > .small").top, aside: r(".enquire-aside").top, form: r("#enquiry").bottom,
                two: r("#f-from").top === r("#f-to").top, three: r("#f-adults").top === r("#f-rooms").top}; }''')
    check(pp.is_hidden('[data-trip]') and trip(pp) == control, 'phone: no card "Your trip so far": the choices are a thumb away')
    check(order['privacy'] >= order['actions'] and order['privacy'] - order['actions'] < 40 and order['aside'] >= order['form'], f'phone: the privacy line right under the buttons; "Or write to us directly" below the form ({order})')
    check(order['two'] and order['three'], 'phone: the two dates in one row, the three numbers in another')
    pp.goto(BASE + '/enquire/#g-stay')
    pp.goto(BASE + '/enquire/?stay=rote-wand')
    pp.evaluate('location.hash = "g-stay"')
    until(pp, lambda: pp.evaluate('scrollY') > 0)
    pp.wait_for_timeout(500)
    seen = pp.evaluate('document.querySelectorAll("#enquiry .step-title")[1].getBoundingClientRect().top - document.querySelector(".site-header").getBoundingClientRect().bottom')
    check(0 <= seen < 60, f'phone: the link of the list in the header arrives at the title of the step ({round(seen)})')
    phone.close()

    # 18. widths
    for w in (320, 360, 390, 768, 1024, 1280, 1440):
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p3 = c.new_page()
        for path in ['/', '/es/', '/pt/', '/enquire/', '/es/enquire/', '/pt/enquire/', '/de/enquire/?destination=germany', '/enquire/?destination=megeve&stay=chalets-megeve&type=chalet',
                     '/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4',
                     '/de/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4',
                     '/enquire/?destination=zermatt,laax,megeve&type=hotel&house=Chalet%20141&children=2', '/es/enquire/?destination=austria,switzerland&flexible=1&children=2&reply=whatsapp', '/about/', '/experiences/', '/stay/apartments-las-lenas/']:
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
