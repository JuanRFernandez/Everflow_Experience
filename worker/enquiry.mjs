/* The enquiry service of everflowexperience.com: a Cloudflare Worker at https://api.everflowexperience.com/enquiry.

   POST /enquiry takes one enquiry as JSON, from the website's form ("source": "form") or from an assistant or agent
   acting for a traveller ("source": "agent"), checks it against the site's catalog (/api/catalog.json) and forwards it
   as one e-mail to our own mailbox, with the traveller's address as Reply-To. It keeps nothing: no database, no log of
   what was sent (it notes only an error code when a mail cannot go out). GET /enquiry describes the service.
   The keys are the enquiry link's (llms.txt, "Send the enquiry directly"); a list takes an array or one
   comma-separated string.

   The form's own checks (a field people leave empty, the seconds the page was open, and an Origin that is the site's)
   apply only to "source": "form". A browser cannot fake them; a script can, so the rate limits are the real guard.
   An agent's enquiry is checked for its values only.

   Configuration, in worker/wrangler.toml; the mailbox is a secret, never in this public repository (docs/ENQUIRY_ENDPOINT.md):
     SITE         https://everflowexperience.com: the only origin whose pages may post, and where the catalog is
     FROM         the sender, an address of the site's domain
     TO           (secret) the mailbox the enquiries go to, a verified destination address of Cloudflare Email Routing
     CONFIRM      "on": the traveller who used the form gets a short confirmation in the page's language, with no
                  word of what was entered (sending to any address needs Email Sending, beyond the Workers Free plan);
                  at most one a minute to the same address and a few a minute in all (CONFIRM_EACH, CONFIRM_ALL),
                  and none at all without those two bindings
     MIN_SECONDS  the form is refused when it was sent sooner than this after the page opened (default 3)
     EMAIL        the send_email binding;   LIMIT   the rate limit of enquiries (optional)
   No dependencies: the Workers runtime, and in the tests Node, run it as it is. */

const LANGS = ['en', 'es', 'pt', 'de'];
const LANG_NAME = { en: 'English', es: 'Spanish', pt: 'Portuguese', de: 'German' };
const LISTS = ['destination', 'type', 'stay', 'house', 'interest'];
const LIMITS = { name: 200, email: 200, phone: 40, dates: 200, ages: 200, message: 4000, agent: 100 };
const SHORTENED = ['dates', 'ages', 'message'];  // free text that may run long is shortened; a name that long is refused
const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
// the browser's own rule for type=email, with a dot in the domain: what passes here is safe in a Reply-To header
const MAIL = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;
const SLUG = /^[a-z0-9-]{1,60}$/;
const PAGE = /^\/(?:[a-z]{2}\/)?enquire\/$/;
const MAX_BODY = 32 * 1024;
const DAY = 86400000;
const LABEL = {
  name: 'Name', email: 'E-mail', phone: 'Phone', reply: 'Reply by', destination: 'Destination', type: 'Type of stay',
  stay: 'Where to stay', interest: 'Activities', date_from: 'Arrival', date_to: 'Departure', dates: 'Dates',
  adults: 'Adults', children: 'Children', ages: "Children's ages", rooms: 'Rooms or bedrooms',
};
const NEXT = 'A person on our team reads every enquiry and answers within one working day, often straight away.';
const CONFIRMATION = {  // fixed words only, never what was typed into the form; ES, PT and DE made with DeepL
  en: ['Your enquiry to EverFlow Experience ({id})',
    'Thank you for your enquiry. It has reached us under the reference {id}.',
    'A person on our team reads every enquiry and answers within one working day, often straight away.',
    'You receive this e-mail because this address was given in the enquiry form on everflowexperience.com. If you did not send it, simply ignore this e-mail.'],
  es: ['Tu consulta a EverFlow Experience ({id})',
    'Gracias por tu consulta. La recibimos con la referencia {id}.',
    'Una persona de nuestro equipo lee cada consulta y responde dentro de un día hábil, muchas veces en el momento.',
    'Recibes este correo electrónico porque esta dirección se indicó en el formulario de consulta de everflowexperience.com. Si no enviaste la consulta, simplemente ignora este correo electrónico.'],
  pt: ['Sua consulta à EverFlow Experience ({id})',
    'Agradecemos sua consulta. Ela chegou até nós com a referência {id}.',
    'Uma pessoa da nossa equipe lê cada consulta e responde em até um dia útil, muitas vezes na hora.',
    'Você recebeu este e-mail porque este endereço foi informado no formulário de consulta do site everflowexperience.com. Caso não tenha sido você quem enviou a consulta, basta ignorar este e-mail.'],
  de: ['Ihre Anfrage an EverFlow Experience ({id})',
    'Vielen Dank für Ihre Anfrage. Sie ist unter der Referenz {id} bei uns eingegangen.',
    'Eine Person aus unserem Team liest jede Anfrage und antwortet innerhalb eines Werktags, oft sofort.',
    'Sie erhalten diese E-Mail, weil diese Adresse im Anfrageformular auf everflowexperience.com angegeben wurde. Falls Sie die Anfrage nicht gesendet haben, ignorieren Sie diese E-Mail bitte einfach.'],
};

let cached = null;  // the catalog, read at most every five minutes by each copy of the Worker

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const cors = corsHeaders(request, env);
    if (url.pathname !== '/enquiry') return json({ ok: false, error: 'not_found', see: `${env.SITE}/llms.txt` }, 404, cors);
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: { ...cors, 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Max-Age': '86400' } });
    }
    if (request.method === 'GET' || request.method === 'HEAD') return json(describe(env, url), 200, cors);
    if (request.method !== 'POST') return json({ ok: false, error: 'method_not_allowed' }, 405, { ...cors, Allow: 'GET, POST, OPTIONS' });
    return enquire(request, env, cors);
  },
};

async function enquire(request, env, cors) {
  const now = Date.now();
  if (env.LIMIT) {  // per address and Cloudflare location, approximate: enough to stop a flood
    const { success } = await env.LIMIT.limit({ key: request.headers.get('CF-Connecting-IP') || 'unknown' });
    if (!success) return json({ ok: false, error: 'too_many_requests' }, 429, { ...cors, 'Retry-After': '60' });
  }
  if (!/^application\/json\b/i.test(request.headers.get('Content-Type') || '')) {
    return json({ ok: false, error: 'unsupported_media_type', expected: 'application/json' }, 415, cors);
  }
  if (Number(request.headers.get('Content-Length') || 0) > MAX_BODY) return json({ ok: false, error: 'too_large' }, 413, cors);
  const raw = await readBody(request);  // counted as it comes: a body sent in chunks has no Content-Length
  if (raw === null) return json({ ok: false, error: 'too_large' }, 413, cors);
  let input;
  try { input = JSON.parse(raw); } catch { return json({ ok: false, error: 'invalid_json' }, 400, cors); }
  if (!input || typeof input !== 'object' || Array.isArray(input)) return json({ ok: false, error: 'invalid_json' }, 400, cors);

  if (input.source === 'form') {  // the website's form: from its own pages, by a person, never filled by a bot
    if (request.headers.get('Origin') !== env.SITE) return json({ ok: false, error: 'origin' }, 403, cors);
    const least = Number(env.MIN_SECONDS || 3);
    if (input.trap || !(Number(input.t) >= least)) return json({ ok: false, error: 'refused' }, 422, cors);
  }
  const catalog = await readCatalog(env, now);
  const { enquiry, errors } = normalize(input, catalog, now);
  if (Object.keys(errors).length) {
    return json({ ok: false, error: 'invalid', errors, catalog: `${env.SITE}/api/catalog.json` }, 400, cors);
  }
  const id = reference(now);
  const writeTo = (catalog && catalog.enquiry && catalog.enquiry.email) || env.FROM;
  try {
    await env.EMAIL.send({ from: env.FROM, to: env.TO, replyTo: enquiry.email, subject: subject(enquiry, id),
      text: body(enquiry, names(catalog), id, !catalog) });
  } catch (err) {
    console.error('enquiry not sent:', (err && err.code) || 'error');  // the code only: nothing of the enquiry
    return json({ ok: false, error: 'not_sent', write_to: writeTo }, 502, cors);
  }
  if (env.CONFIRM === 'on' && enquiry.source === 'form' && await mayConfirm(env, enquiry.email)) {
    const [subj, ...lines] = CONFIRMATION[enquiry.lang];
    try {
      await env.EMAIL.send({ from: env.FROM, to: enquiry.email, replyTo: env.FROM, subject: subj.replace('{id}', id),
        text: `${lines.slice(0, 2).join('\n\n').replace('{id}', id)}\n\nEverFlow Experience\n${env.SITE}\n\n${lines[2]}\n` });
    } catch (err) {
      console.error('confirmation not sent:', (err && err.code) || 'error');  // the enquiry is in: the guest hears from us
    }
  }
  const next = (catalog && catalog.enquiry && catalog.enquiry.next) || NEXT;
  return json({ ok: true, id, next }, 200, cors);
}

async function readBody(request) {  // the text of the body, or null once it passes MAX_BODY bytes
  if (!request.body) return '';
  const reader = request.body.getReader();
  const parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY) { await reader.cancel(); return null; }
    parts.push(value);
  }
  const all = new Uint8Array(size);
  let at = 0;
  for (const p of parts) { all.set(p, at); at += p.byteLength; }
  return new TextDecoder().decode(all);
}

async function mayConfirm(env, email) {  // one confirmation a minute to an address, a few a minute in all: no mail bomb
  if (!env.CONFIRM_EACH || !env.CONFIRM_ALL) return false;
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(email.toLowerCase()));
  const key = Array.from(new Uint8Array(digest).slice(0, 16), (b) => b.toString(16).padStart(2, '0')).join('');
  if (!(await env.CONFIRM_EACH.limit({ key })).success) return false;
  return (await env.CONFIRM_ALL.limit({ key: 'all' })).success;
}

/* ---------- the enquiry: every key checked, the free text cleaned, the values the catalog's ---------- */

function normalize(input, catalog, now) {
  const errors = {};
  const q = { source: input.source === 'form' ? 'form' : 'agent' };
  if (input.source !== undefined && input.source !== 'form' && input.source !== 'agent') errors.source = '"form" or "agent"';
  q.lang = LANGS.includes(input.lang) ? input.lang : 'en';
  q.page = q.source === 'form' && typeof input.page === 'string' && PAGE.test(input.page) ? input.page : '';
  for (const k of ['name', 'email', 'phone', 'dates', 'ages', 'message', 'agent']) q[k] = text(input, k, errors);
  if (!q.name && !errors.name) errors.name = 'required';
  if (!q.email && !errors.email) errors.email = 'required';
  else if (q.email && !MAIL.test(q.email)) errors.email = 'a valid e-mail address';
  if (q.phone && q.source === 'agent' && (q.phone.match(/\d/g) || []).length < 6) {  // a guest's own words pass, as the form takes them
    errors.phone = 'a phone number with the country code, such as +49 …';
  }
  q.reply = input.reply === undefined || input.reply === '' ? 'email' : input.reply;
  if (q.reply !== 'email' && q.reply !== 'whatsapp') errors.reply = '"email" or "whatsapp"';
  if (q.reply === 'whatsapp' && !q.phone && !errors.phone) errors.phone = 'required for a reply on WhatsApp';
  q.advise = yes(input.advise);
  q.flexible = yes(input.flexible);
  const today = Math.floor(now / DAY) * DAY;
  const d = new Date(today);
  const first = today - DAY;  // a day of leeway: in Buenos Aires at 22:00 it is still yesterday in UTC terms
  const last = Date.UTC(d.getUTCFullYear() + 3, d.getUTCMonth(), d.getUTCDate()) + DAY;
  q.date_from = date(input, 'date_from', errors, first, last);
  q.date_to = date(input, 'date_to', errors, first, last);
  if (q.date_from && q.date_to && q.date_to < q.date_from) errors.date_to = 'not before date_from';
  for (const k of ['adults', 'children', 'rooms']) q[k] = count(input, k, errors);
  if (!(q.children > 0)) q.ages = '';  // the ages come with the children
  const known = names(catalog);
  for (const k of LISTS) {
    q[k] = list(input, k, errors);
    if (errors[k]) continue;
    const bad = q[k].filter((v) => (known ? !known[k].has(v) : k === 'house' ? v.length > 80 : !SLUG.test(v)));
    if (bad.length) errors[k] = `not in the catalog: ${bad.slice(0, 5).join(', ')}`;
  }
  if (known && !errors.house && !errors.stay) {  // a house brings its stay
    for (const h of q.house) { const s = known.houseStay.get(h); if (s && !q.stay.includes(s)) q.stay.push(s); }
  }
  return { enquiry: q, errors };
}

function clean(v, multiline) {
  let s = String(v).normalize('NFC');
  if (multiline) {
    s = s.replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069]/g, '');
    return s.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  }
  return s.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069]+/g, ' ').replace(/\s+/g, ' ').trim();
}

function text(input, key, errors) {
  const v = input[key];
  if (v === undefined || v === null || v === '') return '';
  if (typeof v !== 'string' && typeof v !== 'number') { errors[key] = 'a string'; return ''; }
  let s = clean(v, key === 'message');
  if (s.length > LIMITS[key]) {
    if (!SHORTENED.includes(key)) { errors[key] = `at most ${LIMITS[key]} characters`; return ''; }
    s = `${s.slice(0, LIMITS[key] - 2).trimEnd()} …`;
  }
  return s;
}

function list(input, key, errors) {
  const v = input[key];
  if (v === undefined || v === null || v === '') return [];
  const items = Array.isArray(v) ? v : typeof v === 'string' ? v.split(',') : null;
  if (!items || items.length > 40 || items.some((x) => typeof x !== 'string')) {
    errors[key] = 'a list of strings, or one comma-separated string';
    return [];
  }
  const out = [];
  for (const x of items) { const s = clean(x); if (s && !out.includes(s)) out.push(s); }
  return out;
}

function yes(v) { return v === true || v === 1 || (typeof v === 'string' && /^(1|true|yes)$/i.test(v.trim())); }

function count(input, key, errors) {
  const v = input[key];
  if (v === undefined || v === null || v === '') return null;
  const s = String(v).trim();
  if (!/^\d{1,3}$/.test(s)) { errors[key] = 'a whole number from 0 to 999'; return null; }
  return Number(s);
}

function date(input, key, errors, first, last) {
  const v = input[key];
  if (v === undefined || v === null || v === '') return '';
  const m = typeof v === 'string' ? ISO.exec(v.trim()) : null;
  const t = m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) : NaN;
  const back = new Date(t);
  if (!m || back.getUTCMonth() !== +m[2] - 1 || back.getUTCDate() !== +m[3]) { errors[key] = 'a date as YYYY-MM-DD'; return ''; }
  if (t < first || t > last) { errors[key] = 'from today up to three years ahead'; return ''; }
  return v.trim();
}

/* ---------- the catalog: the values an enquiry may take, and their names for the mail ---------- */

async function readCatalog(env, now) {
  if (cached && now - cached.at < 5 * 60000) return cached.data;
  try {
    const res = await fetch(`${env.SITE}/api/catalog.json`, { cf: { cacheTtl: 300, cacheEverything: true } });
    if (!res.ok) throw new Error(`status ${res.status}`);
    const data = await res.json();
    if (!data || !Array.isArray(data.destinations)) throw new Error('not the catalog');
    cached = { at: now, data };
    return data;
  } catch (err) {  // an enquiry is never lost to it: without the catalog the values are taken as they come
    console.error('catalog unavailable:', String((err && err.message) || err).slice(0, 80));
    return cached ? cached.data : null;
  }
}

function names(catalog) {
  if (!catalog) return null;
  const map = (items) => new Map((items || []).map((x) => [x.slug, x.name]));
  const house = new Map(), houseStay = new Map();
  for (const s of catalog.stays || []) {
    for (const h of s.houses || []) { house.set(h.name, h.name); houseStay.set(h.name, s.slug); }
  }
  return { destination: map(catalog.destinations), type: map(catalog.types), stay: map(catalog.stays),
    interest: map(catalog.interests), house, houseStay };
}

/* ---------- the mail to our mailbox ---------- */

function subject(q, id) {
  return `Trip enquiry${q.source === 'agent' ? ' (agent)' : ''}: ${q.name.slice(0, 80)} · ${id}`;
}

function body(q, known, id, unchecked) {
  const name = (k, v) => (known && known[k].get(v)) || v;
  const lines = [q.source === 'form'
    ? `Trip enquiry ${id}, sent with the form on ${q.page || 'the website'} (${LANG_NAME[q.lang]}).`
    : `Trip enquiry ${id}, sent by an assistant or agent${q.agent ? ` (${q.agent})` : ''} for the traveller. Reply in ${LANG_NAME[q.lang]}.`, ''];
  const add = (k, v) => { if (v !== '' && v !== null && !(Array.isArray(v) && !v.length)) lines.push(`${LABEL[k]}: ${Array.isArray(v) ? v.join(' · ') : v}`); };
  add('name', q.name);
  add('email', q.email);
  add('phone', q.phone);
  add('reply', q.reply === 'whatsapp' ? 'WhatsApp' : 'E-mail');
  add('destination', q.destination.map((v) => name('destination', v)).concat(q.advise ? ['Not sure yet: advise me'] : []));
  add('type', q.type.map((v) => name('type', v)));
  const where = [];
  for (const s of q.stay) {
    const mine = known ? q.house.filter((h) => known.houseStay.get(h) === s) : [];
    if (mine.length) mine.forEach((h) => where.push(`${h} (${name('stay', s)})`));
    else where.push(name('stay', s));
  }
  if (!known) q.house.forEach((h) => where.push(h));
  add('stay', where);
  add('interest', q.interest.map((v) => name('interest', v)));
  add('date_from', q.date_from);
  add('date_to', q.date_to);
  add('dates', (q.flexible ? ['flexible'] : []).concat(q.dates ? [q.dates] : []));
  add('adults', q.adults);
  if (q.children > 0) { add('children', q.children); add('ages', q.ages); }
  add('rooms', q.rooms);
  if (q.message) lines.push('', q.message);
  if (unchecked) lines.push('', '(The catalog could not be read: the values above are as they came.)');
  lines.push('', `Answer with Reply: it goes to ${q.email}.${q.reply === 'whatsapp' ? ' They asked for the reply on WhatsApp.' : ''}`);
  return `${lines.join('\n')}\n`;
}

function reference(now) {  // EFE-261216-K7QX: the day and four letters, to find the mail again
  const d = new Date(now);
  const pad = (n) => String(n).padStart(2, '0');
  const abc = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const r = crypto.getRandomValues(new Uint8Array(4));
  return `EFE-${String(d.getUTCFullYear()).slice(2)}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}-${Array.from(r, (b) => abc[b % 32]).join('')}`;
}

/* ---------- the answers ---------- */

function corsHeaders(request, env) {  // only the site's own pages may read the answer in a browser
  const h = { Vary: 'Origin' };
  if (request.headers.get('Origin') === env.SITE) h['Access-Control-Allow-Origin'] = env.SITE;
  return h;
}

function describe(env, url) {
  return {
    name: 'EverFlow Experience: enquiries',
    post: `${url.origin}/enquiry`,
    content_type: 'application/json',
    required: ['name', 'email'],
    source: '"agent" when an assistant or agent sends the enquiry for a traveller, once the traveller has agreed to it',
    docs: `${env.SITE}/llms.txt`,
    catalog: `${env.SITE}/api/catalog.json`,
  };
}

function json(data, status, headers) {
  return new Response(JSON.stringify(data), { status, headers: { ...headers, 'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' } });
}
