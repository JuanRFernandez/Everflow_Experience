"""Browser tests for the visitor's list ("Add to my enquiry"): the buttons on the stays, the count in the header, the
enquiry page filled in from the list and back, the form following the list after Back and from another tab, the
six-stay limit, the 30 days, what the browser stores, and the notice, the phone's menu and a touch screen.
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
HOUSED = {p['place'] for p in PARTNERS if p.get('residences')}
HOTEL = next(p for p in HOTELS if p['place'] not in HOUSED)              # a hotel, kept as a whole: the first of its place, so "Where to stay" shows it at once
COLL = next(p for p in PARTNERS if p.get('residences'))                 # a collection: one of its houses is kept
HOUSE = COLL['residences'][0]['name']
WHOLE = [p for p in PARTNERS if p.get('residences')][1]                 # another collection, kept as a whole
OTHER_HOTEL = next(p for p in HOTELS if p['place'] != HOTEL['place'])
SEVEN = HOTELS[:7]                                                       # six for a full list, and one more
STAY_TITLE = '.step-pair:has(#g-stay) > .step-title'                     # "Where to stay" on the form


def ticked_house(pg, name):
    return pg.evaluate('n => [...document.querySelectorAll("input[name=house]")].some(i => i.value === n && i.checked)', name)


def house_label(pg, name):
    return 'label[for="' + pg.evaluate('n => [...document.querySelectorAll("input[name=house]")].find(i => i.value === n).id', name) + '"]'


def click_house(pg, name):
    """A house ticked or unticked as a visitor does it: the card of its collection opens the houses over the form, the
    house is clicked there, "Done" closes them. A notice moves in there and speaks a moment later: wait for it."""
    sheet = pg.evaluate('n => [...document.querySelectorAll("input[name=house]")].find(i => i.value === n).closest("dialog").id', name)
    pg.click(f'[data-opens="{sheet}"]')
    pg.click(house_label(pg, name))
    pg.wait_for_timeout(100)
    pg.click(f'#{sheet} .filter-sheet-foot [data-sheet-close]')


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


def still(pg):
    """Wait for a smooth scroll to end: the page stays where it is for a third of a second."""
    pg.wait_for_timeout(200)
    last, same = None, 0
    for _ in range(50):
        y = pg.evaluate('scrollY')
        same = same + 1 if y == last else 0
        if same >= 3:
            return True
        last = y
        pg.wait_for_timeout(100)
    return False


def in_view(pg, selector):
    """The element is in the window below the sticky header, and nothing is drawn over it (an open menu, say)."""
    return pg.evaluate("""s => {
        const e = document.querySelector(s), r = e.getBoundingClientRect();
        const h = document.querySelector('.site-header').getBoundingClientRect();
        if (r.top < h.bottom - 0.5 || r.bottom > innerHeight) return false;
        const at = document.elementFromPoint(r.left + Math.min(8, r.width / 2), r.top + r.height / 2);
        return !!at && e.contains(at);
    }""", selector)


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
check('href="/datenschutz.html#enquiry-form"' in enquire and 'href="/es/datenschutz.html#enquiry-form"' in html('es/enquire/index.html'),
      'the enquiry page leads to that section (EN, ES)')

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
    check(pg.inner_text(f'[data-stay-card]:has(#s-{COLL["slug"]}) [data-houses]') == HOUSE, 'the card of the collection names the house')
    check(all(pg.is_checked(f'#d-{p["place"]}') for p in (HOTEL, COLL, WHOLE)), 'their destinations are ticked')
    check(not any(ticked_house(pg, r['name']) for r in WHOLE['residences']), 'no house of the whole collection')
    check(note_of(pg) == 'From your list: 3 stays.', f'the note: "{note_of(pg)}"')
    check(until(pg, lambda: 'stay=' in pg.url), 'the address is written a moment after the page opens')
    check(HOTEL['slug'] in pg.url and WHOLE['slug'] in pg.url and 'house=' + quote(HOUSE) in pg.url,
          f'the address keeps the trip ({pg.url.split("?")[1][:90]}…)')
    pg.click(f'label[for="s-{WHOLE["slug"]}"]')
    check(stays_of(pg) == as_set([{'stay': COLL['slug'], 'house': HOUSE}, {'stay': HOTEL['slug']}]), f'unticked on the form: out of the list ({stays_of(pg)})')
    check(pg.inner_text('[data-list-count]') == '2' and note_of(pg) == 'From your list: 2 stays.', 'the header and the note follow the form')
    click_house(pg, second)
    check({'stay': COLL['slug'], 'house': second} in stored(pg)['stays'] and pg.inner_text('[data-list-count]') == '3'
          and note_of(pg) == 'From your list: 3 stays.', 'a house ticked on the form joins the list')

    # ---- the header link on the enquiry page stays on the page
    pg.fill('#f-name', 'Ana')
    pg.click('[data-list-link]')
    check(pg.input_value('#f-name') == 'Ana' and pg.url.endswith('#g-stay')
          and pg.locator('[data-list-link]').get_attribute('aria-current') == 'page',
          'on the enquiry page the header link leads to Where to stay and loses nothing typed')
    check(still(pg) and until(pg, lambda: in_view(pg, STAY_TITLE), 2), 'Where to stay then shows below the header, its heading in view')

    # ---- what the form does with a full list: the seventh is refused there too, as on the buttons
    put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
    pg.goto(BASE + '/enquire/')
    pg.evaluate(f'document.getElementById("s-{SEVEN[6]["slug"]}").click()')
    check(stays_of(pg) == as_set([{'stay': p['slug']} for p in SEVEN[:6]]) and not pg.is_checked(f'#s-{SEVEN[6]["slug"]}'),
          'a seventh stay ticked on the form: refused there too, the list keeps its six')
    check(pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.', 'and the notice says why')

    # ---- a full list and a link to a seventh stay: the form shows seven; the link's stay, unticked and ticked again,
    #      comes back without the list, which keeps its six and its day
    put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
    before = stored(pg)
    pg.goto(BASE + f'/enquire/?stay={SEVEN[6]["slug"]}')
    seventh = f'#s-{SEVEN[6]["slug"]}'
    check(pg.is_checked(seventh) and len(checked_stays(pg)) == 7 and note_of(pg) == 'From your list: 6 stays.',
          'a full list and a link to a seventh stay: the form shows the seven')
    pg.click(f'label[for="s-{SEVEN[6]["slug"]}"]')
    unticked = not pg.is_checked(seventh) and until(pg, lambda: SEVEN[6]['slug'] not in pg.url)
    pg.click(f'label[for="s-{SEVEN[6]["slug"]}"]')
    check(unticked and pg.is_checked(seventh) and stored(pg) == before and pg.inner_text('[data-list-status]') == ''
          and until(pg, lambda: SEVEN[6]['slug'] in pg.url),
          "the link's stay unticked and ticked again: it is back, and the list keeps its six and its day")
    pg.reload()
    check(until(pg, lambda: pg.is_checked(seventh)) and len(checked_stays(pg)) == 7 and stored(pg) == before, 'and after a reload')

    # ---- a full list and a link to a whole collection: one of its houses, ticked on the form, narrows what the link
    #      asks for and needs no room in the list; a second house would, and is refused
    put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
    before = stored(pg)
    pg.goto(BASE + f'/enquire/?stay={COLL["slug"]}')
    click_house(pg, HOUSE)
    check(ticked_house(pg, HOUSE) and pg.is_checked(f'#s-{COLL["slug"]}') and stored(pg) == before and pg.inner_text('[data-list-status]') == ''
          and until(pg, lambda: 'house=' + quote(HOUSE) in pg.url),
          "a full list and a link to a whole collection: one of its houses ticked on the form narrows the link's choice; the list keeps its six")
    click_house(pg, second)
    check(not ticked_house(pg, second) and ticked_house(pg, HOUSE) and stored(pg) == before
          and pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.',
          'a second house of it would need room in the list: refused, as on the buttons')
    pg.reload()
    check(until(pg, lambda: ticked_house(pg, HOUSE)) and not ticked_house(pg, second) and stored(pg) == before, 'and after a reload, the one house')

    def refused_again(one, another, when):
        """The one house unticked, another ticked in its place, then the first ticked again: refused, as without a reload."""
        click_house(pg, one)
        click_house(pg, another)
        click_house(pg, one)
        check(ticked_house(pg, another) and not ticked_house(pg, one) and stored(pg) == before
              and pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.',
              f'{when}: the one house unticked, another ticked in its place, then the first again: refused (a house taken this '
              f'way never becomes the link\'s own)')

    refused_again(HOUSE, second, 'after a reload')
    until(pg, lambda: 'house=' + quote(second) in pg.url and 'house=' + quote(HOUSE) not in pg.url)  # the history entry written
    pg.reload()
    until(pg, lambda: ticked_house(pg, second))
    refused_again(second, HOUSE, 'after a second reload')

    # ---- a full list and a link to one house, or to two houses of one collection: the house the link brought, unticked
    #      and ticked again, comes back without the list, as the link's stay does; after a reload too
    def house_again(names, when):
        """The link's first house unticked and ticked again: back, with no notice; the list keeps its six and its day."""
        what = (f"a full list and a link to {' and '.join(names)}: the link's house unticked and ticked again comes back "
                f'without the list ({when})')
        if not ticked_house(pg, HOUSE):  # not even there to begin with: its list of houses is closed, nothing to click
            check(False, what + ': the house is not ticked to begin with')
            return
        click_house(pg, HOUSE)
        gone = not ticked_house(pg, HOUSE) and until(pg, lambda: 'house=' + quote(HOUSE) not in pg.url)
        click_house(pg, HOUSE)
        check(gone and ticked_house(pg, HOUSE) and stored(pg) == before and pg.inner_text('[data-list-status]') == ''
              and until(pg, lambda: 'house=' + quote(HOUSE) in pg.url), what)  # the history entry written

    for names in ([HOUSE], [HOUSE, second]):
        put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
        before = stored(pg)
        pg.goto(BASE + '/enquire/?' + '&'.join('house=' + quote(n) for n in names))
        house_again(names, 'as the page opens')
        pg.reload()
        until(pg, lambda: ticked_house(pg, HOUSE))
        house_again(names, 'after a reload')

    # ---- the last house of a collection unticked on the form: the form asks for the whole collection, so the list does
    put(pg, [{'stay': COLL['slug'], 'house': HOUSE}, {'stay': HOTEL['slug']}])
    pg.goto(BASE + '/enquire/')
    click_house(pg, HOUSE)
    check(stays_of(pg) == as_set([{'stay': COLL['slug']}, {'stay': HOTEL['slug']}]) and pg.is_checked(f'#s-{COLL["slug"]}')
          and pg.inner_text('[data-list-count]') == '2' and note_of(pg) == 'From your list: 2 stays.',
          'the last house of a collection unticked on the form: the collection, still ticked, is kept whole in the list')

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

    # ---- the list changes in another tab while the form is open: the form follows, and says so with a change event on
    #      the form itself, which does not bubble (the form's e-mail and copy box follow it, when the Worker is on)
    changes = "window.formChanges = []; document.getElementById('enquiry').addEventListener('change', ev => { if (ev.target === ev.currentTarget) window.formChanges.push(ev.bubbles); });"
    pg.evaluate(changes)
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{WHOLE["slug"]}/')
    other.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    check(until(pg, lambda: pg.is_checked(f'#s-{WHOLE["slug"]}') and note_of(pg) == 'From your list: 2 stays.'),
          'a stay kept in another tab is ticked on the open form')
    check(pg.evaluate('window.formChanges') == [False], f'and the form says so: a change event on the form, not bubbling ({pg.evaluate("window.formChanges")})')
    other.goto(BASE + f'/stay/{HOTEL["slug"]}/')
    other.locator(f'.page-head {keep(HOTEL["slug"])}').click()
    check(until(pg, lambda: not pg.is_checked(f'#s-{HOTEL["slug"]}') and note_of(pg) == 'From your list: 1 stay.'),
          'a stay removed in another tab is unticked on the open form')
    check(pg.evaluate('window.formChanges') == [False, False], 'and the form says so again')
    other.close()
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{OTHER_HOTEL["slug"]}/')
    other.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    other.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    pg.wait_for_timeout(300)
    check(pg.is_checked(f'#s-{OTHER_HOTEL["slug"]}'), "a stay the link brought stays ticked when it leaves the list elsewhere")
    check(pg.evaluate('window.formChanges') == [False, False], 'a change of the list that changes nothing on the form says nothing')
    other.close()
    pg.click(f'label[for="s-{OTHER_HOTEL["slug"]}"]')
    check(stays_of(pg) == as_set([{'stay': WHOLE['slug']}]), 'unticking the link\'s stay leaves the list as it is')

    # ---- a stay the list does not hold, unticked on the form: the list keeps even its day. That stay is then the
    #      visitor's choice, no longer the link's: kept and removed elsewhere, it is unticked like any other
    put(pg, [{'stay': WHOLE['slug']}], days_ago=3)
    pg.goto(BASE + f'/enquire/?stay={OTHER_HOTEL["slug"]}')
    before = stored(pg)
    pg.click(f'label[for="s-{OTHER_HOTEL["slug"]}"]')
    pg.wait_for_timeout(300)
    check(stored(pg) == before, f'a stay the list does not hold, unticked on the form: the list keeps even its day ({stored(pg)})')
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{OTHER_HOTEL["slug"]}/')
    other.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    check(until(pg, lambda: pg.is_checked(f'#s-{OTHER_HOTEL["slug"]}')), 'kept in another tab, it is ticked again')
    other.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    check(until(pg, lambda: not pg.is_checked(f'#s-{OTHER_HOTEL["slug"]}')),
          'removed there, it is unticked: the link no longer holds it once the visitor unticked it')
    other.close()

    # ---- the list's stays stay the list's on a page with no note of where they came from: another language (its
    #      link carries them in its address), or a reload after a jump within the page
    put(pg, [{'stay': COLL['slug'], 'house': HOUSE}, {'stay': WHOLE['slug']}, {'stay': HOTEL['slug']}])
    pg.goto(BASE + '/enquire/')
    until(pg, lambda: 'house=' in (pg.get_attribute('.lang-list a[hreflang="es"]', 'href') or ''))
    pg.goto(BASE + pg.get_attribute('.lang-list a[hreflang="es"]', 'href'))
    check(pg.is_checked(f'#s-{HOTEL["slug"]}') and pg.is_checked(f'#s-{WHOLE["slug"]}') and ticked_house(pg, HOUSE)
          and note_of(pg) == 'De tu lista: 3 alojamientos.', f'in Spanish the same ticks, from the list ({note_of(pg)})')
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{COLL["slug"]}/')
    other.locator(keep(COLL['slug'], HOUSE)).click()
    check(until(pg, lambda: not ticked_house(pg, HOUSE) and not pg.is_checked(f'#s-{COLL["slug"]}')),
          'there, a house removed elsewhere is unticked, and its collection with it')
    other.goto(BASE + f'/stay/{WHOLE["slug"]}/')
    other.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    check(until(pg, lambda: not pg.is_checked(f'#s-{WHOLE["slug"]}') and note_of(pg) == 'De tu lista: 1 alojamiento.'),
          'and a stay removed elsewhere is unticked, as on the page it came from')
    pg.click('[data-list-link]')
    state = pg.evaluate('history.state')
    check(pg.url.endswith('#g-stay') and isinstance(state, dict) and state.get('list') == [{'stay': HOTEL['slug']}],
          f'the jump to Where to stay opens a history entry that carries the note ({state})')
    pg.reload()
    other.goto(BASE + f'/stay/{HOTEL["slug"]}/')
    other.locator(f'.page-head {keep(HOTEL["slug"])}').click()
    check(until(pg, lambda: not pg.is_checked(f'#s-{HOTEL["slug"]}')), 'after that jump and a reload, a stay removed elsewhere is unticked too')
    other.close()

    # ---- a house's own link while the list holds its collection whole: the collection leaving the list elsewhere
    #      leaves on the form the house the link asked for, and its collection with it
    put(pg, [{'stay': COLL['slug']}])
    pg.goto(BASE + f'/stay/{COLL["slug"]}/')
    pg.locator(f'a[href*="house={quote(HOUSE)}"]').first.click()
    pg.wait_for_url('**/enquire/**')
    check(pg.is_checked(f'#s-{COLL["slug"]}') and ticked_house(pg, HOUSE) and note_of(pg) == 'From your list: 1 stay.',
          f'"Enquire about this chalet" on {HOUSE}, its collection in the list: the collection and the house are ticked')
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{COLL["slug"]}/')
    other.locator(f'.page-head {keep(COLL["slug"])}').click()
    check(until(pg, lambda: note_of(pg) == '') and pg.is_checked(f'#s-{COLL["slug"]}') and ticked_house(pg, HOUSE),
          'the collection taken out of the list elsewhere: the house the link asked for stays ticked, with its collection')
    other.close()
    pg.reload()
    check(until(pg, lambda: pg.is_checked(f'#s-{COLL["slug"]}') and ticked_house(pg, HOUSE)), 'and after a reload')

    # ---- Back from Where to stay, after a change there: the entry shown takes the form as it is, so a reload keeps it
    put(pg, [{'stay': HOTEL['slug']}])
    pg.goto(BASE + f'/enquire/?stay={OTHER_HOTEL["slug"]}')
    until(pg, lambda: HOTEL['slug'] in pg.url)
    pg.click('[data-list-link]')
    pg.click(f'label[for="s-{OTHER_HOTEL["slug"]}"]')
    until(pg, lambda: OTHER_HOTEL['slug'] not in pg.url)
    pg.go_back()
    check(until(pg, lambda: not pg.url.endswith('#g-stay') and OTHER_HOTEL['slug'] not in pg.url and HOTEL['slug'] in pg.url),
          f'Back from the jump: the address shown follows the form, without the stay unticked after the jump ({pg.url.split("?")[-1]})')
    pg.reload()
    check(until(pg, lambda: checked_stays(pg) == [HOTEL['slug']]), f'and a reload brings back the form as it was left ({checked_stays(pg)})')
    put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
    pg.goto(BASE + '/enquire/')
    until(pg, lambda: 'stay=' in pg.url)
    pg.click('[data-list-link]')
    pg.evaluate('document.getElementById("enquiry").dispatchEvent(new CustomEvent("everflow:sent"))')
    pg.go_back()
    until(pg, lambda: not pg.url.endswith('#g-stay'))
    pg.reload()
    check(until(pg, lambda: checked_stays(pg) == sorted([HOTEL['slug'], WHOLE['slug']])),
          f'sent after the jump, then Back and a reload: the stays just sent are still ticked ({checked_stays(pg)})')

    # ---- sent straight from the page (the Worker, another pull request): the list has done its work
    put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
    pg.goto(BASE + '/enquire/')
    pg.evaluate('document.getElementById("enquiry").dispatchEvent(new CustomEvent("everflow:sent"))')
    check(stored(pg) is None and pg.locator('[data-list-link]').is_hidden() and note_of(pg) == '',
          'after a direct send the list is emptied: no count, no note')
    pg.reload()
    check(until(pg, lambda: checked_stays(pg) == sorted([HOTEL['slug'], WHOLE['slug']])),
          f'a reload after the send finds the stays just sent still ticked ({checked_stays(pg)})')

    # ---- sent while the list changed in another tab: the event says what was sent (the Worker's pull request). That
    #      leaves the list; a stay kept meanwhile stays in it, for the next enquiry. The form shows what was sent, and
    #      from then on the form and the list no longer follow each other
    third = next(p for p in HOTELS if p['place'] not in (HOTEL['place'], WHOLE['place']))
    fourth = next(p for p in HOTELS if p['slug'] not in (HOTEL['slug'], third['slug']))
    put(pg, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
    pg.goto(BASE + '/enquire/')
    pg.evaluate(changes)
    sent = {'stays': [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}], 'destinations': sorted({HOTEL['place'], WHOLE['place']})}
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{third["slug"]}/')
    other.locator(f'.page-head {keep(third["slug"])}').click()  # while the enquiry is on its way
    until(pg, lambda: pg.is_checked(f'#s-{third["slug"]}'))
    pg.evaluate('d => document.getElementById("enquiry").dispatchEvent(new CustomEvent("everflow:sent", {detail: d}))', sent)
    check(stays_of(pg) == as_set([{'stay': third['slug']}]) and pg.inner_text('[data-list-count]') == '1' and note_of(pg) == '',
          f'sent: what was sent leaves the list; a stay kept meanwhile stays in it, for the next enquiry ({stays_of(pg)})')
    check(checked_stays(pg) == sorted([HOTEL['slug'], WHOLE['slug']]) and not pg.is_checked(f'#d-{third["place"]}')
          and all(pg.is_checked(f'#d-{d}') for d in sent['destinations']),
          f'the form shows what was sent: the stay kept meanwhile and its destination are unticked ({checked_stays(pg)})')
    trip = pg.evaluate('() => ["where", "stay"].map(k => document.querySelector("[data-trip-" + k + "]").textContent)')
    sent_places = {pg.get_attribute(f'#d-{d}', 'data-name') for d in sent['destinations']}
    sent_stays = {pg.get_attribute(f'#s-{s}', 'data-name') for s in (HOTEL['slug'], WHOLE['slug'])}
    check(set(trip[0].split(', ')) == sent_places and set(trip[1].split('; ')) == sent_stays, f'"Your trip so far" shows what was sent too ({trip})')
    check(pg.get_attribute('[data-list-link]', 'href') == '/enquire/', 'the header link now opens a new enquiry')
    other.goto(BASE + f'/stay/{fourth["slug"]}/')
    other.locator(f'.page-head {keep(fourth["slug"])}').click()
    check(until(pg, lambda: pg.inner_text('[data-list-count]') == '2') and checked_stays(pg) == sorted([HOTEL['slug'], WHOLE['slug']])
          and note_of(pg) == '' and pg.evaluate('window.formChanges') == [False],
          'a stay kept elsewhere after the send: the header counts it; the form sent does not follow')
    other.close()
    fifth = next(p for p in HOTELS if p['slug'] not in (HOTEL['slug'], WHOLE['slug'], third['slug'], fourth['slug']))
    pg.click(f'label[for="s-{HOTEL["slug"]}"]')
    pg.evaluate(f'document.getElementById("s-{fifth["slug"]}").click()')
    pg.wait_for_timeout(300)
    check(stays_of(pg) == as_set([{'stay': third['slug']}, {'stay': fourth['slug']}]) and pg.is_checked(f'#s-{fifth["slug"]}'),
          f'a stay unticked or ticked on the form sent leaves the list alone ({stays_of(pg)})')
    with pg.expect_navigation():
        pg.click('[data-list-link]')
    check(until(pg, lambda: checked_stays(pg) == sorted([third['slug'], fourth['slug']])) and note_of(pg) == 'From your list: 2 stays.',
          f'the header link: a new enquiry with what is left in the list ({checked_stays(pg)})')

    # ---- within one collection: a house sent leaves the list, another house kept meanwhile stays; the whole collection,
    #      kept meanwhile in place of its houses, leaves it with the house sent
    def sent_now(detail):
        pg.evaluate('d => document.getElementById("enquiry").dispatchEvent(new CustomEvent("everflow:sent", {detail: d}))', detail)

    put(pg, [{'stay': COLL['slug'], 'house': HOUSE}])
    pg.goto(BASE + '/enquire/')
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{COLL["slug"]}/')
    other.locator(keep(COLL['slug'], second)).click()
    until(pg, lambda: ticked_house(pg, second))
    sent_now({'stays': [{'stay': COLL['slug'], 'house': HOUSE}], 'destinations': [COLL['place']]})
    check(stays_of(pg) == as_set([{'stay': COLL['slug'], 'house': second}]) and ticked_house(pg, HOUSE) and not ticked_house(pg, second),
          f'a house sent leaves the list; another house of its collection, kept meanwhile, stays in it ({stays_of(pg)})')
    pg.goto(BASE + '/enquire/')
    other.locator(f'.page-head {keep(COLL["slug"])}').click()
    until(pg, lambda: not ticked_house(pg, second) and pg.is_checked(f'#s-{COLL["slug"]}'))
    sent_now({'stays': [{'stay': COLL['slug'], 'house': second}], 'destinations': [COLL['place']]})
    check(stored(pg) is None and ticked_house(pg, second),
          f'a house sent: the whole collection, kept meanwhile in place of its houses, leaves the list with it ({stored(pg)})')
    put(pg, [{'stay': COLL['slug']}])
    pg.goto(BASE + '/enquire/')
    other.locator(keep(COLL['slug'], HOUSE)).click()  # in the list, the house takes the place of its whole collection
    until(pg, lambda: ticked_house(pg, HOUSE))
    sent_now({'stays': [{'stay': COLL['slug']}], 'destinations': [COLL['place']]})
    check(stored(pg) is None and pg.is_checked(f'#s-{COLL["slug"]}') and not ticked_house(pg, HOUSE),
          f'the whole collection sent: a house of it, kept meanwhile in its place, leaves the list with it ({stored(pg)})')
    other.close()
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

    # ---- a stay the link brought, unticked on the form sent: no longer the link's, in this page's history entry too.
    #      Kept in the list later and the page loaded again, the list ticks it, and unticks it when it leaves the list
    put(pg, [{'stay': HOTEL['slug']}])
    pg.goto(BASE + f'/enquire/?stay={WHOLE["slug"]}')
    sent_now({'stays': [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}], 'destinations': sorted({HOTEL['place'], WHOLE['place']})})
    pg.click(f'label[for="s-{WHOLE["slug"]}"]')
    check(until(pg, lambda: pg.evaluate('history.state && history.state.link') == []) and stored(pg) is None,
          "a stay the link brought, unticked on the form sent: the history entry no longer holds it as the link's; the list stays empty")
    other = ctx.new_page()
    other.goto(BASE + f'/stay/{WHOLE["slug"]}/')
    other.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    pg.reload()
    ticked = until(pg, lambda: pg.is_checked(f'#s-{WHOLE["slug"]}') and note_of(pg) == 'From your list: 1 stay.')
    other.locator(f'.page-head {keep(WHOLE["slug"])}').click()
    check(ticked and until(pg, lambda: not pg.is_checked(f'#s-{WHOLE["slug"]}')) and stored(pg) is None,
          'kept in the list later and the page loaded again: the list ticks it, and unticks it when it leaves the list')
    other.close()
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

    # ---- a full list and a link to a seventh stay, unticked so that six could be sent, then ticked again while the
    #      enquiry was on its way (as the link's, without room): not sent, so the form sent unticks it, and the history
    #      entry no longer holds it as the link's. After a reload with the list full, it needs room like any other
    put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
    pg.goto(BASE + f'/enquire/?stay={SEVEN[6]["slug"]}')
    pg.click(f'label[for="s-{SEVEN[6]["slug"]}"]')
    posted = {'stays': [{'stay': s} for s in checked_stays(pg)],  # what the form sends, as it is sent
              'destinations': pg.evaluate('[...document.querySelectorAll("input[name=destination]:checked")].map(d => d.value)')}
    pg.click(f'label[for="s-{SEVEN[6]["slug"]}"]')
    taken = pg.is_checked(seventh) and until(pg, lambda: pg.evaluate('history.state && history.state.link') == [{'stay': SEVEN[6]['slug']}])
    sent_now(posted)
    check(taken and not pg.is_checked(seventh) and pg.evaluate('history.state.link') == [] and stored(pg) is None
          and SEVEN[6]['slug'] not in pg.url,
          "a link's stay ticked again while the enquiry was on its way, and not sent: the form sent unticks it, and the "
          "history entry no longer holds it as the link's")
    put(pg, [{'stay': p['slug']} for p in SEVEN[:6]], days_ago=2)
    before = stored(pg)
    pg.reload()
    until(pg, lambda: note_of(pg) == 'From your list: 6 stays.')
    pg.evaluate(f'document.getElementById("s-{SEVEN[6]["slug"]}").click()')
    check(not pg.is_checked(seventh) and stored(pg) == before
          and pg.inner_text('[data-list-status]') == 'Your enquiry holds at most 6 stays. Remove one first.',
          'after a reload, with the list full again, it needs room like any other stay: refused')
    pg.evaluate(f'localStorage.removeItem("{KEY}")')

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
    def back_case(br, label, cache):
        c = br.new_context(viewport={'width': 1280, 'height': 900})
        c.add_init_script("window.addEventListener('pageshow', e => { window.__restored = e.persisted; });")
        p = c.new_page()
        errs = []
        p.on('pageerror', lambda e: errs.append(str(e)))
        p.goto(BASE + '/stay/')
        put(p, [{'stay': HOTEL['slug']}, {'stay': WHOLE['slug']}])
        p.goto(BASE + '/enquire/')
        p.fill('#f-name', 'Ana')
        p.locator('#f-name').blur()  # as a click on a link does: a page left with the cursor in a field, Chrome now and then does not keep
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
        check(restored is cache, f'{label}, Back: the page is {how}, as this browser does it')
        check(ok,
              f'{label}, Back ({how}): the form ticks what was added and unticks what was removed ({checked_stays(p)})')
        check(note_of(p) == 'From your list: 2 stays.' and p.inner_text('[data-list-count]') == '2', f'{label}, Back: the note and the header agree')
        check(p.input_value('#f-name') == 'Ana', f'{label}, Back ({how}): what was typed is still there')
        p.click(f'label[for="s-{HOTEL["slug"]}"]')
        check(stays_of(p) == as_set([{'stay': OTHER_HOTEL['slug']}]), f'{label}, Back: the next change on the form keeps what changed elsewhere')
        p.reload()
        check(until(p, lambda: checked_stays(p) == [OTHER_HOTEL['slug']]) and note_of(p) == 'From your list: 1 stay.',
              f'{label}, reload: the same ticks ({checked_stays(p)})')
        check(not errs, f'{label}: no script error ({errs[:1]})')
        c.close()

    back_case(browser, 'Playwright browser', False)  # Playwright turns the back/forward cache off
    # with the cache on, as in a visitor's browser. The headless shell (BROWSER_CHANNEL="", as on GitHub) never keeps a
    # page, whatever the switch: there the full Chromium build stands in, which `playwright install chromium` brings too
    cached = pw.chromium.launch(channel=channel or 'chromium', headless=True, ignore_default_args=['--disable-back-forward-cache'])
    back_case(cached, 'browser with the back/forward cache', True)

    # ---- sent, then a stay kept on another page, then Back to the page as the browser kept it: it still shows what
    #      was sent, and only the header counts the new stay
    c = cached.new_context(viewport={'width': 1280, 'height': 900})
    c.add_init_script("window.addEventListener('pageshow', e => { window.__restored = e.persisted; });")
    p = c.new_page()
    errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto(BASE + '/stay/')
    put(p, [{'stay': HOTEL['slug']}])
    p.goto(BASE + '/enquire/')
    until(p, lambda: 'stay=' in p.url)
    p.evaluate('d => document.getElementById("enquiry").dispatchEvent(new CustomEvent("everflow:sent", {detail: d}))',
               {'stays': [{'stay': HOTEL['slug']}], 'destinations': [HOTEL['place']]})
    p.goto(BASE + f'/stay/{OTHER_HOTEL["slug"]}/')
    p.locator(f'.page-head {keep(OTHER_HOTEL["slug"])}').click()
    p.go_back(wait_until='commit')

    def counted():
        try:
            return p.evaluate('document.readyState') == 'complete' and p.inner_text('[data-list-count]') == '1'
        except Exception:  # the page is still being replaced
            return False
    ok = until(p, counted, 5)
    check(ok and p.evaluate('window.__restored === true') and checked_stays(p) == [HOTEL['slug']] and note_of(p) == '' and not errs,
          f'sent, a stay kept elsewhere, then Back to the page as the browser kept it: it shows what was sent; the header counts '
          f'the new stay ({checked_stays(p)}, {errs[:1]})')
    c.close()
    cached.close()

    # ---- the notice: shown at least five seconds, then gone, its text too, so that a screen reader does not come
    #      across it later; while it shows, the keyboard's focus stops clear of it, and only then
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
    pg = ctx.new_page()
    pg.goto(BASE + '/stay/')

    def bottom():
        return pg.evaluate('getComputedStyle(document.documentElement).scrollPaddingBottom')

    def telling():
        return pg.evaluate('[document.querySelector(".list-toast").classList.contains("is-shown"), document.documentElement.classList.contains("is-telling")]')
    check(bottom() == 'auto', f'no notice: nothing is kept clear at the bottom, Page Down moves a whole window ({bottom()})')
    pg.locator(keep(HOTEL['slug'])).first.click()
    said = pg.locator('[data-list-status]').text_content()
    check(telling() == [True, True] and bottom() == '128px', f'while the notice shows, the focus stops 8rem above the bottom ({bottom()})')
    pg.wait_for_timeout(max(5000, len(said) * 90) - 1000)  # a second of slack for a slow machine
    check(telling() == [True, True], f'just before {max(5, len(said) * 0.09):.1f} seconds the notice still shows')
    check(until(pg, lambda: telling() == [False, False] and pg.locator('[data-list-status]').text_content() == '' and bottom() == 'auto', 2),
          f'then it goes, and its text with it ({pg.locator("[data-list-status]").text_content()!r}); the bottom is free again')
    pg.emulate_media(media='print')
    check(pg.locator('.list-toast').evaluate('t => getComputedStyle(t).display') == 'none', 'printed, the page leaves the notice out')
    pg.emulate_media(media='screen', forced_colors='active')
    pg.locator(keep(HOTEL['slug'])).first.click()
    edge = pg.locator('.list-toast').evaluate('t => { const s = getComputedStyle(t); return [s.borderTopStyle, s.borderTopWidth, s.borderTopColor]; }')
    check(edge[:2] == ['solid', '1px'] and edge[2] not in ('transparent', 'rgba(0, 0, 0, 0)'),
          f'in forced colours (high contrast) the notice keeps a visible border ({edge})')
    ctx.close()

    # ---- a phone keeps the hover on a button after a tap: a stay just let go must not look kept. Not every test browser
    #      keeps it (on Linux the headless shell does not), so the hover is held on here, as a phone holds it
    ctx = browser.new_context(viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg = ctx.new_page()
    pg.goto(BASE + '/stay/')
    check(pg.evaluate('matchMedia("(hover: none)").matches'), 'a touch screen: no hover to rely on, (hover: none)')
    tapped = pg.locator(keep(HOTEL['slug'])).first
    tapped.scroll_into_view_if_needed()
    tapped.tap()
    tapped.tap()
    cdp = ctx.new_cdp_session(pg)
    cdp.send('DOM.enable')
    cdp.send('CSS.enable')
    node = cdp.send('DOM.querySelector', {'nodeId': cdp.send('DOM.getDocument', {'depth': 0})['root']['nodeId'],
                                          'selector': keep(HOTEL['slug'])})['nodeId']
    cdp.send('CSS.forcePseudoState', {'nodeId': node, 'forcedPseudoClasses': ['hover']})

    def look():
        return tapped.evaluate('b => [b.matches(":hover"), getComputedStyle(b).backgroundColor]')
    pg.wait_for_timeout(400)  # past the colour's transition
    check(until(pg, lambda: look() == [True, 'rgba(0, 0, 0, 0)'], 2) and not is_kept(tapped),
          f'touch screen, tapped twice: the button, still "hovered", looks as before, not kept ({look()})')
    cdp.detach()
    ctx.close()

    # ---- on a phone the list's link closes the menu: on the enquiry page it only jumps to Where to stay, which the
    #      open menu would cover
    ctx = browser.new_context(viewport={'width': 390, 'height': 800}, device_scale_factor=2)
    pg = ctx.new_page()
    pg.goto(BASE + '/stay/')
    put(pg, [{'stay': HOTEL['slug']}])
    pg.goto(BASE + '/enquire/')
    pg.click('.menu-toggle')
    check(pg.get_attribute('.menu-toggle', 'aria-expanded') == 'true', '390 px: the menu opens')
    pg.click('[data-list-link]')
    check(pg.get_attribute('.menu-toggle', 'aria-expanded') == 'false' and pg.locator('.site-header.is-open').count() == 0
          and pg.url.endswith('#g-stay'), "390 px, menu open: the list's link closes the menu and leads to Where to stay")
    check(still(pg) and until(pg, lambda: in_view(pg, STAY_TITLE), 2), '390 px: Where to stay shows below the header, nothing over it')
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
