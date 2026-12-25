# EverFlow Experience — Website

Static website for [everflowexperience.com](https://everflowexperience.com): tailor-made ski and
mountain trips, hosted across the Alps.
No framework, no server: plain HTML, CSS and JavaScript, generated from the content files by one
small Python script and served by **GitHub Pages**.

`master` is the live site. Change it only through a pull request: on every pull request GitHub
Actions lints, builds, checks and tests the site, and every push to `master` that passes is built
and deployed (`.github/workflows/site.yml`). Nothing generated is committed: the repository holds
the sources, `_site/` is the build.

## Structure

```
├── content/                   # EVERYTHING the site says: edit here
│   ├── site.json              # name, brand line, contact, IATA TIDS code, legal dates, extra photo credits, the Search Console tag
│   ├── pages.json             # texts of home, about, enquiry, how it works, FAQ, the guests' words
│   ├── destinations.json      # countries and places (facts, who / when / how)
│   ├── partners.json          # hotels, chalets, apartments: texts, key facts, photos, credit line, place
│   ├── experiences.json       # the eight experiences
│   ├── guides.json            # the guides: sections, places and hotels they name
│   ├── team.json              # who hosts: the first entry is the host the home page shows
│   ├── i18n/es.json, pt.json, de.json  # Spanish, Portuguese, German: each English text → its translation
│   └── legal/                 # Impressum and Datenschutz texts (German / English)
├── assets/
│   ├── css/everflow.css       # the one stylesheet (tokens in :root)
│   ├── js/everflow.js         # menu, galleries (a photo opens large), stay filters, the visitor's list, enquiry form, click-to-load map, home video
│   ├── fonts/                 # Playfair Display + Public Sans, self-hosted (SIL OFL)
│   ├── vendor/leaflet/        # Leaflet 1.9.4 (BSD-2), loaded only after "Open the interactive map"
│   ├── img/                   # WebP files written by scripts/photos.py
│   │   ├── brand/             # the wordmark (SVG, ink and white) and the icons
│   │   └── stays/<partner>/   # partner photos, each shown with the partner's credit line
│   ├── stays/<partner>/       # partner brochures, unmodified, only with written permission
│   └── video/hero-1080.mp4    # home video, original quality (tablets and larger screens only)
├── brand/                     # source files of the logo: the wordmark as PNG and, traced from it, as SVG (scripts/photos.py brand)
├── scripts/
│   ├── build.py               # content/ → _site/ (standard library only)
│   ├── check.py               # site checks on _site/ and on the repository (also run in CI)
│   ├── photos.py              # original photo → WebP files for the site (needs Pillow)
│   ├── map.py                 # Natural Earth data → assets/img/map/alps.svg, the drawn map of the destinations
│   ├── library.py             # the hotel library (local tool, see CLAUDE.md)
│   └── library.example.json   # the shape of library.local.json (the local paths of the hotel library)
├── tests/                     # browser tests (Playwright): python tests/run.py
├── worker/                    # the enquiry form's Cloudflare Worker, relay to our enquiry spreadsheet (enquiry.mjs, wrangler.toml); off until deployed
├── docs/HOTEL_MATERIAL.md     # which partners are shown, on which basis, with which credit
├── docs/ENQUIRY_ENDPOINT.md   # how to switch the Worker on (and off), and what it keeps
├── .github/workflows/site.yml # lint, build, check, test on every pull request; build and deploy on master
├── requirements-dev.txt       # the tools: Playwright, ruff, Pillow, pypdf
├── pyproject.toml             # the lint settings
├── CLAUDE.md                  # rules for Claude sessions in this repo
├── .claude/skills/hotels/     # the steps for a hotel question, a partner page, an offer
└── _site/                     # THE BUILT SITE (git-ignored): pages, sitemap.xml, robots.txt, llms.txt, api/catalog.json, CNAME, a copy of assets/
```

## Working on the site

1. Once: `pip install -r requirements-dev.txt` and `python -m playwright install chromium`
   (only for the browser tests; the build needs nothing but Python 3.12).
2. Change the text in `content/*.json` (or the layout in `scripts/build.py`, the look in
   `assets/css/everflow.css`).
3. `python scripts/build.py` writes the site into `_site/`.
4. `python scripts/check.py` must end with `0 failures`; `ruff check scripts tests` must be clean.
5. Preview: `python -m http.server --directory _site`, then open http://localhost:8000.
   (Links start with `/`, so opening the files directly does not work.)
6. For a change a visitor can see: `python tests/run.py` (Chrome; with `BROWSER_CHANNEL` set to
   nothing it uses the bundled Chromium, as in CI). `tests/test_enquiry.py` covers the enquiry form
   (its choices, the link in and out, every enquiry link of the site, the checks, the message in
   four languages, time zones, no script, the four steps, the stays that open over it and "Your
   trip so far"),
   `test_guides.py` the guides in three languages, `test_stay.py` "Where to stay" (the order, the
   filters and their address, the phone's sheet, "Show more stays"), `test_review.py` menu,
   galleries, map and the form's messages, `test_lenas.py` Las Leñas, `test_agents.py` what an AI
   agent reads (llms.txt, the catalog, the schema.org data of the stay pages) and the way it takes,
   from the catalog to a filled-in form, `test_shortlist.py` the visitor's list ("Add to my
   enquiry": the buttons, the header count, the form filled in from the list and back, six stays at
   most, the 30 days, what the browser stores, the notice, the phone's menu, a touch screen),
   `test_endpoint.py` the form sending straight to the Worker, which Node runs locally for it with a
   stand-in for the enquiry spreadsheet (`tests/worker_host.mjs`; Node 20 or later on the path);
   every page suite ends with a sideways-scroll check at 320 to 1440 px.
7. A pull request to `master`. The site is deployed from the merge within a few minutes.

A new photo: `uv run --with pillow python scripts/photos.py site <original> assets/img/<folder>/<name>`.
It writes up to three sizes (800, 1600, 2400 px, never larger than the original); the browser picks
the one the screen needs, so phones stay fast and large screens get a sharp photo. Every photo is
logged with its original in the library folder (outside the repo): `photos.py rebuild` redoes them
all, for instance after a change of quality.
A partner's photo: `uv run --with pillow python scripts/photos.py stay <partner> <name> <original>`;
it refuses when the permission register does not allow photos of that partner.
A destination's photo is freely licensed (`credit`, `license`, `source_url`, `license_url` in
`content/destinations.json`) or given by a partner whose register line allows photos: then it is
made with `photos.py site <original> assets/img/destinations/<name> --partner <slug>` (which asks the
register), names the partner (`"partner": "<slug>"`) and carries the partner's `credit`, with no licence.
A photo that also shows small gets one more file, 400 px wide: a destination's (the filter Where on
"Where to stay", the question "Where to?" of the enquiry form) and the cover of every stay and of every
house of a collection (the small cards of the form). `site`, `stay` and `rebuild` write it; for a new
stay run `photos.py small` once it stands in `content/partners.json` (the build stops while one is
missing, and when a destination has no photo). Where the photos of a country's destinations show small,
they share one credit line under them ("Photos: …"); a stay's small photo carries its own.
The wordmark: `uv run --with pillow python scripts/photos.py brand` colours `brand/everflow-wordmark.svg`
for the header and the footer and cuts the icons from the PNG.

A stay (`content/partners.json`) has a `type`: `hotel`, `chalet` or `apartment`, or a list when it
is more than one, the main one first. A house of a collection (`residences`) also has its key facts
(`guests`, `bedrooms`, `bathrooms`, `size_m2`: a number, a range such as `12–16`, or `about 800`),
`ski_access`, up to four `highlights`, a one-sentence `card` and a two- or three-sentence `about`;
every stay card shows three labels, the way to the slopes (`ski_access`) and the `highlights`, chosen
to add to the card's sentence, not to repeat it: a hotel and a collection have exactly three (a
collection's speak for its houses: "Some ski-in/ski-out"), a house at least three (its card shows the
first three, its block on the collection's page all). `amenities`, three to eight labels as short, in the
words of its page, is what a hotel shows under its photos when it opens over the enquiry form; without
it a stay shows `ski_access`, its `highlights` and the must-haves that none of them names (`amenities()`
in `scripts/build.py`). Every value stands in the partner's material
(`library.py verify`); a value that cannot be checked stays out. Every hotel and house also has
`features`, the must-haves the filters ask for, in this order: `ski-in`, `pool`, `spa` (a sauna, a
hammam or a spa), `hot-tub`, `gym`; `[]` when it has none, none on a collection. The build stops when
the key is missing or when none of the stay's own texts (its card and labels, its description, its
photo captions) has a word for it. The word alone does not settle it: a pool in the village or a
sauna in one apartment of the building does not count, and that is for whoever adds the stay to judge.

"Where to stay" shows twelve stays, then "Show more stays". The destinations take turns, the
featured ones first (`where_places()`), and so do the partners within a destination. The bar
above asks four questions, Where (the country first, then its destinations with stays), Type, Guests
and Must-haves, each in a panel of its own (one open at a time; Escape, a click outside and "Done"
close it); below 64rem a "Filters" button opens the same panels in a sheet. A stay shows when it
has one of the destinations chosen and one of the types, all the must-haves chosen, and room for
the guests (a stay without a number of guests stays). The choice lives in the address, which Back
and the language menu keep, and the history entry notes how many stays are shown:

    /stay/?place=lech,megeve&type=chalet&guests=10&with=ski-in,pool

The older `?type=chalet&place=megeve`, `#hotels` and `#chalets` still work. Without script every
stay shows. Every stay has a button that opens the enquiry with the stay filled in
(`/enquire/?destination=…&stay=…&house=…&type=…`).

**The country first.** The filter Where and the question "Where to?" of the enquiry form start with a
tile per country, with its flag and what it holds ("13 stays", "4 places"; `by_country()` in
`scripts/build.py`, `byCountry()` in `assets/js/everflow.js`). A tile is a checkbox. Ticked, it shows
the photos of its places and stands for the whole country until one of them is ticked, which narrows
it; let go, it takes the places ticked in it along. Several countries can be ticked. In both links a
country's slug is a value like a place's (`place=austria`, `destination=austria,megeve`). No photo is
loaded until its country is ticked; without the script every country shows its places. A new country
needs its `lead` in `content/destinations.json`, its flag in `FLAGS` and its ISO code in `COUNTRY_CODE`
(both in `scripts/build.py`).

The enquiry form is built from the same content, as choices a person or an AI agent can read: each
option is a checkbox whose `name` is the key and whose `value` is the slug in `content/` (for a
house, its name). It is meant to take a minute. Four short steps: Where to?, Where to stay, When and
who, Your details; only name and e-mail are required. What few guests need waits until it is asked for
(`extras()` in `assets/js/everflow.js`): the activities are folded up, the dates in words come with "My
dates are flexible", the children's ages with a number of children, the phone with a reply on WhatsApp,
which makes it required when the form goes by e-mail; a link that fills one of them in shows it. A new
question belongs there, or stays out. "Where to?" has every destination, with or without a stay of
ours, under its country, or "Not sure yet". The message and the address name the destinations in the
order of the page.

"Where to stay" shows the stays of the chosen destinations and types as small cards (`stay_pick()`),
none before there is a choice. A card opens over the form, so nothing chosen is lost: a hotel its
photos with what it has under them (`amenities()`), a collection the sheet of its houses
(`house_sheet()`), and a house its photos in turn. The cover shows at once, the other photos come from
the stay's own page. The box on a card, or "Add to my enquiry" under the photos, takes the stay; a stay
without photos opens its page in a new tab. A destination without a listed stay gets "we'll propose
stays that fit".

"Your trip so far" repeats the choices beside the questions from 56rem on, where it stays in view while
the visitor scrolls; a narrower screen has no room for it. The script fills it, so without the script it
stays hidden. "Or write to us directly" (e-mail, WhatsApp, Instagram) follows below the form. A link
fills the form in, with several values per key, comma-separated or repeated:

    /enquire/?destination=zermatt,megeve&type=chalet&interest=ski-coaching&adults=2&dates=late%20February

The keys: `destination` (a country's slug, too), `type`, `stay` and `interest` (slugs); `house` (a
house's name, repeated for more than one); `advise=1`; `date_from` and `date_to` (YYYY-MM-DD);
`flexible=1`; `dates` (free text); `adults`, `children` and `rooms` (numbers); `reply=whatsapp`. The
contact and the children's ages go after `#` (`#name=…&email=…&phone=…&message=…&ages=…`): that part
never reaches a server, and the form takes it out of the address once it has read it. Values are
URL-encoded (a `+` is a space: write a phone's `+` as `%2B`). A value the form does not know is
ignored. While the form is filled in, the address keeps the trip choices (never the contact, free
text or ages), so a reload, the Back button and the language menu keep them. Without the script
every option shows, and a note gives the e-mail address and WhatsApp instead of the send buttons.

A guest's words go into `content/pages.json` under `testimonials` (the quote verbatim, first name,
country, trip and season), only with the guest's written consent, which stays in Drive; the home
page and the enquiry page show them once the list has entries. `content/team.json` holds the host, who
stands on the home page and on /about/; a further entry would follow on /about/, and one without a
`photo` shows its name and role alone. The texts say "we", never "our team" or "our coaches"
(`scripts/check.py` fails on them, in every language).

A guide (`content/guides.json`) is running text plus cards of the places and the hotels and
chalets it names; the destination pages it lists under `related` link to it. A guide states what
the destination and partner pages already state, or plain general knowledge: a new fact about a
hotel goes on its partner page first, checked against the hotel's material. Every guide needs
`name`, `eyebrow`, `h1`, `lead`, `description` and `card` (and may have a shorter `seo_title`), and
exists in Spanish and Portuguese like the home page (its texts in `content/i18n/`).

## Languages

Every page also exists in Spanish (`/es/`, Latin American Spanish) and Portuguese (`/pt/`,
Brazilian), for the guests and agencies who write from Argentina and Brazil, and in German (`/de/`):
the home page, the destinations, where to stay with every partner page, the experiences, the guides,
about and the enquiry form. The legal pages hold their German and English text in every language;
only the header and footer around it change. The language menu in the header (a globe: English,
Español, Português, Deutsch) leads to the same page in each language; only the page for a wrong
address (`404.html`, one for the whole site) is English, and its menu leads to each home page. A
link on a page in one language never leads to a page in another (`tests/test_languages.py`).

The Spanish and Portuguese home pages have a section for guests from Brazil and Argentina (coaching
in Portuguese and Spanish, the flights, Las Leñas, the guide written for them), right after the hero;
the English and German home pages leave it out. The guide itself is in every language.

The intro of the home page is one short line on what we arrange, then who hosts. The line names the
services one by one and promises no package; "the Alps and beyond" stands for every place, and a country
is named there once it has a page. The line is also the description of the page in a search result and in
the preview of a shared link.

The home page shows first the six destinations `featured` in `content/destinations.json`, and the
featured experiences four to a row (two by two on a tablet), like the four guides. "Destinations"
lists the countries in the order of the file and, within each, the places with a stay of ours first.

For AI assistants and agents, built from the content like the pages and in English:
`_site/llms.txt` sums the site up, and says first how to request a proposal (the form, the link
that fills it in with its keys, the contact after `#`) and what happens next; its texts are in
`content/pages.json` under `agents`. `_site/api/catalog.json` lists every choice of the enquiry form
(the countries, the destinations, the stays with the houses of a collection, the types, the
activities), each with the value the link takes, its page and its own enquiry link, and the keys of the link
(`ENQUIRY_QUERY`, `ENQUIRY_HASH`, `ENQUIRY_ENCODING` and the example in `scripts/build.py`, which
follow `assets/js/everflow.js`; the example has no fixed date, so it never goes stale). Every stay
page carries schema.org data in its language, saying only what that page shows: a `Hotel` or a
`LodgingBusiness` (a house of apartments) in its destination, or for a collection the list of its
houses (`House`, `Apartment`) with the figures, labels and text of their cards, since a collection is
no business of that name; a photo carries the credit line the page shows under it (`creditText`).
The home page carries the `TravelAgency`. Once the form's Worker is switched on (`"endpoint"` in
`content/site.json`, docs/ENQUIRY_ENDPOINT.md), llms.txt and the catalog also say how an agent sends the
enquiry itself as JSON, in the data contract v2 of our enquiry spreadsheet (`ENQUIRY_V2` in `scripts/build.py`;
the form sends the same). None of it gives a price:
`scripts/check.py` fails on a price or offer in the schema.org data and in the catalog, and when the
catalog's values are not exactly those of the form.

`content/i18n/es.json`, `pt.json` and `de.json` map each English text of the pages to its translation.
A new or changed English text has no translation until it is added: the page shows it in English
meanwhile, and `scripts/check.py` warns. To add the missing ones:

1. `python scripts/build.py --missing missing.json` lists them (`missing.json` is a scratch file;
   do not commit it).
2. Translate them with DeepL (target `ES-419`, `PT-BR` and `DE`; German addresses the reader with
   "Sie"), then check the output against the rule
   for place names: a city, region, range or lake with a living exonym takes it (Múnich / Munique,
   Zúrich / Zurique, Ginebra / Genebra, Baviera, el Tirol, Saboya / Saboia, Engadina, los Dolomitas /
   as Dolomitas, los Andes); a resort, village, lift, ski area or brand keeps its local name (Lech am
   Arlberg, Zermatt, Megève, Kitzbühel, Garmisch-Partenkirchen, Cortina d'Ampezzo, Ski Arlberg,
   Les 3 Vallées). St. Moritz and Las Leñas stay as they are in every language.
   German takes München, Zürich, Genf, Mailand, Venedig, Tirol, Savoyen, Engadin, die Dolomiten.
   `{name}`-style placeholders, `[links](/…)` and numbers stay unchanged; Spanish, Portuguese and
   German write thousands with a point (1.300 m) and decimals with a comma (1,5 horas).
3. Add them to the files, then `python scripts/build.py` and `python scripts/check.py`.

A translation that no page uses any more is a warning too: remove it. The Spanish, Portuguese and
German pages follow the same wording rules as the English ones: `scripts/check.py` fails on
reserva/reservar, pago/pagamento and comisión/comissão there, and on buchen/Buchung (also in
compounds and related forms such as Buchungsanfrage, ausgebucht, buchbar or umbuchen), reservieren,
bezahlen/Zahlung, Kaution, Stornierung and Provision on the German pages.

## Rules the site follows

- **Zero third-party requests on page load.** Fonts, scripts, photos and the video are served
  from this repo; a Content-Security-Policy on every page enforces it in the browser. The only
  external request is the map tiles (OpenStreetMap), and only after the visitor clicks "Open the
  interactive map"; the map shown first is drawn from Natural Earth data and served from this repo. No cookies, no tracking, no cookie banner.
  The one thing the site keeps in the browser is the visitor's list ("Add to my enquiry", localStorage): only the
  stays and the day of the last change, no identifier, at most six (on the form as on the buttons), deleted after
  30 days without a change (privacy policy 3.2). The enquiry form follows it while it exists and never starts one
  by itself; a stay that is no longer on the site leaves it when the form opens. The enquiry page's history entry
  (history.state) notes which ticks the link brought and which the list did, so a reload or Back keeps them apart;
  the one of "Where to stay" notes how many stays are shown, so Back returns to the same list. The privacy policy
  (3.4) describes both, with what each page keeps in its address. `tests/test_stay.py` checks what 3.4 says about
  "Where to stay", and that the page, opened with all four filters, keeps only their keys in its address, only the
  number shown in its history entry (also after "Show more stays") and nothing of its own in the browser's storage;
  a new filter or a new key in the history entry needs its own words in 3.4.
- **Partner photos carry their owner's credit.** Every photo of a hotel or chalet sits in a
  figure with its credit line under it ("© <owner>", or a courtesy line such as "Photo courtesy
  of the owner"), and every credit line is listed in the Impressum, also for a destination's
  photos a partner gave us. The small destination photos in the filters of "Where to stay" and on
  the enquiry form share one line per country ("Photos: …") that carries each one's credit.
  `scripts/check.py` fails otherwise.
- **No prices, no booking or payment on the site.** The enquiry form opens the visitor's own
  e-mail or WhatsApp with the message ready; nothing is stored but the visitor's list in their browser.
  Once the Worker in `worker/` is switched on, the form sends the enquiry through it to our enquiry
  spreadsheet; the Worker keeps nothing (docs/ENQUIRY_ENDPOINT.md). `scripts/check.py` fails on a
  price, or on booking, reservation or payment wording (in the text, in labels and alt texts, in the
  script's texts and in the Worker's).
- **Legal pages stay current.** A change of address, tax status, tool or provider goes into
  `content/legal/` together with a new date in `content/site.json`.
- **The repository is public, the hotel library is not.** The material the partners sent, its
  searchable text and the permission register live outside the repository; `scripts/check.py`
  fails if one of those files is in it, or if a text file holds a Drive path, a local path or
  an e-mail address other than the site's own (the tests' made-up guests use `example.org`).

## Checks and deployment

`python scripts/check.py` (also in GitHub Actions on every pull request and push to `master`):
`_site/` is what the content gives (and carries `CNAME` and `.nojekyll`), every link, image and
anchor resolves, nothing loads from another host, every page carries the site's Content-Security-Policy
(only the enquiry pages may also connect to the form's Worker, once it is set), every page has one `<h1>` and labelled form
fields, images are under 950 KB without metadata, partner photos are credited, the sitemap is
complete, every language version a page names exists, no text file holds a control character,
and nothing internal is in the repository. It warns about texts without a translation and
translations nothing uses.

`.github/workflows/site.yml` runs, on every pull request and every push to `master`: `ruff`,
`scripts/build.py`, `scripts/check.py` and `tests/run.py` (Chromium). A push to `master` that
passes is deployed to GitHub Pages from the built `_site/` (Pages source: GitHub Actions). The
domain comes from `content/site.json`; the build writes it into `_site/CNAME`.
