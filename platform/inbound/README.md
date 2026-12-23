# Custom-domain inbound mail

The public Guerrilla Mail domains are on every disposable-email blocklist, so
many registration forms reject them even though delivery works. A domain you
own is the only way to get an address that sites treat as normal mail.

This directory contains the Cloudflare Email Worker that forwards raw MIME to
the platform. The platform stores the message, and the website and Android app
read it through the same `/api/v1/mail` shape they already use.

## 1. Prepare the domain

1. Add the domain to Cloudflare (the free plan is enough).
2. Open **Email → Email Routing** and enable it. Cloudflare creates the MX and
   SPF records automatically.
3. Keep the domain's normal mail (if any) working; Email Routing only handles
   the routes you create.

## 2. Configure the platform

Open the dashboard at `/deploy/`, find **بريد النطاق المخصص**, and:

1. Enter the domain, for example `mail.example.com`.
2. Press **توليد سر الـ Webhook** and copy the secret immediately.
3. Copy the generated Worker code from the panel.

The API equivalent is:

```bash
curl -X POST https://<platform-host>/api/v1/mail/custom \
  -H 'Content-Type: application/json' \
  -d '{"domains":["mail.example.com"],"generateSecret":true}'
```

The response contains `secret` once. A later `GET /api/v1/mail/custom` reports
only `secretConfigured`; it never returns the secret again.

## 3. Create the Worker

1. In Cloudflare, open **Workers & Pages → Create → Worker**.
2. Paste the contents of `cloudflare-worker.js`.
3. Add two variables:
   - `INBOUND_URL` = `https://<platform-host>/api/v1/inbound`
   - `INBOUND_SECRET` = the secret from step 2 (use **Encrypt** / secret).
4. Deploy the Worker.

## 4. Route the domain

1. In **Email Routing → Routes**, create a catch-all route:
   - **Custom address**: `*@mail.example.com`
   - **Action**: **Send to a Worker**
   - **Destination**: the Worker from step 3.
2. Send a test message from any mailbox to `anything@mail.example.com`.
3. Open the site or app, create an address on `mail.example.com`, and the
   message should appear in the inbox.

## Notes

- The Worker forwards the original bytes, so HTML, text and attachments are
  preserved. Attachments are served through
  `/api/v1/attachment?url=custom:<id>:<index>` with the mailbox token.
- The webhook requires `Authorization: Bearer <secret>` (or
  `X-Inbound-Secret`). It returns `401` for a wrong secret, `409` when no
  custom domain is configured, and `413` above `INBOUND_MAX_BYTES` (10 MB by
  default).
- Duplicate deliveries are de-duplicated by `Message-ID` + recipient.
- Messages older than `CUSTOM_MAIL_TTL_HOURS` (72 by default) are removed on
  the next read or write.
- Environment alternative:
  `CUSTOM_MAIL_DOMAINS=mail.example.com,example.org` and `INBOUND_SECRET=...`
  before starting `platform/run.sh`.
- Keep the secret out of logs and screenshots. Rotate it from the dashboard if
  it leaks.
