"""Browser checks for the enquiry form: the choices (the country first, then its places, or anywhere in it; types with
"on request", stays and their houses, activities), dates, group and reply channel; the link in (several values per key,
the contact after #) and out (the address keeps the trip); every enquiry link of the site; the checks; the message in EN,
ES, PT and DE; time zones; no script; forced colours; the look (six numbered questions, a button per country with its
flag, a photo per place, the trip so far beside the questions or, on a phone, before the send buttons). Also the stay labels, Atenas Building, Interalpen 5,400 m², the FAQ, the hero note,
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
COUNTRY = {p['slug']: p['country'] for p in build.PLACES}
IN = {c['slug']: [p['slug'] for p in build.places_in(c['slug'])] for c in build.COUNTRIES}  # the places of each country


def stays_in(country):
    return sorted(p['slug'] for p in PARTNERS if COUNTRY[p['place']] == country)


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
for holder, key, says in ((build.PLACE['zermatt'], 'image', 'place zermatt: it needs its photo'), (build.COUNTRIES[0], 'anywhere', 'country austria: it needs its "anywhere"'),
                          (build.FLAGS, 'italy', 'country italy: add its flag')):
    saved = holder.pop(key)
    try:
        build.validate()
        check(False, f'validate accepts a place or a country without what the form shows ({says})')
    except build.BuildError as err:
        check(says in str(err), f'validate names what the form would lack: {says}')
    holder[key] = saved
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


def tab(country):  # the button of a country
    return f'[aria-controls="d-country-{country}"]'


def open_country(pg, country):  # its places show, unless they do already
    if pg.is_hidden(f'#d-country-{country}'):
        pg.click(tab(country))


def tick(pg, *places):  # each place among the photos of its country
    for place in places:
        open_country(pg, COUNTRY[place])
        pg.check(f'#d-{place}')


def held(pg, country):  # what the button of a country says it holds, or has chosen
    return pg.inner_text(tab(country) + ' .country-held')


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
    check(sorted(values(pg, 'destination')) == sorted([*COUNTRY, *IN]), f'fresh: a choice for every destination ({len(COUNTRY)}) and for every country ({len(IN)}), valued by slug')
    check(shown(pg, 'destination') == [] and pg.locator('#g-destination [data-country-tab]:visible').count() == len(IN), 'fresh: a button for every country; no country is open, so no place shows yet')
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
    tick(pg, 'lech')
    check(sorted(shown(pg, 'stay')) == LECH, f'Lech: its {len(LECH)} stays ({shown(pg, "stay")})')
    check(status(pg) == f'{len(LECH)} stays fit your choices.', f'the status line counts them ({status(pg)})')
    check(not pg.is_visible('[data-show-all]') and not pg.is_visible('[data-stay-hint]'), 'the hint and the button go')
    check(pg.eval_on_selector_all('[data-stay-list] [data-country]', 'els => els.filter(e => !e.hidden).length') == 1, 'only the country with stays keeps its group')
    tick(pg, 'seefeld')
    check(sorted(shown(pg, 'stay')) == sorted(LECH + SEEFELD), 'Lech and Seefeld: the stays of both')
    pg.uncheck('#d-lech')
    check(sorted(shown(pg, 'stay')) == SEEFELD, 'Lech let go: Seefeld\'s stays only')
    pg.uncheck('#d-seefeld')
    check(sorted(shown(pg, 'stay')) == stays_in('austria') and status(pg) == f'{len(stays_in("austria"))} stays fit your choices.',
          f'no place chosen, Austria still open: the stays of the whole country ({status(pg)})')
    pg.click(tab('austria'))
    check(shown(pg, 'stay') == [] and pg.is_visible('[data-show-all]') and status(pg) == '', 'Austria closed: nothing chosen, the list closes again')
    tick(pg, 'laax')
    check(shown(pg, 'stay') == ['rocksresort-laax'] and status(pg) == '1 stay fits your choices.', f'Laax: one stay ({status(pg)})')

    # 2b. the country first: one touch on it is a choice already; its places, or places of several countries, narrow it
    def where(p=pg):
        return p.text_content('[data-trip-where]')

    pg.goto(BASE + '/enquire/')
    pg.click(tab('france'))
    check(where() == 'France' and query(pg) == {'destination': ['france']} and shown(pg, 'destination') == IN['france'] + ['france']
          and pg.get_attribute(tab('france'), 'aria-expanded') == 'true' and ticked(pg, 'destination') == [],
          f'France opened: its places show, and as long as none is chosen France counts as a whole ({where()}, {pg.url})')
    check('Destination: France' in whatsapp_text(pg).split('\n'), 'the message says so')
    pg.click(tab('switzerland'))
    check(where() == 'Switzerland' and shown(pg, 'destination') == IN['switzerland'] + ['switzerland'] and pg.get_attribute(tab('france'), 'aria-expanded') == 'false',
          f'Switzerland opened: France closes, and only the open country counts ({where()})')
    pg.check('#d-zermatt')
    check(where() == 'Zermatt' and held(pg, 'switzerland') == '1 chosen' and held(pg, 'france') == '2 places', f'Zermatt chosen: the place instead of the country; its button counts it ({where()})')
    pg.click(tab('italy'))
    check(where() == 'Zermatt' and query(pg) == {'destination': ['zermatt']} and held(pg, 'switzerland') == '1 chosen', 'a look at Italy adds nothing to a choice already made')
    pg.check('#d-italy')
    check(where() == 'Zermatt, Italy' and query(pg) == {'destination': ['zermatt,italy']}, f'"Anywhere in Italy" does ({where()})')
    pg.check('#d-cortina')
    check(where() == "Zermatt, Cortina d'Ampezzo" and not pg.is_checked('#d-italy') and held(pg, 'italy') == '1 chosen', f'a place of Italy takes the place of the whole country ({where()})')
    pg.check('#d-italy')
    check(where() == 'Zermatt, Italy' and not pg.is_checked('#d-cortina') and held(pg, 'italy') == '1 chosen', f'and the other way round ({where()})')
    pg.click(tab('italy'))
    check(where() == 'Zermatt, Italy' and shown(pg, 'destination') == [], 'the country closed: what was chosen in it stays')
    pg.reload()
    check(where() == 'Zermatt, Italy' and shown(pg, 'destination') == IN['switzerland'] + ['switzerland'] and held(pg, 'italy') == '1 chosen',
          f'a reload keeps both, the first of them in view ({where()})')
    pg.uncheck('#d-zermatt')
    tick(pg, 'cortina')
    pg.uncheck('#d-cortina')
    pg.click(tab('italy'))
    check(where() == 'Not chosen yet' and query(pg) == {} and held(pg, 'italy') == '1 place', f'everything let go, the country closed: nothing chosen ({where()}, {pg.url})')
    pg.click(tab('germany'))
    pg.check('#f-advise')
    check(where() == 'Germany, Not sure yet: advise me' and query(pg) == {'destination': ['germany'], 'advise': ['1']}, f'"advise me" goes with a country, too ({where()})')
    kinds = {k for p in PARTNERS if COUNTRY[p['place']] == 'germany' for k in build.place_types(p['place'])}
    marked = {k for k in ('hotel', 'chalet', 'apartment') if pg.is_visible(f'label[for="t-{k}"] .on-request')}
    check(marked == {'hotel', 'chalet', 'apartment'} - kinds and marked and not pg.is_visible('#type-offer'), f'the types that Germany lacks are "on request" ({sorted(marked)}); the lines on what there is are for single places')
    pg.click('#s-kempinski-berchtesgaden')
    check(where() == 'Germany, Not sure yet: advise me' and ticked(pg, 'stay') == ['kempinski-berchtesgaden'], 'a stay of the open country leaves the country as it is')
    pg.goto(BASE + '/enquire/?destination=italy')
    note = "Italy: we'll propose stays that fit."
    check(pg.is_checked('#d-italy') and shown(pg, 'destination') == ['cortina', 'italy'] and pg.inner_text('[data-stay-note]').strip() == note,
          f'a link with a country: it is open, "Anywhere in Italy" chosen; no stay of ours there, and the note says so ({pg.inner_text("[data-stay-note]")})')
    pg.goto(BASE + '/enquire/?destination=austria,lech,megeve')
    check(where() == 'Lech am Arlberg, Austria, Megève' and shown(pg, 'destination') == IN['austria'] + ['austria'], f'a link with a country, a place of it and one of another: all three stay as they came ({where()})')
    for start, key, end in (('austria', 'ArrowRight', 'france'), ('france', 'ArrowLeft', 'austria'), ('austria', 'ArrowLeft', 'argentina'), ('argentina', 'ArrowRight', 'austria')):
        pg.focus(tab(start))
        pg.keyboard.press(key)
        on = pg.evaluate('document.activeElement.getAttribute("aria-controls")')
        check(on == f'd-country-{end}', f'{key} on {start} goes to {end}, past the photos of the open country ({on})')
    left = pg.evaluate('''() => ["altKey", "metaKey", "none"].map(k => document.activeElement.dispatchEvent(
        new KeyboardEvent("keydown", {key: "ArrowLeft", [k]: true, bubbles: true, cancelable: true})))''')
    check(left == [True, True, False], f'with Alt or Cmd the arrow is the browser\'s own Back ({left})')

    # 3. destinations without a listed stay
    pg.goto(BASE + '/enquire/')
    tick(pg, 'zermatt')
    note = "Zermatt: we'll propose stays that fit."
    check(pg.inner_text('[data-stay-note]').strip() == note and status(pg) == note and shown(pg, 'stay') == [], 'Zermatt: the note, no stays')
    check(pg.locator('#enquiry .on-request:visible').count() == 0 and not pg.is_visible('#type-offer'), 'Zermatt: every type open, nothing "on request"')
    tick(pg, 'gstaad')
    bare = [pg.inner_text(f'label[for="d-{s}"]').strip() for s in ticked(pg, 'destination')]
    check(pg.inner_text('[data-stay-note]').strip() == f"{bare[0]} and {bare[1]}: we'll propose stays that fit.", f'two of them: one note naming both ({bare})')
    tick(pg, 'lech')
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
    tick(pg, 'laax')
    pg.check('#s-rocksresort-laax')
    pg.uncheck('#d-laax')
    pg.click(tab('switzerland'))
    pg.focus('#s-rocksresort-laax')
    pg.keyboard.press('Space')
    check(ticked(pg, 'stay') == [] and focus(pg) == 's-rocksresort-laax' and 'rocksresort-laax' in shown(pg, 'stay'),
          f'the last stay unticked from the keyboard: the list stays, and the focus with it ({focus(pg)})')
    pg.goto(BASE + '/enquire/')
    pg.click(tab('switzerland'))
    for box, what in (('#d-laax', 'a photo'), ('#d-switzerland', 'a chip')):
        chip = pg.locator(f'{box} >> xpath=..')
        h = chip.bounding_box()['height']
        states = []
        for x, y in ((3, 3), (3, h - 3), (30, 3), (30, h - 3)):  # the corners and the edges around the box
            chip.click(position={'x': x, 'y': y})
            states.append(pg.is_checked(box))
        check(states == [True, False, True, False], f'every point inside {what} ticks it ({states})')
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
    pg.click(tab('austria'))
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
        tick(pg, 'laax')
        check(status(pg) == one_fits, f'/{lang}/: the status line ({status(pg)})')
        pg.click(SUBMIT)
        check(status(pg) == fix and focus(pg) == 'f-name', f'/{lang}/: the checks ({status(pg)})')
        if lang != 'de':
            check(not NOT_SAID.search(pg.content().split('<main')[1]), f'/{lang}/enquire/: no reserva, pago or comisión in the markup')
    pg.goto(f'{BASE}/es/enquire/?destination=zermatt,innsbruck')
    check(pg.inner_text('[data-stay-note]').strip() == 'Innsbruck y Zermatt: te propondremos alojamientos adecuados.', f'the places in the order of the page ({pg.inner_text("[data-stay-note]")})')
    # Austria comes first, and Innsbruck with it; moved after Zermatt, it shows the "e", as Italy does after Zermatt
    pg.goto(f'{BASE}/es/enquire/')
    pg.evaluate("() => document.getElementById('d-zermatt').parentNode.after(document.getElementById('d-innsbruck').parentNode)")
    pg.click(tab('switzerland'))
    pg.check('#d-zermatt')
    pg.check('#d-innsbruck')
    check(pg.inner_text('[data-stay-note]').strip() == 'Zermatt e Innsbruck: te propondremos alojamientos adecuados.', f'Spanish says "e" before the sound i ({pg.inner_text("[data-stay-note]")})')
    pg.goto(f'{BASE}/es/enquire/?destination=zermatt,italy')
    check(pg.inner_text('[data-stay-note]').strip() == 'Zermatt e Italia: te propondremos alojamientos adecuados.' and pg.text_content('[data-trip-where]') == 'Zermatt, Italia',
          f'a whole country by its name in Spanish ({pg.inner_text("[data-stay-note]")})')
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
    check(not p2.is_visible('[data-trip]') and p2.locator('#g-destination .place-pick:visible').count() == len(COUNTRY) and not p2.is_visible('[data-country-tab]')
          and p2.locator('#g-destination .country > legend:visible').count() == len(IN) and sorted(shown(p2, 'destination')) == sorted([*COUNTRY, *IN]),
          f'no script: no trip card (the script fills it); every country shows its places under its name, all {len(COUNTRY)} with their photo, without the buttons')
    tracks = p2.evaluate('getComputedStyle(document.getElementById("enquiry")).gridTemplateColumns')
    check(len(tracks.split()) == 1, f'no script: the form takes the whole width, no empty column for the card ({tracks})')
    nojs.close()

    # 13. forced colours: a chosen pick keeps a stronger border
    forced = browser.new_context(viewport={'width': 1280, 'height': 900}, forced_colors='active')
    pf = forced.new_page()
    pf.goto(BASE + '/enquire/?destination=lech,italy')
    widths = pf.evaluate('["#d-lech", "#d-courchevel", "#d-italy", "#d-austria"].map(s => getComputedStyle(document.querySelector(s).parentNode).borderTopWidth)')
    check(widths[0] == '2px' and widths[1] != '2px' and widths[2] == '2px' and widths[3] != '2px', f'forced colours: a chosen photo and a chosen button stand out ({widths})')
    widths = pf.evaluate('["austria", "italy"].map(s => getComputedStyle(document.querySelector(`[aria-controls="d-country-${s}"]`)).borderTopWidth)')
    check(widths[0] == '2px' and widths[1] != '2px', f'forced colours: the open country stands out ({widths})')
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

    # 17. the look: six numbered questions, the countries and their places in photos, the trip so far beside them (below them on a phone)
    pg.goto(BASE + '/enquire/')
    titles = pg.eval_on_selector_all('#enquiry .step-title', 'els => els.filter(e => e.offsetParent !== null).map(e => e.textContent.trim())')
    check(titles == ['Where to?', 'What kind of stay?', 'Where to stay', 'What would you like to do?', 'When and who', 'Your details'], f'six questions, in order ({titles})')
    marks = pg.eval_on_selector_all('#enquiry .step-title', 'els => els.map(e => e.tagName + "|" + getComputedStyle(e).counterIncrement + "|" + getComputedStyle(e, "::before").content)')
    check(len(marks) == 6 and all(m.startswith('H2|step 1|') and 'counter(step' in m for m in marks), f'each question a heading, numbered by the stylesheet ({marks[:2]})')
    names = pg.eval_on_selector_all('#enquiry fieldset.choice[id]', 'els => els.map(e => e.id + ":" + e.querySelector("legend").textContent.trim())')
    check(names == ['g-destination:Destination', 'g-type:What kind of stay?', 'g-stay:Where to stay', 'g-interest:What would you like to do?', 'g-when:When',
                    'g-group:Who is travelling', 'g-details:Your details'], f'the names of the groups, which the checks report ({names})')
    groups = pg.evaluate('''() => [...document.querySelectorAll("#g-destination [data-country-tab]")].map(b => {
        const box = document.getElementById(b.getAttribute("aria-controls")), all = q => [...box.querySelectorAll(q)];
        return {name: b.querySelector(".country-name").textContent, held: b.querySelector(".country-held").textContent, flag: !!b.querySelector("svg.flag path"),
                follows: b.nextElementSibling === box && box.hidden, legend: box.querySelector("legend").textContent, lead: box.querySelector("legend + p").textContent,
                places: all(".place-pick input").map(i => i.value), photos: all(".place-pick img").length, credits: all(".credit-line").length,
                whole: all(".picks input").map(i => i.value + ": " + i.dataset.places), says: all(".picks label").map(l => l.textContent)}; })''')
    want = [{'name': c['name'], 'held': '1 place' if len(IN[c['slug']]) == 1 else f'{len(IN[c["slug"]])} places', 'flag': True, 'follows': True, 'legend': c['name'],
             'lead': c['lead'], 'places': IN[c['slug']], 'photos': len(IN[c['slug']]), 'credits': 1, 'whole': [f'{c["slug"]}: {" ".join(IN[c["slug"]])}'],
             'says': [f'Anywhere in {c["name"]}']} for c in build.COUNTRIES]
    check(groups == want and sum(g['photos'] for g in groups) == len(build.PLACES), 'the country first: a button for each, with its flag and how many places it has; behind it its name and its line, '
          f'a photo for every place, "Anywhere in …" and one credit line ({[(g["name"], g["held"], g["photos"]) for g in groups]})')
    check(pg.text_content('#g-destination .step-hint') == 'First the country, then the places you like.' and pg.is_visible('#g-destination #f-advise')
          and not pg.evaluate('!!document.querySelector("#f-advise").closest(".country")'), 'the hint above them, and "Not sure yet: advise me" below, whatever is open')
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
    pg.focus(tab('austria'))
    order = []
    for _ in range(len(IN['austria']) + 1):
        pg.keyboard.press('Tab')
        order.append(focus(pg))
    check(order == [f'd-{s}' for s in IN['austria']] + ['d-austria'], f'Tab goes from the button of a country into its photos, then to "Anywhere in Austria" ({order})')
    pg.uncheck('#d-lech')
    open_country(pg, 'france')
    pg.uncheck('#d-megeve')
    pg.click(tab('france'))
    check(trip(pg)[0] == 'Not chosen yet' and pg.locator('[data-trip-where].is-empty').count() == 1, 'both places let go, and the country closed: "Not chosen yet" again')
    pg.goto(f'{BASE}/enquire/?advise=1&destination=megeve&type=chalet&house=Chalet%20141&date_from={YEAR}-02-06&date_to={YEAR}-02-13&adults=1&children=1')
    pg.fill('#f-dates', 'Carnival week')
    want = ['Megève, Not sure yet: advise me', 'Chalet · Chalet 141', 'Not chosen yet', f'February 6, {YEAR} – February 13, {YEAR} · Carnival week', '1 adult, 1 child']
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
    # the countries and their photos at every width: rows that fit, names that fit, photos of one height side by side
    ROWS = """els => { const r = {}; els.filter(e => e.offsetParent).forEach(e => { const y = Math.round(e.getBoundingClientRect().top); r[y] = (r[y] || 0) + 1; });
        return Object.keys(r).sort((a, b) => a - b).map(k => r[k]); }"""
    CUT = """() => [...document.querySelectorAll("#g-destination .country-name, #g-destination .country-held, #g-destination .place-pick-name")].filter(e => {
        const text = document.createRange(); text.selectNodeContents(e);
        return e.offsetParent && text.getBoundingClientRect().right > e.parentNode.getBoundingClientRect().right - 4; }).map(e => e.textContent)"""
    # (900 px, a tablet: the card beside them leaves the questions little more than half the width)
    for w, tabs, wide in ((1440, [6], True), (1280, [6], True), (1024, [3, 3], True), (900, [3, 3], False), (768, [6], True), (390, [3, 3], False), (360, [3, 3], False), (320, [2, 2, 2], False)):
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p = c.new_page()
        for lang in ('', '/es', '/pt', '/de'):
            p.goto(f'{BASE}{lang}/enquire/')
            rows = p.eval_on_selector_all('#g-destination [data-country-tab]', ROWS)
            check(rows == tabs, f'{w} px{lang}: the countries in even rows ({rows})')
            for country, places in IN.items():
                open_country(p, country)
                n = len(places)
                rows = p.eval_on_selector_all('#g-destination .place-pick', ROWS)
                want = [n] if wide else [1] * (n % 2) + [2] * (n // 2)
                heights = p.eval_on_selector_all('#g-destination .place-pick', 'els => [...new Set(els.filter(e => e.offsetParent).map(e => Math.round(e.getBoundingClientRect().height)))]')
                cut = p.evaluate(CUT)
                over = p.evaluate('document.documentElement.scrollWidth - innerWidth')
                if rows != want or cut or over > 0 or (wide and len(heights) != 1):
                    check(False, f'{w} px{lang}, {country}: its photos in rows of {want} ({rows}), every name whole ({cut}), of one height ({heights}), nothing wider than the screen ({over})')
        c.close()
    print('the countries at every width checked')
    # nothing of the photos is loaded until a country is opened, and then only its own
    phone = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pp = phone.new_page()
    photos = []
    pp.on('request', lambda r: photos.append(r.url.rsplit('/', 1)[1]) if '/img/destinations/' in r.url else None)
    pp.goto(BASE + '/enquire/')
    pp.wait_for_load_state('networkidle')
    early = list(photos)
    pp.locator(tab('france')).tap()
    until(pp, lambda: len(photos) >= 2)
    pp.wait_for_load_state('networkidle')
    check(early == [] and sorted(x.rsplit('-', 1)[0] for x in photos) == ['courchevel', 'megeve'], f'phone: no photo is loaded before a country is opened, then those of its places ({early}, {photos})')
    SEEN = """c => { const r = e => e.getBoundingClientRect(); const box = document.getElementById("d-country-" + c);
        return [r(document.querySelector("#g-destination [data-country-tab]")).top - r(document.querySelector(".site-header")).bottom, innerHeight - r(box.querySelector(".place-pick")).bottom].map(Math.round); }"""
    for country in ('argentina', 'switzerland'):  # the last button of the second row, and the country with the most photos
        pp.locator(tab(country)).tap()
        until(pp, lambda c=country: min(pp.evaluate(SEEN, c)) >= 0)
        pp.wait_for_timeout(300)
        seen = pp.evaluate(SEEN, country)
        check(min(seen) >= 0, f'phone: {country} opens with the countries still in view under the header, and its first photo whole ({seen})')
    phone.close()
    phone = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pp = phone.new_page()
    pp.goto(BASE + '/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4')
    order = pp.evaluate('''() => { const r = s => document.querySelector(s).getBoundingClientRect();
        return {details: r("#g-details").bottom, top: r("[data-trip]").top, bottom: r("[data-trip]").bottom, actions: r("#enquiry .actions").top,
                aside: r(".enquire-aside").top, form: r("#enquiry").bottom, position: getComputedStyle(document.querySelector("[data-trip]")).position}; }''')
    check(order['position'] == 'static' and order['details'] <= order['top'] and order['bottom'] <= order['actions'], f'phone: the card after the questions, before the send buttons ({order})')
    check(order['aside'] >= order['form'] and trip(pp) == control, 'phone: the card repeats the control; "Or write to us directly" below the form')
    phone.close()

    # 18. widths
    for w in (320, 360, 390, 768, 1024, 1280, 1440):
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p3 = c.new_page()
        for path in ['/', '/es/', '/pt/', '/enquire/', '/es/enquire/', '/pt/enquire/', '/de/enquire/?destination=germany', '/enquire/?destination=megeve&stay=chalets-megeve&type=chalet',
                     '/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4',
                     '/de/enquire/?destination=lech,megeve&type=chalet&interest=ski-coaching,culinary-and-wine&flexible=1&adults=6&children=4',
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
