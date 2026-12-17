/* The enquiry service of everflowexperience.com: a Cloudflare Worker at https://api.everflowexperience.com/enquiry.

   POST /enquiry takes one enquiry in the data contract v2 (llms.txt, "Send the enquiry directly"), from the website's
   form ("source": "web") or from an assistant or agent acting for a traveller ("source": "agent"). The Worker checks
   what belongs here, then passes the body on exactly as it came to our enquiry spreadsheet, a Google Apps Script web
   app. The spreadsheet checks every field, stores the enquiry, confirms it to the traveller and answers with its
   reference (ENQ-2026-0001). The Worker keeps nothing and never logs a part of an enquiry. GET /enquiry describes it.

   Checked here, before the spreadsheet is asked:
   - at most 5 requests a minute from one IP address (LIMIT);
   - a request that names an origin comes from the site's own pages; the form's always does;
   - the size (20,000 characters at most, as the spreadsheet), the JSON, "v": 2 and the source;
   - the form's own checks, for "source": "web" only: the field people leave empty ("hp") and the seconds the page was
     open ("t", more than MIN_SECONDS). A browser cannot fake its origin; a script can, so the limits are the real guard;
   - destinations, stay_types, stays (with their houses) and interests against the site's catalog (/api/catalog.json),
     read at most every five minutes; a value that copy does not know has the catalog read again past both caches,
     once the copy is more than a minute old and at most once a minute, so a stay just published is mostly taken at
     once, and at the latest about six minutes later.

   The answer is the spreadsheet's, with an HTTP status for it: ok 200; busy 503; forbidden and server_error 502;
   any other error 400. The Worker's own: too_many 429; no usable answer from the spreadsheet 502 ("unavailable").

   Configuration, in worker/wrangler.toml. The two secrets are never written in this public repository
   (docs/ENQUIRY_ENDPOINT.md):
     EXEC_URL     (secret) the web app's address, https://script.google.com/…/exec
     RELAY_KEY    (secret) the key the web app expects, sent as ?relay_key=… (Apps Script reads no request headers)
     SITE         https://everflowexperience.com: the only origin whose pages may post, and where the catalog is
     MIN_SECONDS  the form is refused when it was sent this many seconds after the page opened, or sooner (3)
     LIMIT        the rate limit binding (optional)
   No dependencies: the Workers runtime, and in the tests Node, run it as it is. */

const VERSION = 2;
const MAX_CHARS = 20000;          // the spreadsheet's limit on the body
const MAX_BYTES = 4 * MAX_CHARS;  // the most those characters take in UTF-8: reading stops beyond it
const WAIT = 25000;               // the spreadsheet stores the enquiry and sends its mails before it answers
// a web app's address: script.google.com/macros/s/…/exec, or …/a/macros/<domain>/s/…/exec for a Workspace account
const EXEC = /^https:\/\/script\.google\.com\/(?:a\/macros\/[a-z0-9.-]+|macros)\/s\/[\w-]+\/exec$/;
const ID = /^[A-Z][A-Z0-9-]{2,39}$/;                  // the spreadsheet's reference: ENQ-2026-0001
const CODE = /^[a-z_]{1,40}(?::[a-z_.]{1,60})?$/;     // its error codes: busy, invalid_field:agent.name
const STATUS = { busy: 503, forbidden: 502, server_error: 502, unavailable: 502, too_many: 429 };
const LISTS = { destinations: 'destinations', stay_types: 'types', interests: 'interests' };  // key: the catalog's list

let cached = null;  // the catalog, read at most every five minutes by each copy of the Worker
let freshAt = 0;    // when this copy last read it past the caches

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
    const result = await enquire(request, env);
    const status = result.ok ? 200 : STATUS[result.error] || 400;
    return json(result, status, status === 429 ? { ...cors, 'Retry-After': '60' } : cors);
  },
};

async function enquire(request, env) {
  if (env.LIMIT) {  // per address and Cloudflare location, approximate: enough to stop a flood
    const { success } = await env.LIMIT.limit({ key: request.headers.get('CF-Connecting-IP') || 'unknown' });
    if (!success) return fail('too_many');
  }
  const origin = request.headers.get('Origin');
  if (origin !== null && origin !== env.SITE) return fail('wrong_origin');  // a page of another website, never
  const type = (request.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
  if (type && type !== 'application/json' && type !== 'text/plain') return fail('unsupported_media_type');
  if (Number(request.headers.get('Content-Length') || 0) > MAX_BYTES) return fail('too_large');
  const raw = await readBody(request);  // counted as it comes: a body sent in chunks has no Content-Length
  if (raw === null) return fail('too_large');
  let text;
  try { text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(raw); } catch { return fail('invalid_json'); }
  if (text.length > MAX_CHARS) return fail('too_large');
  let input;
  try { input = JSON.parse(text); } catch { return fail('invalid_json'); }
  if (!input || typeof input !== 'object' || Array.isArray(input)) return fail('invalid_json');
  if (input.v !== VERSION) return fail('unsupported_version');
  const source = input.source === undefined ? 'web' : input.source;  // as the spreadsheet reads it
  if (source !== 'web' && source !== 'agent') return fail('invalid_field:source');
  if (source === 'web') {  // the website's form: from its own pages, by a person, never filled in by a bot
    if (origin !== env.SITE) return fail('wrong_origin');
    const t = input.t;
    if (input.hp !== '' || typeof t !== 'number' || !Number.isFinite(t) || t <= Number(env.MIN_SECONDS || 3)) return fail('rejected');
  }
  const wrong = await checkCatalog(input, env);
  if (wrong) return fail(`invalid_field:${wrong}`);
  return relay(raw, env);
}

async function readBody(request) {  // the bytes of the body, or null once they pass MAX_BYTES
  if (!request.body) return new Uint8Array(0);
  const reader = request.body.getReader();
  const parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BYTES) { await reader.cancel(); return null; }
    parts.push(value);
  }
  const all = new Uint8Array(size);
  let at = 0;
  for (const p of parts) { all.set(p, at); at += p.byteLength; }
  return all;
}

/* ---------- the catalog: the values an enquiry may name ---------- */

function offCatalog(q, catalog) {  // the first key with a value the catalog does not list, or ''
  if (!catalog) return '';  // not readable just now: the spreadsheet still checks the form of every value
  for (const [key, list] of Object.entries(LISTS)) {
    const v = q[key];
    if (v === undefined || v === null) continue;
    const known = new Set((catalog[list] || []).map((x) => x.slug));
    if (!Array.isArray(v) || v.some((x) => !known.has(x))) return key;
  }
  if (q.stays === undefined || q.stays === null) return '';
  if (!Array.isArray(q.stays)) return 'stays';
  const houses = new Map((catalog.stays || []).map((s) => [s.slug, new Set((s.houses || []).map((h) => h.name))]));
  for (const s of q.stays) {  // {stay}, or {stay, house} with a house of that stay
    const own = s && typeof s === 'object' && !Array.isArray(s) ? houses.get(s.stay) : undefined;
    if (!own) return 'stays';
    if (s.house !== undefined && s.house !== null && s.house !== '' && !own.has(s.house)) return 'stays';
  }
  return '';
}

async function checkCatalog(input, env) {  // the first key with a value the catalog does not list, or ''
  const wrong = offCatalog(input, await readCatalog(env));
  /* the copy here, and Cloudflare's, may be minutes older than the site: a value it does not know has the catalog
     read once more past both caches, once that copy is more than a minute old and at most once a minute */
  const now = Date.now();
  if (!wrong || !cached || now - cached.at <= 60000 || now - freshAt <= 60000) return wrong;
  freshAt = now;
  const data = await loadCatalog(`${env.SITE}/api/catalog.json?fresh=${now}`);
  return data ? offCatalog(input, data) : wrong;
}

async function readCatalog(env) {
  if (cached && Date.now() - cached.at < 5 * 60000) return cached.data;
  const data = await loadCatalog(`${env.SITE}/api/catalog.json`, { cf: { cacheTtl: 300, cacheEverything: true } });
  return data || (cached ? cached.data : null);
}

async function loadCatalog(url, init) {  // the catalog, kept for the next enquiries; null when it cannot be read
  const now = Date.now();
  try {
    const res = await fetch(url, init);
    if (!res.ok) throw new Error(`status ${res.status}`);
    const data = await res.json();
    if (!data || !Array.isArray(data.destinations) || !Array.isArray(data.stays)) throw new Error('not the catalog');
    cached = { at: now, data };
    return data;
  } catch (err) {  // an enquiry is never lost to it: the spreadsheet checks the values on its own
    console.error('catalog unavailable:', String((err && err.message) || err).slice(0, 80));
    return null;
  }
}

/* ---------- the spreadsheet ---------- */

function ready(env) {  // both secrets are set, and the address is a web app's
  return typeof env.EXEC_URL === 'string' && EXEC.test(env.EXEC_URL) && typeof env.RELAY_KEY === 'string' && env.RELAY_KEY.length >= 32;
}

async function relay(raw, env) {  // the body as it came, as text; Apps Script answers through a redirect, followed as GET
  if (!ready(env)) {
    console.error('relay: EXEC_URL or RELAY_KEY is missing or wrong');
    return fail('unavailable');
  }
  const target = new URL(env.EXEC_URL);
  target.searchParams.set('relay_key', env.RELAY_KEY);
  let res;
  try {
    res = await fetch(target, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: raw,
      redirect: 'follow', signal: AbortSignal.timeout(WAIT) });
  } catch (err) {
    console.error('relay failed:', (err && err.name) || 'error');  // the name only: never the address, never the key
    return fail('unavailable');
  }
  let data = null;
  try { data = res.ok ? await res.json() : null; } catch { data = null; }
  if (data && data.ok === true && typeof data.id === 'string' && ID.test(data.id)) return { ok: true, id: data.id };
  if (data && data.ok === false && typeof data.error === 'string' && CODE.test(data.error)) return fail(data.error);
  console.error('relay: no usable answer, status', res.status);
  return fail('unavailable');
}

/* ---------- the answers ---------- */

function fail(error) { return { ok: false, error }; }

function corsHeaders(request, env) {  // only the site's own pages may read the answer in a browser
  const h = { Vary: 'Origin' };
  if (request.headers.get('Origin') === env.SITE) h['Access-Control-Allow-Origin'] = env.SITE;
  return h;
}

function describe(env, url) {
  return {
    name: 'EverFlow Experience: enquiries',
    v: VERSION,
    post: `${url.origin}/enquiry`,
    content_type: 'application/json',
    source: '"agent" when an assistant or agent sends the enquiry for a traveller, once the traveller has agreed to it',
    docs: `${env.SITE}/llms.txt`,
    catalog: `${env.SITE}/api/catalog.json`,
    ready: ready(env),
  };
}

function json(data, status, headers) {
  return new Response(JSON.stringify(data), { status, headers: { ...headers, 'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' } });
}
