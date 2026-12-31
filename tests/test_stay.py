"""Browser tests for "Where to stay": filters, enquiry links, lightbox button, widths. python tests/test_stay.py <repo root>"""
import functools
import http.server
import json
import os
import re
import sys
import threading
from urllib.parse import parse_qs, unquote, urlparse

from playwright.sync_api import sync_playwright

ROOT = sys.argv[1]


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


def visible_cards(pg):
    return pg.eval_on_selector_all('#stay-grid > .card', 'els => els.filter(e => !e.hidden).length')


def tile(slug):  # the tile of a country, its checkbox in it
    return f'label[for="fp-{slug}"]'


def open_country(pg, slug):
    """The filter Where, the country first: its tile shows its places, unless they show already."""
    if pg.is_hidden(f'#fp-country-{slug}'):
        pg.click(tile(slug))


def until(pg, expression, seconds=3):
    """Wait until the expression holds in the page (wait_for_function evaluates strings, which the site's CSP refuses)."""
    for _ in range(int(seconds * 20)):
        if pg.evaluate(expression):
            return True
        pg.wait_for_timeout(50)
    return False


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get('BROWSER_CHANNEL', 'chrome') or None, headless=True)
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))

    # ---- filters: Where | Type | Guests | Must-haves | Show N stays
    partners = json.load(open(os.path.join(ROOT, 'content', 'partners.json'), encoding='utf-8'))
    stays = [(p, r) for p in partners for r in (p.get('residences') or [None])]
    WHERE = ['lech', 'courchevel', 'laax', 'engelberg', 'megeve', 'kitzbuehel', 'seefeld', 'gstaad', 'berchtesgaden', 'munich', 'alta-badia', 'val-gardena', 'cortina', 'las-lenas']
    COUNTRIES = {'austria': ['lech', 'kitzbuehel', 'seefeld'], 'france': ['megeve', 'courchevel'], 'switzerland': ['laax', 'gstaad', 'engelberg'],
                 'germany': ['berchtesgaden', 'munich'], 'italy': ['alta-badia', 'val-gardena', 'cortina'], 'argentina': ['las-lenas']}
    pg.goto(BASE + '/stay/')
    total = pg.eval_on_selector_all('#stay-grid > .card', 'els => els.length')
    check(total == len(stays), f'every hotel and every house is a card ({total})')
    check(pg.is_visible('[data-filter-bar]') and not pg.is_visible('[data-filter-open]'), 'at 1280 px the bar shows, not the "Filters" button')
    check(visible_cards(pg) == 12 and pg.is_visible('[data-show-more]'), f'twelve stays show at first, then "Show more stays" ({visible_cards(pg)})')
    check(pg.inner_text('[data-filter-count]') == f'{total} stays' and pg.inner_text('.filter-bar [data-filter-show]') == f'Show {total} stays',
          'the count and the button say every stay')
    first = pg.eval_on_selector_all('#stay-grid > .card', 'els => els.slice(0, 14).map(e => e.dataset.place)')
    check(first == WHERE, f'the first fourteen stays: one in each destination, the featured first ({first})')
    order = pg.eval_on_selector_all('#stay-grid > .card', 'els => els.map(e => e.dataset.place)')
    check(order[14:17] == ['lech', 'courchevel', 'megeve'], f'then the destinations with more stays take turns ({order[14:18]})')
    check(pg.eval_on_selector_all('#stay-grid > .card', 'els => els.map(e => e.querySelector(".card-title").textContent)')[14]
          == 'Hotel & Chalet Aurelio', 'and within a destination its partners take turns: Lech\'s second stay is Aurelio, not a second chalet')

    # the panels: one open at a time; Escape, a click outside and "Done" close it
    pg.click('[data-filter-toggle="place"]')
    check(pg.get_attribute('[data-filter-toggle="place"]', 'aria-expanded') == 'true', 'its button says it is open')
    # Where: the country first, then its places
    tabs = pg.eval_on_selector_all('#filter-place .country-tab', 'els => els.map(e => [e.querySelector(".country-name").textContent, e.querySelector(".country-held").textContent, !!e.querySelector("svg.flag")])')
    held = {c: sum(p['place'] in places for p, _ in stays) for c, places in COUNTRIES.items()}
    check([t[0].lower() for t in tabs] == list(COUNTRIES) and [t[1] for t in tabs] == [f'{n} stay' if n == 1 else f'{n} stays' for n in held.values()] and all(t[2] for t in tabs),
          f'Where: a tile per country with stays, with its flag and its number of stays ({tabs})')
    check(pg.locator('#filter-place .country:visible').count() == 0 and pg.locator('#filter-place .place-pick:visible').count() == 0, 'no country is chosen at first, no photo shows')
    grouped = pg.eval_on_selector_all('#filter-place .country', 'els => Object.fromEntries(els.map(f => [f.id.slice(11), [...f.querySelectorAll(".place-pick")].map(e => [e.querySelector("input").value, !!e.querySelector("img")])]))')
    check({c: [x[0] for x in v] for c, v in grouped.items()} == COUNTRIES and all(x[1] for v in grouped.values() for x in v),
          f'each country holds its own places with a stay, each a photo, and nothing else ({ {c: [x[0] for x in v] for c, v in grouped.items()} })')
    pg.click(tile('austria'))
    check(pg.locator('#filter-place .country:visible').count() == 1 and pg.locator('#filter-place .place-pick:visible').count() == 3
          and pg.is_checked('#fp-austria'), 'Austria chosen: its three photos show')
    credit = pg.inner_text('#fp-country-austria [data-credits]')
    check(credit.startswith('Photos: Lech am Arlberg © Florian Lindner · CC BY 2.5;') and 'LAAX' not in credit, f'with their credits in one line, no other country\'s ({credit[:80]})')
    check(pg.inner_text('[data-filter-count]') == f'{held["austria"]} stays' and urlparse(pg.url).query == 'place=austria'
          and pg.inner_text('[data-filter-toggle="place"] [data-filter-value]') == 'Austria', f'and one click on a country shows its stays ({pg.inner_text("[data-filter-count]")})')
    pg.click(tile('switzerland'))
    check(pg.locator('#filter-place .country:visible').count() == 2 and '© LAAX | Mathias Wittwer' in pg.inner_text('#fp-country-switzerland [data-credits]')
          and urlparse(pg.url).query == 'place=austria,switzerland' and pg.inner_text('[data-filter-count]') == f'{held["austria"] + held["switzerland"]} stays',
          f'another country joins it, with its own photos: the stays of both ({pg.inner_text("[data-filter-count]")})')
    pg.check('#fp-laax')
    check(urlparse(pg.url).query == 'place=austria,laax' and pg.inner_text(tile('switzerland') + ' .country-held') == '1 chosen'
          and pg.inner_text('[data-filter-count]') == f'{held["austria"] + 1} stays', 'a place narrows its country, whose tile counts it, and no other')
    tags = pg.eval_on_selector_all('[data-filter-tags] .filter-tag', 'els => els.map(e => e.firstChild.textContent)')
    check(tags == ['Austria', 'Laax'], f'a tag for the country and one for the place ({tags})')
    pg.uncheck('#fp-laax')
    check(urlparse(pg.url).query == 'place=austria,switzerland' and pg.is_visible('#fp-country-switzerland'), 'the place let go: the whole country again, its photos still there')
    pg.check('#fp-laax')
    pg.click(tile('austria'))
    check(pg.is_hidden('#fp-country-austria') and urlparse(pg.url).query == 'place=laax', 'a second click on a country lets it go, with its photos')
    pg.click('#filter-place [data-filter-done]')
    pg.click('[data-filter-tags] .filter-tag >> nth=0')
    check(urlparse(pg.url).query == '' and pg.inner_text('[data-filter-toggle="place"] [data-filter-value]') == 'Any destination',
          'the last place let go by its tag: any destination again, not the country it is in')
    pg.click('[data-filter-toggle="place"]')
    pg.click(tile('germany'))
    pg.check('#fp-berchtesgaden')
    pg.click(tile('germany'))
    check(pg.is_hidden('#fp-country-germany') and not pg.is_checked('#fp-berchtesgaden') and urlparse(pg.url).query == '' and pg.inner_text('[data-filter-count]') == f'{total} stays',
          'a country let go takes the place chosen in it along')
    pg.click(tile('germany'))
    pg.click('#filter-place [data-filter-done]')
    pg.click('[data-stay-result] [data-filter-clear]')
    check(urlparse(pg.url).query == '' and pg.is_hidden('#fp-country-germany'), '"Clear all" lets a country go, too')
    pg.click('[data-filter-toggle="place"]')
    pg.click('[data-filter-toggle="type"]')
    check(pg.is_hidden('#filter-place') and pg.is_visible('#filter-type'), 'one panel open at a time')
    pg.focus('#ft-hotel')  # the focus inside the panel, so that only the script can bring it back
    pg.keyboard.press('Escape')
    check(pg.is_hidden('#filter-type') and pg.evaluate('document.activeElement.dataset.filterToggle') == 'type',
          'Escape closes it and gives the focus back to its button')
    pg.click('[data-filter-toggle="with"]')
    pg.click('h1')
    check(pg.is_hidden('#filter-with'), 'a click outside closes it')
    pg.click('[data-filter-toggle="guests"]')
    pg.click('#filter-guests [data-filter-done]')
    check(pg.is_hidden('#filter-guests'), '"Done" closes it')

    # the control: Lech and Megève, chalet, 10 guests, ski-in/ski-out: six stays. Each click goes to the checkbox itself
    pg.click('[data-filter-toggle="place"]')
    open_country(pg, 'austria')
    pg.check('#fp-lech')
    open_country(pg, 'france')
    pg.check('#fp-megeve')
    pg.click('[data-filter-toggle="type"]')
    pg.check('#ft-chalet')
    pg.click('[data-filter-toggle="guests"]')
    for _ in range(10):
        pg.click('#filter-guests [data-step="1"]')
    pg.click('[data-filter-toggle="with"]')
    pg.check('#fw-ski-in')
    pg.keyboard.press('Escape')
    names = pg.eval_on_selector_all('#stay-grid > .card', 'els => els.filter(e => !e.hidden).map(e => e.querySelector(".card-title").textContent)')
    check(sorted(names) == sorted(['Chalet Mimi', 'Hotel & Chalet Aurelio', 'The Barn', 'Chalet Sun', 'Chalet des Sens', 'Chalet Divinity']),
          f'the control: Lech + Megève, Chalet, 10 guests, Ski-in/ski-out gives Mimi, Aurelio, The Barn, Sun, des Sens, Divinity ({names})')
    check(pg.inner_text('[data-filter-count]') == '6 stays' and pg.inner_text('.filter-bar [data-filter-show]') == 'Show 6 stays', 'the count says 6 stays')
    check(urlparse(pg.url).query == 'place=lech,megeve&type=chalet&guests=10&with=ski-in', f'the address keeps the choice ({urlparse(pg.url).query})')
    values = pg.eval_on_selector_all('[data-filter-value]', 'els => els.map(e => e.textContent)')
    check(values == ['Lech am Arlberg +1', 'Chalet', '10 guests', 'Ski-in/ski-out'], f'each button shows its choice ({values})')
    tags = pg.eval_on_selector_all('[data-filter-tags] .filter-tag', 'els => els.map(e => e.firstChild.textContent)')
    check(tags == ['Lech am Arlberg', 'Megève', 'Chalet', '10 guests', 'Ski-in/ski-out'], f'a tag for every choice ({tags})')
    label = pg.get_attribute('[data-filter-tags] .filter-tag >> nth=1', 'aria-label')
    check(label == 'Remove: Megève', f'a tag says what it removes ({label})')
    pg.click('[data-filter-tags] .filter-tag >> nth=1')
    check(not pg.is_checked('#fp-megeve') and 'place=lech&' in pg.url and pg.evaluate('document.activeElement.firstChild.textContent') == 'Chalet',
          'its × lets the choice go, and the focus moves to the next tag')
    pg.click('[data-stay-result] [data-filter-clear]')
    check(urlparse(pg.url).query == '' and visible_cards(pg) == 12 and pg.inner_text('[data-filter-count]') == f'{total} stays'
          and pg.is_hidden('[data-stay-result] [data-filter-clear]'), '"Clear all" lets every choice go')

    # within Where and Type one of the choices, between the questions and within Must-haves all of them
    def fitting(query):
        pg.goto(BASE + '/stay/?' + query)
        return pg.inner_text('[data-filter-count]')

    def count(test):
        n = sum(1 for p, r in stays if test(p, r if r is not None else p))
        return f'{n} stay' if n == 1 else f'{n} stays'
    check(fitting('type=hotel,apartment') == count(lambda p, x: {'hotel', 'apartment'} & set([x['type']] if isinstance(x['type'], str) else x['type'])),
          'two types: a stay of either')
    check(fitting('with=pool,gym') == count(lambda p, x: {'pool', 'gym'} <= set(x['features'])), 'two must-haves: a stay with both')

    def takes(x):
        return max([int(n) for n in re.findall(r'\d+', str(x.get('guests', '')))] or [0])
    check(fitting('guests=20') == count(lambda p, x: takes(x) == 0 or takes(x) >= 20),
          'guests: the stays that take as many, and those that do not say (a hotel)')
    totals = pg.evaluate('''() => { const n = {}; document.querySelectorAll("#stay-grid > .card").forEach(c =>
        (c.dataset.features || "").split(" ").filter(Boolean).forEach(f => { n[f] = (n[f] || 0) + 1; })); return n; }''')
    check(totals == {'ski-in': 8, 'pool': 36, 'spa': 49, 'hot-tub': 27, 'gym': 27}, f'the must-haves of all stays ({totals})')

    # a country in the address: its stays, its photos open on it, the language menu keeps it
    check(fitting('place=austria,megeve') == count(lambda p, x: p['place'] in ('lech', 'kitzbuehel', 'seefeld', 'megeve')), 'a country and a place of another one: the stays of both')
    pg.click('[data-filter-toggle="place"]')
    check(pg.is_visible('#fp-country-austria') and pg.is_checked('#fp-austria') and pg.is_checked('#fp-megeve')
          and pg.get_attribute('.lang-list a >> nth=3', 'href') == '/de/stay/?place=austria,megeve', 'the link opens Austria, and Megève stays chosen')

    # old addresses, unknown values, nothing that fits
    check(fitting('type=chalet&place=megeve') == '20 stays', 'an old address (?type=chalet&place=megeve) still works: 20 chalets in Megève')
    check(fitting('place=lech&place=megeve') == count(lambda p, x: p['place'] in ('lech', 'megeve')), 'a key may also come twice')
    pg.goto(BASE + '/stay/?type=nonsense&place=atlantis&guests=0&with=sauna')
    check(urlparse(pg.url).query == '' and pg.inner_text('[data-filter-count]') == f'{total} stays', 'unknown values leave the address')
    pg.goto('about:blank')  # a new load: a jump within the same page would not run the script again
    pg.goto(BASE + '/stay/#hotels')
    check('type=hotel' in pg.url and '#hotels' not in pg.url and pg.is_checked('#ft-hotel'), 'an old #hotels link chooses the hotels')
    pg.goto(BASE + '/stay/?type=hotel&place=megeve')
    check(visible_cards(pg) == 0 and pg.is_visible('[data-filter-empty]') and pg.inner_text('[data-filter-count]') == '0 stays', 'no match: the empty note shows')
    href = pg.get_attribute('[data-filter-empty] a', 'href')
    check(href == '/enquire/?destination=megeve&type=hotel', f'the empty note leads to the enquiry with the places and types ({href})')

    # "Show more stays", Back from a stay, another language
    pg.goto(BASE + '/stay/')
    pg.click('[data-show-more]')
    check(visible_cards(pg) == 24 and pg.evaluate('JSON.stringify(history.state)') == '{"shown":24}',
          'twelve more; the history entry keeps the number, and nothing else')
    check(pg.evaluate('document.activeElement.closest(".card") === document.querySelectorAll("#stay-grid > .card")[12]'),
          'the focus goes to the first stay just shown')
    pg.click('#stay-grid > .card >> nth=20 >> .card-link')
    pg.wait_for_url('**/stay/*/**')
    pg.go_back()
    pg.wait_for_url('**/stay/')
    check(visible_cards(pg) == 24, f'Back from a stay: as many stays as before ({visible_cards(pg)})')
    pg.goto(BASE + '/stay/?type=chalet&with=pool')
    links = pg.eval_on_selector_all('.lang-list a', 'els => els.map(e => e.getAttribute("href"))')
    check(links == ['/stay/?type=chalet&with=pool', '/es/stay/?type=chalet&with=pool', '/pt/stay/?type=chalet&with=pool', '/de/stay/?type=chalet&with=pool'],
          f'the language menu keeps the choice ({links})')
    pg.goto(BASE + links[3])
    check(pg.is_checked('#ft-chalet') and pg.is_checked('#fw-pool') and pg.inner_text('[data-filter-count]').endswith('Unterkünfte'),
          f'the German page opens with the same choice ({pg.inner_text("[data-filter-count]")})')

    # what the page keeps is what the privacy policy says (3.4, in English and German): the four filters in the
    # address and, in the history entry, the number of stays shown; in the browser's storage nothing but the visitor's
    # list (3.2), and no cookie. A new filter or a new key in the history entry needs its own words in 3.4.
    pg.goto(BASE + '/stay/?place=lech,megeve&type=chalet&guests=10&with=ski-in')
    kept = pg.evaluate('''() => ({ keys: [...new URLSearchParams(location.search).keys()], state: Object.keys(history.state || {}),
        local: Object.keys(localStorage).filter(k => k !== 'everflow-enquiry-list'), session: Object.keys(sessionStorage), cookie: document.cookie })''')
    check(kept == {'keys': ['place', 'type', 'guests', 'with'], 'state': ['shown'], 'local': [], 'session': [], 'cookie': ''},
          f'the address keeps the four filters, the history entry only the number shown, and nothing else is stored ({kept})')
    for lang in ('', 'es/', 'pt/', 'de/'):
        privacy = open(os.path.join(ROOT, '_site', lang + 'datenschutz.html'), encoding='utf-8').read()
        check('On the “Where to stay” page, the filters you choose (destinations, type of stay, number of guests, must-haves) are kept in the page address' in privacy
              and 'the history entry notes how many stays were shown' in privacy
              and 'Auf der Seite „Unterkünfte“' in privacy and 'die gewählten Filter (Reiseziele, Unterkunftsart, Zahl der Gäste, Ausstattung)' in privacy
              and 'der Verlaufseintrag vermerkt, wie viele Unterkünfte angezeigt wurden' in privacy,
              f'/{lang}datenschutz.html (3.4, English and German) names the filters in the address and the number in the history entry')

    # the house's kicker like a hotel's: type, place, country
    pg.goto(BASE + '/stay/')
    kickers = pg.eval_on_selector_all('#stay-grid > .card', 'els => Object.fromEntries(els.map(e => [e.querySelector(".card-title").textContent, e.querySelector(".card-kicker").textContent]))')
    check(kickers['Chalet Mimi'] == 'Chalet · Oberlech, Austria' and kickers['Chalet Alexandra'] == 'Chalet · Megève, France'
          and kickers['Chalet B'] == 'Chalet · Courchevel 1850, France', f"a house says its place and country ({kickers['Chalet Alexandra']})")

    # keyboard: Tab to Where, Enter opens it, Tab to the first country, Space chooses it, Tab to its first place, Space again
    pg.goto(BASE + '/stay/')
    pg.focus('[data-filter-toggle="place"]')
    for key in ('Enter', 'Tab', ' ', 'Tab', ' '):
        pg.keyboard.press(key)
    check(pg.is_checked('#fp-lech') and 'place=lech' in pg.url, 'keyboard: Enter opens Where, Tab and Space choose Austria, Tab and Space choose Lech')
    passed = []  # what Tab stops at between Lech and the next country
    while len(passed) < 12 and pg.evaluate('document.activeElement.id') != 'fp-france':
        pg.keyboard.press('Tab')
        passed.append(pg.evaluate('document.activeElement.id || document.activeElement.tagName'))
    for key in (' ', 'Tab', ' '):
        pg.keyboard.press(key)
    check(passed[:2] == ['fp-kitzbuehel', 'fp-seefeld'] and set(passed[2:-1]) <= {'A'} and pg.is_checked('#fp-megeve') and 'place=lech,megeve' in pg.url,
          f'keyboard: Tab goes on past the other photos and their credits to France, and into its photos ({passed})')
    pg.focus('#filter-place [data-filter-done]')
    pg.keyboard.press('Tab')
    check(pg.is_hidden('#filter-place') and pg.get_attribute('[data-filter-toggle="place"]', 'aria-expanded') == 'false',
          'keyboard: Tab out of the panel closes it, so it covers nothing the focus goes to')

    # Back within the page (the skip link opens a history entry of its own) keeps the choice in the address
    pg.goto('about:blank')
    pg.goto(BASE + '/stay/')
    pg.focus('.skip-link')
    pg.keyboard.press('Enter')
    check(urlparse(pg.url).fragment == 'main', f'the skip link opens an entry of its own ({pg.url})')
    pg.click('[data-filter-toggle="type"]')
    pg.check('#ft-chalet')
    pg.go_back()
    check(pg.is_checked('#ft-chalet') and urlparse(pg.url).query == 'type=chalet'
          and pg.get_attribute('.lang-list a >> nth=3', 'href') == '/de/stay/?type=chalet',
          f'Back to the entry before the skip link: the address and the language menu keep the choice ({pg.url})')
    pg.reload()
    check(pg.is_checked('#ft-chalet'), 'and a reload then keeps it')

    # guests: the field shows the number the filter uses; typing and the stepper write the address a moment later
    pg.goto(BASE + '/stay/')
    pg.click('[data-filter-toggle="guests"]')
    pg.fill('#f-guests', '150')
    pg.keyboard.press('Tab')
    until(pg, '() => location.search === "?guests=99"')
    check(pg.input_value('#f-guests') == '99', f'150 guests: the field shows 99, the most there is ({pg.input_value("#f-guests")})')
    pg.fill('#f-guests', '0')
    pg.keyboard.press('Tab')
    until(pg, '() => location.search === ""')
    check(pg.input_value('#f-guests') == '' and pg.inner_text('[data-filter-toggle="guests"] [data-filter-value]') == 'Any number',
          '0 guests: the field is empty again, as the filter is')
    box_ = pg.locator('#filter-guests .stepper').bounding_box()
    done = pg.locator('#filter-guests [data-filter-done]').bounding_box()
    check(done['y'] >= box_['y'] + box_['height'], '"Done" sits under the stepper, as in the other panels')

    # the button "Show N stays" never narrows, so the panels under the bar stay where they are
    pg.goto(BASE + '/stay/')
    width0 = pg.locator('.filter-bar [data-filter-show]').bounding_box()['width']
    pg.click('[data-filter-toggle="with"]')
    left0 = pg.locator('#filter-with').bounding_box()['x']
    pg.check('#fw-ski-in')
    check(pg.locator('.filter-bar [data-filter-show]').bounding_box()['width'] >= width0 and pg.locator('#filter-with').bounding_box()['x'] == left0,
          'ticking a must-have: "Show 8 stays" keeps the button\'s width and the panel does not move')

    # the credit line keeps every licence on one line
    licences = pg.eval_on_selector_all('#filter-place [data-credits] a.nowrap', 'els => els.map(e => e.textContent)')
    check('CC BY-SA 4.0' in licences and len(licences) == ''.join(pg.locator('#filter-place [data-credits]').all_text_contents()).count(' · '),
          f'the credit line keeps each licence on one line ({len(licences)})')

    # laptop screens: a panel that opens below the fold comes into view, with its "Done"
    for w, h in ((1366, 768), (1280, 720)):
        lc = browser.new_context(viewport={'width': w, 'height': h}, reduced_motion='reduce')
        lp = lc.new_page()
        lp.goto(BASE + '/stay/')
        for key in ('place', 'with'):
            lp.evaluate('window.scrollTo(0, 0)')
            lp.click(f'[data-filter-toggle="{key}"]')
            lp.wait_for_timeout(100)
            done = lp.locator(f'#filter-{key} [data-filter-done]').bounding_box()
            top = lp.locator(f'[data-filter-toggle="{key}"]').bounding_box()['y']
            header = lp.evaluate('document.querySelector(".site-header").getBoundingClientRect().bottom')
            check(done['y'] + done['height'] <= h and top >= header,
                  f'{w}x{h}: {key} opens in view, "Done" on the screen and its button under the header ({round(done["y"] + done["height"])} <= {h})')
            lp.keyboard.press('Escape')
        lp.evaluate('window.scrollTo(0, 0)')
        lp.click('[data-filter-toggle="place"]')
        open_country(lp, 'austria')
        lp.wait_for_timeout(100)
        done = lp.locator('#filter-place [data-filter-done]').bounding_box()
        top = lp.locator('[data-filter-toggle="place"]').bounding_box()['y']
        check(done['y'] + done['height'] <= h and top >= header, f'{w}x{h}: with the photos of Austria open, too ({round(done["y"] + done["height"])} <= {h})')
        lc.close()

    # Spanish and Portuguese: the longest labels fit their boxes
    for lang, words in (('es', 'Acceso directo a las pistas'), ('pt', 'Acesso direto às pistas')):
        sc = browser.new_context(viewport={'width': 1024, 'height': 900})
        sp = sc.new_page()
        sp.goto(f'{BASE}/{lang}/stay/?with=ski-in,pool')
        fit = sp.evaluate('''() => { const t = document.querySelector('[data-filter-toggle="with"]'), m = t.querySelector('.filter-value-more');
            return !!m && m.getBoundingClientRect().right <= t.getBoundingClientRect().right && m.textContent === '+1'; }''')
        check(fit and sp.inner_text('[data-filter-toggle="with"] .filter-value-name') == words,
              f'{lang} at 1024 px: a long must-have is cut short, its "+1" stays in view')
        sp.click('[data-filter-toggle="guests"]')
        room = sp.evaluate('''() => { const i = document.querySelector('#f-guests'), s = document.createElement('span'), c = getComputedStyle(i);
            s.textContent = i.placeholder; s.style.font = c.font; s.style.position = 'absolute'; document.body.appendChild(s);
            const need = s.getBoundingClientRect().width; s.remove();
            return [need, i.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight)]; }''')
        check(room[0] <= room[1], f'{lang}: the guests field shows its whole placeholder ({round(room[0])} <= {round(room[1])} px)')
        sc.close()

    # below 64rem: a "Filters" button opens the same panels in a sheet; the countries three to a row, their photos two
    for width in (390, 320):
        phone = browser.new_context(viewport={'width': width, 'height': 800}, is_mobile=True, has_touch=True, device_scale_factor=2)
        pp = phone.new_page()
        pp.goto(BASE + '/stay/')
        check(pp.is_visible('[data-filter-open]') and not pp.is_visible('[data-filter-bar]'), f'{width} px: the "Filters" button instead of the bar')
        pp.click('[data-filter-open]')
        check(pp.evaluate('document.querySelector("[data-filter-sheet]").open') and all(pp.is_visible(f'#filter-{k}') for k in ('place', 'type', 'guests', 'with')),
              f'{width} px: the sheet opens with every panel')
        ROWS = """els => { const r = {}; els.filter(e => e.offsetParent).forEach(e => { const y = Math.round(e.getBoundingClientRect().top); r[y] = (r[y] || 0) + 1; });
            return Object.keys(r).sort((a, b) => a - b).map(k => r[k]); }"""
        rows = pp.eval_on_selector_all('#filter-place .country-tab', ROWS)
        check(rows == ([3, 3] if width == 390 else [2, 2, 2]), f'{width} px: the countries in rows that fit ({rows})')
        cut = pp.eval_on_selector_all('#filter-place .country-name, #filter-place .country-held', 'els => els.filter(e => e.getBoundingClientRect().right > e.parentNode.getBoundingClientRect().right - 4).map(e => e.textContent)')
        check(cut == [], f'{width} px: every name and number fits its button ({cut})')
        open_country(pp, 'austria')
        rows = pp.eval_on_selector_all('#filter-place .place-pick', ROWS)
        check(rows == ([3] if width == 390 else [2, 1]), f'{width} px: Austria\'s three photos in rows that fit ({rows})')
        seen = pp.evaluate("""() => { const b = document.querySelector("[data-filter-sheet-body]").getBoundingClientRect();
            return [document.querySelector("#filter-place .country-tab").getBoundingClientRect().top - b.top, b.bottom - document.querySelector("#fp-country-austria .place-pick").getBoundingClientRect().bottom]; }""")
        check(min(seen) >= 0, f'{width} px: the countries and the photos are in view ({seen})')
        check(pp.evaluate('document.documentElement.scrollWidth') <= width and pp.evaluate(
            '(() => { const b = document.querySelector("[data-filter-sheet-body]"); return b.scrollWidth <= b.clientWidth; })()'),
            f'{width} px: nothing wider than the screen, the sheet open')
        pp.click(tile('austria'))  # let go again
        open_country(pp, 'france')
        pp.check('#fp-courchevel')
        foot = pp.locator('.filter-sheet-foot [data-filter-show]')
        check(foot.is_visible() and foot.inner_text() == 'Show 9 stays' and pp.is_visible('.filter-sheet-foot [data-filter-clear]'),
              f'{width} px: "Clear all" and "Show 9 stays" at the foot ({foot.inner_text()})')
        foot.click()
        check(not pp.evaluate('document.querySelector("[data-filter-sheet]").open') and pp.inner_text('[data-filter-n]') == '1'
              and visible_cards(pp) == 9, f'{width} px: "Show 9 stays" closes the sheet; the button counts one choice')
        pp.click('[data-filter-open]')
        pp.keyboard.press('Escape')
        check(not pp.evaluate('document.querySelector("[data-filter-sheet]").open') and pp.is_hidden('#filter-place'), f'{width} px: Escape closes the sheet')
        phone.close()

    # a tablet or a phone held sideways: the countries in one row, and the photos of the one that is open in another
    tab = browser.new_context(viewport={'width': 800, 'height': 900})
    tp = tab.new_page()
    tp.goto(BASE + '/stay/')
    tp.click('[data-filter-open]')
    open_country(tp, 'austria')
    rows = [tp.eval_on_selector_all(q, ROWS) for q in ('#filter-place .country-tab', '#filter-place .place-pick')]
    check(rows == [[6], [3]], f'800 px: the sheet shows the countries in one row and Austria\'s photos in one ({rows})')
    # widening the window with the sheet open: the sheet closes and the focus goes to the bar, not to the hidden button
    tp.focus('#fp-lech')
    tp.set_viewport_size({'width': 1280, 'height': 900})
    until(tp, '() => !document.querySelector("[data-filter-sheet]").open')
    check(tp.evaluate('document.activeElement.dataset.filterToggle') == 'place', 'widening with the sheet open: the focus goes to Where in the bar')
    tab.close()

    # ---- the head of the page (the same three lines as the stays on the home page) and three labels on every card
    pg.goto(BASE + '/stay/')
    head = pg.eval_on_selector_all('.page-head .eyebrow, .page-head h1', 'els => els.map(e => e.textContent.trim())')
    check(head == ['Where we host our guests', 'Lodging tailored to your stay.'], f'the head of /stay/ is the home page\'s ({head})')
    labels = pg.eval_on_selector_all('#stay-grid > .card', 'els => els.map(e => e.querySelectorAll(".chip").length)')
    check(len(labels) == total and set(labels) == {3}, f'every stay card shows three labels ({sorted(set(labels))})')
    pg.goto(BASE + '/')
    labels = pg.eval_on_selector_all('#stay .card', 'els => els.map(e => e.querySelectorAll(".chip").length)')
    check(labels == [3] * 6, f'the six stays on the home page, collections included, show three labels each ({labels})')
    for w, per_row in ((1280, 4), (1100, 2), (800, 2), (390, 1)):  # four cards in a row, two by two below 72rem
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p4 = c.new_page()
        p4.goto(BASE + '/')
        for sid in ('experiences', 'guides'):
            tops = p4.eval_on_selector_all(f'#{sid} .grid > .card', 'els => els.map(e => Math.round(e.getBoundingClientRect().top))')
            check(len(tops) == 4 and tops.count(tops[0]) == per_row, f'home at {w}px: the four {sid} cards, {per_row} to a row ({tops})')
        c.close()

    # ---- Courchevel: every house of the collection is a stay there, and the destination shows the collection
    partners = json.load(open(os.path.join(ROOT, 'content', 'partners.json'), encoding='utf-8'))
    houses = len(next(p for p in partners if p['slug'] == 'chalets-courchevel')['residences'])
    pg.goto(BASE + '/stay/?place=courchevel')
    n = visible_cards(pg)
    check(n == houses, f'Courchevel shows {n} stays, the {houses} houses content/partners.json lists')
    pg.goto(BASE + '/destinations/courchevel/')
    titles = pg.locator('#stay .card-title').all_inner_texts()
    check(titles == ['Chalets in Courchevel'], f'the Courchevel page shows the collection\'s card ({titles})')
    check(pg.locator('#stay .note').count() == 0, 'and no longer the "on request" note')

    # the button lies above the card's link
    pg.goto(BASE + '/stay/?place=megeve')
    btn = pg.locator('#stay-grid > .card:not([hidden]) .card-enquire').first
    btn.click()
    pg.wait_for_url('**/enquire/**')
    check('/enquire/' in pg.url, 'a click on the card\'s button opens the enquiry, not the house')

    # ---- enquiry prefill and message
    pg.goto(BASE + '/stay/chalets-megeve/')
    link = pg.get_attribute('#chalet-cham-louka .card-enquire', 'href')
    pg.goto(BASE + link)
    def ticked(name):
        return pg.eval_on_selector_all(f'#enquiry input[name="{name}"]:checked', 'els => els.map(e => e.value)')
    check(ticked('destination') == ['france', 'megeve'], 'prefill: destination, with its country')
    check(ticked('stay') == ['chalets-megeve'], 'prefill: stay')
    check(ticked('type') == ['chalet'], 'prefill: type')
    check(ticked('house') == ["Chalet Cham Lou'Ka"], f'prefill: house ({ticked("house")})')
    pg.fill('#f-name', 'Test Guest')
    pg.fill('#f-email', 'guest@example.org')
    pg.evaluate('window.__opened = []; window.open = function (u) { window.__opened.push(u); return null; }')
    pg.click('#send-whatsapp')
    url = pg.evaluate('window.__opened.filter(Boolean)[0] || ""')
    text = unquote(parse_qs(urlparse(url).query).get('text', [''])[0])
    check('Type of stay: Chalet' in text and "Where to stay: Chalet Cham Lou'Ka (Chalets in Megève)" in text, 'the WhatsApp message names the type and the house')
    check(text.index('Destination') < text.index('Type of stay') < text.index('Where to stay'), 'the lines come in order')

    pg.goto(BASE + '/enquire/?destination=lech&stay=rote-wand&type=hotel&house=%3Cb%3Ex%3C%2Fb%3E')
    check(ticked('type') == ['hotel'] and ticked('house') == [] and pg.locator('#enquiry b').count() == 0, 'an unknown house value is dropped, never written into the page')
    pg.goto(BASE + '/enquire/?type=castle')
    check(ticked('type') == [], 'an unknown type is ignored')

    # ---- lightbox button
    pg.goto(BASE + '/stay/chalets-megeve/')
    pg.click('#chalet-141 .photo-open >> nth=0')
    check(pg.is_visible('.lightbox-enquire'), 'the full-screen view shows the enquiry button')
    check(pg.inner_text('.lightbox-enquire') == 'Enquire about this chalet', 'its label names the chalet type')
    h = pg.get_attribute('.lightbox-enquire', 'href')
    check('house=Chalet%20141' in h and 'type=chalet' in h, f'it opens the enquiry for that house ({h})')
    pg.keyboard.press('Escape')
    pg.goto(BASE + '/stay/rote-wand/')
    pg.click('.gallery .photo-open >> nth=0')
    check(pg.inner_text('.lightbox-enquire') == 'Enquire about this hotel', 'on a hotel page it names the hotel')
    pg.keyboard.press('Escape')

    # focus on a house's photo strip rings the card
    pg.goto(BASE + '/stay/chalets-megeve/')
    pg.focus('#chalet-141 .gallery-track')
    ring = pg.evaluate('getComputedStyle(document.querySelector("#chalet-141")).outlineStyle')
    check(ring == 'solid', f"focus on the photos of a house rings the card ({ring})")
    # forced colours (high contrast): a chosen type and a chosen destination keep a stronger border
    fc = browser.new_context(viewport={'width': 1280, 'height': 900}, forced_colors='active')
    pf = fc.new_page()
    pf.goto(BASE + '/stay/?type=chalet&place=lech')
    pf.click('[data-filter-toggle="type"]')
    edges = pf.evaluate('["#ft-chalet", "#ft-hotel"].map(s => getComputedStyle(document.querySelector(s).parentNode).borderTopWidth)')
    check(edges[0] == '2px' and edges[1] != '2px', f'forced colours: the chosen type stands out ({edges})')
    pf.click('[data-filter-toggle="place"]')
    edges = pf.evaluate('["#fp-lech", "#fp-kitzbuehel"].map(s => getComputedStyle(document.querySelector(s).parentNode).borderTopWidth)')
    check(edges[0] == '2px' and edges[1] != '2px', f'forced colours: the chosen destination stands out ({edges})')
    edges = pf.evaluate('["austria", "france"].map(s => getComputedStyle(document.querySelector(`label[for="fp-${s}"]`)).borderTopWidth)')
    check(edges[0] == '2px' and edges[1] != '2px', f'forced colours: the chosen country stands out ({edges})')
    fc.close()
    check(not errors, f'no script errors ({errors[:2]})')

    # ---- without the script
    nojs = browser.new_context(java_script_enabled=False, viewport={'width': 1280, 'height': 900})
    p2 = nojs.new_page()
    p2.goto(BASE + '/stay/?type=chalet')
    check(not p2.is_visible('[data-stay-filters]'), 'without the script the filters stay hidden')
    check(p2.eval_on_selector_all('#stay-grid > .card', 'els => els.filter(e => e.offsetParent !== null).length') == total,
          'without the script every stay shows')
    check(not p2.is_visible('[data-show-more]') and not p2.is_visible('[data-stay-result]'), 'without the script: no "Show more stays", no count line')
    nojs.close()

    # ---- widths
    pages = ['/', '/stay/', '/stay/?place=lech,megeve&type=chalet&guests=10&with=ski-in', '/stay/chalets-megeve/', '/stay/pepper-collection/', '/stay/rote-wand/', '/stay/aurelio-lech/',
             '/enquire/', '/es/enquire/', '/pt/', '/destinations/lech/', '/es/destinations/lech/']
    for w in (320, 360, 390, 768, 1024, 1280, 1440):
        c = browser.new_context(viewport={'width': w, 'height': 900})
        p3 = c.new_page()
        for path in pages:
            p3.goto(BASE + path)
            over = p3.evaluate('document.documentElement.scrollWidth - window.innerWidth')
            if over > 0:
                check(False, f'{path} at {w}px scrolls sideways by {over}px')
        c.close()
    print('widths checked')
    browser.close()

print(f'{len(fails)} failures')
sys.exit(1 if fails else 0)
