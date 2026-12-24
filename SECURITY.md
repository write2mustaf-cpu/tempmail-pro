# TempMail Pro — security model

This document describes the layers that are actually implemented in the APK and
the delivery platform. It is deliberately specific: a control that is not wired
into a build, a server check or a test is not listed as protection.

## Threat model

We defend against the common distribution attacks on a free APK:

| Threat | Control |
| :--- | :--- |
| APK/DEX is edited after signing | APK Signature Scheme v2/v3 verification; the runtime compares the signing certificate with the pinned SHA-256 before building any screen |
| The app is re-signed and republished as a clone | The signature pin fails and `SecurityBlockActivity` is the only screen reached |
| A repackaged build tries to hide behind a debugger or hook | Release builds reject an attached debugger; `frida`, `xposed`, `substrate`, `lsposed` markers in `/proc/self/maps` are reported as critical |
| The API is impersonated or downgraded to cleartext | `network_security_config.xml` disables cleartext and pins the Let's Encrypt intermediate + ISRG root for the API host |
| API keys are extracted from the APK | No API key or private key is compiled into the app; account credentials are encrypted with an Android Keystore AES-GCM key |
| The backend receives forged deployment/provider requests | Mutations require `PLATFORM_ADMIN_TOKEN` (or an unproxied loopback caller); provider keys and backend env are admin-only |
| Brute force / request floods | Per-client, per-bucket fixed-window limits with `Retry-After`; body size limits |
| A modified build runs silently | Security events are stored locally in an encrypted, bounded journal and posted to the platform; high/critical events can alert the Telegram admin |

The client checks are **defence in depth, not a DRM guarantee**. A determined
attacker with the signing key, a patched runtime and a rooted device can always
remove a client-side check. The server-side controls below are what make a stolen
client token or a forged deployment request fail even when the APK is unpacked.

## Android APK

- **R8 full mode** (`android.enableR8.fullMode=true`) with shrinking and resource
  shrinking. The previous blanket `-keep com.bhnsoftech.tempmailpro.**` rule is
  gone. `proguard-rules.pro` keeps only reflective boundaries: WorkManager
  workers, ViewModels, ML Kit/native callbacks, the widget provider and manifest
  entry points.
- **Signature pin**: `SECURITY_CERT_SHA256` in `app/build.gradle` is the
  production certificate
  `9eef790382f96126fda57c45eaee203d648d074e9b868124b5c592549197f975`.
  Debug builds disable enforcement so a developer can iterate with the debug key.
- **Runtime probe** (`SecurityGuard`): signature, debugger, root artifacts,
  hook frameworks, emulator fingerprints, ADB state and installer package. A bad
  signature or debugger is fatal; root/hook/emulator/installer are reported.
- **Play Integrity** (`IntegrityClient`): a one-time server nonce is requested,
  a Play Integrity token is produced when `PLAY_INTEGRITY_CLOUD_PROJECT` is
  configured, and the platform decodes it with a Google service account. The
  server requires `PLAY_RECOGNIZED`, `MEETS_DEVICE_INTEGRITY`, the exact package
  name and the exact nonce before returning `trusted=true`. An unavailable
  verdict is `unknown`, never `trusted`.
- **Secrets at rest**: addresses, account ids, domains, passwords, tokens and the
  saved account list are encrypted with AES-256-GCM under a non-exportable
  Android Keystore key. Old plain-text values are re-encrypted on first read; a
  corrupted ciphertext is discarded rather than returned as a password.
- **TLS**: no cleartext anywhere. The API domain has a `pin-set` with an
  expiration date, so a future certificate rotation fails closed instead of
  silently removing the pin. Hostname verification remains the platform default.
- **No secret literals**: the self-test greps the APK for private keys and common
  API-token patterns. The Google Cloud project number is a public identifier, not
  a credential; the service-account JSON lives only on the server.

### Configure Play Integrity

1. Link the app to a Google Cloud project and enable the **Play Integrity API**.
2. Build with the project number (not a secret):
   ```bash
   PLAY_INTEGRITY_CLOUD_PROJECT=123456789012 ./gradlew :app:assembleRelease
   ```
3. Put a service-account JSON on the platform host and set
   `GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json`.
4. Optionally set `PLAY_INTEGRITY_PACKAGE` (default
   `com.bhnsoftech.tempmailpro`).
5. Open the dashboard and check `GET /api/v1/security/admin`:
   `integrityConfigured` must be `true` before treating verdicts as trustworthy.

Without those credentials the app still starts and logs
`integrity_unconfigured`; this is an explicit "not evaluated" state.

### Rotate the signing certificate

Update both places in the same change:

- `app/build.gradle` → `SECURITY_CERT_SHA256` and the release
  `SECURITY_CERT_SHA256` override.
- `app/src/main/res/xml/network_security_config.xml` if the API certificate
  chain changes, including `pin-set expiration`.

`scripts/security-self-test.sh <apk> <expected-sha256>` refuses an APK whose
signer differs from the expected value and proves that a modified copy fails
`apksigner verify`.

## Delivery platform

- `PLATFORM_ADMIN_TOKEN` protects deployment, site, backend env/logs, custom mail
  settings and provider operations. `platform/run.sh` generates a random token in
  `platform/state/admin.env` (mode 600) on first start and exports it to the
  process. Enter it in the dashboard's **رمز الإدارة** field.
- If no token is configured, only an unproxied loopback client may mutate state.
  A request carrying `X-Forwarded-For`/`X-Real-IP` is treated as remote.
- Security headers on every response: `nosniff`, `DENY` framing,
  `no-referrer`, a restrictive permissions policy, COOP/CORP, HSTS when the
  request is HTTPS, and `Cache-Control: no-store` for security endpoints.
- CORS is restricted to the configured public/site origins and the runtime
  hostnames; it does not use `*`.
- Per-IP buckets: deploy/backend 20/min, auth 30/min, mail 240/min, security
  event intake 30/min, general API 180/min.
- `GET /api/v1/security/events` is admin-only; intake validates event names,
  severities, lengths and detail keys before writing SQLite.
- IPs are stored as a truncated HMAC-SHA-256, not raw addresses.
- Security event alerts use `TELEGRAM_BOT_TOKEN` + `TELEGRAM_ADMIN_IDS` when set
  (the bot's `platform/state/telegram.env` is reused if the server process does
  not inherit them).

### Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/security/admin` | Whether an admin token and Play Integrity are configured |
| `POST` | `/api/v1/security/nonce` | One-time nonce for Play Integrity (TTL 5 min) |
| `POST` | `/api/v1/security/integrity` | Decode a Play Integrity token and record the verdict |
| `POST` | `/api/v1/security/events` | Batched client security events (max 50) |
| `GET` | `/api/v1/security/events` | Admin-only recent events |

## Verification commands

```bash
./gradlew :app:testDebugUnitTest :app:ktlintCheck :app:lintDebug
./gradlew :app:assembleRelease
./scripts/security-self-test.sh dist/TempMailPro-1.10.0.apk 9eef790382f96126fda57c45eaee203d648d074e9b868124b5c592549197f975
.venv/bin/python -m unittest discover -s platform/tests -v
```

The Android tests cover the pure threat model (pin normalization, fatal
signature/debugger decisions, installer classification, severity). The platform
tests cover event validation, rate limiting, admin fallback, IP hashing and
Play Integrity verdict parsing. The APK self-test covers signing, tamper
rejection and clone detection.

## Known limits

- Play Integrity requires Google Play services on the device. Appteka/APK
  sideloads on a de-Googled device produce `integrity_unconfigured`; the local
  signature pin still applies.
- Root and hook detection are heuristics and can be bypassed on a customized
  device; they are alerting signals, not authentication.
- The delivery API is only as private as the runtime proxy in front of it. Keep
  the admin token out of URLs and out of client-side code.
- TLS pins must be rotated before the pinned chain expires (currently
  2028-09-02); the app intentionally fails closed if that date passes.
