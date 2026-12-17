"""Browser tests for the visitor's list ("Add to my enquiry"): the buttons on the stays, the count in the header, the
enquiry page filled in from the list and back, the six-stay limit, the 30 days, and what the browser stores.
python tests/test_shortlist.py <repo root>"""
import functools
import http.server
import json
import os
import re
import sys
import threading
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ROOT = sys.argv[1]
KEY = 'everflow-enquiry-list'
PARTNERS = json.load(open(os.path.join(ROOT, 'content', 'partners.json'), encoding='utf-8'))
HOTEL = next(p for p in PARTNERS if not p.get('residences'))            # a hotel: kept as a whole
COLL = next(p for p in PARTNERS if p.get('residences'))                 # a collection: one of its houses is kept
HOUSE = COLL['residences'][0]['name']
WHOLE = [p for p in PARTNERS if p.get('residences')][1]                 # another collection, kept as a whole
OTHER_HOTEL = next(p for p in PARTNERS if not p.get('residences') and p['place'] != HOTEL['place'])


def ticked_house(pg, name):
    return pg.evaluate('n => [...document.querySelectorAll("input[name=house]")].some(i => i.value === n && i.checked)', name)


def house_label(pg, name):
    return 'label[for="' + pg.evaluate('n => [...document.querySelectorAll("input[name=house]")].find(i => i.value === n).id', name) + '"]'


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
fails = []


def check(cond, what):
    print(('ok    ' if cond else 'FAIL  ') + what)
    if not cond:
        fails.append(what)


def html(path):
    return open(os.path.join(ROOT, '_site', path), encoding='utf-8').read()


def stored(pg):
    raw = pg.evaluate(f'localStorage.getItem("{KEY}")')
    return json.loads(raw) if raw else None


def put(pg, stays, days_ago=0):
    """The list as a button would have left it, `days_ago` days before today (the browser's own date)."""
    pg.evaluate("""([key, stays, ago]) => {
        const d = new Date(); d.setDate(d.getDate() - ago);
        const p = n => String(n).padStart(2, '0');
        localStorage.setItem(key, JSON.stringify({day: d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()), stays}));
    }""", [KEY, stays, days_ago])


def today(pg):
    return pg.evaluate("(() => { const d = new Date(), p = n => String(n).padStart(2, '0'); return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()); })()")


def until(pg, done, seconds=3):
    """Wait for a condition checked from here: the pages' Content-Security-Policy forbids the eval of wait_for_function."""
    for _ in range(int(seconds * 10)):
        if done():
            return True
        pg.wait_for_timeout(100)
    return done()


def label_of(button):
    """What the button shows: its ✓ (drawn before the label) and the label in view, not the name kept for screen readers."""
    return button.evaluate("""b => {
        const on = [...b.querySelectorAll('.keep-add, .keep-in')].find(s => s.getClientRects().length);
        const mark = getComputedStyle(on, '::before').content.replace(/^"|"( \\/ "")?$/g, '').replace(/".*$/, '');
        return ((mark === 'none' ? '' : mark) + on.textContent).trim();
    }""")


def keep(slug, house=None):
    return f'[data-keep="{slug}"]' + (f'[data-keep-house="{house}"]' if house else ':not([data-keep-house])')


# ---- the built pages: every stay has its button, hidden until the script shows it
stay_index = html('stay/index.html')
cards = len(re.findall(r'<article class="card"', stay_index))
buttons = re.findall(r'<button type="button" class="button button--small button--ghost keep" data-keep="([a-z0-9-]+)"(?: data-keep-house="([^"]+)")? aria-pressed="false" hidden>', stay_index)
check(cards and len(buttons) == cards, f'/stay/: every one of the {cards} stays has an "Add to my enquiry" button ({len(buttons)})')
houses = sum(len(p.get('residences') or []) for p in PARTNERS)
check(sum(1 for _, h in buttons if h) == houses, f'/stay/: each of the {houses} houses keeps its own name')
for path in ('index.html', 'es/stay/index.html', 'de/enquire/index.html', 'datenschutz.html'):
    page = html(path)
    check(page.count('data-list-link') == 1 and re.search(r'<a class="list-link"[^>]*data-list-link[^>]* hidden>', page) is not None,
          f'{path}: the header has the link to the list, hidden without the script')
    check(page.count('data-list-status') == 1 and 'role="status"' in page.split('data-list-status')[0][-120:],
          f'{path}: one notice for the list, read out by screen readers')
page = html(f'stay/{COLL["slug"]}/index.html')
check(page.count(f'data-keep="{COLL["slug"]}"') == len(COLL['residences']) + 1, f'{COLL["slug"]}: a button for the collection and one for each house')
check(html('de/stay/index.html').count('Zu meiner Anfrage hinzufügen') == cards, '/de/stay/: the button in German')
privacy = html('datenschutz.html')
check('When you click “Add to my enquiry” on a stay, your browser keeps that stay in its local storage' in privacy
      and 'Only the stays you chose are kept, with the day of your last change, and no identifier.' in privacy
      and 'After 30 days without a change the list is deleted' in privacy
      and '§ 25(2) no. 2 TDDDG' in privacy, 'privacy 3.2 (EN): local storage, only the stays and the day, no identifier, 30 days')
check('Gespeichert werden nur die von Ihnen gewählten Unterkünfte und das Datum Ihrer letzten Änderung, ohne Kennung.' in privacy
      and 'Nach 30 Tagen ohne Änderung wird die Liste' in privacy and '§ 25 Abs. 2 Nr. 2 TDDDG' in privacy,
      'privacy 3.2 (DE): the same')

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get('BROWSER_CHANNEL', 'chrome') or None, headless=True)

    # ---- without the script: no button, no link
    ctx = browser.new_context(java_script_enabled=False)
    pg = ctx.new_page()
    pg.goto(BASE + '/stay/')
    check(pg.locator('[data-keep]').first.is_hidden() and pg.locator('[data-list-link]').is_hidden(),
          'without the script there is no button and no link')
    ctx.close()

    # ---- a browser that keeps nothing (storage blocked): the same, and no error
    ctx = browser.new_context()
    ctx.add_init_script("Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('blocked', 'SecurityError'); }});")
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto(BASE + '/stay/')
    check(pg.locator('[data-keep]').first.is_hidden() and pg.locator('[data-list-link]').is_hidden(), 'storage blocked: no button, no link')
    pg.goto(BASE + '/enquire/')
    pg.evaluate(f'document.getElementById("s-{HOTEL["slug"]}").click()')
    check(not errors, f'storage blocked: no script error ({errors[:1]})')
    ctx.close()

    ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))

    # ---- the form alone keeps nothing: a list starts with a button
    pg.goto(BASE + f'/enquire/?destination={HOTEL["place"]}')
    pg.click(f'label[for="s-{HOTEL["slug"]}"]')
    pg.wait_for_timeout(300)
    check(stored(pg) is None and pg.locator('[data-list-link]').is_hidden(), 'a stay ticked on the form, without a list: nothing is stored')

    # ---- the buttons and the header
    pg.goto(BASE + '/stay/')
    first = pg.locator(keep(HOTEL['slug'])).first
    check(first.is_visible() and first.get_attribute('aria-pressed') == 'false', 'the button shows, not pressed')
    check(pg.locator('[data-list-link]').is_hidden(), 'the header link is hidden while the list is empty')
    first.click()
    check(first.get_attribute('aria-pressed') == 'true' and label_of(first) == '✓ In my enquiry', f'pressed: "{label_of(first)}"')
    link = pg.locator('[data-list-link]')
    check(link.is_visible() and pg.inner_text('[data-list-count]') == '1', 'the header shows the count, 1')
    name = link.evaluate('a => a.textContent.replace(/\\s+/g, " ").trim()')
    check(name == 'My enquiry1: 1 stay' or name == 'My enquiry 1: 1 stay', f'the link reads "My enquiry: 1 stay" ({name!r})')
    check(link.get_attribute('href') == '/enquire/', 'the link opens the enquiry')
    notice = pg.inner_text('[data-list-status]')
    check(notice.endswith(' is in your enquiry.') and pg.locator('.list-toast.is-shown').count() == 1, f'the notice: "{notice}"')
    data = stored(pg)
    check(data == {'day': today(pg), 'stays': [{'stay': HOTEL['slug']}]},
          f'stored: only the stay and the day of the change, no identifier ({data})')
    first.click()
    check(first.get_attribute('aria-pressed') == 'false' and link.is_hidden() and stored(pg) is None,
          'pressed again: out of the list, the header link goes, nothing is left in the browser')
    check(pg.inner_text('[data-list-status]').endswith(' is no longer in your enquiry.'), 'the notice says it left')

    # ---- at most six
    all_buttons = pg.locator('[data-keep]')
    for i in range(6):
        all_buttons.nth(i).click()
    check(pg.inner_text('[data-list-count]') == '6' and len(stored(pg)['stays']) == 6, 'six stays in the list')
    all_buttons.nth(6).click()
    check(all_buttons.nth(6).get_attribute('aria-pressed') == 'false' and len(stored(pg)['stays']) == 6,
          'a seventh is not added')
    check(pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.', 'the notice says why')
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

    # ---- the same list on every page and in every language
    pg.goto(BASE + f'/stay/{COLL["slug"]}/')
    pg.locator(keep(COLL['slug'], HOUSE)).click()
    head = pg.locator(f'.page-head {keep(COLL["slug"])}')
    check(head.is_visible() and head.get_attribute('aria-pressed') == 'false', 'a house kept: the whole collection is not')
    pg.goto(BASE + f'/stay/{HOTEL["slug"]}/')
    pg.locator(f'.page-head {keep(HOTEL["slug"])}').click()
    pg.goto(BASE + '/de/stay/')
    de = pg.locator(keep(COLL['slug'], HOUSE)).first
    check(de.get_attribute('aria-pressed') == 'true' and label_of(de) == '✓ In meiner Anfrage',
          f'in German the same stays are kept: "{label_of(de)}"')
    check(pg.inner_text('[data-list-count]') == '2' and 'Meine Anfrage' in pg.inner_text('[data-list-link]'), 'the German header: Meine Anfrage, 2')

    # ---- a second tab follows
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{WHOLE["slug"]}/')
    pg.goto(BASE + f'/de/stay/{WHOLE["slug"]}/')
    pg.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    until(other, lambda: other.inner_text('[data-list-count]') == '3')
    check(other.locator(f'.page-head {keep(WHOLE["slug"])}').get_attribute('aria-pressed') == 'true', 'another tab follows the list')
    other.close()

    # ---- the enquiry page: the list fills in Where to stay, with the destinations
    pg.goto(BASE + '/enquire/')
    check(pg.is_checked(f'#s-{HOTEL["slug"]}') and pg.is_checked(f'#s-{COLL["slug"]}') and ticked_house(pg, HOUSE)
          and pg.is_checked(f'#s-{WHOLE["slug"]}'), 'the enquiry: the hotel, the house with its collection, the whole collection')
    check(pg.get_attribute(f'[aria-controls="houses-{COLL["slug"]}"]', 'aria-expanded') == 'true', 'the houses of the collection are open')
    check(all(pg.is_checked(f'#d-{p["place"]}') for p in (HOTEL, COLL, WHOLE)), 'their destinations are ticked')
    check(not any(ticked_house(pg, r['name']) for r in WHOLE['residences']), 'no house of the whole collection')
    check(pg.inner_text('[data-list-note]') == 'From your list: 3 stays.', f'the note: "{pg.inner_text("[data-list-note]")}"')
    until(pg, lambda: 'stay=' in pg.url)  # the address is written a moment after the last change
    check(HOTEL['slug'] in pg.url and WHOLE['slug'] in pg.url and 'house=' + quote(HOUSE) in pg.url,
          f'the address keeps the trip ({pg.url.split("?")[1][:90]}…)')
    pg.click(f'label[for="s-{WHOLE["slug"]}"]')
    data = stored(pg)
    check(data['stays'] == [{'stay': COLL['slug'], 'house': HOUSE}, {'stay': HOTEL['slug']}] or
          sorted(json.dumps(x) for x in data['stays']) == sorted(json.dumps(x) for x in [{'stay': COLL['slug'], 'house': HOUSE}, {'stay': HOTEL['slug']}]),
          f'unticked on the form: out of the list ({data["stays"]})')
    check(pg.inner_text('[data-list-count]') == '2', 'the header follows the form')
    second = COLL['residences'][1]['name']
    pg.click(house_label(pg, second))
    check({'stay': COLL['slug'], 'house': second} in stored(pg)['stays'] and pg.inner_text('[data-list-count]') == '3',
          'a house ticked on the form joins the list')

    # ---- a link adds to the list on the page
    put(pg, [{'stay': HOTEL['slug']}])
    pg.goto(BASE + f'/enquire/?destination={OTHER_HOTEL["place"]}&stay={OTHER_HOTEL["slug"]}')
    check(pg.is_checked(f'#s-{OTHER_HOTEL["slug"]}') and pg.is_checked(f'#s-{HOTEL["slug"]}'), "the link's stay and the list's, together")
    check(pg.inner_text('[data-list-note]') == 'From your list: 1 stay.', 'the note counts the list: 1 stay')
    check(stored(pg)['stays'] == [{'stay': HOTEL['slug']}], 'opening the page changes nothing in the list')

    # ---- 30 days without a change
    put(pg, [{'stay': HOTEL['slug']}], days_ago=29)
    pg.goto(BASE + '/')
    check(pg.locator('[data-list-link]').is_visible() and stored(pg) is not None, 'after 29 days the list is still there')
    put(pg, [{'stay': HOTEL['slug']}], days_ago=30)
    pg.goto(BASE + '/')
    check(pg.locator('[data-list-link]').is_hidden() and stored(pg) is None, 'after 30 days it is deleted at the next visit')
    put(pg, [{'stay': HOTEL['slug']}], days_ago=30)
    pg.goto(BASE + '/enquire/')
    check(not pg.is_checked(f'#s-{HOTEL["slug"]}') and pg.locator('[data-list-note]').is_hidden(), 'and fills in nothing')

    # ---- what the browser holds is only read as the buttons write it
    pg.evaluate(f'localStorage.setItem("{KEY}", "not json")')
    pg.goto(BASE + '/stay/')
    check(stored(pg) is None and pg.locator('[data-list-link]').is_hidden(), 'a broken list is deleted')
    put(pg, [{'stay': HOTEL['slug'], 'id': 'x'}, {'stay': 'Not A Slug'}, {'stay': 'gone-stay'}, 'x', {'stay': HOTEL['slug']},
             {'stay': COLL['slug'], 'house': 7}])
    pg.goto(BASE + '/enquire/')
    check(pg.inner_text('[data-list-note]') == 'From your list: 2 stays.', 'only well-formed stays count, once each, a stay no longer listed is skipped')
    pg.click(f'label[for="s-{HOTEL["slug"]}"]')
    check(stored(pg)['stays'] == [{'stay': COLL['slug']}] and set(stored(pg)) == {'day', 'stays'},
          f'once changed, nothing else is kept ({stored(pg)})')
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

    # ---- a house name with a quote or an ampersand stays a name
    tricky = next((r['name'] for p in PARTNERS for r in (p.get('residences') or []) if re.search(r"[&'’]", r['name'])), None)
    if tricky:
        owner = next(p for p in PARTNERS if any(r['name'] == tricky for r in (p.get('residences') or [])))
        pg.goto(BASE + f'/stay/{owner["slug"]}/')
        pg.locator(f'[data-keep-house="{tricky}"]').click()
        check(stored(pg)['stays'] == [{'stay': owner['slug'], 'house': tricky}], f'"{tricky}" is kept as it is written')
        pg.evaluate(f'localStorage.removeItem("{KEY}")')
    check(not errors, f'no script error ({errors[:2]})')
    ctx.close()

    # ---- on a phone the count stays in view beside the menu, and nothing overflows
    for width in (320, 390):
        ctx = browser.new_context(viewport={'width': width, 'height': 800}, device_scale_factor=2)
        pg = ctx.new_page()
        pg.goto(BASE + '/stay/')
        put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
        pg.goto(BASE + f'/es/stay/{HOTEL["slug"]}/')
        link = pg.locator('[data-list-link]')
        box, menu = link.bounding_box(), pg.locator('.menu-toggle').bounding_box()
        check(link.is_visible() and box['x'] + box['width'] <= menu['x'] and box['y'] < 80,
              f'{width} px: the count beside the menu, without opening it')
        check(pg.locator('.list-label').evaluate('e => e.getBoundingClientRect().width') <= 1, f'{width} px: only the mark and the number show')
        check(pg.evaluate('document.documentElement.scrollWidth') <= width, f'{width} px: nothing wider than the screen')
        check(link.evaluate('a => a.textContent.replace(/\\s+/g, " ")').endswith(': 2 alojamientos'), f'{width} px: read out in Spanish, "2 alojamientos"')
        ctx.close()
    browser.close()

httpd.shutdown()
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
