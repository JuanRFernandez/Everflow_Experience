#!/usr/bin/env python3
"""Site checks on the built site in _site/, run locally (python scripts/build.py, then python scripts/check.py)
and in CI on every pull request.

 1. _site/ is what content/*.json gives (python scripts/build.py --check), and its CNAME is the site's domain.
 2. Every local src/href/srcset/poster/data-src/url() resolves to a file in the repository, and every
    link to an anchor (#x, /page/#x) finds that id on the target page.
 3. Nothing is loaded from a third-party host on page view: no <link>, <script>, <img>, <iframe>,
    <video>, <audio>, <source>, <object> or <embed> with an external URL, and no CSS @import /
    url(http...). Fonts and Leaflet are self-hosted; map tiles load only after "Open the interactive map".
    Every page carries the site's Content-Security-Policy; only the enquiry pages may also connect to the
    form's Worker, once content/site.json sets it.
 4. HTML tags are balanced; every page has one <main> and one <h1>, and its canonical address is its
    own; generated pages carry no inline style, script or event handler (the Content-Security-Policy
    forbids them); every form field has a label; every <img> has alt, width and height.
 5. Images: at most 950 KB, no EXIF or XMP metadata; every photo of a partner, on its own page or given
    for a destination, sits in a <figure> whose caption is one of the partner's credit lines ("© Owner",
    or "Photo courtesy of the owner"; for a destination's photo, the credit content/destinations.json
    names); every credit is in the Impressum. Destination photos shown as a set without a caption each
    (a country's places in the filter Where and in the enquiry's "Where to?") share one line "Photos: …"
    (data-credits); every one of them that has a credit must stand in such a line; a photo of a stay never
    goes without its own caption.
 6. Words: no price anywhere; no book/booking, reserve/reservation, pay/paid/payment/payable,
    commission or "racers" outside the legal pages (in the text, in alt/title/aria-label/placeholder/
    description attributes, in the schema.org data and in the script's texts; in every language in the
    Worker's own texts (its answers)), no reserva, no form of pagar/pagamento and
    no comisión/comissão on the Spanish and Portuguese pages, no buchen/Buchung (compounds and
    buchbar, umbuchen included), reservieren, bezahlen/Zahlung, Kaution, Stornierung or Provision on
    the German pages; no team, coaches or instructors "of ours" (the site shows its host alone and says
    "we"); no regional brand line; German quotes close with “; names that must never appear on the site do not; nothing calls EverFlow "IATA
    accredited", in any language and on no page (it has an IATA TIDS code, which is not an accreditation).
 7. This repository is public: nothing of the hotel library is in it (local configuration, extracted
    text, facts files, our notes on a partner's website or offer, the permission register, internal
    hotel documents), and no text file holds a Drive path, a local path, a Drive link, the address of
    the enquiry spreadsheet's web app (the Worker's secret) or an e-mail address other than the site's own.
 8. sitemap.xml lists exactly the pages that may be indexed; every language version a page names
    (hreflang) exists.
 9. The summary and the catalog for AI agents (llms.txt, api/catalog.json) follow the words of 6; the
    schema.org data of every page is valid JSON with no price or offer in it; the catalog offers
    exactly the choices of the enquiry form, and every address it gives is a page of the site (an
    anchor, an id on it).
Warnings: unreferenced files under assets/img, assets/video, assets/css, assets/js; a text that has
no translation in content/i18n/ yet (the page shows it in English), and a translation no page uses.
Exit code 1 on any failure.
"""
import codecs
import html
import html.parser
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import build  # noqa: E402

SITE_DIR = '_site'  # the built site; a page is checked where it is served from
PAGES = []
for dp, dirs, files in os.walk(SITE_DIR):
    dirs[:] = sorted(dirs)
    for f in sorted(files):
        if f.endswith('.html'):
            PAGES.append(os.path.join(dp, f).replace(os.sep, '/'))
CSS = sorted(os.path.join(dp, f).replace(os.sep, '/') for dp, _, fs in os.walk(f'{SITE_DIR}/assets') for f in fs if f.endswith('.css'))
LEGAL = {f'{SITE_DIR}/{lang}{name}' for lang in ('', 'es/', 'pt/', 'de/') for name in ('impressum.html', 'datenschutz.html')}


def rel(page):
    """The address path of a page of _site/: _site/es/index.html -> es/index.html."""
    return page[len(SITE_DIR) + 1:]

ATTR = re.compile(r'\b(?:src|href|poster|data|data-src)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>"\']+))', re.I)
SRCSET = re.compile(r'\bsrcset\s*=\s*"([^"]*)"', re.I)
URLFN = re.compile(r'url\(\s*(?:"([^"]*)"|\'([^\']*)\'|([^)\s"\']+))\s*\)', re.I)
OG = re.compile(r'<meta\s+property="og:image"\s+content="https://everflowexperience\.com/([^"]+)"', re.I)
EXTERNAL_TAG = re.compile(
    r'<(link|script|img|iframe|video|audio|source|object|embed)\b([^>]*?)\b(?:href|src|poster|data)\s*=\s*["\']?((?:https?:)?//[^"\'\s>]+)',
    re.I | re.S)
EXTERNAL_CSS = re.compile(r'@import\s+(?:url\()?\s*["\']?(?:https?:)?//|url\(\s*["\']?(?:https?:)?//', re.I)
SKIP = ('http://', 'https://', '//', 'mailto:', 'tel:', 'data:', 'javascript:', '#')
MONEY = r'(?:EUR|CHF|USD|GBP|euros?|dollars?|franken|francs?)'
PRICE = re.compile(rf'(?:[€$£]|\b{MONEY})\s?\d|\d[\d.,]*(?:\s?[-–])?\s?(?:[€$£]|{MONEY}\b)', re.I)
PRICE_JS = re.compile(rf'(?:[€£]|\b{MONEY})\s?\d|\d[\d.,]*(?:\s?[-–])?\s?(?:[€£]|{MONEY}\b)', re.I)  # "$1" is code
CODE = re.compile(r'<script\b.*?</script>|<style\b.*?</style>', re.I | re.S)
TAGS = re.compile(r'<[^>]+>')
BOOKING = re.compile(r'\b(?:pre|re|un|over)?book(?:s|ed|ing|ings)?\b|\b(?:pre|un)?reserv(?:e|es|ed|ing|ation|ations)\b'
                     r'|\b(?:pre|re|un|under|over|post)?(?:pay(?:s|ing|ment|ments|able|ables|ers?|ees?|outs?)?|paid)\b'
                     r'|\bpaypal\b|request has been received', re.I)
NOT_SAID = re.compile(r'\bcommissions?\b|\bracers?\b', re.I)  # Juan, 19.10.2026: no commissions, no "racers"
OUR_PEOPLE = re.compile(  # Juan, 24.12.2026: the site shows its host alone and says "we", in every language
    r'\b(?:our|nuestr[oa]s?|noss[oa]s?|unser(?:e[mnrs]?)?)\s+(?:[\w-]+\s+)?'
    r'(?:teams?|coach(?:es)?|instructor(?:e?s)?|equipos?|equipes?|instrutor(?:es)?|skilehrer\w*)\b', re.I)
NOT_SAID_ES_PT = re.compile(  # the same in es/ and pt/: no bookings, no payments (every form of pagar; página,
    # pagoda, pagano and the English "page" of the markup stay out), no commissions
    r'\breserv\w*|\b(?:pre|pré-?)?p[aá]g(?!in|od|an[aoi]|es?\b)\w*|\bcomisi(?:ón|ones)\b|\bcomiss(?:ão|ões)\b', re.I)
NOT_SAID_DE = re.compile(  # the same in de/: no buchen/Buchung, also in compounds (Buchungsanfrage, Hotelbuchung,
    # ausgebucht, Frühbucher), no reservieren/Reservation, no bezahlen/Zahlung (Anzahlung, Vorauszahlung), no Kaution,
    # no Stornierung, no Provision ("Telfs-Buchen" is a place; "Zahlen" alone also means figures, so only the payment
    # forms are caught; Erzählung and Aufzählung are written with ä)
    r'(?<!Telfs-)\b(?:vor|um|zu|dazu|hinzu|nach|mit|über)?buch(?:en|t|te|ten)\b|buchbar|buchung|gebucht|bucher|reservier'
    r'|reservation|bezahl|zahlung'
    r'|\bgezahlt\b|\bzahlbar\b|kaution|stornier|\bstorno|provision|\bkommission', re.I)
ACCREDITED = re.compile(  # IATA's TIDS terms: a TIDS code is no accreditation ("keine IATA-Akkreditierung" may stand)
    r'\bIATA[-\s]+(?:accredited|akkreditiert\w*|acreditad[oa]s?)\b|\baccredited\s+(?:by|with)\s+(?:the\s+)?IATA\b'
    r'|\bvon\s+der\s+IATA\s+akkreditiert|\bacreditad[oa]s?\s+(?:por|pela|pelo|ante)\s+(?:la\s+|a\s+|o\s+)?IATA\b', re.I)
READABLE = re.compile(r'\b(?:alt|title|aria-label|placeholder|content|label|data-title|data-[\w-]*label|data-one|data-many'
                      r'|data-play|data-pause|data-i18n|data-offer)\s*=\s*"([^"]*)"', re.I)  # attributes whose text a visitor sees or hears
ALTERNATE = re.compile(r'<link rel="alternate" hreflang="[^"]+" href="https://everflowexperience\.com(/[^"]*)"')
CANONICAL = re.compile(r'<link rel="canonical" href="https://everflowexperience\.com(/[^"]*)"')
SIZE = re.compile(r'-\d+\.webp$')  # the width suffix of a photo file: laax-800.webp -> laax
REGIONAL = re.compile('bavarian' + r'\s+' + 'alps', re.I)
NEVER = [codecs.decode(w, 'rot13') for w in ('rqra yhkhel', 'rqrayhkhel', 'ubgry qnf gveby', 'enr cvafba')]
DE_QUOTE = re.compile(r'„[^“"]{0,200}"')
PRIVATE = re.compile(  # also our own notes on a partner's website or offer, which the library reads
    r'(^|/)(library\.local\.json|\.library/|assets/Hotels/|facts/)|(^|[/.])facts\.json$|permission[^/]*\.csv$'
    r'|_EFE_[^/]*-(?:Website-Facts|Offer-Text|Owner-Facts)_v\d+\.md$', re.I)
TEXT = ('.html', '.css', '.js', '.mjs', '.md', '.json', '.yml', '.yaml', '.toml', '.txt', '.py', '.svg', '.xml')
INTERNAL = re.compile(  # a Drive folder of the team, a drive-letter path, a Drive link, the enquiry spreadsheet's web app
    r'\b\d\d_[A-Z][A-Z0-9_&-]{2,}|[A-Za-z]:[\\/](?![\\/ ])|(?i:my[ ]drive|meine[ ]ablage|(?:drive|docs|sheets)\.google\.com)'
    r'|script\.google\.com/(?:a/macros/[^/\s]+|macros)/s/[\w-]{20,}')  # its address is the Worker's secret EXEC_URL
MAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}')
CONTROL = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]')  # no text file holds one; a mangled escape would
OWN_MAIL = {'info@everflowexperience.com'}  # an address meant to be public is added here, on purpose
PLACEHOLDER_MAIL = re.compile(r'@example\.(?:org|com|net)$', re.I)  # the reserved domains the tests use for made-up guests
IMG_MAX = 950 * 1024  # scripts/photos.py keeps 800 px under 180 KB, 1600 px under 480 KB, 2400 px under 900 KB
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
CSP_META = re.compile(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">')
SALE = re.compile(r'price|offer', re.I)  # a schema.org property that would state a price or an offer for sale

failures, warnings, referenced = [], [], set()
if build.endpoint() and not build.endpoint().startswith('https://'):  # a local address is for the tests only
    failures.append(f'content/site.json enquiry.endpoint: {build.endpoint()} is not an https address')


def strings(x):
    """Every text of a JSON document, its keys left out."""
    if isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)
    elif isinstance(x, str):
        yield x


def keys(x):
    """Every key of a JSON document, at any depth."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from keys(v)
    elif isinstance(x, list):
        for v in x:
            yield from keys(v)


def courtesy_lines():
    """EverFlow's own courtesy credit lines ("Photo courtesy of …") and their translations: shown without "©"."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    lines = set()
    partners = json.load(open(os.path.join(root, 'content', 'partners.json'), encoding='utf-8'))
    partners = partners['partners'] if isinstance(partners, dict) else partners
    for p in partners:
        credits = [p.get('credit')] + [ph.get('credit') for ph in p.get('photos', [])]
        credits += [ph.get('credit') for r in p.get('residences', []) for ph in r.get('photos', [])]
        lines.update(c for c in credits if c and c.startswith('Photo courtesy'))
    for lang in ('es', 'pt', 'de'):
        words = json.load(open(os.path.join(root, 'content', 'i18n', f'{lang}.json'), encoding='utf-8'))
        lines.update(words[c] for c in list(lines) if c in words)
    return lines


COURTESY = courtesy_lines()


def resolve(page, ref):
    """Path in _site/ a reference points to: /x from the site root, x from the page's folder; dir/ -> dir/index.html."""
    if ref.startswith('/'):
        path = f'{SITE_DIR}/{ref.lstrip("/")}'
    else:
        base = os.path.dirname(page)
        path = os.path.normpath(os.path.join(base, ref)).replace(os.sep, '/')
    if path.endswith('/'):
        path += 'index.html'
    return path


def local_refs(path, text):
    for m in list(ATTR.finditer(text)) + list(URLFN.finditer(text)):
        yield next((g for g in m.groups() if g), '').strip()
    for m in SRCSET.finditer(text):
        for part in m.group(1).split(','):
            if part.strip():
                yield part.strip().split()[0]
    for m in OG.finditer(text):
        yield '/' + m.group(1)


class Page(html.parser.HTMLParser):
    VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.errors, self.ids, self.labels, self.controls = [], [], set(), set(), []
        self.h1 = self.main = 0
        self.inline, self.imgs, self.figure, self.loose = [], [], [], []
        self.credits, self.credit_depth = '', 0  # the text of a line "Photos: …" (data-credits), for photos without a caption

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if self.credit_depth and tag not in self.VOID:
            self.credit_depth += 1
        elif 'data-credits' in d and tag not in self.VOID:
            self.credit_depth = 1
            self.credits += ' '
        if 'id' in d:
            self.ids.add(d['id'])
        if tag == 'h1':
            self.h1 += 1
        if tag == 'main':
            self.main += 1
        if tag == 'label' and d.get('for'):
            self.labels.add(d['for'])
        if tag in ('input', 'select', 'textarea') and d.get('type') not in ('hidden', 'submit', 'button'):
            self.controls.append(d.get('id'))
        if 'style' in d:
            self.inline.append(f'style= on <{tag}>')
        for k in d:
            if k.startswith('on'):
                self.inline.append(f'{k}= on <{tag}>')
        if tag == 'script' and not d.get('src') and d.get('type') != 'application/ld+json':
            self.inline.append('inline <script>')
        if tag == 'style':
            self.inline.append('<style> block')
        if tag == 'figure':
            self.figure.append({'stay': False, 'caption': ''})
        if tag == 'img':
            self.imgs.append(d)
            src = d.get('src') or ''
            if src.startswith('/assets/img/stays/') or SIZE.sub('', src) in GIVEN:  # a partner's photo: its credit under it
                if self.figure:
                    self.figure[-1]['stay'] = src
                else:
                    self.loose.append(src)
            elif SIZE.sub('', src) in DEST_CREDIT and not self.figure:  # a destination's photo without its caption
                self.loose.append(src)
        if tag == 'figcaption' and self.figure:
            self.figure[-1]['in_caption'] = True
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_data(self, data):
        if self.figure and self.figure[-1].get('in_caption'):
            self.figure[-1]['caption'] += data
        if self.credit_depth:
            self.credits += data

    def handle_endtag(self, tag):
        if self.credit_depth:
            self.credit_depth -= 1
        if tag == 'figcaption' and self.figure:
            self.figure[-1]['in_caption'] = False
        if tag == 'figure' and self.figure:
            fig = self.figure.pop()
            if fig['stay']:
                self.stay_figures.append(fig)
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append((tag, self.getpos()))

    stay_figures = None


def parse(text):
    p = Page()
    p.stay_figures = []
    p.feed(text)
    return p


def image_meta(path):
    """True when a JPEG or WebP file carries EXIF or XMP metadata."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return b'EXIF' in data[12:4096] or b'XMP ' in data[12:4096]
    if data[:2] == b'\xff\xd8':
        return b'Exif\x00\x00' in data[:65536] or b'http://ns.adobe.com/xap/1.0/' in data[:65536]
    return False


# ---------------------------------------------------------------- 1. generated pages are current
try:
    out = build.render_all()
    out.update(build.site_files())
except build.BuildError as err:
    failures.append(f'content/: {err}')
    out = {}
for path, text in out.items():
    full = f'{SITE_DIR}/{path}'
    if not os.path.isfile(full) or open(full, encoding='utf-8', newline='').read() != text:
        failures.append(f'{full} is not what content/ gives: run python scripts/build.py')
for path in build.generated_on_disk():
    if out and path not in out:
        failures.append(f'{SITE_DIR}/{path} was generated before but no longer is: run python scripts/build.py')
for code, texts in sorted(build.MISSING.items()):  # the page shows the English text meanwhile
    for s in sorted(texts):
        warnings.append(f'content/i18n/{code}.json: no translation yet for "{s[:70]}"')
for code in sorted(build.I18N):
    for s in sorted(set(build.I18N[code]) - build.USED.get(code, set())):
        warnings.append(f'content/i18n/{code}.json: "{s[:70]}" is no longer on any page; remove it')

for name in ('CNAME', '.nojekyll'):
    if not os.path.isfile(f'{SITE_DIR}/{name}'):
        failures.append(f'{SITE_DIR}/{name} is missing: python scripts/build.py writes it (the domain for GitHub Pages, no Jekyll)')
if os.path.isfile(f'{SITE_DIR}/llms.txt'):  # the summary for AI assistants follows the site's rules too
    summary = open(f'{SITE_DIR}/llms.txt', encoding='utf-8').read()
    for m in list(PRICE.finditer(summary)) + list(BOOKING.finditer(summary)) + list(NOT_SAID.finditer(summary)):
        failures.append(f'{SITE_DIR}/llms.txt says "{m.group(0)}"; no prices, bookings, payments or commissions')
    for m in OUR_PEOPLE.finditer(summary):
        failures.append(f'{SITE_DIR}/llms.txt says "{m.group(0)}"; the site shows its host alone (say we)')
    for m in ACCREDITED.finditer(summary):
        failures.append(f'{SITE_DIR}/llms.txt says "{m.group(0)}"; EverFlow has an IATA TIDS code, not an IATA accreditation')
    for link in re.findall(r'\]\(https://everflowexperience\.com(/[^)]*)\)', summary):
        if not os.path.isfile(resolve(f'{SITE_DIR}/index.html', link.split('#')[0].split('?')[0])):
            failures.append(f'{SITE_DIR}/llms.txt links {link}, which has no page')
if not PAGES:
    failures.append(f'{SITE_DIR}/ holds no pages: run python scripts/build.py first')

partners = json.load(open('content/partners.json', encoding='utf-8'))
credits = {p['slug']: {build.credit_text(c) for c in build.partner_credits(p)} for p in partners}
GIVEN = {}  # a destination's photos given by a partner: the photo's base path -> (the partner, the credit it must show)
for place in build.PLACES:
    for im in [place.get('image') or {}] + place.get('gallery', []):
        if im.get('partner'):
            GIVEN['/' + im['src']] = (im['partner'], build.credit_text(im['credit']))
            credits.setdefault(im['partner'], set()).add(build.credit_text(im['credit']))
DEST_CREDIT = {}  # every destination photo: its base path -> the credit it shows ("© Author · CC BY 2.5"; '' when it has none)
for place in build.PLACES:
    for im in [place.get('image') or {}] + place.get('gallery', []):
        if im.get('src'):
            DEST_CREDIT['/' + im['src']] = (build.credit_text(im['credit']) + (f' · {im["license"]}' if im.get('license') else '')
                                            if im.get('credit') else '')

# ---------------------------------------------------------------- 2-6. every page
parsed = {}
for page in PAGES:
    text = open(page, encoding='utf-8').read()
    parsed[page] = p = parse(text)
    for raw in local_refs(page, text):
        ref = raw.split('?')[0].split('#')[0]
        if not ref or raw.lower().startswith(SKIP):
            continue
        target = resolve(page, ref)
        referenced.add(target)
        if not os.path.isfile(target):
            failures.append(f'{page}: broken reference {raw}')
    for m in EXTERNAL_TAG.finditer(text):
        if m.group(1).lower() == 'link' and re.search(r'rel\s*=\s*["\']?(?:canonical|alternate)\b', m.group(2) + text[m.end():m.end() + 80], re.I):
            continue  # names a page, loads nothing
        failures.append(f'{page}: external <{m.group(1).lower()}> loaded on page view: {m.group(3)}')
    if p.stack or p.errors:
        failures.append(f'{page}: unbalanced tags {p.stack[:5]} {p.errors[:5]}')
    if p.h1 != 1:
        failures.append(f'{page}: {p.h1} <h1> elements (one per page)')
    if p.main != 1:
        failures.append(f'{page}: {p.main} <main> elements (one per page)')
    if build.MARK in text:
        for what in sorted(set(p.inline)):
            failures.append(f'{page}: {what} (the Content-Security-Policy blocks inline code and style)')
        # the site's policy on every page; only the enquiry pages may also send to the form's Worker, once it is set
        point = build.endpoint() if rel(page).endswith('enquire/index.html') else ''
        policy = CSP_META.search(text)
        if not policy or html.unescape(policy.group(1)) != build.csp(build.origin(point) if point else ''):
            failures.append(f'{page}: its Content-Security-Policy is not the site\'s '
                            f'(connect-src: the site{" and " + build.origin(point) if point else " only"})')
    for cid in p.controls:
        if not cid or cid not in p.labels:
            failures.append(f'{page}: form field {cid or "(no id)"} has no <label for>')
    for d in p.imgs:
        for attr in ('alt', 'width', 'height'):
            if attr not in d:
                failures.append(f'{page}: <img src="{d.get("src")}"> has no {attr}')
    shared = ' '.join(p.credits.split())  # the line "Photos: …" of photos shown without a caption each
    for src in p.loose:
        base = SIZE.sub('', src)
        if base.startswith('/assets/img/stays/'):  # a stay's photo: always in its figure, with its own credit under it
            failures.append(f'{page}: photo {src} is shown without a <figure> and its credit')
        elif base not in GIVEN and not DEST_CREDIT.get(base):
            continue  # our own photo of a place: no credit to show
        elif shared and (GIVEN[base][1] if base in GIVEN else DEST_CREDIT[base]) in shared:
            continue
        else:
            want = GIVEN[base][1] if base in GIVEN else DEST_CREDIT.get(base)
            failures.append(f'{page}: photo {src} is shown without a <figure>, and no line "Photos: …" (data-credits) on the page '
                            f'credits it "{want}"')
    for fig in p.stay_figures:
        caption = fig['caption'].strip()
        given = GIVEN.get(SIZE.sub('', fig['stay']))
        slug = given[0] if given else fig['stay'].split('/')[4]
        if not (caption.startswith('©') or caption in COURTESY):
            failures.append(f'{page}: photo {fig["stay"]} has no credit under it ("© Owner" or "Photo courtesy of …")')
        elif given and caption != given[1]:
            failures.append(f'{page}: photo {fig["stay"]} is credited "{caption}", not "{given[1]}" as content/destinations.json says')
        elif slug in credits and caption not in credits[slug] and caption not in COURTESY:
            failures.append(f'{page}: photo {fig["stay"]} is credited "{caption}", which is not a credit line of {slug} in content/partners.json')
    data = []  # the texts of the schema.org data: search engines and assistants read them like the page
    for block in LD.findall(text):
        try:
            found = json.loads(block)
        except ValueError as err:
            failures.append(f'{page}: its schema.org data is not valid JSON ({err})')
            continue
        data += strings(found)
        for k in keys(found):
            if SALE.search(k):
                failures.append(f'{page}: its schema.org data has "{k}"; no prices or offers on the site')
    data = ' ' + ' '.join(data)
    visible = html.unescape(TAGS.sub(' ', CODE.sub(' ', text)))
    for m in PRICE.finditer(html.unescape(CODE.sub(' ', text)) + data):  # attributes count: alt, title, meta
        failures.append(f'{page}: shows a price ("{m.group(0).strip()}"); prices never go on the site')
    for m in ACCREDITED.finditer(html.unescape(TAGS.sub(' ', text))):  # the legal pages too, and the structured data
        failures.append(f'{page}: says "{m.group(0)}"; EverFlow has an IATA TIDS code, not an IATA accreditation')
    if page not in LEGAL:
        readable = visible + ' ' + ' '.join(html.unescape(m.group(1)) for m in READABLE.finditer(CODE.sub(' ', text))) + data
        for m in BOOKING.finditer(readable):
            failures.append(f'{page}: says "{m.group(0)}"; the site takes no bookings and no payments (say plan, arrange, enquire)')
        for m in NOT_SAID.finditer(readable):
            failures.append(f'{page}: says "{m.group(0)}"; the site does not mention commissions or racers')
        for m in OUR_PEOPLE.finditer(readable):
            failures.append(f'{page}: says "{m.group(0)}"; the site shows its host alone (say we)')
    if rel(page).startswith(('es/', 'pt/')) and page not in LEGAL:  # attributes count: the enquiry form's messages are in one
        for m in NOT_SAID_ES_PT.finditer(html.unescape(CODE.sub(' ', text)) + data):
            failures.append(f'{page}: says "{m.group(0)}"; the site takes no bookings and does not mention commissions')
    if rel(page).startswith('de/') and page not in LEGAL:
        for m in NOT_SAID_DE.finditer(html.unescape(CODE.sub(' ', text)) + data):
            failures.append(f'{page}: says "{m.group(0)}"; the site takes no bookings and does not mention commissions')
    for m in ALTERNATE.finditer(text):
        if resolve('index.html', m.group(1)) not in PAGES:
            failures.append(f'{page}: names {m.group(1)} as a language version, but there is no such page')
    canonical = CANONICAL.search(text)
    if canonical and resolve('index.html', canonical.group(1)) != page:
        failures.append(f'{page}: its canonical address is {canonical.group(1)}, another page (built from the wrong source?)')
    for m in DE_QUOTE.finditer(visible):
        failures.append(f'{page}: German quote closed with a straight quote: {m.group(0)[:40]}')

# Anchors (#x on the same page, /page/#x on another) must find their id.
for page in PAGES:
    text = open(page, encoding='utf-8').read()
    for m in re.finditer(r'\bhref\s*=\s*"([^"]*#[^"]+)"', text):
        href = m.group(1)
        if href.lower().startswith(SKIP[:6]):
            continue
        target_ref, anchor = href.split('#', 1)
        target = page if not target_ref else resolve(page, target_ref.split('?')[0])
        if target in parsed and anchor not in parsed[target].ids:
            failures.append(f'{page}: link to #{anchor} on {target}, which has no such id')

# ---------------------------------------------------------------- 9. the catalog for AI agents
CATALOG = f'{SITE_DIR}/api/catalog.json'
catalog = None
if not os.path.isfile(CATALOG):
    failures.append(f'{CATALOG} is missing: run python scripts/build.py')
else:
    try:
        catalog = json.load(open(CATALOG, encoding='utf-8'))
    except ValueError as err:
        failures.append(f'{CATALOG} is not valid JSON ({err})')
if catalog is not None:
    said = ' '.join(strings(catalog))
    for m in list(PRICE.finditer(said)) + list(BOOKING.finditer(said)) + list(NOT_SAID.finditer(said)) + list(ACCREDITED.finditer(said)) + list(OUR_PEOPLE.finditer(said)):
        failures.append(f'{CATALOG} says "{m.group(0)}"; no prices, bookings, payments or commissions, no "IATA accredited", no team of ours')
    for k in keys(catalog):
        if SALE.search(k):
            failures.append(f'{CATALOG} has "{k}"; no prices or offers')
    for address in sorted({m.group(0) for m in MAIL.finditer(said)} - OWN_MAIL):
        if not PLACEHOLDER_MAIL.search(address):  # the made-up traveller of the JSON example: maria@example.org
            failures.append(f'{CATALOG} holds the e-mail address {address}; only the site\'s own address goes in')
    for s in strings(catalog):  # every address it gives is a page of the site, and an anchor an id on that page
        if not s.startswith(build.SITE['url'] + '/'):
            continue
        ref, _, anchor = s[len(build.SITE['url']):].partition('#')
        target = resolve(f'{SITE_DIR}/index.html', ref.split('?')[0])
        if not os.path.isfile(target):
            failures.append(f'{CATALOG} gives {s}, which has no page')
        elif anchor and target in parsed and anchor not in parsed[target].ids:
            failures.append(f'{CATALOG} gives {s}, but {target} has no id {anchor}')
    form = open(f'{SITE_DIR}/enquire/index.html', encoding='utf-8').read() if os.path.isfile(f'{SITE_DIR}/enquire/index.html') else ''
    offered = {}
    for m in re.finditer(r'<input type="checkbox" id="[^"]+" name="([^"]+)" value="([^"]*)"', form):
        offered.setdefault(m.group(1), set()).add(html.unescape(m.group(2)))
    listed = {'destination': {d['slug'] for key in ('destinations', 'countries') for d in catalog.get(key, [])},
              'type': {k['slug'] for k in catalog.get('types', [])},
              'stay': {s['slug'] for s in catalog.get('stays', [])},
              'house': {h['name'] for s in catalog.get('stays', []) for h in s.get('houses', [])},
              'interest': {x['slug'] for x in catalog.get('interests', [])}}
    for key, values in listed.items():
        if values != offered.get(key, set()):
            failures.append(f'{CATALOG}: its {key} values are not those of the enquiry form '
                            f'(only in the catalog: {sorted(values - offered.get(key, set()))[:3]}, '
                            f'only in the form: {sorted(offered.get(key, set()) - values)[:3]})')

# Every credit shown under a photo is listed in the Impressum.
if f'{SITE_DIR}/impressum.html' in parsed:
    imp = html.unescape(open(f'{SITE_DIR}/impressum.html', encoding='utf-8').read())
    for slug, cs in credits.items():
        for c in sorted(cs):
            if c not in imp:
                failures.append(f'impressum.html: the photo credit "{c}" ({slug}) is missing from "Urheberrecht und Bildnachweise"')

for css in CSS:
    text = open(css, encoding='utf-8').read()
    if EXTERNAL_CSS.search(text):
        failures.append(f'{css}: loads a resource from a third-party host (@import / url(http...))')
    for raw in local_refs(css, text):
        ref = raw.split('?')[0].split('#')[0]
        if not ref or raw.lower().startswith(SKIP):
            continue
        target = os.path.normpath(os.path.join(os.path.dirname(css), ref)).replace(os.sep, '/')
        referenced.add(target)
        if not os.path.isfile(target):
            failures.append(f'{css}: broken url() {raw}')

WORKER = [('worker', [], sorted(f for f in os.listdir('worker') if f.endswith('.mjs')))] if os.path.isdir('worker') else []
for dp, _, fs in [*os.walk('assets/js'), *WORKER]:  # the site's script, and the form's Worker (its own file, not a bundle)
    for f in fs:
        p = os.path.join(dp, f).replace(os.sep, '/')
        for m in PRICE_JS.finditer(open(p, encoding='utf-8').read()):
            failures.append(f'{p}: shows a price ("{m.group(0).strip()}"); prices never go on the site')
        texts = ' '.join(re.findall(r"'([^'\n]*)'", open(p, encoding='utf-8').read()))
        if p.startswith('worker/'):  # its texts sit in every kind of quote, and its patterns hold quotes: all of it is read
            texts = open(p, encoding='utf-8').read()
        for m in BOOKING.finditer(texts):
            failures.append(f'{p}: a text of the script says "{m.group(0)}"; the site takes no bookings and no payments')
        for m in NOT_SAID.finditer(texts):
            failures.append(f'{p}: a text of the script says "{m.group(0)}"; the site does not mention commissions or racers')
        for m in [*NOT_SAID_ES_PT.finditer(texts), *NOT_SAID_DE.finditer(texts)] if p.startswith('worker/') else []:
            failures.append(f'{p}: a text of the Worker says "{m.group(0)}"; no bookings, payments or commissions in any language')
        referenced.update(f'{SITE_DIR}/{v}' for v in re.findall(r"'/(assets/vendor/[^']+)'", open(p, encoding='utf-8').read()))

for folder in ('assets/img', 'assets/video', 'assets/css', 'assets/js', 'assets/stays'):
    for dp, _, fs in os.walk(folder):
        for f in fs:
            p = os.path.join(dp, f).replace(os.sep, '/')
            if f'{SITE_DIR}/{p}' not in referenced:
                warnings.append(f'unreferenced asset: {p}')
            if p.startswith('assets/img/') and p.lower().endswith(('.webp', '.jpg', '.jpeg', '.png')):
                if os.path.getsize(p) > IMG_MAX:
                    failures.append(f'{p}: {os.path.getsize(p) // 1024} KB; images stay under {IMG_MAX // 1024} KB (scripts/photos.py)')
                if image_meta(p):
                    failures.append(f'{p}: carries EXIF/XMP metadata; export it with scripts/photos.py')

# ---------------------------------------------------------------- 8. sitemap
if os.path.isfile(f'{SITE_DIR}/sitemap.xml'):
    listed = set(re.findall(r'<loc>https://everflowexperience\.com(/[^<]*)</loc>', open(f'{SITE_DIR}/sitemap.xml', encoding='utf-8').read()))
    for page in PAGES:
        text = open(page, encoding='utf-8').read()
        url = build.url_of(rel(page))
        indexable = 'name="robots" content="noindex' not in text
        if indexable and url not in listed:
            failures.append(f'sitemap.xml: {url} is missing')
        if not indexable and url in listed:
            failures.append(f'sitemap.xml: {url} is noindex but listed')
    for url in listed:
        if resolve('index.html', url) not in PAGES:
            failures.append(f'sitemap.xml: {url} has no page')

# ---------------------------------------------------------------- 7. public repository
try:  # what is tracked, and what "git add -A" would take
    listed = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
                            capture_output=True, check=True).stdout
    tracked = [p for p in listed.decode('utf-8', 'replace').split('\0') if p]
except (OSError, subprocess.CalledProcessError):
    tracked = []
    (failures if os.environ.get('CI') else warnings).append(
        'git is not available: could not check that nothing internal is in the repository')
for path in tracked:
    if PRIVATE.search(path):
        failures.append(f'{path}: belongs outside this public repository')
    if not path.lower().endswith(TEXT) or path.startswith('assets/vendor/') or not os.path.isfile(path):
        continue
    text = open(path, encoding='utf-8', errors='replace').read()
    if CONTROL.search(text):
        failures.append(f'{path}: holds a control character (a mangled escape such as \\201C for a curly quote?)')
    for m in INTERNAL.finditer(text):
        failures.append(f'{path}: names an internal path or link ("{m.group(0)}"); this repository is public')
    for address in sorted({m.group(0) for m in MAIL.finditer(text)} - OWN_MAIL):
        if not PLACEHOLDER_MAIL.search(address):
            failures.append(f'{path}: holds the e-mail address {address}; only the site\'s own address goes in')
    low = text.lower()
    for word in NEVER:
        if word in low:
            failures.append(f'{path}: names a partner that is never named in this repository')
    if REGIONAL.search(text):
        failures.append(f'{path}: uses the old regional brand line; the line is "{build.SITE["line"]}"')

for w in warnings:
    print('WARN', w)
for f in failures:
    print('FAIL', f)
print(f'{len(PAGES)} pages, {len(CSS)} stylesheets, {len(referenced)} local references checked, '
      f'{len(failures)} failures, {len(warnings)} warnings')
sys.exit(1 if failures else 0)
