---
name: hotels
description: Answer questions about the hotels EverFlow works with, put a hotel on the website, or turn a guest's request into an offer, always from the hotel library and with the source of every fact. Use when the user asks what a hotel offers, wants a hotel shown on the site, has received new material from a hotel, or has a request such as "four friends, 4 to 7 February, good skiing".
---

# Hotels: the library, the partner pages, the offers

This repository is public. Three things never enter it: what a hotel pays us, who we talk to
there, and any hotel that has not agreed to be shown. They live outside:

| What | Where | Used for |
|---|---|---|
| The material as the hotels sent it | Drive, one folder per hotel | photos, brochures, guides |
| The library: that material as searchable text | outside this repo, path in `library.local.json` | every answer |
| The permission register | a CSV outside this repo, path in `library.local.json` | what may go on the site |
| Terms, contacts, state of each deal | the partner Sheet and the mail threads | offers, never the site |

## Always first

```
uv run --with pypdf python scripts/library.py status
```

If it lists documents that are new or changed, rebuild before answering:
`uv run --with pypdf python scripts/library.py build --apply`. If `library.local.json` is
missing, copy `scripts/library.example.json` to the repo root as `library.local.json` and ask Juan for the four paths.

## A question about a hotel

1. `python scripts/library.py search <words> [--in <part of the folder or file name>]`.
   All words must stand on the same page. Try the German word too: many guides are bilingual.
2. Read the pages that were found, in the library file, before answering.
3. Answer with the document and the page for every fact.
4. End with what could not be searched for that hotel (`status` lists scans and files that
   were left out). "Not found" is an answer; a guess is not. A price, a payment term or a
   bank detail that turns up in a document is not repeated in an answer.

## A partner on the website

1. `python scripts/library.py permissions`. Go on only if the partner's line says `site: yes`.
   `never` and `no` stop the work: tell Juan what is missing and offer to draft the request.
   The register records the basis (the partner's words in writing, or Juan's decision with its
   date); a decision that is not in the register is not a basis. A partner the register shows
   without its name (the chalets in Megève) is never named in the repository.
2. Write the facts as claim, quote, document and page into a facts file next to the library
   (`facts/<partner>.facts.json`) and run `python scripts/library.py verify <file>`. Every fact
   on the page must pass, or stand on the partner's official website, which the page links.
   Facts that change with the season, and prices, do not go on the page. Facts from a website
   go first into our own note in the partner's Drive folder,
   `YYYY-MM-DD_EFE_<Partner>-Website-Facts_vNN.md` (an offer page: `-Offer-Text_`; what an
   owner tells us: `-Owner-Facts_`), each with its verbatim quote and address. The library reads
   these notes, one page per `## ` section, so `verify` checks them too.
3. Add the partner to `content/partners.json`: `register` (its exact name in the register),
   `place` (a slug in `content/destinations.json`; add the place if it is new), our words for
   `card`, `lead`, `facts`, `why`, the partner's own programme under `arranges`, `provider`,
   `credit` exactly as the register writes it, and `photos`. A hotel also gets `type` (`hotel`,
   or a list such as `["hotel", "chalet"]`, the main one first), and `ski_access` and
   `highlights`, three together: the labels its card shows, chosen to add to the card's
   sentence; and `amenities`, three to eight labels: what the enquiry form shows under its
   photos (pool, spa, restaurant, Kids Club), every must-have of its `features` among them.
   A collection gets three `highlights` that hold for its houses ("Some ski-in/ski-out",
   "Hammam in every chalet"), each backed by a quote per house, and lists its houses under
   `residences`, each with `type` (`chalet` or `apartment`), `where`, the key facts
   `guests`, `bedrooms`, `bathrooms` and `size_m2` (a number, a range such as `12–16`, or
   `about 800`), `ski_access` and `highlights` (three at least: the card shows the first three),
   a one-sentence `card`, a two- or three-sentence `about`, and its photos; a house of more than one type
   names them in `kind` ("Chalet and apartments"), and `renderings: true` marks pictures that
   are renderings (the card and the text say so too). In the facts file such a value
   carries `house`, `field` and `value` next to its quote. A value no document states stays
   out, and so does one the documents contradict; Juan hears about both.
   Every hotel and house also gets `features`, the must-haves the filters of "Where to stay" ask
   for, in this order: `ski-in`, `pool`, `spa` (a sauna, a hammam or a spa), `hot-tub`, `gym`;
   `[]` when it has none, and no `features` on a collection. The build stops when none of the
   stay's own texts (card, labels, description, photo captions) has a word for one of them, but
   it cannot tell whose pool a text names: a pool in the village or a sauna in one apartment of
   the building does not count, so check each one yourself.
4. Photos only when the register says `photos: yes`:
   `uv run --with pillow python scripts/photos.py stay <partner> <name> "<original under the material folder>"`
   (a photo inside a zip: `"<zip>::<member>"`). A photo the partner gives for a destination page:
   `photos.py site "<original>" assets/img/destinations/<name> --partner <partner>`, then `"partner"`
   and its `credit` on the photo in `content/destinations.json`. Four to eight photos: outside, a room, food or
   spa, the surroundings. The script refuses what the register does not allow and writes WebP
   files without metadata, in up to three sizes, into `assets/img/stays/<partner>/` and logs the
   original in the library folder; every photo is shown with its credit line ("© <credit>",
   or a courtesy line such as "Photo courtesy of the owner", which stands without "©"). Once the
   photos stand in `content/partners.json`, `uv run --with pillow python scripts/photos.py small`
   writes the 400 px file of the cover (the first photo of the stay, and of each house) for the
   enquiry form; the build stops without it. The Impressum lists the credit by itself: change
   `impressum_stand` in `content/site.json`.
5. No downloads of partner documents unless the register says `brochure: yes`.
6. The page exists in Spanish, Portuguese and German too (`/es/stay/<partner>/`, ...): its new
   texts, the photos' alt texts included, get their translations in `content/i18n/es.json`,
   `pt.json` and `de.json` in the same pull request (CLAUDE.md rule 8; README → Languages).
   `python scripts/build.py --missing missing.json` lists them.
7. `python scripts/build.py`, `python scripts/check.py`, a look at the pages in a browser at
   full and at phone width (`python -m http.server --directory _site`), then a pull request. One
   partner, one pull request. Add the partner to `docs/HOTEL_MATERIAL.md`.

## An offer for a guest

Two steps.

1. Shortlist two or three hotels from the library and the Sheet, with the reason for each and
   its source. Draft the availability and rate request to each hotel. Juan sends it.
2. When the hotels have answered, draft the proposal for the guest: the hotel's quoted rate
   with its validity date, what is included, what the guest has to decide. The guest books
   through us; the contract is with the hotel.

An offer holds what the hotel quoted for those dates and what it includes; contacts at the
hotel and the terms of agreements stay internal. A rate comes from the hotel's answer for
those dates, never from a brochure or from memory. A hotel whose agreement has ended is not
offered.

## Never

- Send a mail, publish, merge, or change the partner Sheet. Drafts and pull requests only.
- Read folders outside the ones listed in `library.local.json`.
- Put the name or e-mail address of a contact at a hotel, a commission, a rate, a term of an
  agreement, a Drive path or a local path into a file of this repository, a commit message
  or a pull request.
- Invent a fact, a contact or a credit line. Ask.
