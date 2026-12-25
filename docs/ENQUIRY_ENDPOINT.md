# Sending enquiries straight to us

The enquiry form can send an enquiry straight to our enquiry spreadsheet instead of opening the guest's own e-mail
app. An assistant or agent acting for a traveller can do the same with one JSON request.

Both go through a small Cloudflare Worker at `https://api.everflowexperience.com/enquiry` (`worker/enquiry.mjs`).
For each enquiry it does four things:

1. It checks what belongs there:
   - the origin and the size;
   - the data contract v2;
   - the form's own checks;
   - the values against the site's catalog (`/api/catalog.json`).
2. It passes the body on, exactly as it came, to the spreadsheet's web app (Google Apps Script). The spreadsheet then:
   - checks every field;
   - stores the enquiry;
   - sends the guest a confirmation of receipt;
   - tells us;
   - prepares the drafts to the hotels.
3. It answers with the spreadsheet's reference, such as `ENQ-2026-0001`.
4. It keeps nothing.

While `"endpoint"` in `content/site.json` is empty, the site works as before:
- the form opens the e-mail app or WhatsApp;
- no page names the Worker;
- the privacy policy is the one published.

## Switch it on

The first steps are done in a terminal, in this repository, with our Cloudflare account. Node.js must be installed;
`npx` fetches Wrangler 4. The last step is a pull request.

1. **Log in.**

   ```
   cd worker
   npx wrangler@4 login
   ```

2. **The web app's address.** The Research session gives it to you.

   ```
   npx wrangler@4 secret put EXEC_URL
   ```

   Paste the address when Wrangler asks for it. It looks like `https://script.google.com/macros/s/…/exec`.
3. **The key.** In the spreadsheet, open EFE ▸ Crear clave del Worker and copy the key from the box.

   ```
   npx wrangler@4 secret put RELAY_KEY
   ```

   Paste the key when Wrangler asks for it. It never goes into a chat, a mail or this repository.

   Both values are stored in Cloudflare only. Nothing of them reaches this public repository; `scripts/check.py`
   fails if the web app's address ever stands in a file.
4. **Deploy.**

   ```
   npx wrangler@4 deploy
   ```

   This creates `api.everflowexperience.com` with its DNS record and certificate. It needs no Email Routing: our mail
   stays with Google Workspace, and its MX records are not touched.
5. **Check it answers.** Open https://api.everflowexperience.com/enquiry in a browser. It shows a short JSON
   description of the service with `"ready": true`. `false` means a secret is missing, or the address is not a web
   app's: repeat step 2 or 3, then deploy again.
6. **Send a test enquiry.** In PowerShell, with an address of yours instead of `you@example.org`:

   ```
   Invoke-RestMethod -Method Post -Uri https://api.everflowexperience.com/enquiry -ContentType application/json `
     -Body '{"v":2,"source":"agent","agent":{"name":"Test"},"name":"Test","email":"you@example.org","adults":1,"message":"Test, please ignore"}'
   ```

   The answer has `"ok": true` and a reference such as `ENQ-2026-0001`. The enquiry must appear in the ENQUIRIES tab
   of the spreadsheet under that reference. If it does not:
   - `forbidden`: the key in Cloudflare is not the spreadsheet's; repeat step 3.
   - `unavailable`: the address is wrong, or the web app did not answer within 25 seconds; repeat step 2. A web app
     that answered later may have stored the test all the same: look in ENQUIRIES first.
   - `wrong_origin`: the body says `"source": "web"` (or names no source), like the spreadsheet's
     `test/sample_enquiry.json`, but comes without the site's Origin, as everything from a terminal does. Test with
     `"source": "agent"`, as above.
   - `npx wrangler@4 tail` shows the Worker's error names while you test, never what was sent.

   In the row of the test, `ack_sent` reads `sent` when the confirmation of receipt went to your address. `dry_run`
   means the spreadsheet's DRY_RUN is still on, and the confirmation went to NOTIFY_EMAIL instead (see step 7).
   `repeat` means this address already had a confirmation in the last 24 hours: test again with another address of
   yours. The other values: `capped`, the day's confirmations (MAX_ACKS_PER_DAY) are used up, and the spreadsheet
   sends you an alert; `off`, no mail goes out at all: NOTIFY_EMAIL is empty or not an address of our domain, or the
   web app does not run as an account of our domain; `failed`, the confirmation could not be sent, and the spreadsheet
   sends you an alert; `pending`, the enquiry is stored and its confirmation not yet marked.

   Afterwards delete the test row, or put TEST in its notes.
7. **Switch the site over, in one pull request.** The privacy policy's 3.4 then says "We then send you a short
   confirmation of receipt by email", and llms.txt and the catalog describe `agent.contact_email` as where our
   confirmation goes. That is true only once the spreadsheet's DRY_RUN is `false` and the test of step 6 reads `sent`:
   while DRY_RUN is on, every confirmation goes to NOTIFY_EMAIL, not to the guest. The Research README ("Salida en
   vivo") has the opposite order: this pull request is its step 1, and DRY_RUN = `false` its last step. Settle the
   order before this step, so that both documents say the same: either DRY_RUN goes to `false` first, or this pull
   request leaves those sentences out until it does (`tests/test_endpoint.py` checks them, and changes with them).
   - `content/site.json`: `"endpoint": "https://api.everflowexperience.com/enquiry"`, and a new `datenschutz_stand`
     (en and de). The privacy policy changes with the endpoint:
     - 3.1: Cloudflare runs the service;
     - 3.4: the form service on Cloudflare, the spreadsheet in Google Workspace, both as processors; the confirmation
       of receipt; the request counter;
     - 9: enquiries are deleted 12 months after the last contact.
   - `tests/test_enquiry.py` and `tests/test_agents.py` test the e-mail flow and assume the endpoint is off. The same
     pull request adapts them.
   - The line under the form's buttons changes by itself: `privacy` in `content/pages.json` says that the e-mail app
     or WhatsApp opens, `privacy_direct` only what the details are for.
   - Once the visitor's list ("Add to my enquiry") is in: so far only 3.4 without the endpoint says where the list is
     kept. The endpoint's part of 3.4 gets that sentence as well, and `tests/test_shortlist.py`, which checks it,
     follows.
   - Then `python scripts/build.py`, `python scripts/check.py`, `python tests/run.py` and screenshots.

   From then on the buttons read "Send enquiry" and "Continue on WhatsApp". Only the enquiry pages may connect to
   the Worker (Content-Security-Policy). llms.txt and the catalog document the data contract v2.

## A new key

Make the new key with EFE ▸ Crear clave del Worker, then put it in Cloudflare with `npx wrangler@4 secret put
RELAY_KEY`. Between the two steps the spreadsheet answers `forbidden`, and the form offers e-mail and WhatsApp
instead, with the message ready.

## Switch it off

Set `"endpoint"` back to `""` with a new `datenschutz_stand`. The form opens the e-mail app again.
`npx wrangler@4 delete` removes the Worker.

## What it keeps, and what it refuses

- **No storage, no stored logs.** Observability is off in `wrangler.toml`. The Worker writes only an error name,
  never what was entered, never the address or the key. That name is readable live with `npx wrangler@4 tail`.
- **At most 5 enquiries a minute from one IP address,** counted by Cloudflare in each of its locations: `too_many`,
  429.
- **No other website.** A request that names an origin must come from the site's own pages; the form's always does.
  Otherwise: `wrong_origin`.
- **The form's checks.** An enquiry with `"source": "web"` must come from the site's pages (`wrong_origin`). It is
  refused (`rejected`) when the hidden field `hp` is filled in, or when `t` is 3 or less: `t` is the seconds between
  opening the page and sending it. A browser cannot fake those checks; a script can, so the limits are the real guard.
- **An agent's checks.** An agent's enquiry skips the form's checks.
- **The catalog.** Destinations (or countries, for anywhere in one), types of stay, stays, houses and activities
  must be ones the catalog lists (`invalid_field:<key>`). The Worker keeps a copy for five minutes. A value that
  copy does not know has it read the catalog again past all caches, at most once a minute: a stay just published is
  taken at once, or at the latest about a minute later. A read of the catalog that takes more than two seconds
  counts as failed, and the copy decides. A read past the caches goes on even when the guest who caused it leaves.
- **Time.** The Worker waits at most 25 seconds for the spreadsheet, and takes at most about 30 in all, the catalog
  included. The form waits 35, so the Worker's answer always comes first.
- **Everything else** is checked by the spreadsheet: required fields, lengths, dates, numbers. It also keeps the
  daily limits.

The HTTP status follows the answer:

| Answer | Status |
|---|---|
| ok | 200 |
| busy | 503 |
| forbidden, server_error, unavailable (no usable answer) | 502 |
| too_many | 429 |
| any other error | 400 |

On any error the form offers the e-mail app and WhatsApp with the message ready, so a guest always gets through.
A spreadsheet that answers only after the Worker's 25 seconds may still have stored the enquiry and sent its
confirmation: the guest then sees "not sent", and the same enquiry may come in a second time, by e-mail.

`tests/test_endpoint.py` runs the Worker with Node against a stand-in for the web app (`tests/worker_host.mjs`) and
tests all of this, in the browser too.
