/* Runs the enquiry Worker (worker/enquiry.mjs) on a local port for tests/test_endpoint.py, as the Workers runtime
   would: Node has the same fetch, Request and Response. Behind it stands a stand-in for the enquiry spreadsheet's web
   app that answers as Apps Script does: a 302 to a second address, which the Worker follows as GET and which gives
   the JSON. The Worker's requests to https://script.google.com go to the stand-in; nothing leaves this machine but
   what the Worker asks of the site (the catalog, from the test's own server). The rate limit counts in memory.

     node tests/worker_host.mjs <site origin>     prints the port, then serves until stdin closes

   Besides /enquiry: GET /__relayed gives what reached the stand-in (relay_key, Content-Type and body of each POST; the
   method of each follow-up request), the Worker's reads of the catalog, each with its query and the cf options it
   asked Cloudflare's cache for, which Node ignores, and how many promises the Worker handed to ctx.waitUntil (kept;
   Node never cancels a request, Cloudflare may once its client is gone).

   POST /__env changes the configuration: limit (requests allowed before 429; resets the count), MIN_SECONDS,
   EXEC_URL, RELAY_KEY, answer, what the stand-in answers next: "ok", "error:<code>", "html" (a page, not JSON) or
   "down" (the connection drops), delay, milliseconds the stand-in waits before it answers, advance, seconds the clock
   (Date.now) moves on (back, when negative), so the Worker's copy of the catalog grows old without a wait, jump,
   seconds the clock moves on while the Worker reads the catalog next, as if that read took so long, stuck: the
   next read past the caches never ends, as on Cloudflare one whose request was cancelled, and cut, milliseconds the
   Worker's wait for the spreadsheet (its 25 seconds, the only timer of that length) lasts instead, while set: 0 ends it. */
import http from 'node:http';
import worker from '../worker/enquiry.mjs';

const realNow = Date.now;
let ahead = 0;  // milliseconds the clock has been moved on (POST /__env {"advance": seconds})
Date.now = () => realNow() + ahead;

const site = process.argv[2];
const KEY = 'test-relay-key-0123456789abcdef0123456789abcdef';
const state = { limit: 1000, count: 0, answer: 'ok', next: 1, delay: 0, jump: 0, stuck: false, cut: 0 };
const realTimeout = AbortSignal.timeout.bind(AbortSignal);
AbortSignal.timeout = (ms) => realTimeout(state.cut && ms === 25000 ? state.cut : ms);  // the spreadsheet's 25 seconds, cut
const relayed = { posts: [], followed: [], catalog: [], kept: 0 };
const ctx = { waitUntil(p) { relayed.kept += 1; Promise.resolve(p).catch(() => {}); } };  // as the Workers runtime's, without the cancelling
const env = {
  SITE: site,
  MIN_SECONDS: '1',
  EXEC_URL: 'https://script.google.com/macros/s/TEST/exec',
  RELAY_KEY: KEY,
  LIMIT: { async limit() { state.count += 1; return { success: state.count <= state.limit }; } },
};

async function bodyOf(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  return Buffer.concat(chunks);
}

/* the stand-in for the spreadsheet's web app */
const answers = new Map();
const script = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://script');
  const raw = await bodyOf(req);
  if (u.pathname === '/macros/s/TEST/exec' && req.method === 'POST') {
    relayed.posts.push({ key: u.searchParams.get('relay_key'), type: req.headers['content-type'] || '', body: raw.toString('utf8') });
    if (state.delay) {
      await new Promise((done) => { setTimeout(done, state.delay); });
      if (res.destroyed || req.socket.destroyed) return;  // the Worker has stopped waiting
    }
    if (state.answer === 'down') { req.socket.destroy(); return; }
    let data;
    if (u.searchParams.get('relay_key') !== KEY) data = { ok: false, error: 'forbidden' };
    else if (state.answer.startsWith('error:')) data = { ok: false, error: state.answer.slice(6) };
    else if (state.answer === 'html') data = null;
    else data = { ok: true, id: `ENQ-${new Date().getFullYear()}-${String(state.next++).padStart(4, '0')}` };
    const token = `k${answers.size + 1}`;
    answers.set(token, data);
    res.writeHead(302, { Location: `http://127.0.0.1:${script.address().port}/macros/echo?user_content_key=${token}` });
    res.end();
    return;
  }
  if (u.pathname === '/macros/echo') {
    relayed.followed.push({ method: req.method, length: raw.length });
    const data = answers.get(u.searchParams.get('user_content_key'));
    if (data === null) {
      res.writeHead(200, { 'Content-Type': 'text/html' });
      res.end('<html><body>Sorry, unable to open the file at this time.</body></html>');
      return;
    }
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(data));
    return;
  }
  res.writeHead(404);
  res.end();
});

const realFetch = globalThis.fetch;
globalThis.fetch = (input, init) => {  // the web app's address leads to the stand-in
  const u = new URL(input instanceof Request ? input.url : String(input));
  if (u.hostname === 'script.google.com') return realFetch(`http://127.0.0.1:${script.address().port}${u.pathname}${u.search}`, init);
  if (u.pathname === '/api/catalog.json') {
    relayed.catalog.push({ query: u.search, cf: (init && init.cf) || null });
    if (state.jump) { ahead += state.jump * 1000; state.jump = 0; }
    if (state.stuck && u.search.startsWith('?fresh=')) { state.stuck = false; return new Promise(() => {}); }  // its timeout too
  }
  return realFetch(input, init);
};

const PASS = ['content-type', 'content-length', 'origin', 'cf-connecting-ip'];
const server = http.createServer(async (req, res) => {
  const raw = await bodyOf(req);
  if (req.url === '/__relayed') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(relayed));
    return;
  }
  if (req.url === '/__env' && req.method === 'POST') {
    const patch = JSON.parse(raw.toString('utf8'));
    if ('limit' in patch) { state.limit = patch.limit; state.count = 0; }
    if ('answer' in patch) state.answer = patch.answer;
    if ('advance' in patch) ahead += patch.advance * 1000;
    if ('delay' in patch) state.delay = patch.delay;
    if ('jump' in patch) state.jump = patch.jump;
    if ('stuck' in patch) state.stuck = Boolean(patch.stuck);
    if ('cut' in patch) state.cut = patch.cut;
    for (const k of ['MIN_SECONDS', 'EXEC_URL', 'RELAY_KEY']) if (k in patch) env[k] = patch[k];
    res.writeHead(204);
    res.end();
    return;
  }
  const headers = new Headers();
  for (const k of PASS) if (req.headers[k] !== undefined) headers.set(k, req.headers[k]);
  const body = ['GET', 'HEAD', 'OPTIONS'].includes(req.method) ? undefined : raw;
  try {
    const answer = await worker.fetch(new Request(`http://${req.headers.host}${req.url}`, { method: req.method, headers, body }), env, ctx);
    res.writeHead(answer.status, Object.fromEntries(answer.headers));
    res.end(Buffer.from(await answer.arrayBuffer()));
  } catch (err) {
    res.writeHead(500, { 'Content-Type': 'text/plain' });
    res.end(`the Worker threw: ${err && err.stack}`);
  }
});
script.listen(0, '127.0.0.1', () => {
  server.listen(0, '127.0.0.1', () => { process.stdout.write(`${server.address().port}\n`); });
});
process.stdin.on('end', () => process.exit(0));
process.stdin.resume();
