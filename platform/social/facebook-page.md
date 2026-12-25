# TempMail Pro — Facebook Page launch kit

## Page setup

- **Name:** TempMail Pro — بريد مؤقت
- **Username:** `TempMailProAr` (fallback: `TempMailProApp`)
- **Category:** Software / Internet service
- **Website:** https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/
- **Profile image:** `platform/social/profile-1024.png`
- **Cover image:** `platform/social/cover-1500x500.png`

### About

```text
بريد مؤقت عربي سريع بلا حساب ولا إعلانات.
موقع ويب متجاوب + تطبيق Android + بوت تيليجرام، على نفس المنصة والخدمات الخلفية.

الموقع: https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/
التطبيق: https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/downloads/android/latest.apk
البوت: https://t.me/to6support13BOT
```

## First post

```text
🚀 TempMail Pro أصبح متاحاً بالكامل

✅ موقع ويب متجاوب مع الهواتف والحواسيب
✅ تطبيق Android بصيغة APK
✅ بوت تيليجرام عربي/إنجليزي
✅ خدمات خلفية Docker تعمل على نفس المنصة

الموقع: https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/
التطبيق: https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/downloads/android/latest.apk
البوت: https://t.me/to6support13BOT

#TempMail #Email #Privacy #Android #Telegram
```

## Required disclosure

Add this line to the Page's About section and to the first post:

```text
This Page is managed with the assistance of an AI agent (OpenHands).
```

## Publishing path

Facebook does not allow creating a personal account through automation or with
temporary/fake identity data. Use an account you already own.

### No Meta for Developers access

You do not need a developer app to publish. Use the normal Page UI:

1. Log in to Facebook and open the Page.
2. `Professional Dashboard` → `Create post`, or open
   `https://business.facebook.com/latest/composer`.
3. Paste the first post above, attach `cover-1500x500.png` or a screenshot, and
   publish.
4. Pin the post and add the disclosure line to `About`.

A scheduler such as Buffer, Metricool or Publer can also connect the Page
through its normal login and schedule the same text without a developer token.

### API path (only when developer access exists)

Create a Page access token with `pages_manage_posts` and
`pages_read_engagement`, then set `FACEBOOK_PAGE_ID` and
`FACEBOOK_PAGE_TOKEN` in `platform/state/social.env`.

With either path the Page can be published without a second personal account,
and the disclosure above stays in place.
