"""Browser tests for the visitor's list ("Add to my enquiry"): the buttons on the stays, the count in the header, the
enquiry page filled in from the list and back, the form following the list after Back and from another tab, the
six-stay limit, the 30 days, and what the browser stores.
python tests/test_shortlist.py <repo root>"""
import functools
import http.server
import json
import os
import re
import sys
import threading
from html import unescape
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ROOT = sys.argv[1]
KEY = 'everflow-enquiry-list'
PARTNERS = json.load(open(os.path.join(ROOT, 'content', 'partners.json'), encoding='utf-8'))
HOTELS = [p for p in PARTNERS if not p.get('residences')]
HOTEL = HOTELS[0]                                                        # a hotel: kept as a whole
COLL = next(p for p in PARTNERS if p.get('residences'))                 # a collection: one of its houses is kept
HOUSE = COLL['residences'][0]['name']
WHOLE = [p for p in PARTNERS if p.get('residences')][1]                 # another collection, kept as a whole
OTHER_HOTEL = next(p for p in HOTELS if p['place'] != HOTEL['place'])
SEVEN = HOTELS[:7]                                                       # six for a full list, and one more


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


def stays_of(pg):
    data = stored(pg)
    return sorted(json.dumps(x, sort_keys=True) for x in (data or {}).get('stays', []))


def as_set(items):
    return sorted(json.dumps(x, sort_keys=True) for x in items)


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
        const on = [...b.querySelectorAll('.keep-add, .keep-in')].find(s => getComputedStyle(s).visibility !== 'hidden');
        const mark = getComputedStyle(on, '::before').content.replace(/^"|"( \\/ "")?$/g, '').replace(/".*$/, '');
        return ((mark === 'none' ? '' : mark) + on.textContent).trim();
    }""")


def is_kept(button):
    return button.evaluate('b => b.classList.contains("is-kept")')


def ax(pg, selector):
    """Chrome's accessible name and states of the first element matching the selector (its accessibility tree)."""
    cdp = pg.context.new_cdp_session(pg)
    try:
        root = cdp.send('DOM.getDocument', {'depth': 0})['root']['nodeId']
        node = cdp.send('DOM.querySelector', {'nodeId': root, 'selector': selector})['nodeId']
        tree = cdp.send('Accessibility.getPartialAXTree', {'nodeId': node, 'fetchRelatives': False})['nodes']
    finally:
        cdp.detach()
    n = next(x for x in tree if not x.get('ignored'))
    return re.sub(r'\s+', ' ', n.get('name', {}).get('value', '')).strip(), {x['name'] for x in n.get('properties', [])}


def keep(slug, house=None):
    return f'[data-keep="{slug}"]' + (f'[data-keep-house="{house}"]' if house else ':not([data-keep-house])')


def checked_stays(pg):
    return pg.evaluate('[...document.querySelectorAll("input[name=stay]:checked")].map(i => i.value).sort()')


def note_of(pg):
    n = pg.locator('[data-list-note]')
    return '' if n.is_hidden() else n.inner_text()


# ---- the built pages: every stay has its button, hidden until the script shows it
stay_index = html('stay/index.html')
cards = len(re.findall(r'<article class="card"', stay_index))
buttons = re.findall(r'<button type="button" class="button button--small button--ghost keep" data-keep="([a-z0-9-]+)"(?: data-keep-house="([^"]+)")? hidden>', stay_index)
check(cards and len(buttons) == cards, f'/stay/: every one of the {cards} stays has an "Add to my enquiry" button ({len(buttons)})')
names = sorted(r['name'] for p in PARTNERS for r in (p.get('residences') or []))
check(sorted(unescape(h) for _, h in buttons if h) == names,
      f'/stay/: each of the {len(names)} houses keeps its own name, as the enquiry form writes it')
check('aria-pressed' not in ''.join(re.findall(r'<button[^>]* keep"[^>]*>', stay_index)),
      'the button has no aria-pressed: its label says what it does')
for path in ('index.html', 'es/stay/index.html', 'de/enquire/index.html', 'datenschutz.html'):
    page = html(path)
    check(page.count('data-list-link') == 1 and re.search(r'<a class="list-link"[^>]*data-list-link[^>]* hidden>', page) is not None,
          f'{path}: the header has the link to the list, hidden without the script')
    check(page.index('data-list-link') > page.index('</nav>') and page.index('data-list-link') < page.index('</header>'),
          f'{path}: the link comes last in the header, where it is drawn')
    check(page.count('data-list-status') == 1 and 'role="status"' in page.split('data-list-status')[0][-120:],
          f'{path}: one notice for the list, read out by screen readers')
enquire = html('enquire/index.html')
check(re.search(r'<a class="list-link" href="#g-stay" aria-current="page" data-list-link', enquire) is not None and 'id="g-stay"' in enquire,
      'on the enquiry page the link leads to Where to stay on the same page')
check('<a class="list-link" href="/enquire/" data-list-link' in stay_index, 'elsewhere it opens the enquiry page')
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
check('if you keep a list of stays, it remains in your browser (see section 3.2)' in privacy
      and 'wenn Sie eine Liste mit Unterkünften anlegen, wird diese in Ihrem Browser gespeichert (siehe Abschnitt 3.2)' in privacy,
      'privacy 3.4 (EN, DE): nothing on the website itself, the list in the browser')
check('which stays on the form came from the link and which from your list (see section 3.2)' in privacy
      and 'welche Unterkünfte im Formular über den Link und welche aus Ihrer Liste stammen (siehe Abschnitt 3.2)' in privacy,
      "privacy 3.4 (EN, DE): the history entry's note of where the stays came from")
check('The stays you add to your enquiry are kept only in your browser.' in enquire
      and 'Los alojamientos que agregues a tu consulta se guardan únicamente en tu navegador.' in html('es/enquire/index.html'),
      'the enquiry page says where the list is kept (EN, ES)')

with sync_playwright() as pw:
    channel = os.environ.get('BROWSER_CHANNEL', 'chrome') or None
    browser = pw.chromium.launch(channel=channel, headless=True)

    # ---- without the script: no button, no link
    ctx = browser.new_context(java_script_enabled=False)
    pg = ctx.new_page()
    pg.goto(BASE + '/stay/')
    check(pg.locator('[data-keep]').evaluate_all('bs => bs.length > 0 && bs.every(b => b.hidden)') and pg.locator('[data-list-link]').is_hidden(),
          'without the script there is no button and no link')
    ctx.close()

    # ---- a browser that keeps nothing (storage blocked): the same, and no error
    ctx = browser.new_context()
    ctx.add_init_script("Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('blocked', 'SecurityError'); }});")
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto(BASE + '/stay/')
    check(pg.locator('[data-keep]').evaluate_all('bs => bs.every(b => b.hidden)') and pg.locator('[data-list-link]').is_hidden(),
          'storage blocked: no button, no link')
    pg.goto(BASE + '/enquire/')
    pg.evaluate(f'document.getElementById("s-{HOTEL["slug"]}").click()')
    check(not errors, f'storage blocked: no script error ({errors[:1]})')
    ctx.close()

    # ---- a browser that reads but will not store (full): no notice that says it was kept
    ctx = browser.new_context()
    ctx.add_init_script("Storage.prototype.setItem = function () { throw new DOMException('full', 'QuotaExceededError'); };")
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto(BASE + '/stay/')
    full_button = pg.locator(keep(HOTEL['slug'])).first
    full_button.click()
    check(not is_kept(full_button) and not pg.inner_text('[data-list-status]').endswith(' is in your enquiry.') and not errors,
          'storage full: the button stays as it was and no notice claims the stay was kept')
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
    check(first.is_visible() and not is_kept(first) and label_of(first) == 'Add to my enquiry', 'the button shows: "Add to my enquiry"')
    name, states = ax(pg, keep(HOTEL['slug']))
    check(re.fullmatch(r'Add to my enquiry ?: ' + re.escape(HOTEL['name']), name) is not None and 'pressed' not in states,
          f'its name says what it does and which stay, with no pressed state ({name!r})')
    check(pg.locator('[data-list-link]').is_hidden(), 'the header link is hidden while the list is empty')
    width = first.evaluate('b => b.getBoundingClientRect().width')
    first.click()
    check(is_kept(first) and label_of(first) == '✓ In my enquiry', f'kept: "{label_of(first)}"')
    name, states = ax(pg, keep(HOTEL['slug']))
    check(re.fullmatch(r'In my enquiry ?: ' + re.escape(HOTEL['name']), name) is not None and 'pressed' not in states,
          f'its name now says it is in the enquiry, without the ✓ ({name!r})')
    check(abs(first.evaluate('b => b.getBoundingClientRect().width') - width) < 0.5, 'the button keeps its width: nothing around it moves')
    link = pg.locator('[data-list-link]')
    check(link.is_visible() and pg.inner_text('[data-list-count]') == '1', 'the header shows the count, 1')
    name = ax(pg, '[data-list-link]')[0]
    check(re.fullmatch(r'My enquiry ?: 1 stay', name) is not None, f'the link reads "My enquiry: 1 stay", the number once ({name!r})')
    check(link.get_attribute('href') == '/enquire/', 'the link opens the enquiry')
    notice = pg.inner_text('[data-list-status]')
    check(notice == f'{HOTEL["name"]} is in your enquiry.' and pg.locator('.list-toast.is-shown').count() == 1, f'the notice: "{notice}"')
    data = stored(pg)
    check(data == {'day': today(pg), 'stays': [{'stay': HOTEL['slug']}]},
          f'stored: only the stay and the day of the change, no identifier ({data})')
    first.click()
    check(not is_kept(first) and link.is_hidden() and stored(pg) is None,
          'clicked again: out of the list, the header link goes, nothing is left in the browser')
    check(pg.inner_text('[data-list-status]') == f'{HOTEL["name"]} is no longer in your enquiry.', 'the notice says it left')

    # ---- on a desktop the keyboard meets the header in the order it is drawn
    first.click()
    xs = pg.evaluate("""[...document.querySelectorAll('.site-header a, .site-header summary, .site-header button')]
        .filter(e => e.getClientRects().length && (e.tagName === 'SUMMARY' || !e.closest('details:not([open])')))
        .map(e => Math.round(e.getBoundingClientRect().left))""")
    check(xs == sorted(xs) and len(xs) >= 6, f'1280 px: Tab goes from left to right through the header ({xs})')
    first.click()

    # ---- at most six
    all_buttons = pg.locator('[data-keep]')
    for i in range(6):
        all_buttons.nth(i).click()
    check(pg.inner_text('[data-list-count]') == '6' and len(stored(pg)['stays']) == 6, 'six stays in the list')
    all_buttons.nth(6).click()
    check(not is_kept(all_buttons.nth(6)) and len(stored(pg)['stays']) == 6, 'a seventh is not added')
    check(pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.', 'the notice says why')
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

    # ---- a collection: as a whole or by its houses, never both
    pg.goto(BASE + f'/stay/{COLL["slug"]}/')
    head = pg.locator(f'.page-head {keep(COLL["slug"])}')
    head.click()
    check(stays_of(pg) == as_set([{'stay': COLL['slug']}]), 'the whole collection is kept')
    pg.locator(keep(COLL['slug'], HOUSE)).click()
    check(stays_of(pg) == as_set([{'stay': COLL['slug'], 'house': HOUSE}]) and not is_kept(head),
          'one of its houses takes its place')
    second = COLL['residences'][1]['name']
    pg.locator(keep(COLL['slug'], second)).click()
    check(stays_of(pg) == as_set([{'stay': COLL['slug'], 'house': HOUSE}, {'stay': COLL['slug'], 'house': second}]), 'a second house joins it')
    head.click()
    check(stays_of(pg) == as_set([{'stay': COLL['slug']}]) and pg.inner_text('[data-list-count]') == '1',
          'the whole collection again: it takes the place of its houses')
    put(pg, [{'stay': COLL['slug']}, {'stay': COLL['slug'], 'house': HOUSE}])
    pg.reload()
    check(pg.inner_text('[data-list-count]') == '1' and is_kept(pg.locator(keep(COLL['slug'], HOUSE))) and not is_kept(head),
          'a list that holds both (written elsewhere) counts the house only, as the form would send it')
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

    # ---- the same list on every page and in every language
    pg.locator(keep(COLL['slug'], HOUSE)).click()
    pg.goto(BASE + f'/stay/{HOTEL["slug"]}/')
    pg.locator(f'.page-head {keep(HOTEL["slug"])}').click()
    pg.goto(BASE + '/de/stay/')
    de = pg.locator(keep(COLL['slug'], HOUSE)).first
    check(is_kept(de) and label_of(de) == '✓ In meiner Anfrage', f'in German the same stays are kept: "{label_of(de)}"')
    check(pg.inner_text('[data-list-count]') == '2' and re.fullmatch(r'Meine Anfrage ?: 2 Unterkünfte', ax(pg, '[data-list-link]')[0]) is not None,
          'the German header: Meine Anfrage, 2 Unterkünfte')

    # ---- a second tab follows
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{WHOLE["slug"]}/')
    pg.goto(BASE + f'/de/stay/{WHOLE["slug"]}/')
    pg.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    check(until(other, lambda: other.inner_text('[data-list-count]') == '3') and is_kept(other.locator(f'.page-head {keep(WHOLE["slug"])}')),
          'another tab follows the list')
    other.close()

    # ---- the enquiry page: the list fills in Where to stay, with the destinations
    pg.goto(BASE + '/enquire/')
    check(pg.is_checked(f'#s-{HOTEL["slug"]}') and pg.is_checked(f'#s-{COLL["slug"]}') and ticked_house(pg, HOUSE)
          and pg.is_checked(f'#s-{WHOLE["slug"]}'), 'the enquiry: the hotel, the house with its collection, the whole collection')
    check(pg.get_attribute(f'[aria-controls="houses-{COLL["slug"]}"]', 'aria-expanded') == 'true', 'the houses of the collection are open')
    check(all(pg.is_checked(f'#d-{p["place"]}') for p in (HOTEL, COLL, WHOLE)), 'their destinations are ticked')
    check(not any(ticked_house(pg, r['name']) for r in WHOLE['residences']), 'no house of the whole collection')
    check(note_of(pg) == 'From your list: 3 stays.', f'the note: "{note_of(pg)}"')
    check(until(pg, lambda: 'stay=' in pg.url), 'the address is written a moment after the page opens')
    check(HOTEL['slug'] in pg.url and WHOLE['slug'] in pg.url and 'house=' + quote(HOUSE) in pg.url,
          f'the address keeps the trip ({pg.url.split("?")[1][:90]}…)')
    pg.click(f'label[for="s-{WHOLE["slug"]}"]')
    check(stays_of(pg) == as_set([{'stay': COLL['slug'], 'house': HOUSE}, {'stay': HOTEL['slug']}]), f'unticked on the form: out of the list ({stays_of(pg)})')
    check(pg.inner_text('[data-list-count]') == '2' and note_of(pg) == 'From your list: 2 stays.', 'the header and the note follow the form')
    pg.click(house_label(pg, second))
    check({'stay': COLL['slug'], 'house': second} in stored(pg)['stays'] and pg.inner_text('[data-list-count]') == '3'
          and note_of(pg) == 'From your list: 3 stays.', 'a house ticked on the form joins the list')

    # ---- the header link on the enquiry page stays on the page
    pg.fill('#f-name', 'Ana')
    pg.click('[data-list-link]')
    check(pg.input_value('#f-name') == 'Ana' and pg.url.endswith('#g-stay')
          and pg.locator('[data-list-link]').get_attribute('aria-current') == 'page',
          'on the enquiry page the header link leads to Where to stay and loses nothing typed')

    # ---- what the form does with a full list
    put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
    pg.goto(BASE + '/enquire/')
    pg.evaluate(f'document.getElementById("s-{SEVEN[6]["slug"]}").click()')
    check(stays_of(pg) == as_set([{'stay': p['slug']} for p in SEVEN[:6]]) and pg.is_checked(f'#s-{SEVEN[6]["slug"]}'),
          'a seventh stay ticked on the form: ticked there, the list keeps its six')
    check(pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.', 'and the notice says why')

    # ---- unticked on the form until the list is empty: then the form keeps nothing again
    put(pg, [{'stay': HOTEL['slug']}])
    pg.goto(BASE + '/enquire/')
    pg.click(f'label[for="s-{HOTEL["slug"]}"]')
    check(stored(pg) is None and pg.locator('[data-list-link]').is_hidden() and note_of(pg) == '',
          'the last stay unticked: the list is gone, with the header link and the note')
    pg.click(f'label[for="s-{HOTEL["slug"]}"]')
    pg.wait_for_timeout(300)
    check(stored(pg) is None, 'ticked again on the form: no new list')

    # ---- a link adds to the list on the page
    put(pg, [{'stay': HOTEL['slug']}], days_ago=3)
    before = stored(pg)
    pg.goto(BASE + f'/enquire/?destination={OTHER_HOTEL["place"]}&stay={OTHER_HOTEL["slug"]}')
    check(pg.is_checked(f'#s-{OTHER_HOTEL["slug"]}') and pg.is_checked(f'#s-{HOTEL["slug"]}'), "the link's stay and the list's, together")
    check(note_of(pg) == 'From your list: 1 stay.', 'the note counts the list: 1 stay')
    pg.wait_for_timeout(400)
    check(stored(pg) == before, 'opening the page changes nothing in the list, not even its day')

    # ---- the list changes in another tab while the form is open
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{WHOLE["slug"]}/')
    other.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    check(until(pg, lambda: pg.is_checked(f'#s-{WHOLE["slug"]}') and note_of(pg) == 'From your list: 2 stays.'),
          'a stay kept in another tab is ticked on the open form')
    other.goto(BASE + f'/stay/{HOTEL["slug"]}/')
    other.locator(f'.page-head {keep(HOTEL["slug"])}').click()
    check(until(pg, lambda: not pg.is_checked(f'#s-{HOTEL["slug"]}') and note_of(pg) == 'From your list: 1 stay.'),
          'a stay removed in another tab is unticked on the open form')
    other.close()
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{OTHER_HOTEL["slug"]}/')
    other.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    other.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    pg.wait_for_timeout(300)
    check(pg.is_checked(f'#s-{OTHER_HOTEL["slug"]}'), "a stay the link brought stays ticked when it leaves the list elsewhere")
    other.close()
    pg.click(f'label[for="s-{OTHER_HOTEL["slug"]}"]')
    check(stays_of(pg) == as_set([{'stay': WHOLE['slug']}]), 'unticking the link\'s stay leaves the list as it is')

    # ---- sent straight from the page (the Worker, another pull request): the list has done its work
    put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
    pg.goto(BASE + '/enquire/')
    pg.evaluate('document.getElementById("enquiry").dispatchEvent(new CustomEvent("everflow:sent"))')
    check(stored(pg) is None and pg.locator('[data-list-link]').is_hidden() and note_of(pg) == '',
          'after a direct send the list is emptied: no count, no note')

    # ---- 30 days without a change, and a day the clock cannot have meant
    put(pg, [{'stay': HOTEL['slug']}], days_ago=29)
    pg.goto(BASE + '/')
    check(pg.locator('[data-list-link]').is_visible() and stored(pg) is not None, 'after 29 days the list is still there')
    put(pg, [{'stay': HOTEL['slug']}], days_ago=30)
    pg.goto(BASE + '/')
    check(pg.locator('[data-list-link]').is_hidden() and stored(pg) is None, 'after 30 days it is deleted at the next visit')
    put(pg, [{'stay': HOTEL['slug']}], days_ago=30)
    pg.goto(BASE + '/enquire/')
    check(not pg.is_checked(f'#s-{HOTEL["slug"]}') and note_of(pg) == '', 'and fills in nothing')
    put(pg, [{'stay': HOTEL['slug']}], days_ago=-1)
    pg.goto(BASE + '/')
    check(stored(pg) is not None, 'a day ahead (another time zone): the list stays')
    put(pg, [{'stay': HOTEL['slug']}], days_ago=-5)
    pg.goto(BASE + '/')
    check(stored(pg) is None, 'days ahead (a clock that was wrong): the list is deleted')

    # ---- what the browser holds is only read as the buttons write it
    pg.evaluate(f'localStorage.setItem("{KEY}", "not json")')
    pg.goto(BASE + '/stay/')
    check(stored(pg) is None and pg.locator('[data-list-link]').is_hidden(), 'a broken list is deleted')
    put(pg, [{'stay': HOTEL['slug'], 'id': 'x'}, {'stay': 'Not A Slug'}, {'stay': 'gone-stay'}, 'x', {'stay': HOTEL['slug']},
             {'stay': COLL['slug'], 'house': 7}])
    pg.goto(BASE + '/stay/')
    check(pg.inner_text('[data-list-count]') == '3', 'well-formed entries count once each: a stay no longer on the site too, until the form opens')
    pg.goto(BASE + '/enquire/')
    check(note_of(pg) == 'From your list: 2 stays.' and pg.inner_text('[data-list-count]') == '2'
          and stays_of(pg) == as_set([{'stay': HOTEL['slug']}, {'stay': COLL['slug']}]),
          'the enquiry page drops the stay no longer on the site: the header and the note agree')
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
        pg.goto(BASE + '/enquire/')
        check(ticked_house(pg, tricky), f'"{tricky}" is ticked on the form')
        pg.evaluate(f'localStorage.removeItem("{KEY}")')
    check(not errors, f'no script error ({errors[:2]})')
    ctx.close()

    # ---- Back to the enquiry page after the list changed on another page: the form follows it, whether the browser
    #      keeps the page as it was (back/forward cache) or builds it again and restores the boxes
    def back_case(br, label):
        c = br.new_context(viewport={'width': 1280, 'height': 900})
        c.add_init_script("window.addEventListener('pageshow', e => { window.__restored = e.persisted; });")
        p = c.new_page()
        errs = []
        p.on('pageerror', lambda e: errs.append(str(e)))
        p.goto(BASE + '/stay/')
        put(p, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
        p.goto(BASE + '/enquire/')
        p.fill('#f-name', 'Ana')
        until(p, lambda: 'stay=' in p.url)
        p.goto(BASE + f'/stay/{OTHER_HOTEL["slug"]}/')
        p.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()   # added elsewhere
        p.goto(BASE + f'/stay/{WHOLE["slug"]}/')
        p.locator(f'.page-head {keep(WHOLE["slug"])}').click()          # removed elsewhere
        p.go_back(wait_until='commit')
        p.go_back(wait_until='commit')

        def follows():
            try:
                return p.evaluate('document.readyState') == 'complete' and checked_stays(p) == sorted([HOTEL['slug'], OTHER_HOTEL['slug']])
            except Exception:  # the page is still being replaced
                return False
        ok = until(p, follows, 5)
        restored = p.evaluate('window.__restored === true')
        how = 'kept as it was' if restored else 'built again'
        check(ok,
              f'{label}, Back ({how}): the form ticks what was added and unticks what was removed ({checked_stays(p)})')
        check(note_of(p) == 'From your list: 2 stays.' and p.inner_text('[data-list-count]') == '2', f'{label}, Back: the note and the header agree')
        check(p.input_value('#f-name') == 'Ana' if restored else True, f'{label}, Back: what was typed is still there')
        p.click(f'label[for="s-{HOTEL["slug"]}"]')
        check(stays_of(p) == as_set([{'stay': OTHER_HOTEL['slug']}]), f'{label}, Back: the next change on the form keeps what changed elsewhere')
        p.reload()
        check(until(p, lambda: checked_stays(p) == [OTHER_HOTEL['slug']]) and note_of(p) == 'From your list: 1 stay.',
              f'{label}, reload: the same ticks ({checked_stays(p)})')
        check(not errs, f'{label}: no script error ({errs[:1]})')
        c.close()

    back_case(browser, 'Playwright browser')
    cached = pw.chromium.launch(channel=channel, headless=True, ignore_default_args=['--disable-back-forward-cache'])
    back_case(cached, 'browser with the back/forward cache')
    cached.close()

    # ---- on a phone the count stays in view beside the menu, and nothing overflows
    for width in (320, 390):
        ctx = browser.new_context(viewport={'width': width, 'height': 800}, device_scale_factor=2)
        pg = ctx.new_page()
        pg.goto(BASE + '/stay/')
        put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
        pg.goto(BASE + f'/es/stay/{HOTEL["slug"]}/')
        link = pg.locator('[data-list-link]')
        box, menu = link.bounding_box(), pg.locator('.menu-toggle').bounding_box()
        check(link.is_visible() and box['x'] >= menu['x'] + menu['width'] and box['y'] < 80 and box['x'] + box['width'] <= width,
              f'{width} px: the count beside the menu, without opening it')
        check(pg.locator('.list-label').evaluate('e => e.getBoundingClientRect().width') <= 1, f'{width} px: only the mark and the number show')
        check(pg.evaluate('document.documentElement.scrollWidth') <= width, f'{width} px: nothing wider than the screen')
        check(re.fullmatch(r'Mi consulta ?: 2 alojamientos', ax(pg, '[data-list-link]')[0]) is not None, f'{width} px: read out in Spanish, "2 alojamientos"')
        ctx.close()

    # ---- the desktop header with a list fits on one line where the menu is longest (Portuguese, Spanish at 1024 px)
    for lang in ('pt', 'es'):
        ctx = browser.new_context(viewport={'width': 1024, 'height': 800})
        pg = ctx.new_page()
        pg.goto(BASE + '/stay/')
        put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
        pg.goto(BASE + f'/{lang}/stay/')
        heights = pg.evaluate("[...document.querySelectorAll('.site-nav > a')].map(a => Math.round(a.getBoundingClientRect().height))")
        check(pg.locator('[data-list-link]').is_visible() and max(heights) <= 44, f'1024 px, {lang}: the menu stays on one line with the list shown ({heights})')
        ctx.close()
    browser.close()

httpd.shutdown()
print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
