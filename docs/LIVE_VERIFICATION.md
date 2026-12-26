# TempMail Pro — سجل التحقق الحي

تاريخ التحقق: 2026-12-26  
الفرع: `main`  
آخر إصدار موقّع: `1.10.9` (`versionCode 82`)  
آخر commit للتحقق: `8cf1c14` مع تثبيت رابط API النشط

## 1. المزوّدون — مصفوفة الإنشاء والقراءة

كل صف يبدأ بإنشاء حساب حقيقي عبر `POST /api/v1/mail/accounts`، ثم يصدر الرمز عبر
`POST /api/v1/mail/token`، ثم يقرأ `GET /api/v1/mail/messages`، ثم يطلب رسالة غير موجودة،
ثم يحذف الحساب عندما يدعم المزوّد ذلك.

| المزوّد | النطاق المستخدم | إنشاء | رمز | قائمة | رسالة غير موجودة | حذف الحساب |
|---|---|---:|---:|---:|---:|---:|
| `tempm.email` | `tempm.email` | 201 | 200 | 200 | 404 | 204 |
| `1timetech` | `gmail10p.com` | 201 | 200 | 200 | 404 | غير مدعوم |
| `1timetech2` | `gmail10p.com` | 201 | 200 | 200 | 404 | غير مدعوم |
| `temp-mail.io` | `bwmyga.com` | 201 | 200 | 200 | 404 | غير مدعوم |
| `linshi` | `linshi.xyz` | 201 | 200 | 200 | 404 | غير مدعوم |
| `temp-mail.plus` | `any.pink` | 201 | 200 | 200 | 404 | غير مدعوم |
| `guerrilla` | `grr.la` | 201 | 200 | 200 | 404 | 204 |
| `tempfastmail` | تلقائي من المزوّد | OK | — | 200 | 404 | غير مدعوم |

`tempfastmail` اختُبر مباشرة عبر المحوّل لأنه لا ينشر نطاقات مسبقة، وبقية الصفوف عبر
واجهة الـAPI العامة. إعادة التشغيل النهائية بعد إصلاح تجديد الجلسة: **7/7** نجحت.

### اختبار رسالة حقيقية

- `tempm.email`: الرسالة ذات الموضوع `TempMail Pro live delivery probe` موجودة في
  `probe14a5dcd8@tempm.email`، وقت الوصول `2026-12-26T05:10:00Z`، و`list/detail` يعودان `200`.
- `guerrilla`: اختبار المصفوفة أعاد رسالة واحدة، و`detail=200` و`deleteMessage=204`.
- `linshi` و`guerrilla`: وصلت رسائل حقيقية في اختبارات سابقة ثم حُذفت أثناء التنظيف؛
  الصناديق الحالية فارغة. لا يوجد الآن SMTP صادر مهيأ لإعادة إرسال رسالة جديدة.

## 2. تجديد الجلسة عند 401

كان `/token` يعيد الرمز المحفوظ نفسه، لذلك كان `401` من المزوّد يتكرر بعد انتهاء
صلاحية الرمز. أضيف `login()` لمحوّلي `tempm.email` و`mail.tm`، وصار
`multi_engine.issue_token(address, password)` يتبادل كلمة المرور التي يملكها التطبيق
ويحفظ الرمز الجديد. اختبار حي: رمزان مختلفان لعنوان `tempm.email`، و`GET /messages`
بالرمز الثاني أعاد `200`. الاختبارات: `188 passed, 5 subtests passed`.

## 3. عطل رابط API المتكرر

اكتُشف أن `platform/web/config.json` و`platform/web/build.json` ومتغيّر GitHub
`TEMPMAIL_API_BASE` كانوا يشيرون إلى:

```text
https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/api/v1
```

هذا المضيف يعيد `404` أو `502 Bad Gateway` (آخر فحص: `HTTP 502` على
`/api/v1/mail/health`)، ولذلك كان التطبيق والموقع يظهران `HTTP 502`
أو `HTTP 404` حتى عندما يكون المزوّد سليماً. تم توجيهها إلى المضيف النشط:

```text
https://work-1-alyekkzcjnoarydy.prod-runtime.all-hands.dev/api/v1
```

هذا يفسّر تكرار `404` بعد نقل بيئة العمل. الحل الدائم هو نشر الخادم على مضيف ثابت
وتحديث `TEMPMAIL_API_BASE` و`config.json` مرة واحدة، وليس تثبيت مضيف جلسة مؤقت.

## 4. الأخطاء التي أُصلحت

| العطل | السبب | الإصلاح | الدليل |
|---|---|---|---|
| `500` لرسالة غير موجودة | صنف `ProviderError` مكرر بين `multi/base.py` و`multi/providers/base.py` | صار المحوّلات تستورد الصنف نفسه | `missingDetail=404` في كل صفوف المصفوفة |
| `502` لحذف `tempm.email` | المزوّد لا يوفر حذف رسالة منفردة، والحالة كانت `None` فتُحوَّل إلى `502` | `405 unsupported` صريح | `delete=405` في السجل الحي |
| `200` لتفاصيل رسالة غير موجودة لدى `guerrilla` | لم يكن هناك تحقق من `mail_id` | تحقق صريح ثم `404` | `missingDetail=404` |
| شاشة `HTTP 404` الخام | التطبيق كان يعرض رمز الحالة بدل رسالة المزوّد | رسالة عربية تحمل اسم المزوّد وزر إعادة المحاولة | تغييرات `MessageActivity` و`Failures` |
| رفض التطبيق نفسه بعد التثبيت | بصمة شهادة قديمة `96d8…` داخل APK مقابل شهادة `9eef…` | بناء `1.10.7` وما بعده يقرأ البصمة من ملف المفاتيح | `apksigner` و`strings classes.dex` متطابقان |

## 5. الاختبارات والبناء

```text
Platform: 188 passed, 5 subtests passed
Android: BUILD SUCCESSFUL
Lint:    No issues found
Release: TempMailPro-1.10.9.apk — versionCode 82, versionName 1.10.9
```

## 6. حدود التحقق

- لم يُختبر وصول إشعار فعلي والشاشة مطفأة: لا يوجد `adb` ولا محاكي Android ولا `/dev/kvm`
  في بيئة العمل.
- بوت Telegram لم يبدأ: `TELEGRAM_BOT_TOKEN` غير موجود.
- الـAPI العام يعمل على مضيف بيئة العمل، وليس استضافة دائمة. صورة
  `ghcr.io/write2mustaf-cpu/tempmail-pro:1.10.9` جاهزة، لكن `RENDER_DEPLOY_HOOK` واعتماد
  الاستضافة غير متوفرين.
- `tempm.email` لا يدعم حذف رسالة منفردة في OpenAPI الرسمي؛ الـ`405` سلوك مقصود.
