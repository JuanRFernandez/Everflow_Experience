/* Runs the enquiry Worker (worker/enquiry.mjs) on a local port for tests/test_endpoint.py, as the Workers runtime
   would: Node has the same fetch, Request and Response. The mail binding only records what it is given, and the rate
   limit counts in memory.

     node tests/worker_host.mjs <site origin>     prints the port, then serves until stdin closes

   Besides /enquiry: GET /__sent gives the mails recorded so far; POST /__env changes the configuration (CONFIRM,
   MIN_SECONDS, fail: the next sends throw, limit: requests allowed before 429, which also resets the counts of the
   confirmation's limits: one a minute to an address, ten in all). */
import http from 'node:http';
import worker from '../worker/enquiry.mjs';

const site = process.argv[2];
const sent = [];
const state = { fail: false, limit: 1000, count: 0 };
const keyed = (max) => ({ max, counts: new Map(), async limit({ key }) {  // a rate limit per key, as Cloudflare's
  this.counts.set(key, (this.counts.get(key) || 0) + 1);
  return { success: this.counts.get(key) <= this.max };
} });
const env = {
  SITE: site,
  FROM: 'info@everflowexperience.com',
  TO: 'mailbox@example.org',
  CONFIRM: 'off',
  MIN_SECONDS: '1',
  EMAIL: {
    async send(message) {
      if (state.fail) { const err = new Error('refused'); err.code = 'E_TEST'; throw err; }
      sent.push(message);
      return { messageId: `test-${sent.length}` };
    },
  },
  LIMIT: { async limit() { state.count += 1; return { success: state.count <= state.limit }; } },
  CONFIRM_EACH: keyed(1),
  CONFIRM_ALL: keyed(10),
};
const PASS = ['content-type', 'content-length', 'origin', 'cf-connecting-ip'];

const server = http.createServer(async (req, res) => {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const raw = Buffer.concat(chunks);
  if (req.url === '/__sent') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(sent));
    return;
  }
  if (req.url === '/__env' && req.method === 'POST') {
    const patch = JSON.parse(raw.toString('utf8'));
    for (const k of ['fail', 'limit']) if (k in patch) state[k] = patch[k];
    if ('limit' in patch) { state.count = 0; env.CONFIRM_EACH.counts.clear(); env.CONFIRM_ALL.counts.clear(); }
    for (const k of ['CONFIRM', 'MIN_SECONDS']) if (k in patch) env[k] = patch[k];
    res.writeHead(204);
    res.end();
    return;
  }
  const headers = new Headers();
  for (const k of PASS) if (req.headers[k] !== undefined) headers.set(k, req.headers[k]);
  const body = ['GET', 'HEAD', 'OPTIONS'].includes(req.method) ? undefined : raw;
  try {
    const answer = await worker.fetch(new Request(`http://${req.headers.host}${req.url}`, { method: req.method, headers, body }), env, {});
    res.writeHead(answer.status, Object.fromEntries(answer.headers));
    res.end(Buffer.from(await answer.arrayBuffer()));
  } catch (err) {
    res.writeHead(500, { 'Content-Type': 'text/plain' });
    res.end(`the Worker threw: ${err && err.stack}`);
  }
});
server.listen(0, '127.0.0.1', () => { process.stdout.write(`${server.address().port}\n`); });
process.stdin.on('end', () => process.exit(0));
process.stdin.resume();
