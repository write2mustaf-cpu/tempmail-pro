# سياسة الأمان · Security policy

<div dir="rtl">

## ما يهمّنا

بريد مؤقت برو يخزّن عنوانك وكلمة مرورك مشفّرين على جهازك (AES-GCM عبر Android Keystore)، ولا يملك المشروع أي خادم.
لذلك تتركّز المخاطر الحقيقية في ثلاثة أماكن:

| المجال | مثال |
| :--- | :--- |
| تخزين الأسرار محليًا | ضعف في تشفير التفضيلات أو في إدارة مفتاح Keystore |
| الشبكة | قبول اتصال غير HTTPS، أو تنزيل مرفق من نطاق غير متوقّع، أو تسريب اعتماد في سجل |
| ملفات الإصدار | APK موقّع بمفتاح مختلف، أو بصمة SHA-256 لا تطابق المنشور في صفحة الإصدار |

## الإبلاغ عن ثغرة

**لا تفتح بلاغًا عامًا لثغرة أمنية.** أرسل التفاصيل إلى:

- البريد: **mwings740@gmail.com**
- أو رسالة خاصة على تيليجرام: [t.me/SourceForging](https://t.me/SourceForging)

اذكر: الإصدار، الجهاز ونظام أندرويد، خطوات إعادة الإنتاج، والأثر المتوقّع. إن أمكن أرفق مقطع فيديو أو سجلًا.
أُقرّ باستلام التقرير خلال ٧٢ ساعة، وأُعلِمك بخطة الإصلاح وموعد الإصدار الذي يحتويه.

## نطاق مقبول

- كود التطبيق في هذا المستودع، وإعدادات التوقيع، وملفات APK المنشورة.
- إعدادات GitHub Actions (تسريب أسرار، صلاحيات زائدة، تنفيذ كود من Fork).

خارج النطاق: خدمة [mail.tm](https://mail.tm) نفسها (أبلغ مطوّريها)، وأجهزة مخترقة مسبقًا، وهجمات الحرمان من الخدمة.

## ما نتعهّد به

- لا نطلب منك بياناتك الشخصية أو كلمة مرورك لتشخيص مشكلة.
- لن يُنشر تقريرك قبل إصلاح الثغرة، ما لم ترغب أنت في ذلك.
- يُذكر فضل المُبلّغ في ملاحظات الإصدار الذي يحتوي الإصلاح، إن رغب.

</div>

---

<div dir="ltr">

## Scope

TempMail Pro keeps your address and password encrypted on the device (AES-GCM via Android Keystore) and has no
backend of its own. The realistic risk areas are local secret storage, network handling (HTTPS only, attachment
domain checks, no credentials in logs) and release integrity (same signing key, matching SHA-256 in the release notes).

## Reporting

**Do not open a public issue for a vulnerability.** Email **mwings740@gmail.com** or send a private message on
[Telegram](https://t.me/SourceForging) with the version, device, reproduction steps and expected impact. You get an
acknowledgement within 72 hours, plus a fix plan and the release that ships it.

## In scope

Application code, signing configuration and the published APKs, and the GitHub Actions setup (secret leakage,
excessive permissions, executing code from forks). Out of scope: the mail.tm service itself, already-compromised
devices and denial-of-service attacks.

</div>
