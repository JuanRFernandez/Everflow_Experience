/* EverFlow Experience: the one script of the site. No dependencies; Leaflet is loaded only
   after the visitor clicks "Open the interactive map". Every page works without this script. */
(function () {
  'use strict';

  function $(sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); }
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- old one-page links (/#experiences ...) lead to the new pages ---------- */
  var LEGACY = {
    '#experiences': '/experiences/', '#reach': '/destinations/', '#stay': '/stay/', '#meet': '/about/#team',
    '#about': '/about/', '#contact': '/enquire/'
  };
  if ((location.pathname === '/' || location.pathname === '/index.html') && LEGACY[location.hash] &&
      !document.getElementById(location.hash.slice(1))) {
    location.replace(LEGACY[location.hash]);
  }
  if (location.pathname === '/experiences/' && location.hash === '#hotels-and-chalets') {
    location.replace('/stay/');  // hotels and chalets were an experience until 21.10.2026; they have their own pages
  }

  /* ---------- a destination's photo (the filter Where, the enquiry's "Where to?"): its checkbox sits in a corner, so
     when the keyboard brings the focus there, the whole photo comes into view ---------- */
  document.addEventListener('focusin', function (ev) {
    var box = ev.target;
    if (!box.matches || !box.matches('.place-pick input')) return;
    try { if (!box.matches(':focus-visible')) return; } catch (err) { /* an older browser: show it anyway */ }
    box.parentNode.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });

  /* ---------- mobile menu ---------- */
  function initMenu() {
    var header = $('.site-header');
    var toggle = $('.menu-toggle');
    if (!header || !toggle) return;
    function set(open) {
      header.classList.toggle('is-open', open);
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    toggle.addEventListener('click', function () { set(toggle.getAttribute('aria-expanded') !== 'true'); });
    header.addEventListener('focusout', function (ev) {  // the keyboard left the menu: it closes, so it covers nothing
      if (header.classList.contains('is-open') && ev.relatedTarget && !header.contains(ev.relatedTarget)) set(false);
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Escape' || !header.classList.contains('is-open')) return;
      var inside = header.contains(document.activeElement);
      set(false);
      if (inside) toggle.focus();  // never pulls the focus out of a form field
    });
    // a link chosen closes the menu: on the enquiry page the list's link only jumps to Where to stay, which it would cover
    $$('#site-nav a, [data-list-link]').forEach(function (a) { a.addEventListener('click', function () { set(false); }); });
  }

  /* ---------- the language menu: a <details>; it also closes on Escape, on a click elsewhere and when the focus
     leaves it, so the open list never covers what the keyboard reaches next ---------- */
  function initLangMenu() {
    var menu = $('.lang-menu');
    if (!menu) return;
    document.addEventListener('click', function (ev) {  // a click elsewhere, or a language chosen: on the legal pages
      // English and Deutsch jump within the same page, so the list would otherwise stay open over the text
      if (menu.open && (!menu.contains(ev.target) || ev.target.closest('.lang-list a'))) menu.open = false;
    });
    menu.addEventListener('focusout', function (ev) {
      if (menu.open && ev.relatedTarget && !menu.contains(ev.relatedTarget)) menu.open = false;
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Escape' || !menu.open) return;
      var inside = menu.contains(document.activeElement);
      menu.open = false;
      if (inside) $('summary', menu).focus();  // never pulls the focus out of a form field
    });
  }

  /* ---------- galleries: counter "01 / 06" (or "01–03 / 06" when three fit) and previous / next ---------- */
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function initGallery(g) {
    var track = $('.gallery-track', g);
    var items = $$('.gallery-item', g);
    var controls = $('.gallery-controls', g);
    var count = $('.gallery-count', g);
    var prev = $('[data-prev]', g);
    var next = $('[data-next]', g);
    if (!track || items.length < 2 || !controls) return;
    controls.hidden = false;
    var first = 0;      // the first photo or card fully in view
    var aim = null;     // where a click is scrolling to, so quick clicks add up
    var settle = null;
    function inView() {
      var box = track.getBoundingClientRect();
      var from = -1, to = -1, near = 0;
      items.forEach(function (it, i) {
        var r = it.getBoundingClientRect();
        if (r.left >= box.left - 2 && r.right <= box.right + 2) { if (from < 0) from = i; to = i; }
        if (Math.abs(r.left - box.left) < Math.abs(items[near].getBoundingClientRect().left - box.left)) near = i;
      });
      return from < 0 ? [near, near] : [from, to];  // an item wider than the track: the one at its left edge
    }
    function update() {
      var v = inView();
      first = v[0];
      count.textContent = (v[0] === v[1] ? pad(v[0] + 1) : pad(v[0] + 1) + '–' + pad(v[1] + 1)) + ' / ' + pad(items.length);
      var left = track.scrollLeft;
      prev.setAttribute('aria-disabled', first === 0 && left <= 4 ? 'true' : 'false');  // not disabled: the focus stays
      next.setAttribute('aria-disabled', v[1] === items.length - 1 || left + track.clientWidth >= track.scrollWidth - 4 ? 'true' : 'false');
    }
    function off(button) { return button.getAttribute('aria-disabled') === 'true'; }
    function go(i) {
      aim = Math.max(0, Math.min(items.length - 1, i));
      var max = track.scrollWidth - track.clientWidth;
      track.scrollTo({ left: Math.min(max, items[aim].offsetLeft - track.offsetLeft), behavior: reduceMotion ? 'auto' : 'smooth' });
    }
    prev.addEventListener('click', function () { if (!off(prev)) go((aim === null ? first : aim) - 1); });
    next.addEventListener('click', function () { if (!off(next)) go((aim === null ? first : aim) + 1); });
    var ticking = false;
    track.addEventListener('scroll', function () {
      window.clearTimeout(settle);
      settle = window.setTimeout(function () { aim = null; update(); }, 200);  // the scroll has come to rest
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(function () { ticking = false; update(); });
    }, { passive: true });
    window.addEventListener('resize', update);
    update();
  }

  /* ---------- home video: only on wide screens, without reduced motion or data saving ---------- */
  function initVideo() {
    var media = $('.hero-media[data-src]');
    var button = $('.video-toggle');
    if (!media || !button || reduceMotion) return;
    var net = navigator.connection || {};
    if (net.saveData || (net.effectiveType && net.effectiveType !== '4g')) return;  // a slow or metered connection: the photo stays
    if (!window.matchMedia('(min-width: 48rem)').matches) return;
    var video = document.createElement('video');
    video.muted = true;
    video.loop = true;
    video.playsInline = true;
    video.setAttribute('playsinline', '');
    video.setAttribute('aria-hidden', 'true');
    video.preload = 'metadata';  // play() fetches the rest, after the page has loaded
    video.src = media.getAttribute('data-src');
    video.addEventListener('canplay', function () {
      var img = $('img', media);
      media.insertBefore(video, img);
      if (img) img.hidden = true;
      button.hidden = false;
    }, { once: true });
    var p = video.play();
    if (p && p.catch) p.catch(function () {});
    var pauseLabel = button.getAttribute('data-pause') || 'Pause video';
    var playLabel = button.getAttribute('data-play') || 'Play video';
    button.addEventListener('click', function () {
      if (video.paused) { video.play(); button.textContent = pauseLabel; }
      else { video.pause(); button.textContent = playLabel; }
    });
  }

  /* ---------- the WhatsApp links say which page the visitor writes from ---------- */
  function initWhatsAppLinks() {
    var footer = $('.site-footer');
    var greeting = footer && footer.getAttribute('data-wa-greeting');
    if (!greeting) return;
    var text = encodeURIComponent(greeting.replace('{page}', location.pathname));
    $$('a[href^="https://wa.me/"]').forEach(function (link) {
      if (link.href.indexOf('?') === -1) link.href += '?text=' + text;
    });
  }

  /* ---------- the visitor's list for one enquiry ("Add to my enquiry"): the stays they keep, in this browser only
     (localStorage, no cookie), until the enquiry page fills them in. It holds the stays and the day of the last change,
     nothing else and no identifier; at most six stays, as one enquiry takes; on the first visit 30 days after the last
     change it is deleted. Nothing of it leaves the browser unless the visitor sends the enquiry. ---------- */
  var LIST_KEY = 'everflow-enquiry-list', LIST_MAX = 6, LIST_DAYS = 30;
  var showList = function () {};  // set by initKeep: the buttons and the header follow the list
  function localDay() { var d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function listStore() {  // null where the browser keeps nothing (storage blocked): then there is no list at all
    try { var s = window.localStorage; s.getItem(LIST_KEY); return s; } catch (err) { return null; }
  }
  function sameStay(x, y) { return x.stay === y.stay && (x.house || '') === (y.house || ''); }
  function has(items, k) { return items.some(function (x) { return sameStay(x, k); }); }
  function readList() {
    var s = listStore(), data = null;
    if (!s) return [];
    try { data = JSON.parse(s.getItem(LIST_KEY) || 'null'); } catch (err) { data = null; }
    if (!data) { s.removeItem(LIST_KEY); return []; }
    var day = /^\d{4}-\d{2}-\d{2}$/.test(data.day || '') ? Date.parse(data.day) : NaN;
    var age = (Date.parse(localDay()) - day) / 864e5;  // in days: a little below 0 when the visitor has crossed time zones since
    if (!Array.isArray(data.stays) || !(age >= -2 && age < LIST_DAYS)) {  // 30 days without a change, or a day no clock can have meant
      s.removeItem(LIST_KEY);
      return [];
    }
    var out = [];
    data.stays.forEach(function (x) {  // only what a button of this site writes: a stay's slug and a house's name
      if (!x || typeof x.stay !== 'string' || !/^[a-z0-9-]{1,80}$/.test(x.stay)) return;
      var item = typeof x.house === 'string' && x.house && x.house.length <= 100 ? { stay: x.stay, house: x.house } : { stay: x.stay };
      if (out.length < LIST_MAX && !has(out, item)) out.push(item);
    });
    // a collection is asked for as a whole or by its houses, as on the form: its houses stand for it
    return out.filter(function (x) { return x.house || !out.some(function (y) { return y.stay === x.stay && y.house; }); });
  }
  function writeList(items) {  // true once the browser has stored it
    var s = listStore();
    if (!s) return false;
    try {
      if (items.length) s.setItem(LIST_KEY, JSON.stringify({ day: localDay(), stays: items.slice(0, LIST_MAX) }));
      else s.removeItem(LIST_KEY);
      return true;
    } catch (err) { return false; }  // the browser refused to store it (full): the list stays as it was
  }
  var noticeHiding = null;
  function tellList(key, vars) {  // the short notice of what changed (role=status: read out), long enough to read it
    var notice = $('[data-list-status]');
    if (!notice) return;
    var s = notice.getAttribute('data-' + key) || '', over = $$('dialog[open]').pop() || $('main');
    Object.keys(vars || {}).forEach(function (k) { s = s.split('{' + k + '}').join(vars[k]); });
    if (notice.parentNode === over) notice.textContent = s;
    else {  // a sheet or a photo open over the page would cover it: it moves in there, and speaks once it is there
      notice.textContent = '';
      over.appendChild(notice);
      window.setTimeout(function () { notice.textContent = s; }, 60);
    }
    notice.classList.add('is-shown');
    document.documentElement.classList.add('is-telling');  // meanwhile the keyboard's focus is kept clear of it (CSS)
    window.clearTimeout(noticeHiding);
    noticeHiding = window.setTimeout(function () {
      notice.classList.remove('is-shown');
      document.documentElement.classList.remove('is-telling');
      // once it has faded, its text goes too: a screen reader must not come across it later, no longer true
      noticeHiding = window.setTimeout(function () { notice.textContent = ''; }, 300);
    }, Math.max(5000, s.length * 90));
  }

  /* the buttons on the stays and the count in the header. A button's label says what it does now ("Add to my enquiry",
     "✓ In my enquiry"), so it carries no aria-pressed: a toggle's name must not change (WAI-ARIA Authoring Practices). */
  function initKeep() {
    if (!listStore()) return;  // the buttons and the header link stay hidden
    var buttons = $$('[data-keep]'), link = $('[data-list-link]');
    function itemOf(b) {
      var house = b.getAttribute('data-keep-house');
      return house ? { stay: b.getAttribute('data-keep'), house: house } : { stay: b.getAttribute('data-keep') };
    }
    showList = function () {
      var items = readList();
      buttons.forEach(function (b) {
        b.classList.toggle('is-kept', has(items, itemOf(b)));
        b.hidden = false;
      });
      if (!link) return;
      link.hidden = !items.length;
      $('[data-list-count]', link).textContent = items.length;
      $('[data-list-stays]', link).textContent = ': ' + link.getAttribute(items.length === 1 ? 'data-one' : 'data-many').split('{n}').join(items.length);
    };
    buttons.forEach(function (b) {
      b.addEventListener('click', function () {
        var items = readList(), mine = itemOf(b), name = $('.visually-hidden', b).textContent.replace(/^:\s*/, '');
        if (has(items, mine)) {
          if (writeList(items.filter(function (x) { return !sameStay(x, mine); }))) tellList('removed', { name: name });
        } else {
          // a house takes the place of its whole collection in the list, and the whole collection that of its houses
          var rest = items.filter(function (x) { return x.stay !== mine.stay || !x.house === !mine.house; });
          if (rest.length >= LIST_MAX) tellList('full');
          else if (writeList(rest.concat([mine]))) tellList('added', { name: name });
        }
        showList();
      });
    });
    window.addEventListener('storage', function (ev) { if (ev.key === LIST_KEY || ev.key === null) showList(); });  // another tab
    showList();
  }

  /* what a button opens below the fold comes into view, `from` (the button, or the first of its row) no higher than
     under the header, or than the top of the sheet of filters */
  function reveal(from, opened) {
    var sheet = from.closest('.filter-sheet-body'), header = $('.site-header');
    var frame = sheet ? sheet.getBoundingClientRect() : null;
    var top = frame ? frame.top : header ? Math.max(header.getBoundingClientRect().bottom, 0) : 0;
    var over = opened.getBoundingClientRect().bottom - (frame ? frame.bottom : window.innerHeight) + 16;
    var by = Math.min(over, from.getBoundingClientRect().top - top - 8);
    if (by > 0) (sheet || window).scrollBy({ top: by, behavior: reduceMotion ? 'auto' : 'smooth' });
  }

  /* ---------- the country first (the enquiry's "Where to?", the filter Where): the photos of a country's places show
     while its box is ticked. The country by itself stands for all of them; a place ticked narrows it and brings it along,
     and a country let go takes its places with it. So one touch is a choice already. ---------- */
  function byCountry(root) {
    var countries = $$('input[data-panel]', root);
    function panelOf(c) { return document.getElementById(c.getAttribute('data-panel')); }
    function placesIn(c) { return $$('input', panelOf(c)); }
    function ticked(c) { return placesIn(c).filter(function (b) { return b.checked; }); }
    function letGo(c) { c.checked = false; placesIn(c).forEach(function (b) { b.checked = false; }); }
    function sync() {  // the photos, and what each country says, follow the boxes, whoever ticked them
      countries.forEach(function (c) {
        var n = ticked(c).length, held = $('[data-held]', c.parentNode);
        if (n) c.checked = true;
        panelOf(c).hidden = !c.checked;
        held.textContent = n ? held.getAttribute(n === 1 ? 'data-one' : 'data-many').split('{n}').join(n) : held.getAttribute('data-held');
      });
    }
    countries.forEach(function (c) {
      c.addEventListener('change', function () {
        if (!c.checked) letGo(c);
        sync();
        if (!c.checked) return;
        var bar = c.closest('.filter-bar');  // there the filter's whole panel, with its "Done", comes into view
        var first = countries.filter(function (x) { return x.checked; }).length === 1;  // the photos of the first country with the tiles above them
        if (bar) reveal(bar, c.closest('.filter-panel'));
        else reveal(first ? countries[0].parentNode : panelOf(c), panelOf(c));
      });
      placesIn(c).forEach(function (b) { b.addEventListener('change', sync); });
    });
    return {
      sync: sync,
      clear: function () { countries.forEach(letGo); sync(); },
      drop: function (box) {  // let go from elsewhere (a tag of the filters): the last place of a country takes the country along
        countries.forEach(function (c) {
          if (c === box) letGo(c);
          else if (panelOf(c).contains(box)) { box.checked = false; if (!ticked(c).length) c.checked = false; }
        });
        sync();
      },
      chosen: function () {  // the places ticked, and every country ticked without one
        return countries.reduce(function (out, c) { var some = ticked(c); return out.concat(some.length ? some : c.checked ? [c] : []); }, []);
      }
    };
  }
  function placesOf(boxes) {  // a place says itself, a whole country its places
    return boxes.reduce(function (out, b) { return out.concat((b.getAttribute('data-places') || b.value).split(' ')); }, []);
  }

  /* ---------- enquiry: the choices are linked, a link fills the form in (several values each:
     ?destination=zermatt,megeve&type=chalet&house=Chalet%20141&adults=2&date_from=2027-02-06; the contact after #,
     which never reaches a server), the address keeps the trip, and the message opens in the visitor's own e-mail app
     or WhatsApp. Every choice is a native checkbox: what an assistant ticks counts as much as a click. A stay opens over
     the form (a hotel or a house its photos, a collection the sheet of its houses), so nothing chosen is lost. ---------- */
  function initEnquiry() {
    var form = $('#enquiry');
    if (!form) return;
    var past = history.state && typeof history.state === 'object' ? history.state : {};  // this page's history entry, after a reload or Back
    var status = $('#form-status');
    var endpoint = form.getAttribute('data-endpoint');  // set: the enquiry goes to our Worker; none: the e-mail app opens
    var words = {};  // the page's texts for the script, in its language
    try { words = JSON.parse(form.getAttribute('data-i18n') || '{}'); } catch (err) { words = {}; }
    function say(key, vars) {
      var s = words[key] || '';
      Object.keys(vars || {}).forEach(function (k) { s = s.split('{' + k + '}').join(vars[k]); });
      return s.split('{email}').join(form.getAttribute('data-email'));
    }
    function boxes(name) { return $$('input[name="' + name + '"]', form); }
    function ticked(list) { return list.filter(function (b) { return b.checked; }); }
    function chosen(name) { return name === 'destination' ? countries.chosen() : ticked(boxes(name)); }
    function values(name) { return chosen(name).map(function (b) { return b.value; }); }
    function kindsOf(el) { return (el.getAttribute('data-types') || '').split(' ').filter(Boolean); }
    function meets(a, b) { return a.some(function (x) { return b.indexOf(x) >= 0; }); }
    function field(name) { var el = form.elements[name]; return el && el.value ? el.value.trim() : ''; }
    function labelOf(input) { return form.querySelector('label[for="' + input.id + '"]'); }
    function nameOf(input) {  // the name of a choice, or of a field without its "*"
      if (input.tagName === 'FIELDSET') return $('legend', input).textContent.trim();  // a group: its legend
      if (input.getAttribute('data-name')) return input.getAttribute('data-name');  // a country, a place, a stay or a house
      var label = labelOf(input);
      if (!label) return input.value;
      var copy = label.cloneNode(true);
      $$('.req', copy).forEach(function (n) { n.parentNode.removeChild(n); });
      return copy.textContent.trim();
    }
    function list(items) {  // "Laax and Megève", "Laax, Megève and Zermatt", in the page's language
      if (items.length < 2) return items.join('');
      var last = items[items.length - 1], s = say('and', { a: items.slice(0, -1).join(', '), b: last });
      if (form.getAttribute('data-lang') === 'es' && /^h?[ií](?![aeoáéó])/i.test(last) && / y $/.test(s.slice(0, s.length - last.length))) {
        s = s.slice(0, s.length - last.length - 3) + ' e ' + last;  // Spanish writes "e" before the sound i: "Zermatt e Innsbruck"
      }
      return s;
    }
    var dests = boxes('destination'), kinds = boxes('type'), stays = boxes('stay'), houses = boxes('house');
    var advise = form.elements.advise, flexible = form.elements.flexible;
    var stayList = $('[data-stay-list]', form), stayNote = $('[data-stay-note]', form), unsure = $('[data-unsure]', form), more = $('[data-more]', form);
    var from = form.elements.date_from, to = form.elements.date_to;
    var children = form.elements.children;
    var countries = byCountry($('[data-by-country]', form));
    function cardOf(box) { return box.closest('[data-stay-card]'); }
    function sheetOf(stay) { return document.getElementById('houses-' + stay.value); }  // a collection's houses; none for a hotel
    function housesOf(stay) { return houses.filter(function (h) { return h.getAttribute('data-stay') === stay.value; }); }
    function stayOf(house) { return stays.filter(function (s) { return s.value === house.getAttribute('data-stay'); })[0]; }
    function counted(el, n) { return el.getAttribute(n === 1 ? 'data-one' : 'data-many').split('{n}').join(n); }

    /* Where to stay shows the stays that fit the destinations and types, and those already chosen; it is filtered again
       only when a destination or a type changes, so a stay the visitor has just unticked stays where it is (and keeps
       the focus) until then. */
    function refresh(refilter) {
      var asked = chosen('destination'), places = placesOf(asked), ks = values('type'), asks = places.length || ks.length;
      unsure.hidden = asked.length > 0 && !advise.checked && document.activeElement !== advise;  // a country chosen answers the question
      var fitting = !asks ? [] : stays.filter(function (s) {
        return (!places.length || places.indexOf(s.getAttribute('data-place')) >= 0) && (!ks.length || meets(kindsOf(s), ks));
      });
      if (refilter) {
        stays.forEach(function (s) { cardOf(s).hidden = fitting.indexOf(s) < 0 && !s.checked; });
        stayList.hidden = stays.every(function (s) { return cardOf(s).hidden; });
      }
      stays.forEach(function (s) {
        var own = housesOf(s), taken = ticked(own), sheet = sheetOf(s);
        if (!sheet) return;
        if (refilter) {  // its sheet shows the houses of the types chosen, all of them when it has none
          var fit = own.filter(function (h) { return meets(kindsOf(h), ks); });
          own.forEach(function (h) { cardOf(h).hidden = !!fit.length && fit.indexOf(h) < 0 && !h.checked; });
          var label = $('.stay-open-label', cardOf(s));
          label.textContent = counted(label, own.filter(function (h) { return !cardOf(h).hidden; }).length);
        }
        var line = $('[data-houses]', cardOf(s)), count = $('[data-sheet-count]', sheet);  // the houses taken, by name on the card
        line.textContent = taken.map(nameOf).join(' · ');
        line.hidden = !taken.length;
        count.textContent = taken.length ? counted(count, taken.length) : '';
      });
      // the line above the stays: how many fit; a destination without a listed stay, and choices that no listed stay fits
      var lines = [], bare = asked.filter(function (d) { return !kindsOf(d).length; }).map(nameOf);
      if (fitting.length) lines.push(say(fitting.length === 1 ? 'one_fits' : 'many_fit', { n: fitting.length }));
      if (bare.length) lines.push(say('none_here', { places: list(bare) }));
      if (!fitting.length && bare.length < asked.length) lines.push(say('nothing'));
      if (stayNote.getAttribute('data-says') === lines.join('|')) return;  // unchanged: not read out again
      stayNote.setAttribute('data-says', lines.join('|'));
      stayNote.textContent = '';
      lines.forEach(function (text) { var p = document.createElement('p'); p.textContent = text; stayNote.appendChild(p); });
    }

    /* the link: several values per key, comma-separated or repeated; what the page does not know is left out */
    var params = new URLSearchParams(location.search);
    function many(key) {
      var out = [];
      params.getAll(key).forEach(function (v) {
        v.split(',').forEach(function (x) { x = x.trim(); if (x && out.indexOf(x) < 0) out.push(x); });
      });
      return out;
    }
    function tick(list, wanted) { list.forEach(function (b) { if (wanted.indexOf(b.value) >= 0) b.checked = true; }); }
    tick(dests, many('destination'));
    tick(kinds, many('type'));
    tick(stays, many('stay'));
    tick(boxes('interest'), many('interest'));
    tick(houses, many('house'));
    houses.forEach(function (h) { var s = stayOf(h); if (h.checked && s) s.checked = true; });  // a house brings its collection
    /* the visitor's list ("Add to my enquiry") adds its stays, with their destinations, to what the link brings. While a
       list exists, a stay ticked or unticked here goes into it or out of it, one at a time; the form alone keeps nothing.
       The form follows the list when it changes elsewhere (on another page before Back, in another tab), and this
       page's history entry remembers which ticks the link brought and which the list did, for a reload or Back. */
    function entryOf(box) { return box.name === 'house' ? { stay: box.getAttribute('data-stay'), house: box.value } : { stay: box.value }; }
    function boxOf(k) {  // the box of a list entry here: one house, or a whole stay; none for one no longer on the site
      if (!k.house) return stays.filter(function (s) { return s.value === k.stay; })[0];
      return houses.filter(function (h) { return h.value === k.house && h.getAttribute('data-stay') === k.stay; })[0];
    }
    function entries(x) {  // the entries this page wrote into its history entry
      return Array.isArray(x) ? x.filter(function (k) { return k && typeof k.stay === 'string' && (k.house === undefined || typeof k.house === 'string'); }) : null;
    }
    function picks() {  // what the form asks for: a whole stay, or the houses ticked in it
      var narrowed = chosen('house').map(function (h) { return h.getAttribute('data-stay'); });
      return chosen('stay').filter(function (s) { return narrowed.indexOf(s.value) < 0; }).concat(chosen('house')).map(entryOf);
    }
    /* what the link brought, which the list never unticks: from this page's history entry, or else from the address,
       less the list's own stays, which an address can carry too (a language link, a reload of a page without a note) */
    var known = readList();
    var linked = entries(past.link) || picks().filter(function (k) { return !has(known, k); });
    /* as the page opened: unticked and ticked again, the link's own needs no room in the list. An address never brings
       a whole collection and one of its houses (the form then asks for the house); the history entry holds both when,
       with the list full, one house narrowed the link's collection here: that house was taken, it is not the link's own */
    var fromLink = linked.filter(function (k) { return !k.house || !has(linked, { stay: k.stay }); });
    var applied = (entries(past.list) || []).filter(boxOf);  // what the list has ticked here
    var gone = [];  // what the list has unticked: restoring the form after Back, the browser may tick it again
    var sentHere = false;  // sent from this page: the form and the list no longer follow each other
    var listNote = $('[data-list-note]', form);
    function note() {
      if (!listNote) return;
      listNote.hidden = !applied.length;
      if (applied.length) listNote.textContent = listNote.getAttribute(applied.length === 1 ? 'data-one' : 'data-many').split('{n}').join(applied.length);
    }
    function letGo(k) {  // untick a stay that has left the list, unless the link brought it
      var b = boxOf(k);
      if (!b || !b.checked || has(linked, k)) return false;
      // a whole collection that leaves the list stays, with its houses, while the link asked for one of them
      if (!k.house && linked.some(function (x) { return x.stay === k.stay; })) return false;
      b.checked = false;
      var s = k.house ? stayOf(b) : b;
      var others = ticked(housesOf(s));
      if (!k.house) others.forEach(function (h) { h.checked = false; });  // a collection let go takes its houses with it
      else if (others.length || has(linked, { stay: s.value })) return true;
      else s.checked = false;  // the collection came with this house only
      return true;
    }
    function syncList() {  // the form follows the list; true when a box changed
      var kept = readList(), here = kept.filter(boxOf), changed = false;
      if (here.length < kept.length && writeList(here)) showList();  // a stay or house no longer on the site leaves the list
      gone = gone.filter(function (k) { return !has(here, k); });
      applied.concat(gone).forEach(function (k) {
        if (has(here, k) || !letGo(k)) return;
        changed = true;
        if (!has(gone, k)) gone.push(k);
      });
      here.forEach(function (k) {
        var b = boxOf(k), s = k.house ? stayOf(b) : b;
        if (!s.checked) {  // a stay new here brings its destination
          s.checked = true;
          changed = true;
          var place = s.getAttribute('data-place');
          if (placesOf(chosen('destination')).indexOf(place) < 0) dests.forEach(function (d) { if (d.value === place) d.checked = true; });
        }
        if (k.house && !b.checked) {
          b.checked = true;
          changed = true;
        }
      });
      applied = here;
      note();
      return changed;
    }
    syncList();
    function keepList(box) {  // a stay ticked or unticked by the visitor goes into the list or out of it, while there is one
      var k = entryOf(box);
      function mine(x) { return box.name === 'house' ? !sameStay(x, k) : x.stay !== k.stay; }  // a collection takes its houses along
      gone = gone.filter(function (x) { return !sameStay(x, k); });  // the visitor's own choice now
      if (!box.checked) linked = linked.filter(mine);  // unticked by the visitor: no longer what the link asks for either
      if (sentHere) return;  // sent: what is left in the list waits for the next enquiry
      var items = readList(), next;
      if (!items.length) return;  // the form alone keeps nothing
      if (box.checked) {
        if (has(items, k)) return;
        next = items.filter(function (x) { return x.stay !== k.stay || !x.house === !k.house; });  // a house takes its collection's place
        if (next.length >= LIST_MAX) {  // the list holds six, as one enquiry does: the box is refused, as the button is
          // unless the link brought it, or brought its whole collection, of which this is the one house ticked
          var own = has(fromLink, k) || (k.house && has(fromLink, { stay: k.stay }) &&
            !ticked(housesOf(stayOf(box))).some(function (h) { return h !== box; }));
          if (own) { if (!has(linked, k)) linked.push(k); return; }
          box.checked = false;
          tellList('full');
          return;
        }
        next.push(k);
      } else {
        next = items.filter(mine);
        if (next.length === items.length) return;  // it was not in the list: the list, and its day, stay as they were
        var s = box.name === 'house' ? stayOf(box) : null;
        if (s && s.checked && !has(next, { stay: s.value }) && !ticked(housesOf(s)).length) {
          next.push({ stay: s.value });  // its last house unticked, the form asks for the whole collection: so does the list
        }
      }
      if (writeList(next)) { applied = readList().filter(boxOf); showList(); note(); }
    }
    /* sent straight from this page: what was sent leaves the list, and the form shows what was sent. The event says
       which stays and destinations those were; the list may have ticked more meanwhile (in another tab), and they stay
       in it for the next enquiry. From then on the form no longer follows the list, nor the list the form */
    form.addEventListener('everflow:sent', function (ev) {
      var said = ev.detail && typeof ev.detail === 'object' ? ev.detail : {};
      var sent = entries(said.stays), places = Array.isArray(said.destinations) ? said.destinations : null;
      var went = sent || picks();
      sentHere = true;
      if (sent) {
        stays.forEach(function (s) {
          var own = sent.filter(function (k) { return k.stay === s.value; });
          s.checked = own.length > 0;
          housesOf(s).forEach(function (h) { h.checked = has(own, entryOf(h)); });
        });
      }
      if (places) dests.forEach(function (d) { d.checked = places.indexOf(d.value) >= 0; });
      countries.sync();
      /* what the link brought and the form no longer shows is no longer the link's, in the history entry too: a stay
         ticked again while the enquiry was on its way, taken without room in a full list, was not sent */
      linked = linked.filter(function (k) { var b = boxOf(k); return b && b.checked; });
      var kept = readList(), rest = kept.filter(function (k) {  // a whole collection sent covers its houses, and the other way
        return !went.some(function (x) { return x.stay === k.stay && (!x.house || !k.house || x.house === k.house); });
      });
      if (rest.length < kept.length) writeList(rest);
      applied = [];
      gone = [];
      showList();
      note();
      refresh(true);
      write(true);  // and the history entry forgets what the list ticked
      var listLink = $('[data-list-link]');
      if (listLink) listLink.setAttribute('href', location.pathname);  // what is left in the list starts a new enquiry
    });
    var yes = /^(1|true|yes)$/i;
    if (yes.test(params.get('advise') || '')) advise.checked = true;
    if (yes.test(params.get('flexible') || '')) flexible.checked = true;
    var iso = /^\d{4}-\d{2}-\d{2}$/;
    [['date_from', from], ['date_to', to]].forEach(function (d) { var v = params.get(d[0]) || ''; if (iso.test(v)) d[1].value = v; });
    ['adults', 'children', 'rooms'].forEach(function (k) { var v = (params.get(k) || '').trim(); if (/^\d{1,3}$/.test(v)) form.elements[k].value = v; });
    var dates = params.get('dates');
    if (dates) form.elements.dates.value = dates.slice(0, form.elements.dates.maxLength > 0 ? form.elements.dates.maxLength : 200);
    var reply = params.get('reply');
    if (reply === 'whatsapp' || reply === 'email') form.elements.reply.value = reply;
    /* the contact and the children's ages come after #: that part never reaches a server; it fills the form and
       leaves the address at once */
    var contact = location.hash.slice(1);
    if (/(^|&)(name|email|phone|message|ages)=/.test(contact)) {
      var c = new URLSearchParams(contact);
      ['name', 'email', 'phone', 'message', 'ages'].forEach(function (k) {  // no longer than the field takes, if it says
        var v = c.get(k), el = form.elements[k];
        if (v) el.value = v.slice(0, el.maxLength > 0 ? el.maxLength : k === 'message' ? 4000 : 200);
      });
      try { history.replaceState(history.state, '', location.pathname + location.search); } catch (err) { /* the address keeps it */ }
    }

    /* the address keeps the trip, never the contact or free text: a reload, the Back button or another language
       (the language menu follows) find the same choices; the history entry keeps where the stays came from */
    var langLinks = $$('.lang-list a').map(function (a) { return [a, a.getAttribute('href').split('?')[0]]; });
    var writing = null;
    function write(now) {  // a quarter of a second after the last change, or at once (true; an event passed in is not)
      window.clearTimeout(writing);
      if (now === true) put();
      else writing = window.setTimeout(put, 250);
    }
    function put() {
      var q = [];
      ['destination', 'type', 'stay', 'interest'].forEach(function (k) { var v = values(k); if (v.length) q.push(k + '=' + v.join(',')); });
      values('house').forEach(function (v) { q.push('house=' + encodeURIComponent(v)); });
      if (advise.checked) q.push('advise=1');
      if (iso.test(from.value)) q.push('date_from=' + from.value);
      if (iso.test(to.value)) q.push('date_to=' + to.value);
      if (flexible.checked) q.push('flexible=1');
      ['adults', 'children', 'rooms'].forEach(function (k) { var v = field(k); if (/^\d{1,3}$/.test(v)) q.push(k + '=' + v); });
      if (form.elements.reply.value === 'whatsapp') q.push('reply=whatsapp');
      var s = q.length ? '?' + q.join('&') : '', state = { link: linked, list: applied };
      if (location.search !== s || JSON.stringify(history.state) !== JSON.stringify(state)) {
        try { history.replaceState(state, '', location.pathname + s + location.hash); } catch (err) { /* too many changes at once: the next one writes it */ }
      }
      langLinks.forEach(function (l) { l[0].setAttribute('href', l[1] + s); });
      tripCard();  // also after the changes the script makes itself (the list, a link, an enquiry sent)
    }
    /* a jump within the page (the header's list link, the skip link) opens a history entry of its own, and Back or
       Forward between such entries keeps the form as it is: the entry shown gets the form's address and note at once.
       popstate comes in each of these cases; hashchange only when the two addresses differ in the part after # alone */
    window.addEventListener('popstate', function () { write(true); });

    function extras() {  // what few guests need shows once it is asked for: the dates in words, the ages, the phone
      var on = { flexible: flexible.checked || field('dates'), children: parseInt(field('children'), 10) > 0,
        whatsapp: form.elements.reply.value === 'whatsapp' || field('phone') };
      $$('[data-when]', form).forEach(function (f) { f.hidden = !on[f.getAttribute('data-when')]; });
      form.elements.phone.setAttribute('aria-required', form.elements.reply.value === 'whatsapp' ? 'true' : 'false');
      var n = chosen('interest').length, held = $('[data-held]', more);  // the activities are folded up: their line says how many
      held.textContent = n ? counted(held, n) : held.getAttribute('data-held');
    }
    function today(add) {  // the date of this device, never UTC: in Buenos Aires at 22:00 it is still today
      var d = new Date();
      return (d.getFullYear() + (add || 0)) + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
    }
    function set(el, key, value) { if (el[key] !== value) el[key] = value; }
    function limits() {  // set here, not in the page: a page built yesterday knows nothing of today
      // only when they change: Chrome rebuilds a date field whose min or max is assigned, and loses the year being typed
      set(from, 'min', today());
      set(from, 'max', today(3));
      set(to, 'max', today(3));
      set(to, 'min', iso.test(from.value) && from.value > today() ? from.value : today());
    }

    /* the card "Your trip so far": the choices in five lines, in the page's words; it only reads the form */
    var card = $('[data-trip]', form);
    function tripCard() {
      if (!card) return;
      function show(key, text) {
        var dd = $('[data-trip-' + key + ']', card);
        dd.textContent = text || card.getAttribute('data-empty');
        dd.classList.toggle('is-empty', !text);
      }
      var people = $('[data-trip-guests]', card);
      function many(n, one, more) { return people.getAttribute('data-' + (n === 1 ? one : more)).split('{n}').join(n); }
      // commas between the items ("Ski and snowboard coaching, Culinary and wine"); a stay's label has a comma of its own
      // ("Rote Wand Gourmet Hotel, Lech am Arlberg"), so semicolons between the stays, and a dot before them
      show('where', chosen('destination').map(nameOf).concat(advise.checked ? [nameOf(advise)] : []).join(', '));
      var picked = chosenStays().map(function (x) { return x[1] ? x[1].value : nameOf(x[0]); });
      show('stay', [chosen('type').map(nameOf).join(', '), picked.join('; ')].filter(Boolean).join(' · '));
      show('interest', chosen('interest').map(nameOf).join(', '));
      var arrive = day(from.value), leave = day(to.value);  // one date alone keeps its side of the dash
      var days = arrive && leave ? arrive + ' – ' + leave : arrive ? arrive + ' –' : leave ? '– ' + leave : '';
      show('when', [days, field('dates'), flexible.checked ? card.getAttribute('data-flexible') : ''].filter(Boolean).join(' · '));
      var adults = parseInt(field('adults'), 10), kids = parseInt(field('children'), 10);
      show('guests', [adults > 0 ? many(adults, 'adult', 'adults') : '', kids > 0 ? many(kids, 'child', 'children') : ''].filter(Boolean).join(', '));
    }
    form.addEventListener('input', tripCard);
    form.addEventListener('change', tripCard);

    dests.forEach(function (b) { b.addEventListener('change', function () { if (b.checked) advise.checked = false; refresh(true); write(); }); });
    kinds.forEach(function (b) { b.addEventListener('change', function () { refresh(true); write(); }); });
    advise.addEventListener('change', function () { if (advise.checked) countries.clear(); refresh(true); write(); });  // not sure yet: no country
    stays.forEach(function (s) {
      s.addEventListener('change', function () {
        if (!s.checked) housesOf(s).forEach(function (h) { h.checked = false; });  // a collection let go takes its houses with it
        keepList(s);
        refresh(false);
        write();
      });
    });
    houses.forEach(function (h) {
      h.addEventListener('change', function () { var s = stayOf(h); if (h.checked && s) s.checked = true; keepList(h); refresh(false); write(); });
    });
    /* a stay opens over the form: a collection the sheet of its houses, a hotel or a house its photos; a click that asks
       for a new tab, or a stay without photos, opens its page */
    $$('.stay-open', form).forEach(function (link) {
      var sheet = document.getElementById(link.getAttribute('data-opens') || ''), box = $('input', cardOf(link));
      if (!(sheet ? sheet.showModal : openStay && link.hasAttribute('data-photos'))) return;
      link.setAttribute('aria-haspopup', 'dialog');
      link.addEventListener('click', function (ev) {
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
        ev.preventDefault();
        if (sheet) sheet.showModal();
        else openStay({ link: link, box: box, labels: stayList, name: $('.stay-pick-name', cardOf(link)).textContent,
          facts: $('.stay-pick-meta', cardOf(link)).textContent, has: (link.getAttribute('data-has') || '').split('|').filter(Boolean),
          add: say('add'), added: say('added'), details: say('details'), newTab: say('new_tab') });
      });
    });
    form.addEventListener('keydown', function (ev) {  // Enter on a box takes it, as Space does: it never sends the form from there
      if (ev.key !== 'Enter' || !/^(checkbox|radio)$/.test(ev.target.type)) return;
      ev.preventDefault();
      ev.target.click();
    });
    $$('[data-house-sheet]', form).forEach(function (sheet) {
      sheet.addEventListener('click', function (ev) { if (ev.target === sheet) sheet.close(); });  // the backdrop
      $$('[data-sheet-close]', sheet).forEach(function (b) { b.addEventListener('click', function () { sheet.close(); }); });
    });
    boxes('interest').concat(boxes('reply'), [flexible]).forEach(function (b) { b.addEventListener('change', function () { extras(); write(); }); });
    [from, to].forEach(function (d) { d.addEventListener('change', function () { limits(); write(); }); d.addEventListener('focus', limits); });
    ['adults', 'children', 'rooms'].forEach(function (k) { form.elements[k].addEventListener('input', write); });
    children.addEventListener('input', extras);
    countries.sync();
    refresh(true);
    extras();
    if (chosen('interest').length) more.open = true;  // an activity the link brings is seen
    limits();
    tripCard();
    if (card) card.hidden = false;
    if (location.search || applied.length) write();  // a value the page does not know, or free text, leaves the address
    function follow() {  // the form follows the list, and says so: a change event on the form itself, which does not bubble
      if (sentHere) { showList(); return; }  // a form sent shows what was sent
      if (syncList()) { countries.sync(); refresh(true); write(); form.dispatchEvent(new Event('change')); }
    }
    window.addEventListener('pageshow', function () { follow(); gone = []; countries.sync(); extras(); });  // Back: the page as it was, or the form restored
    window.addEventListener('storage', function (ev) { if (ev.key === LIST_KEY || ev.key === null) follow(); });  // another tab

    /* the stays chosen, as [stay, house or null]: a collection's chosen houses one by one; a ticked house counts even
       when its collection was not ticked with it (set by a script) */
    function chosenStays() {
      var out = [], picked = chosen('house');
      stays.forEach(function (s) {
        var mine = housesOf(s).filter(function (h) { return picked.indexOf(h) >= 0; });
        if (mine.length) mine.forEach(function (h) { out.push([s, h]); });
        else if (s.checked) out.push([s, null]);
      });
      return out;
    }

    /* the message, in the page's language: who, how to reply, then the trip, the note and the page it came from */
    function day(value) {
      var m = iso.exec(value) && value.split('-');
      if (!m) return '';
      try {
        return new Intl.DateTimeFormat(document.documentElement.lang, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
          .format(new Date(Date.UTC(+m[0], +m[1] - 1, +m[2])));
      } catch (err) { return value; }
    }
    function message(withNote) {
      var lines = [];
      function line(key, value) { if (value) lines.push(say(key) + ': ' + value); }
      line('name', field('name'));
      line('email', field('email'));
      line('phone', field('phone'));
      line('reply', chosen('reply').map(nameOf).join(''));
      var trip = lines.length;  // what follows may be shortened for the mail app; the contact never is
      line('destination', chosen('destination').map(nameOf).concat(advise.checked ? [nameOf(advise)] : []).join(' · '));
      line('type', chosen('type').map(nameOf).join(' · '));
      line('stay', chosenStays().map(function (x) { return x[1] ? nameOf(x[1]) + ' (' + nameOf(x[0]) + ')' : nameOf(x[0]); }).join(' · '));
      line('interest', chosen('interest').map(nameOf).join(' · '));
      line('arrival', day(from.value));
      line('departure', day(to.value));
      line('dates', (flexible.checked ? [nameOf(flexible)] : []).concat(field('dates') ? [field('dates')] : []).join(' · '));
      line('adults', field('adults'));
      var kids = parseInt(field('children'), 10);
      if (kids > 0) { line('children', String(kids)); line('ages', field('ages')); }
      line('rooms', field('rooms'));
      var note = field('message');
      if (note && withNote !== false) lines.push('', note);
      lines.push('', say('page') + ': ' + location.pathname + ' (' + form.getAttribute('data-lang') + ')');  // where the enquiry came from
      lines.trip = trip;
      return lines;
    }

    /* the checks, in the order of the page: the error stands by its field, the status line names them all, the
       focus goes to the first */
    var checked = (endpoint ? ['g-destination', 'g-stay'] : []).concat(['f-from', 'f-to', 'f-adults', 'f-children', 'f-rooms', 'f-name', 'f-email', 'f-phone']);
    var MAIL = /^[A-Za-z0-9.!#$%&*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;  // the spreadsheet's rule
    function flag(el, text) {
      var note = $('#' + el.id + '-error');
      el.setAttribute('aria-invalid', text ? 'true' : 'false');
      if (note) { note.textContent = text || ''; note.hidden = !text; }
    }
    function valid(onWhatsApp) {
      var problems = {};
      if (endpoint) {  // the phone as the spreadsheet cleans it, back in the field: Apple Contacts wraps a number in direction marks
        var phone = form.elements.phone;
        var clean = phone.value.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2060-\u2069\uFEFF]/g, '')
          .replace(/[\t\n\r]+/g, ' ').replace(/[\u00A0\u2007\u202F]/g, ' ').trim();  // a no-break space is a space
        if (clean !== phone.value) phone.value = clean;
      }
      [from, to].forEach(function (d) { if (d.validity && d.validity.badInput) problems[d.id] = say('date_error'); });
      if (!problems['f-from'] && !problems['f-to'] && iso.test(from.value) && iso.test(to.value) && to.value < from.value) problems['f-to'] = say('order_error');
      [from, to].forEach(function (d) {  // typed or linked, a date before today or past the three years
        if (!problems[d.id] && iso.test(d.value) && (d.value < today() || d.value > today(3))) problems[d.id] = say('range_error');
      });
      ['adults', 'children', 'rooms'].forEach(function (k) { var v = field(k); if (v && !/^\d{1,3}$/.test(v)) problems[form.elements[k].id] = say('number_error'); });
      if (!field('name')) problems['f-name'] = say('name_error');
      if (!field('email') || !form.elements.email.checkValidity()) problems['f-email'] = say('email_error');
      // a reply on WhatsApp needs the number; sent on WhatsApp, the message brings it along
      if (!onWhatsApp && form.elements.reply.value === 'whatsapp' && !field('phone')) problems['f-phone'] = say('phone_error');
      if (endpoint && !onWhatsApp) {  // what the spreadsheet takes, said here rather than refused there
        if (!problems['f-phone'] && !/^[+0-9 ()./-]*$/.test(field('phone'))) problems['f-phone'] = say('phone_chars');
        if (!problems['f-email'] && !MAIL.test(field('email'))) problems['f-email'] = say('email_error');
        [['adults', 50], ['children', 20], ['rooms', 30]].forEach(function (k) {  // none or 0 adults or rooms is left out, never refused
          var el = form.elements[k[0]];
          if (!problems[el.id] && +field(k[0]) > k[1]) problems[el.id] = say('most_error', { n: k[1] });
        });
        if (values('destination').length > 6) problems['g-destination'] = say('at_most', { n: 6 });
        if (chosenStays().length > 6) problems['g-stay'] = say('at_most', { n: 6 });
      }
      checked.forEach(function (id) { flag($('#' + id), problems[id]); });
      var bad = checked.filter(function (id) { return problems[id]; });
      if (!bad.length) return true;
      status.textContent = say('fix', { fields: list(bad.map(function (id) { return nameOf($('#' + id)); })) });
      var first = $('#' + bad[0]), box = first.tagName === 'FIELDSET' && $('input:checked', first);  // a group: its first ticked box
      (box || first).focus();
      return false;
    }
    checked.forEach(function (id) {
      var el = $('#' + id);
      el.addEventListener('input', function () { if (el.getAttribute('aria-invalid') === 'true') flag(el, ''); });
    });
    from.addEventListener('input', function () { if (to.getAttribute('aria-invalid') === 'true') flag(to, ''); });  // the order may be right now
    boxes('reply').forEach(function (b) { b.addEventListener('change', function () { flag(form.elements.phone, ''); }); });
    /* a script that ticks or unticks boxes says so with a change event on the form itself (the visitor's list does, when
       it changes in another tab): a group's error goes, as with a box ticked or unticked by hand */
    form.addEventListener('change', function (ev) {
      if (ev.target !== form) return;
      checked.forEach(function (id) { var el = $('#' + id); if (el.tagName === 'FIELDSET' && el.getAttribute('aria-invalid') === 'true') flag(el, ''); });
    });

    var fallback = $('#mail-fallback'), copyBox = $('#f-copy'), copyButton = $('#copy-message');
    var LIMIT = 1800;  // a longer mailto link is cut or refused by some e-mail apps (Outlook for Windows)
    function mailLink() {
      var email = form.getAttribute('data-email');
      var full = message();
      function link(lines) {  // RFC 6068: the lines of a mailto body end in CRLF
        return 'mailto:' + email + '?subject=' + encodeURIComponent(say('subject') + field('name')) + '&body=' + encodeURIComponent(lines.join('\r\n'));
      }
      var href = link(full), cut = false;
      if (href.length > LIMIT) {  // too long: the note waits in the copy box, then the longest line of the trip is cut first
        cut = true;
        var lines = message(false);
        href = link(lines);
        while (href.length > LIMIT) {
          var at = -1;
          for (var i = lines.trip; i < lines.length - 2; i++) if (at < 0 || lines[i].length > lines[at].length) at = i;
          if (at < 0 || lines[at].length <= 60) break;
          lines[at] = lines[at].slice(0, Math.floor(lines[at].length * 0.75)).replace(/\s+\S*$/, '') + ' …';
          href = link(lines);
        }
        while (href.length > LIMIT && lines.length > lines.trip + 3) { lines.splice(lines.length - 3, 1); href = link(lines); }
      }
      return { href: href, cut: cut, full: full };
    }
    function byMail() {
      var m = mailLink();
      location.href = m.href;
      status.textContent = say('mail') + (m.cut ? ' ' + say('long') : '');
      if (fallback && copyBox) { copyBox.value = m.full.join('\n'); fallback.hidden = false; }  // for a desktop without a mail app: copy and paste
    }

    function waLink() { return 'https://wa.me/' + form.getAttribute('data-whatsapp') + '?text=' + encodeURIComponent(message().join('\n')); }

    /* with data-endpoint the enquiry goes straight to our Worker (worker/enquiry.mjs) in the data contract v2, and the
       Worker passes it on to our enquiry spreadsheet; if it is not taken, for whatever reason, the e-mail app and
       WhatsApp are one click away, with the message ready */
    var opened = Date.now(), sending = false, attempt = 0, sentFrom = null, acted = false;
    var submit = $('button[type="submit"]', form), instead = $('#mail-instead'), waInstead = $('#wa-instead');
    function payload() {  // what was filled in, nothing more (llms.txt, "Send the enquiry directly")
      var data = { v: 2, source: 'web', lang: form.getAttribute('data-lang'), source_page: location.pathname,
        name: field('name'), email: field('email'), phone: field('phone'), reply_via: form.elements.reply.value,
        destinations: values('destination'), open_to_suggestions: advise.checked, stay_types: values('type'),
        stays: chosenStays().map(function (x) { return x[1] ? { stay: x[0].value, house: x[1].value } : { stay: x[0].value }; }),
        interests: values('interest'), dates_flexible: flexible.checked, message: field('message'),
        hp: form.elements.hp ? form.elements.hp.value : '', t: Math.round((Date.now() - opened) / 100) / 10 };
      // the spreadsheet takes both dates, 1 to 60 nights apart; one date alone, or any other pair, goes in words
      var a = iso.test(from.value) ? from.value : '', b = iso.test(to.value) ? to.value : '';
      var nights = a && b ? Math.round((Date.parse(b) - Date.parse(a)) / 864e5) : 0, words = field('dates') ? [field('dates')] : [];
      if (nights >= 1 && nights <= 60) { data.date_from = a; data.date_to = b; } else {
        if (a) words.push(say('arrival') + ': ' + day(a));
        if (b) words.push(say('departure') + ': ' + day(b));
      }
      data.dates_text = words.join(' · ');
      ['adults', 'children', 'rooms'].forEach(function (k) {  // no adults or no rooms reads as not given: 0 would be refused
        var v = field(k);
        if (/^\d{1,3}$/.test(v) && (k === 'children' || +v > 0)) data[k] = +v;
      });
      if (data.children > 0) data.children_ages = field('ages');
      return data;
    }
    function notSent(cut) { return say('not_sent') + (cut ? ' ' + say('long') : ''); }
    function refill() {  // the two links and the copy box hold the form as it is now
      var m = mailLink();
      if (instead) instead.href = m.href;
      if (waInstead) waInstead.href = waLink();
      if (copyBox) copyBox.value = m.full.join('\n');
      return m;
    }
    function failed() {  // not taken: the e-mail app and WhatsApp open with a new click; the message is ready to copy too
      sending = false;
      submit.removeAttribute('aria-disabled');
      var m = refill();
      if (fallback) fallback.hidden = false;
      status.textContent = notSent(m.cut);
      /* the focus moves on to the e-mail link only if the guest has done nothing since sending it (it is still on the
         button, in the field Enter was pressed in, or nowhere): never from where the guest has put it, or is typing */
      var at = document.activeElement;
      if (instead && !acted && (!at || at === submit || at === document.body || at === sentFrom)) instead.focus();
    }
    if (endpoint) {  // after a failure the guest may still change the form: the two links, the copy box and the status follow
      // the guest acts while the enquiry is on its way; a modifier key alone changes nothing (Control, say, which also
      // stops a screen reader's speech)
      var modifier = /^(Alt|AltGraph|CapsLock|Control|Fn|FnLock|Hyper|Meta|NumLock|OS|ScrollLock|Shift|Super|Symbol|SymbolLock)$/;
      ['keydown', 'pointerdown', 'input', 'focusin'].forEach(function (type) {
        document.addEventListener(type, function (ev) { if (sending && !(type === 'keydown' && modifier.test(ev.key))) acted = true; }, true);
      });
      if (instead) instead.addEventListener('click', function () {  // as "Send by e-mail" does without the Worker
        var m = refill();  // a note a script has changed, too: the e-mail and the copy box hold it
        status.textContent = say('mail') + (m.cut ? ' ' + say('long') : '');  // whatever the line said meanwhile
      });
      if (waInstead) waInstead.addEventListener('click', function () { refill(); status.textContent = say('wa'); });
      ['input', 'change'].forEach(function (type) {
        form.addEventListener(type, function (ev) {
          if (!fallback || fallback.hidden || ev.target === copyBox) return;
          var m = refill();
          var was = status.textContent, now = notSent(m.cut);  // a note grown too long for an e-mail app, or short again
          if (now !== was && (was === notSent(false) || was === notSent(true))) status.textContent = now;
        });
      });
    }
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      if (sending || form.classList.contains('is-sent')) return;
      if (!valid(false)) return;
      if (!endpoint || !window.fetch) { byMail(); return; }
      sending = true;
      acted = false;
      sentFrom = document.activeElement;  // the button, or the field the guest pressed Enter in
      submit.setAttribute('aria-disabled', 'true');
      status.textContent = say('sending');
      var mine = ++attempt;  // an answer that comes after the wait has ended is ignored: the guest has the e-mail app by then
      var stop = window.AbortController ? new AbortController() : null;
      /* the spreadsheet stores the enquiry and sends its mails before it answers: the Worker waits at most 25 seconds for
         it and takes at most about 30 in all. The page waits 35, so that the Worker's answer comes first */
      var wait = window.setTimeout(function () { if (stop) stop.abort(); if (mine === attempt) { attempt++; failed(); } }, 35000);
      var enquiry = payload();
      fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(enquiry),
        credentials: 'omit', signal: stop ? stop.signal : undefined })
        .then(function (r) { return r.json().then(function (d) { return r.ok && d && d.ok && d.id ? d : null; }, function () { return null; }); })
        .then(function (d) {
          if (mine !== attempt) return;
          window.clearTimeout(wait);
          if (!d) { failed(); return; }
          sending = false;
          form.classList.add('is-sent');
          if (fallback) fallback.hidden = true;
          status.textContent = say('sent', { id: String(d.id) });
          // the enquiry is with us: another part of the page may act on it (the visitor's list), knowing what was sent
          form.dispatchEvent(new CustomEvent('everflow:sent', { detail: { stays: enquiry.stays, destinations: enquiry.destinations } }));
        }, function () { if (mine !== attempt) return; window.clearTimeout(wait); failed(); });
    });
    if (copyButton && copyBox) copyButton.addEventListener('click', function () {
      if (endpoint && fallback && !fallback.hidden) refill();  // not sent: the form as it is now, as the two links take it
      copyBox.select();
      var done = function () { copyButton.textContent = say('copied'); status.textContent = say('copied'); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(copyBox.value).then(done, function () { document.execCommand('copy'); done(); });
      else { document.execCommand('copy'); done(); }
    });
    var wa = $('#send-whatsapp');
    if (wa) wa.addEventListener('click', function () {
      if (!valid(true)) return;
      window.open(waLink(), '_blank', 'noopener');
      status.textContent = say('wa');
    });
  }

  /* ---------- map: Leaflet and the OpenStreetMap tiles load only after the click ---------- */
  function load(tag, attrs) {
    return new Promise(function (resolve, reject) {
      var el = document.createElement(tag);
      Object.keys(attrs).forEach(function (k) { el[k] = attrs[k]; });
      el.onload = resolve;
      el.onerror = reject;
      document.head.appendChild(el);
    });
  }
  function initMap() {
    var box = $('#map');
    var button = $('#map-load');
    if (!box || !button) return;
    var drawn = $('.map-static', box);  // on a phone the drawn map scrolls sideways: start in the middle
    if (drawn && drawn.scrollWidth > drawn.clientWidth) drawn.scrollLeft = (drawn.scrollWidth - drawn.clientWidth) / 2;
    button.addEventListener('click', function () {
      button.disabled = true;
      button.textContent = button.getAttribute('data-loading') || 'Loading…';
      Promise.all([
        load('link', { rel: 'stylesheet', href: '/assets/vendor/leaflet/leaflet.css' }),
        load('script', { src: '/assets/vendor/leaflet/leaflet.js' })
      ]).then(function () { buildMap(box); }, function () { button.disabled = false; button.textContent = button.getAttribute('data-error') || 'The map could not be loaded.'; });
    });
  }
  function el(tag, text, href) {
    var n = document.createElement(tag);
    if (href) n.href = href;
    n.textContent = text;
    return n;
  }
  function buildMap(box) {
    var pins = JSON.parse(box.getAttribute('data-pins'));
    var drawn = $('.map-static', box);
    if (drawn) drawn.parentNode.removeChild(drawn);  // the interactive map takes the place of the drawn one
    var live = $('.map-live');
    if (live) live.hidden = true;
    box.classList.add('is-live');
    var map = L.map(box, { scrollWheelZoom: false, zoomControl: false });
    L.control.zoom({ zoomInTitle: box.getAttribute('data-zoom-in') || 'Zoom in', zoomOutTitle: box.getAttribute('data-zoom-out') || 'Zoom out' }).addTo(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> contributors'
    }).addTo(map);
    var bounds = [];
    pins.forEach(function (p) {
      var icon = L.divIcon({ className: 'map-pin' + (p.s.length ? ' map-pin--stay' : ''), html: '<span></span>', iconSize: [20, 20], iconAnchor: [10, 10] });
      var popup = document.createElement('div');
      var title = el('p', '');
      title.className = 'map-popup-title';
      title.appendChild(el('a', p.n, p.u));
      popup.appendChild(title);
      if (p.s.length) {
        var ul = document.createElement('ul');
        ul.className = 'map-popup-list';
        p.s.forEach(function (s) { var li = document.createElement('li'); li.appendChild(el('a', s[0], s[1])); ul.appendChild(li); });
        popup.appendChild(ul);
      }
      L.marker([p.lat, p.lon], { icon: icon, title: p.n, alt: p.n }).addTo(map).bindPopup(popup);
      bounds.push([p.lat, p.lon]);
    });
    map.fitBounds(L.latLngBounds(bounds).pad(0.08));
    box.focus({ preventScroll: true });  // the button that was pressed is gone: the keyboard stays on the map
  }

  /* ---------- photos open large: tap a photo of a gallery, or a stay of the enquiry form (openStay: its cover at once,
     the others from its page); arrows, swipe, Esc ---------- */
  var openStay = null;  // set by initLightbox
  function initLightbox() {
    var galleries = $$('[data-gallery]').filter(function (g) { return !g.classList.contains('gallery--cards'); });
    if (!(galleries.length || $('.stay-open[data-photos]')) || typeof HTMLDialogElement === 'undefined') return;
    var box = document.createElement('dialog');
    box.className = 'lightbox';
    box.innerHTML = '<div class="lightbox-bar"><p class="lightbox-title"></p><span class="lightbox-count" aria-live="polite"></span>' +
      '<button type="button" class="lightbox-close" aria-label="Close">×</button><p class="lightbox-facts" hidden></p></div>' +
      '<figure class="lightbox-figure"><img alt=""><figcaption class="credit"></figcaption></figure><ul class="lightbox-has" hidden></ul>' +
      '<button type="button" class="lightbox-nav lightbox-prev" aria-label="Previous photo">←</button>' +
      '<button type="button" class="lightbox-nav lightbox-next" aria-label="Next photo">→</button>' +
      '<a class="button button--small button--light lightbox-enquire" href="/enquire/" hidden></a>' +  // a real link even while hidden
      '<div class="lightbox-enquire lightbox-stay" hidden><a class="lightbox-details" target="_blank" rel="noopener"></a>' +  // a stay of the form: its page in a tab of its own, and its box
      '<button type="button" class="button button--small button--light lightbox-take"></button></div>';
    document.body.appendChild(box);
    var img = $('img', box), caption = $('figcaption', box), title = $('.lightbox-title', box), count = $('.lightbox-count', box);
    var prev = $('.lightbox-prev', box), next = $('.lightbox-next', box), ask = $('.lightbox-enquire', box);
    var facts = $('.lightbox-facts', box), has = $('.lightbox-has', box), ofStay = $('.lightbox-stay', box), take = $('.lightbox-take', box), details = $('.lightbox-details', box);
    var figures = [], current = 0, gallery = null, stay = null;
    function sharpest(source) {
      // the smallest file that is sharp on this screen; set as src so the photo is never shown larger than it is
      var need = window.innerWidth * (window.devicePixelRatio || 1);
      var files = (source.getAttribute('srcset') || '').split(',').map(function (part) {
        var bits = part.trim().split(/\s+/);
        return { url: bits[0], w: parseInt(bits[1], 10) || 0 };
      }).filter(function (f) { return f.url; }).sort(function (x, y) { return x.w - y.w; });
      for (var k = 0; k < files.length; k++) if (files[k].w >= need) return files[k].url;
      return files.length ? files[files.length - 1].url : source.getAttribute('src');
    }
    function show(i) {
      current = Math.max(0, Math.min(figures.length - 1, i));
      img.removeAttribute('src');
      img.src = sharpest($('img', figures[current]));
      describe(figures.length);
    }
    function describe(of) {  // the words around the photo: its text, its credit, which of how many
      var credit = $('figcaption', figures[current]);
      img.alt = $('img', figures[current]).alt;
      caption.innerHTML = credit ? credit.innerHTML : '';
      count.textContent = pad(current + 1) + ' / ' + pad(of);
      prev.setAttribute('aria-disabled', current === 0 ? 'true' : 'false');  // not disabled: the focus stays in the dialog
      next.setAttribute('aria-disabled', current === figures.length - 1 ? 'true' : 'false');
    }
    function open(g, i, of) {  // of: a stay of the form, whose labels g holds
      gallery = g;
      stay = of || null;
      figures = stay ? [$('figure', stay.link.parentNode)] : $$('.gallery-item figure', g);
      title.textContent = stay ? stay.name : g.getAttribute('data-title') || '';
      box.setAttribute('aria-label', stay ? stay.name : g.getAttribute('aria-label') || 'Photos');
      $('.lightbox-close', box).setAttribute('aria-label', g.getAttribute('data-close') || 'Close');  // a translated page names its buttons
      prev.setAttribute('aria-label', g.getAttribute('data-prev-label') || 'Previous photo');
      next.setAttribute('aria-label', g.getAttribute('data-next-label') || 'Next photo');
      var href = !stay && g.getAttribute('data-enquire-href');  // the stay's enquiry button, under the photo
      ask.hidden = !href;
      ofStay.hidden = facts.hidden = has.hidden = !stay;
      if (stay) {
        taken();
        facts.textContent = stay.facts;
        has.innerHTML = '';
        stay.has.forEach(function (s) { has.appendChild(el('li', s)); });
        details.href = stay.link.href;
        details.innerHTML = '';
        details.appendChild(document.createTextNode(stay.details));
        var more = document.createElement('span');
        more.className = 'visually-hidden';
        more.textContent = ': ' + stay.name + ' (' + stay.newTab + ')';
        details.appendChild(more);
      }
      box.classList.toggle('has-enquire', !!href);
      box.classList.toggle('has-stay', !!stay);
      if (href) { ask.href = href; ask.textContent = g.getAttribute('data-enquire-label') || 'Enquire'; }
      show(i);
      document.documentElement.classList.add('has-lightbox');
      box.showModal();
    }
    /* a stay of the form: its cover shows at once, the other photos come from the stay's page (a house's from its
       collection's, read once for all of them); should that fail, the cover stays */
    var pages = {};
    function pageOf(address) {
      if (!pages[address]) {
        pages[address] = fetch(address).then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
          .then(function (text) { return new DOMParser().parseFromString(text, 'text/html'); });
        pages[address].catch(function () { delete pages[address]; });  // the next click tries again
      }
      return pages[address];
    }
    function taken() {
      take.textContent = stay.box.checked ? '✓ ' + stay.added : stay.add;
      take.classList.toggle('is-taken', stay.box.checked);
    }
    take.addEventListener('click', function () { stay.box.click(); taken(); });  // the box of the form decides (a full list refuses it)
    openStay = function (of) {
      var link = of.link, many = parseInt(link.getAttribute('data-photos'), 10);
      open(of.labels, 0, of);
      count.textContent = pad(1) + ' / ' + pad(many);
      if (many < 2 || !window.fetch) return;
      pageOf(link.href.split('#')[0]).then(function (page) {
        var all = $$('.gallery-item figure', (link.hash && page.getElementById(link.hash.slice(1))) || $('[data-gallery]', page) || page);
        if (stay !== of || !box.open || !all.length) return;  // another stay is open by now, or none
        figures = all;
        current = Math.min(current, all.length - 1);
        describe(all.length);
      }).catch(function () { if (stay === of) count.textContent = ''; });
    };
    box.addEventListener('close', function () {
      document.documentElement.classList.remove('has-lightbox');
      if (stay) return;  // the browser gives the focus back to the stay's link
      var track = $('.gallery-track', gallery);
      var item = figures[current] && figures[current].closest('.gallery-item');
      if (track && item) track.scrollLeft = item.offsetLeft - track.offsetLeft;  // the gallery shows the photo seen last
      var back = figures[current] && $('.photo-open', figures[current]);
      if (back) back.focus({ preventScroll: true });
    });
    prev.addEventListener('click', function () { if (current > 0) show(current - 1); });
    next.addEventListener('click', function () { if (current < figures.length - 1) show(current + 1); });
    $('.lightbox-close', box).addEventListener('click', function () { box.close(); });
    box.addEventListener('click', function (ev) { if (ev.target === box || ev.target.classList.contains('lightbox-figure')) box.close(); });
    document.addEventListener('keydown', function (ev) {  // the arrows work wherever the focus is while the view is open
      if (!box.open) return;
      if (ev.key === 'ArrowLeft') { ev.preventDefault(); if (current > 0) show(current - 1); }
      if (ev.key === 'ArrowRight') { ev.preventDefault(); if (current < figures.length - 1) show(current + 1); }
    });
    var startX = null;
    box.addEventListener('touchstart', function (ev) { startX = ev.touches.length === 1 ? ev.touches[0].clientX : null; }, { passive: true });
    box.addEventListener('touchend', function (ev) {
      if (startX === null) return;
      var dx = ev.changedTouches[0].clientX - startX;
      if (Math.abs(dx) > 40) show(current + (dx < 0 ? 1 : -1));
      startX = null;
    }, { passive: true });
    galleries.forEach(function (g) {
      $$('.gallery-item figure', g).forEach(function (fig, i) {
        var photo = $('img', fig);
        if (!photo) return;
        var button = document.createElement('button');  // the photo becomes a button: keyboard and screen readers can open it too
        button.type = 'button';
        button.className = 'photo-open';
        button.setAttribute('aria-haspopup', 'dialog');
        fig.insertBefore(button, photo);
        button.appendChild(photo);
        button.addEventListener('click', function () { open(g, i); });
      });
    });
  }

  /* ---------- "Where to stay": the filters; the address keeps the choice (?place=lech,megeve&type=chalet) ---------- */
  /* Where to stay: the filters Where, Type, Guests and Must-haves. On a wide screen each opens as a panel under the
     bar, one at a time (Escape, a click outside or "Done" closes it); below 64rem a "Filters" button opens the same
     panels in a sheet (a <dialog>). A stay fits one of the places and one of the types chosen, every must-have, and
     the guests when it states how many it takes (a hotel does not). The choice lives in the address
     (/stay/?place=lech,megeve&type=chalet&guests=10&with=ski-in,pool; ?type=chalet&place=megeve, #hotels and #chalets
     still work) and goes with the language menu; the history entry keeps how many stays are shown, so Back from a stay
     finds the list as it was. Without the script every stay shows. */
  function initStayFilters() {
    var box = $('[data-stay-filters]');
    var grid = $('#stay-grid');
    if (!box || !grid) return;
    var STEP = 12, MAX = 99;
    var cards = $$('#stay-grid > .card');
    var bar = $('[data-filter-bar]', box), panels = $('[data-filter-panels]', box);
    var sheet = $('[data-filter-sheet]', box), sheetBody = $('[data-filter-sheet-body]', box);
    var opener = $('[data-filter-open]', box), openerN = $('[data-filter-n]', box);
    var toggles = $$('[data-filter-toggle]', box), shows = $$('[data-filter-show]', box);
    var guests = $('#f-guests', box);
    var result = $('[data-stay-result]'), count = $('[data-filter-count]'), tags = $('[data-filter-tags]');
    var clears = $$('[data-filter-clear]'), more = $('[data-show-more]');
    var empty = $('[data-filter-empty]'), emptyLink = empty && $('a', empty);
    var enquire = emptyLink ? emptyLink.getAttribute('href').split('?')[0] : '';  // the enquiry in the page's language
    var langLinks = $$('.lang-list a').map(function (a) { return [a, a.getAttribute('href').split('?')[0]]; });
    var narrow = window.matchMedia('(max-width: 63.99rem)');
    var KEYS = ['place', 'type', 'with'];
    function inputs(key) { return $$('input[name="' + key + '"]', box); }
    var countries = byCountry($('[data-by-country]', box));
    function chosen(key) { return key === 'place' ? countries.chosen() : inputs(key).filter(function (i) { return i.checked; }); }
    function values(key) { return chosen(key).map(function (i) { return i.value; }); }
    function wanted() { var n = parseInt(guests.value, 10); return n >= 1 ? Math.min(n, MAX) : 0; }
    function say(el, n, attr) { return el.getAttribute((attr || 'data-') + (n === 1 ? 'one' : 'many')).split('{n}').join(n); }

    /* the address: several values per key, comma-separated or repeated; what the page does not know is left out */
    var params = new URLSearchParams(location.search);
    var legacy = { '#hotels': 'hotel', '#chalets': 'chalet' }[location.hash];  // the page had a section per kind until 24.10.2026
    function many(key) {
      var out = [];
      params.getAll(key).forEach(function (v) {
        v.split(',').forEach(function (x) { x = x.trim(); if (x && out.indexOf(x) < 0) out.push(x); });
      });
      return out;
    }
    KEYS.forEach(function (k) {
      var want = many(k).concat(k === 'type' && legacy ? [legacy] : []);
      inputs(k).forEach(function (i) { i.checked = want.indexOf(i.value) >= 0; });
    });
    countries.sync();
    var asked = parseInt(params.get('guests'), 10);
    guests.value = asked >= 1 && asked <= MAX ? String(asked) : '';
    var shown = STEP;
    var state = history.state;  // Back to this page: as many stays as were shown
    if (state && typeof state.shown === 'number' && state.shown > STEP && state.shown <= cards.length + STEP) shown = state.shown;

    function fits(card) {
      var places = placesOf(chosen('place')), kinds = values('type'), musts = values('with'), n = wanted();
      var types = (card.getAttribute('data-type') || '').split(' ');
      var has = (card.getAttribute('data-features') || '').split(' ');
      var takes = parseInt(card.getAttribute('data-guests'), 10);
      return (!places.length || places.indexOf(card.getAttribute('data-place')) >= 0) &&
        (!kinds.length || kinds.some(function (k) { return types.indexOf(k) >= 0; })) &&
        (!n || !takes || takes >= n) &&
        musts.every(function (m) { return has.indexOf(m) >= 0; });
    }
    function picked() {  // every choice, in the order of the bar: what its tag says and how to let it go
      var out = [];
      ['place', 'type'].forEach(function (k) {
        chosen(k).forEach(function (i) {
          // a place let go here is gone: its country does not take its turn as a whole
          out.push({ text: i.getAttribute('data-name'), drop: function () { if (k === 'place') countries.drop(i); else i.checked = false; } });
        });
      });
      if (wanted()) out.push({ text: say(guests, wanted()), drop: function () { guests.value = ''; } });
      chosen('with').forEach(function (i) { out.push({ text: i.getAttribute('data-name'), drop: function () { i.checked = false; } }); });
      return out;
    }
    function summary(toggle, items) {  // what a closed panel shows: "Any destination", "Lech am Arlberg", "Lech am Arlberg +1"
      var value = $('[data-filter-value]', toggle), name = document.createElement('span');
      value.textContent = '';
      name.className = 'filter-value-name';
      name.textContent = items.length ? items[0] : value.getAttribute('data-any');
      value.appendChild(name);
      if (items.length > 1) {  // the count in its own box: a long name is cut short, never the "+1"
        var rest = document.createElement('span');
        rest.className = 'filter-value-more';
        rest.textContent = '+' + (items.length - 1);
        value.appendChild(document.createTextNode(' '));
        value.appendChild(rest);
      }
    }
    function query() {  // the choice as the address puts it, other keys kept
      var q = new URLSearchParams(location.search), mine = { place: values('place').join(','), type: values('type').join(','),
        guests: wanted() ? String(wanted()) : '', 'with': values('with').join(',') };
      Object.keys(mine).forEach(function (k) { q.delete(k); });
      Object.keys(mine).forEach(function (k) { if (mine[k]) q.set(k, mine[k]); });  // in the order of the bar
      var s = q.toString().replace(/%2C/g, ',');
      return s ? '?' + s : '';
    }
    var writing = null;
    function put() {
      writing = null;
      try {
        history.replaceState({ shown: shown }, '', location.pathname + query() + (legacy ? '' : location.hash));
      } catch (err) { /* too many changes at once (Safari and Firefox count them): the next one writes it */ }
    }
    function write(soon) {  // at once, or a quarter of a second after the last step of the guests (true)
      var s = query();
      langLinks.forEach(function (l) { l[0].setAttribute('href', l[1] + s); });  // the same choice in another language
      window.clearTimeout(writing);
      if (soon === true) writing = window.setTimeout(put, 250);
      else put();
    }
    function apply() {
      var fitting = cards.filter(fits);
      cards.forEach(function (c) { c.hidden = fitting.indexOf(c) < 0 || fitting.indexOf(c) >= shown; });
      var n = fitting.length, items = picked();
      count.textContent = say(count, n);
      shows.forEach(function (b) { b.textContent = say(b, n); });
      more.hidden = n <= shown;
      if (empty) empty.hidden = n > 0;
      if (emptyLink) {  // "Tell us what you need" takes the places and the types into the enquiry
        var q = [];
        if (values('place').length) q.push('destination=' + values('place').join(','));
        if (values('type').length) q.push('type=' + values('type').join(','));
        emptyLink.href = enquire + (q.length ? '?' + q.join('&') : '');
      }
      tags.textContent = '';
      items.forEach(function (it) {
        var li = document.createElement('li'), b = document.createElement('button'), x = document.createElement('span');
        b.type = 'button';
        b.className = 'filter-tag';
        b.textContent = it.text;
        b.setAttribute('aria-label', tags.getAttribute('data-remove').split('{x}').join(it.text));
        x.setAttribute('aria-hidden', 'true');
        x.textContent = '×';
        b.appendChild(x);
        b.addEventListener('click', function () {
          var at = $$('.filter-tag', tags).indexOf(b);
          it.drop();
          changed();
          var left = $$('.filter-tag', tags);  // the focus goes to the next tag, or to the count when none is left
          (left[Math.min(at, left.length - 1)] || count).focus();
        });
        li.appendChild(b);
        tags.appendChild(li);
      });
      tags.hidden = !items.length;
      clears.forEach(function (c) { c.hidden = !items.length && !!c.closest('[data-stay-result]'); });  // the sheet keeps its own
      openerN.textContent = items.length;
      openerN.hidden = !items.length;
      toggles.forEach(function (t) {
        var k = t.getAttribute('data-filter-toggle');
        summary(t, k === 'guests' ? (wanted() ? [say(guests, wanted())] : []) : chosen(k).map(function (i) { return i.getAttribute('data-name'); }));
      });
      var b = $('[data-filter-show]', bar), w = b.offsetWidth;  // its width only grows: the panels under the bar stay put
      if (w > (parseFloat(b.style.minWidth) || 0)) b.style.minWidth = w + 'px';
    }
    function changed(soon) { shown = STEP; apply(); write(soon); }

    /* the panels: one open at a time */
    function panelOf(t) { return document.getElementById(t.getAttribute('aria-controls')); }
    function open() { return toggles.filter(function (t) { return t.getAttribute('aria-expanded') === 'true'; })[0]; }
    function close(t, back) {
      if (!t) return;
      t.setAttribute('aria-expanded', 'false');
      panelOf(t).hidden = true;
      if (back) t.focus();
    }
    toggles.forEach(function (t) {
      t.addEventListener('click', function () {
        var was = open();
        close(was);
        if (was === t) return;
        t.setAttribute('aria-expanded', 'true');
        panelOf(t).hidden = false;
        reveal(t, panelOf(t));
      });
    });
    box.addEventListener('focusout', function (ev) {  // the keyboard leaves an open panel: it closes, and covers nothing
      var t = open();
      if (t && !sheet.open && ev.relatedTarget && !t.parentNode.contains(ev.relatedTarget)) close(t);
    });
    $$('[data-filter-done]', box).forEach(function (b) {
      b.addEventListener('click', function () { close(open(), true); });
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && open() && !sheet.open) close(open(), box.contains(document.activeElement));
    });
    document.addEventListener('click', function (ev) {
      var t = open();
      if (t && !t.parentNode.contains(ev.target)) close(t);
    });

    /* below 64rem: the same panels, all open, in a sheet */
    function toSheet() {  // in the sheet every panel shows, one under the other
      sheetBody.appendChild(panels);
      toggles.forEach(function (t) { panelOf(t).hidden = false; });
    }
    function toBar() {
      toggles.forEach(function (t) { t.setAttribute('aria-expanded', 'false'); panelOf(t).hidden = true; });
      if (panels.parentNode !== bar) bar.insertBefore(panels, bar.firstChild);  // moved again, a focused button would lose it
    }
    opener.addEventListener('click', function () {
      close(open());
      toSheet();
      if (sheet.showModal) sheet.showModal(); else sheet.setAttribute('open', '');
      opener.setAttribute('aria-expanded', 'true');
    });
    function shut() { if (sheet.close) sheet.close(); else { sheet.removeAttribute('open'); onClose(); } }
    function onClose() {
      toBar();
      opener.setAttribute('aria-expanded', 'false');
    }
    sheet.addEventListener('close', onClose);
    sheet.addEventListener('click', function (ev) { if (ev.target === sheet) shut(); });  // the backdrop
    $$('[data-filter-close]', sheet).forEach(function (b) { b.addEventListener('click', shut); });
    var onNarrow = function () {
      close(open());
      if (narrow.matches || !sheet.open) return;
      var had = document.activeElement, f = sheet.contains(had) && had.closest('.filter');
      shut();
      onClose();  // at once, not when the close event comes: the focus needs the bar back
      ((f && $('[data-filter-toggle]', f)) || toggles[0]).focus();  // the Filters button is hidden at this width
    };
    if (narrow.addEventListener) narrow.addEventListener('change', onNarrow); else narrow.addListener(onNarrow);

    /* the choices */
    KEYS.forEach(function (k) { inputs(k).forEach(function (i) { i.addEventListener('change', changed); }); });
    guests.addEventListener('input', function () { changed(true); });
    guests.addEventListener('change', function () { guests.value = wanted() ? String(wanted()) : ''; });  // 150 shows 99, 0 nothing
    $$('[data-step]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var n = wanted() + parseInt(b.getAttribute('data-step'), 10);
        guests.value = n >= 1 ? String(Math.min(n, MAX)) : '';
        changed(true);
      });
    });
    shows.forEach(function (b) {
      b.addEventListener('click', function () {
        close(open());
        if (sheet.open) shut();
        result.scrollIntoView({ block: 'start' });
        count.focus();
      });
    });
    clears.forEach(function (c) {
      c.addEventListener('click', function () {
        KEYS.forEach(function (k) { inputs(k).forEach(function (i) { i.checked = false; }); });
        countries.clear();
        guests.value = '';
        changed();
        if (!sheet.open) count.focus();
      });
    });
    more.addEventListener('click', function () {
      var first = cards.filter(fits)[shown];
      shown += STEP;
      apply();
      write();
      var link = first && $('.card-link', first);  // the focus goes to the first stay just shown
      if (link) link.focus();
    });
    if (params.has('type') || params.has('place') || params.has('guests') || params.has('with') || legacy) write();
    else history.replaceState({ shown: shown }, '', location.href);
    legacy = null;  // the old #hotels and #chalets are read once; a later jump within the page keeps its #
    /* a jump within the page (the skip link) opens a history entry of its own: Back or Forward to an entry of this page
       keeps the choice as it is, and the entry shown gets its address at once */
    window.addEventListener('popstate', function () { write(); });
    window.addEventListener('pagehide', function () { if (writing) { window.clearTimeout(writing); put(); } });
    box.hidden = false;
    result.hidden = false;
    apply();
    langLinks.forEach(function (l) { l[0].setAttribute('href', l[1] + location.search); });
  }

  function ready() {
    initMenu();
    initLangMenu();
    $$('[data-gallery]').forEach(initGallery);
    initLightbox();
    window.addEventListener('load', initVideo);  // the video waits for the page
    initWhatsAppLinks();
    initKeep();
    initEnquiry();
    initMap();
    initStayFilters();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready);
  else ready();
})();
