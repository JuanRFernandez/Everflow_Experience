# Sending enquiries straight to us

The enquiry form can send an enquiry straight to our mailbox instead of opening the guest's own e-mail app.
An assistant or agent acting for a traveller can do the same with one JSON request.

Behind both is a small Cloudflare Worker at `https://api.everflowexperience.com/enquiry` (`worker/enquiry.mjs`). For
each enquiry it does four things:

1. It checks the enquiry against the site's catalog (`/api/catalog.json`).
2. It forwards the enquiry as one e-mail to our mailbox, with the guest's address as Reply-To.
3. It answers with a reference such as `EFE-261216-K7QX`.
4. It keeps nothing.

While `"endpoint"` in `content/site.json` is empty, the site works as before:
- the form opens the e-mail app or WhatsApp;
- no page names the Worker;
- the privacy policy is the one published.

## Switch it on

Steps 1–4 are done in our Cloudflare account. Step 5 is a pull request.

1. **Destination address.** In the Cloudflare dashboard, open everflowexperience.com, then Email, then Email
   Routing, then Destination addresses. The mailbox that receives info@everflowexperience.com must show
   **Verified**. The Worker sends only to that address. On the Workers Free plan this is the only kind of address it
   can send to.
2. **Deploy the Worker.** In a terminal, in this repository (Node.js installed; Wrangler 4.36 or later):

   ```
   cd worker
   npx wrangler@4 login
   npx wrangler@4 secret put TO
   npx wrangler@4 deploy
   ```

   `secret put TO` asks for the mailbox address. Type the verified address from step 1. It is stored in Cloudflare
   only and never goes into this public repository. `deploy` creates `api.everflowexperience.com` with its DNS record
   and certificate.
3. **Check it answers.** Open https://api.everflowexperience.com/enquiry in a browser. It shows a short JSON
   description of the service.
4. **Send a test enquiry.** In PowerShell:

   ```
   Invoke-RestMethod -Method Post -Uri https://api.everflowexperience.com/enquiry -ContentType application/json `
     -Body '{"source":"agent","agent":"Test","name":"Test","email":"test@example.org","message":"Test, please ignore"}'
   ```

   The answer has `"ok": true` and a reference, and the mail arrives in the mailbox. If the answer is `not_sent`
   (502), Cloudflare did not let the Worker send from info@everflowexperience.com. Open Email, then Email Sending, in
   the dashboard, add the domain if it asks for it, then send the test again. `npx wrangler@4 tail` shows the error
   code while you test.
5. **Switch the site over, in one pull request:**
   - `content/site.json`: `"endpoint": "https://api.everflowexperience.com/enquiry"`, and a new `datenschutz_stand`
     (en and de). The privacy policy changes with the endpoint:
     - 3.1: Cloudflare runs the service;
     - 3.4: the form service, Cloudflare as processor, the request counter;
     - 9: enquiries are deleted 12 months after the last contact.
   - Then `python scripts/build.py`, `python scripts/check.py`, `python tests/run.py` and screenshots.

   From then on the buttons read "Send enquiry" and "Continue on WhatsApp". Only the enquiry pages may connect to
   the Worker (Content-Security-Policy). llms.txt and the catalog document the JSON.

## Later: a confirmation to the guest

The Worker can send the guest who used the form a short confirmation in the page's language. The confirmation holds
the reference only, never what was typed. Sending to any address needs Cloudflare Email Sending on the Workers Paid
plan. To switch it on:

- `CONFIRM = "on"` in `worker/wrangler.toml`, then `npx wrangler@4 deploy`;
- `"confirmation": true` in `content/site.json`, with a new `datenschutz_stand`, because 3.4 gains a sentence.

Do both on the same day. An enquiry an agent sends never gets a confirmation: the agent has the reference in its
answer.

The confirmation goes to the address typed into the form. A script can pretend to be the form, so the Worker limits
it: at most one confirmation a minute to the same address, and 10 a minute in all (`CONFIRM_EACH`, `CONFIRM_ALL` in
`wrangler.toml`). Without those two limits the Worker sends no confirmation at all.

## Switch it off

Set `"endpoint"` back to `""` with a new `datenschutz_stand`. The form opens the e-mail app again.
`npx wrangler@4 delete` removes the Worker.

## What it keeps, and what it refuses

- **No storage, no stored logs.** Observability is off in `wrangler.toml`. The Worker writes only an error code,
  never what was entered, and that code is readable live with `npx wrangler@4 tail`.
- **At most 5 enquiries a minute from one IP address,** counted by Cloudflare in each of its locations.
- **The form's checks.** An enquiry with `"source": "form"` must name the site as its origin, which a browser cannot fake
  and a script can. It is refused when the hidden field is filled in or when it was sent sooner than 3 seconds after
  the page opened. The page then offers the e-mail app with the message ready, so a refused person still gets through.
  Against scripts, the rate limits are the real guard.
- **An agent's checks.** An agent's enquiry skips those form checks. Every value must be one the catalog lists, and
  name and e-mail are required.

`tests/test_endpoint.py` runs the Worker with Node (`tests/worker_host.mjs`) and tests all of this, in the browser too.
