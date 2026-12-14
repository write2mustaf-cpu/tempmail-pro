<div align="center">

<img src="assets/banner.png" alt="بريد مؤقت برو — TempMail Pro" width="100%">

### صندوق بريد مؤقت على أندرويد — بلا إعلانات، بلا متتبّعات، بلا حساب

[![Android CI](https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/android.yml/badge.svg)](https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/android.yml)
[![Release](https://img.shields.io/github/v/release/write2mustaf-cpu/tempmail-pro?label=release&color=2ea043)](../../releases/latest)
[![Downloads](https://img.shields.io/github/downloads/write2mustaf-cpu/tempmail-pro/total?label=downloads&color=1f6feb)](../../releases)
[![License](https://img.shields.io/badge/license-Free%20License%201.0-blueviolet)](LICENSE)
[![Android](https://img.shields.io/badge/Android-8.1%2B-3ddc84?logo=android&logoColor=white)](https://developer.android.com)
[![Languages](https://img.shields.io/badge/languages-AR%20%7C%20EN%20%7C%20RU-orange)](#لمحة-سريعة)

**[⬇️ تحميل أحدث نسخة](../../releases/latest)** &nbsp;·&nbsp; **[📦 كل الإصدارات](../../releases)** &nbsp;·&nbsp; **[📢 قناة التحديثات](https://t.me/SourceForging)** &nbsp;·&nbsp; **[💬 الدعم](https://t.me/+ZXt8aHvs5ok2ZjM0)**

</div>

---

[كيف يعمل](#كيف-يعمل-التطبيق) · [المزايا](#المزايا) · [لقطات](#لقطات-من-التطبيق) · [التثبيت](#التثبيت) · [الأمان](#الأمان-والخصوصية) · [الأسئلة الشائعة](#الأسئلة-الشائعة) · [هيكل المشروع](#هيكل-المشروع) · [الروابط](#الروابط) · [الترخيص](#الترخيص) · [البناء](#البناء-من-المصدر)

## لمحة سريعة

| البند | القيمة |
| :--- | :--- |
| **التطبيق** | بريد مؤقت برو — TempMail Pro |
| **المنصة** | أندرويد 8.1 وأحدث (API 26+) |
| **الحجم** | ≈ 4.8 ميجابايت |
| **اللغات** | العربية · الإنجليزية · الروسية |
| **الخدمة** | [mail.tm](https://mail.tm) |
| **الترخيص** | TempMail Pro Free License 1.0 |

## كيف يعمل التطبيق

| الخطوة | ما يحدث |
| :---: | :--- |
| **① إنشاء العنوان** | عند أول تشغيل يُنشئ التطبيق عنوانًا عشوائيًا على خدمة [mail.tm](https://mail.tm)، ويحفظ العنوان وكلمة المرور **مشفّرين على جهازك**، فلا يغادران الجهاز أبدًا. |
| **② استقبال الرسائل** | أدخل العنوان في أي موقع أو تطبيق للتسجيل؛ تصلك رسائله إلى التطبيق خلال ثوانٍ، مع تحديث تلقائي اختياري كل 15 ثانية. |
| **③ قراءة ثم حذف** | افتح الرسالة لقراءتها وتنزيل مرفقاتها، واحذف العنوان متى شئت فتُحذف رسائله معه نهائيًا. |

> لا تسجيل، لا بريد حقيقي، لا انتظار — عنوان جاهز في ثانية، ويُحذف بضغطة.

## المزايا

| الميزة | التفاصيل |
| :--- | :--- |
| 📨 عنوان فوري | عنوان مؤقت جديد بضغطة واحدة، وتغيير النطاق عند الحاجة |
| 🔍 صندوق وارد ذكي | بحث داخل الرسائل، تحديث تلقائي، حذف رسالة أو عنوان كاملًا |
| 📎 مرفقات آمنة | تنزيل مباشر بحد أقصى 25 ميجابايت، مع تحقق من النطاق وقبول HTTPS فقط |
| 🛡️ خصوصية كاملة | لا إعلانات، لا تحليلات، لا متتبّعات، وأذونتان فقط: الإنترنت وحالة الشبكة |
| 🌍 ثلاث لغات | العربية والإنجليزية والروسية، وواجهة Material 3 بمظهر فاتح/داكن |
| 🔐 تشفير محلي | العنوان وكلمة المرور عبر Android Keystore (AES-GCM)، والرسائل تُجلب عند الطلب |

## لقطات من التطبيق

<div align="center">

| صندوق الوارد | الوضع الداكن | قراءة الرسالة | الرسالة — داكن | المرفقات |
| :---: | :---: | :---: | :---: | :---: |
| <img src="assets/screens/inbox-light.png" width="196" alt="صندوق الوارد"> | <img src="assets/screens/inbox-dark.png" width="196" alt="صندوق الوارد — الوضع الداكن"> | <img src="assets/screens/message-light.png" width="196" alt="قراءة الرسالة"> | <img src="assets/screens/message-dark.png" width="196" alt="الرسالة — الوضع الداكن"> | <img src="assets/screens/message-attachments.png" width="196" alt="الرسالة مع المرفقات"> |

| صندوق فارغ | لا يوجد اتصال | حول التطبيق | حول التطبيق — داكن | نص الترخيص |
| :---: | :---: | :---: | :---: | :---: |
| <img src="assets/screens/inbox-empty.png" width="196" alt="صندوق الوارد فارغ"> | <img src="assets/screens/inbox-error.png" width="196" alt="لا يوجد اتصال بالإنترنت"> | <img src="assets/screens/about-light.png" width="196" alt="حول التطبيق"> | <img src="assets/screens/about-dark.png" width="196" alt="حول التطبيق — الوضع الداكن"> | <img src="assets/screens/license-dialog.png" width="196" alt="نص الترخيص"> |

<sub>لقطات من واجهة التطبيق نفسها بدقة 1080×2160 — العنوان والرسائل المعروضة بيانات تجريبية</sub>

</div>

## التثبيت

1. نزّل ملف APK من [أحدث إصدار](../../releases/latest) — أو من مجلد [`dist/`](../../tree/main/dist).
2. افتح الملف على هاتفك، وإن طلب النظام السماح بالتثبيت من هذا المصدر فوافق.
3. شغّل التطبيق: سيُنشئ لك عنوانًا جاهزًا فورًا.

> **المتطلبات:** أندرويد 8.1 (API 26) أو أحدث · التطبيق موقّع وجاهز للتثبيت · لا يحتاج أي حساب.

## الأمان والخصوصية

| البند | ما يفعله التطبيق |
| :--- | :--- |
| الأذونات | `INTERNET` و`ACCESS_NETWORK_STATE` فقط — لا وصول للملفات أو جهات الاتصال أو الموقع |
| التخزين | العنوان وكلمة المرور مشفّران بمفتاح داخل Android Keystore (AES-GCM) |
| الشبكة | HTTPS فقط، وتُرسل بيانات الاعتماد إلى نطاق mail.tm وحده، مع رفض التحويلات لغير HTTPS |
| التنزيل | تحقق من المضيف، حد 25 ميجابايت، كتابة إلى ملف مؤقت ثم إعادة تسمية ذرّية، وتنظيف ذاكرة المرفقات بعد 7 أيام |
| التتبّع | لا مكتبات إعلانات ولا تحليلات ولا معرّفات إعلانية |

## الأسئلة الشائعة

<details>
<summary><b>هل التطبيق مجاني فعلًا؟</b></summary>

نعم، مجاني بالكامل بلا إعلانات ولا نسخة مدفوعة ولا اشتراك.
</details>

<details>
<summary><b>هل يمكن استعادة رسالة بعد حذف العنوان؟</b></summary>

لا. حذف العنوان يحذفه من خدمة mail.tm نهائيًا، وتُحذف رسائله معه.
</details>

<details>
<summary><b>هل أستطيع استخدام العنوان لإرسال رسائل؟</b></summary>

لا، التطبيق للاستقبال فقط — وهذا ما يجعله مناسبًا للتسجيل والتحقق.
</details>

<details>
<summary><b>لماذا لا تصل الرسائل أحيانًا؟</b></summary>

بعض المواقع ترفض النطاقات المؤقتة. جرّب تغيير النطاق من داخل التطبيق، أو تحقق من اتصالك بالإنترنت.
</details>

<details>
<summary><b>هل يعمل بدون إنترنت؟</b></summary>

لا، جلب الرسائل يحتاج اتصالًا، لكن عنوانك المحفوظ يبقى كما هو.
</details>

## هيكل المشروع

```
tempmail-pro/
├── app/
│   ├── src/main/
│   │   ├── java/com/bhnsoftech/tempmailpro/
│   │   │   ├── MainActivity.kt      صندوق الوارد والقائمة
│   │   │   ├── MessageActivity.kt   قراءة الرسالة والمرفقات
│   │   │   ├── AboutActivity.kt     شاشة حول التطبيق والترخيص
│   │   │   ├── Api.kt               عميل mail.tm والتنزيل الآمن
│   │   │   ├── Crypto.kt            تشفير Keystore
│   │   │   ├── Session.kt / Prefs.kt  الجلسة والإعدادات
│   │   │   └── Util.kt / EdgeToEdge.kt / LocaleSettings.kt
│   │   └── res/                     التخطيطات والنصوص (ar · en · ru)
│   └── src/test/                    18 اختبارًا للوحدة
├── dist/                            نسخ APK لكل الإصدارات
├── assets/banner.png
├── .github/workflows/android.yml    بناء واختبار تلقائي عند كل دفعة
├── LICENSE
└── README.md
```

## الروابط

| القناة | الرابط |
| :--- | :--- |
| 📢 قناة التحديثات الرسمية | [t.me/SourceForging](https://t.me/SourceForging) |
| ✈️ قناة Telegram | [t.me/+SiOMr4JAU8thZDFk](https://t.me/+SiOMr4JAU8thZDFk) |
| 💬 مجموعة الدعم | [t.me/+ZXt8aHvs5ok2ZjM0](https://t.me/+ZXt8aHvs5ok2ZjM0) |
| 📘 Facebook | [facebook.com/share/1DuqpyXuTa](https://www.facebook.com/share/1DuqpyXuTa/) |
| ✉️ البريد الإلكتروني | [mwings740@gmail.com](mailto:mwings740@gmail.com) |
| 🐞 الإبلاغ عن مشكلة | [فتح بلاغ في Issues](../../issues/new/choose) |
| 💳 دعم شام كاش | `963793dbb5e910b81683981b2c8fd9f6` |

## الترخيص

التطبيق صادر تحت **TempMail Pro Free License 1.0**:

- مجاني للاستخدام الشخصي وغير التجاري.
- الكود المصدري متاح للاطلاع والتعلّم، والتعديل مسموح للاستخدام الشخصي.
- إعادة نشر النسخة الأصلية مسموحة مع ذكر المصدر؛ النسخ المعدّلة لا تستخدم اسم التطبيق أو اسم حزمته الأصلية.
- يُقدَّم التطبيق «كما هو» دون ضمان، والمطوّر غير مسؤول عن أي فقدان رسائل أو بيانات.

النص الكامل في ملف [LICENSE](LICENSE).

> mail.tm علامة تخصّ مالكها. هذا التطبيق مستقل وغير تابع لها ولا مدعوم منها.

## البناء من المصدر

يتطلب JDK 17 أو أحدث و Android SDK 36:

```bash
git clone https://github.com/write2mustaf-cpu/tempmail-pro.git
cd tempmail-pro

./gradlew :app:assembleRelease        # APK الإصدار → app/build/outputs/apk/release/
./gradlew :app:testDebugUnitTest      # 18 اختبارًا
./gradlew :app:lintDebug              # فحص Lint
```

كل دفعة إلى `main` تُشغّل [`Android CI`](.github/workflows/android.yml): اختبارات + Lint + بناء APK،
وتُرفع النتيجة كملف قابل للتنزيل من صفحة الـ Actions.

<div align="center">

**إن أعجبك التطبيق، اترك ⭐ للمستودع وشارك القناة مع من يحتاجها.**

</div>
