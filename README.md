<div align="center">

<img src="assets/banner.png" alt="بريد مؤقت برو — TempMail Pro" width="100%">

<h3>صندوق بريد مؤقّت على أندرويد — بلا إعلانات، بلا متتبّعات، بلا حساب</h3>
<p><em>A disposable inbox for Android — no ads, no trackers, no sign-up.</em></p>

<!-- every badge below reads a real value from this repository -->

<a href="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/android.yml"><img src="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/android.yml/badge.svg?branch=main" alt="Build status"></a>
<a href="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/tests.yml"><img src="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests status"></a>
<a href="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/lint.yml"><img src="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/lint.yml/badge.svg?branch=main" alt="Android Lint"></a>
<a href="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/quality.yml"><img src="https://github.com/write2mustaf-cpu/tempmail-pro/actions/workflows/quality.yml/badge.svg?branch=main" alt="Code quality"></a>
<a href="https://github.com/write2mustaf-cpu/tempmail-pro/releases/latest"><img src="https://img.shields.io/github/v/release/write2mustaf-cpu/tempmail-pro?sort=semver&display_name=tag&style=flat-square&label=latest%20release&color=6750A4" alt="Latest release"></a>
<a href="https://github.com/write2mustaf-cpu/tempmail-pro/releases"><img src="https://img.shields.io/github/downloads/write2mustaf-cpu/tempmail-pro/total?style=flat-square&label=APK%20downloads&color=2ea043" alt="APK downloads"></a>

<br>

<a href="../../releases/latest"><img src="https://img.shields.io/badge/%E2%AC%87%EF%B8%8F%20%D8%AA%D8%AD%D9%85%D9%8A%D9%84%20%D8%A3%D8%AD%D8%AF%D8%AB%20%D9%86%D8%B3%D8%AE%D8%A9-6750A4?style=for-the-badge" alt="تحميل أحدث نسخة"></a>
<a href="../../releases"><img src="https://img.shields.io/badge/%D9%83%D9%84%20%D8%A7%D9%84%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1%D8%A7%D8%AA-3A2140?style=for-the-badge" alt="كل الإصدارات"></a>
<a href="#٧-الشفرة-المصدرية--source-code"><img src="https://img.shields.io/badge/%D8%A7%D9%84%D9%85%D8%B5%D8%AF%D8%B1-1f2328?style=for-the-badge&logo=github" alt="المصدر"></a>
<a href="../../issues/new/choose"><img src="https://img.shields.io/badge/%D8%A8%D9%84%D8%A7%D8%BA%20%D8%A3%D9%88%20%D8%A7%D9%82%D8%AA%D8%B1%D8%A7%D8%AD-0B57D0?style=for-the-badge" alt="بلاغ أو اقتراح"></a>

</div>

---

<div dir="rtl">

## فهرس سريع

| # | القسم | ماذا تجد فيه |
| :---: | :--- | :--- |
| ١ | [المقدمة](#١-مقدمة--introduction) | ما هو التطبيق، ولمن، وما لا يفعله |
| ٢ | [المزايا](#٢-المزايا--features) | الوظائف الفعلية داخل التطبيق |
| ٣ | [لقطات الشاشة](#٣-لقطات-الشاشة--screenshots) | صور حقيقية من التطبيق مع شرح كل صورة |
| ٤ | [التثبيت](#٤-التثبيت--installation) | خطوات التثبيت والتحديث على أندرويد |
| ٥ | [المتطلبات](#٥-المتطلبات--requirements) | نظام التشغيل، الحجم، الأذونات |
| ٦ | [التنزيلات](#٦-التنزيلات--download-center) | أحدث APK، كل الإصدارات، الأحجام، بصمات التحقق، صورة GHCR |
| ٧ | [الشفرة المصدرية](#٧-الشفرة-المصدرية--source-code) | هيكل المشروع والتقنيات |
| ٨ | [البناء من المصدر](#٨-البناء-من-المصدر--build-instructions) | أوامر Gradle ونظام الفحص التلقائي |
| ٩ | [الأسئلة الشائعة](#٩-الأسئلة-الشائعة--faq) | أجوبة عن أكثر ما يُسأل |
| ١٠ | [الدعم والتواصل](#١٠-الدعم-والتواصل--support--contact) | المساهمة، البلاغات، قنوات التواصل |
| ١١ | [منصة النشر](#١١-منصة-النشر--delivery-platform) | الموقع الإلكتروني، APK، Docker، واجهة API الموحّدة |

</div>

---

## ١. مقدمة · Introduction

<div dir="rtl">

**بريد مؤقت برو** تطبيق أندرويد يعطيك صندوق بريد مؤقّتًا جاهزًا في ثانية واحدة، دون تسجيل ولا بريد حقيقي ولا انتظار.
تستخدمه حين يطلب منك موقع أو تطبيق بريدًا إلكترونيًا للتسجيل، فتُدخل العنوان المؤقّت، تصلك رسالة التحقق داخل التطبيق،
ثم تحذف العنوان فتُحذف رسائله معه.

- **العنوان يُنشأ عبر منصة المشروع ويُسلَّم على نطاق `linshi.xyz` النظيف**، ويُحفظ مشفّرًا على جهازك عبر Android Keystore.
- **الرسائل تُجلب عند الطلب**، ولا تُخزَّن على أي خادم تابع للمشروع — لا يوجد خادم للمشروع أصلًا.
- **لا إعلانات، لا تحليلات، لا متتبّعات، ولا أذونات زائدة** — الإنترنت وحالة الشبكة، وإذن الإشعارات إن شغّلتها، و`USE_BIOMETRIC`/`USE_FINGERPRINT` لقفل التطبيق. لا قراءة ملفات ولا كتابتها: النسخ الاحتياطي يمرّ عبر منتقي ملفات النظام.

</div>

<div dir="ltr">

**TempMail Pro** is an Android client for a disposable inbox. Open the app, get a working address in one second,
paste it wherever a sign-up form asks for an email, read the verification mail inside the app, then delete the
address and every message with it. The address is created through the project's mail API and delivered on the
clean `linshi.xyz` domain; the credentials stay encrypted on your device through Android Keystore. There are
no ads, no analytics and no tracking SDK.

</div>

<div dir="rtl">

| السؤال | الجواب |
| :--- | :--- |
| **هل هذا بديل للبريد الحقيقي؟** | لا. إنه صندوق مؤقّت للتحقق والتسجيل، لا للمراسلات المهمة. |
| **هل تُقرأ رسائلي؟** | لا. الرسائل تُجلب عند الطلب عبر واجهة API المشروع، ولا تُخزَّن نسخة دائمة منها على الخادم. |
| **هل يعمل دون اتصال؟** | لا، يحتاج إنترنت لجلب الرسائل، لكن الإعدادات والعنوان محفوظان محليًا. |

</div>

---

## ٢. المزايا · Features

<div dir="rtl">

| الميزة | التفاصيل |
| :--- | :--- |
| 📨 **عنوان فوري** | عنوان جديد بضغطة، واختيار النطاق من قائمة النطاقات المتاحة، وحذف العنوان نهائيًا عند الانتهاء |
| 👥 **عناوين متعددة** | حتى ٥ عناوين محفوظة مع تبديل بضغطة واحدة من «عناوينك» وعدّاد غير مقروء لكل عنوان، بلا حذف أي منها عند التبديل |
| 🔍 **صندوق وارد ذكي** | بحث في الموضوع والمرسل والمعاينة و**رمز التحقق نفسه**، تحديث تلقائي كل ١٥ ثانية (اختياري)، وسحب للتحديث |
| 🧩 **رمز التحقق في القائمة** | شارة مدورة داخل بطاقة الرسالة تحمل رمز التحقق وزر نسخ مستقل، مع أول حرف من اسم المرسل ونقطة «غير مقروءة» — بلا فتح الرسالة |
| ✏️ **عنوان تخصيصي** | اختر اسم المستخدم والنطاق قبل الإنشاء، مع معاينة فورية وبدائل مقترحة إن كان الاسم محجوزًا، وقائمة نطاقات محفوظة تعمل عند تعذّر الشبكة |
| 🔳 **رمز QR للعنوان** | رمز QR يُولَّد على الجهاز بتباين عالٍ، مع نسخ العنوان ومشاركته وحفظه كصورة في المعرض |
| 📎 **مرفقات** | تنزيل مباشر للمرفقات حتى ٢٥ ميجابايت، مع قبول HTTPS فقط والتحقق من النطاق |
| 🔐 **تشفير محلي** | العنوان وكلمة المرور مشفّران بـ AES-GCM عبر Android Keystore، ولا يغادران الجهاز |
| 📋 **نسخ سريع** | زر نسخ بحجم لمس ٤٨dp، ونسخ تلقائي لرمز التحقق عند فتح الرسالة |
| 🌐 **ترجمة على الجهاز** | زر ترجمة ينقل الرسالة وعنوانها إلى عشر لغات عبر ML Kit، بلا إنترنت بعد تنزيل النموذج، مع تبديل بين الأصل والترجمة |
| 🌍 **ثماني لغات** | العربية والإنجليزية والروسية والتركية والألمانية والصينية واليابانية والهندية، **مضمّنة جميعها داخل APK**، مع دعم كامل لاتجاه RTL |
| 🌐 **نسخة ويب متكاملة** | نفس الصندوق والمرشّحات والبحث ورمز QR والإعدادات، بثماني لغات أيضًا، وتعمل على الهاتف واللوحي والحاسوب |
| 🎨 **Material 3** | وضع فاتح وداكن، وخطوط وأزرار ومسافات موحّدة في كل الشاشات |
| 🧩 **ودجت الشاشة الرئيسية** | بطاقة ٤×٢ على شاشتك: عنوانك الحالي، وعدد غير المقروء، وزر نسخ وزر تحديث — بلا فتح التطبيق |
| ♻️ **استعادة تلقائية** | إذا حذف الخادم عنوانك (401)، ينشئ التطبيق بديلًا على نطاق حيّ ويخبرك به — في الصندوق وشاشة الرسالة والإشعارات والودجت |
| 🚫 **شارة «منتهي»** | العنوان المحذوف من الخادم يظهر موسومًا في قائمة العناوين ولا يُبدَّل إليه بالخطأ |
| 🌐 **انقطاع ≠ عنوان ميت** | انقطاع الشبكة أو انشغال الخادم (429/503) لا يوسم عنوانك «منتهي» ولا يستبدله — يُعاد المحاولة لاحقًا |
| ⏳ **احترام تمهّل الخادم** | عند طلب الخادم التمهّل يقرأ التطبيق `Retry-After` ويؤجّل التحديث التالي بدل مهاجمة الخادم كل 15 ثانية |
| 🔎 **سبب واضح لكل فشل** | الرسالة التي لا تُحمّل تعرض سببها الحقيقي: انقطاع، أو تمهّل، أو «لم تعد موجودة» مع زر «رجوع» بدل زر إعادة محاولة لا فائدة منه |
| 🎛️ **تصفية بالوسم** | شريط وسوم فوق الصندوق: «الكل»، و**«غير المقروء» بعدّاده**، ثم كل تصنيف مع عدّاده، والضغط على أي منها يُظهر رسائله وحده |
| 🏷️ **تصنيف تلقائي** | وسم ملوّن على كل رسالة: رمز، أمان، فواتير، تواصل، عروض، أخرى — بقواعد محلية، والبحث يجد الوسم أيضًا |
| 💾 **نسخة احتياطية** | تصدير عناوينك وإعداداتك إلى ملف واحد **مشفّر بكلمة سر تختارها** (AES-GCM + PBKDF2)، واستعادته على جهاز آخر بلا أذونات تخزين — عبر منتقي ملفات النظام |
| 🧹 **حذف تلقائي** | اختر مدة (ساعة، ٢٤ ساعة، ٧ أيام) فتُحذف الرسائل الأقدم منها من كل عناوينك المحفوظة، والمدة الحالية ظاهرة بجوار الخيار |
| 🎬 **شاشة ترحيب** | عند أول تشغيل للتثبيت الجديد وحده: ثلاث خطوات تشرح كيف يعمل التطبيق، ثم وعد الخصوصية وزر «ابدأ الآن» — ومن عنده عنوان محفوظ لا يُقاطَع بها، ويمكن للجميع استدعاؤها من «كيف يعمل التطبيق؟» في القائمة |
| 🔒 **قفل التطبيق** | بصمة أو قفل الشاشة قبل عرض الصندوق، ومهلة دقيقة تُنهيها العودة من الخلفية فتسأل من جديد — في الصندوق والرسالة المفتوحة معًا — وشاشة قفل مستقلة لا تظهر في «التطبيقات الأخيرة»، ولا تُغلق عليك إن أزلت قفل جهازك |
| 🔔 **إشعارات البريد** | تنبيه عند وصول رسالة إلى أي عنوان محفوظ، يفتح صندوق ذلك العنوان، مع فحص كل ١٥ دقيقة ومفتاح لإيقافه — اختياري ولا يُطلب إذنه إلا عند التشغيل |
| 🪶 **شفاف** | بلا إعلانات ولا تحليلات ولا متتبّعات · ≈ ٣٤ ميجابايت أغلبها محرّك الترجمة |

</div>

<div dir="ltr">

Up to five saved addresses with one-tap switching and a per-address unread count · optional mail alerts that
open the right inbox · an optional screen-lock gate in front of the inbox · a timed auto-delete window for old mail · a passphrase-encrypted backup of your addresses and settings · a 4×2 home-screen widget · a one-time welcome screen that explains the app in three steps · local category labels on every inbox row · a chip row that filters the inbox by category · verification codes surfaced as a copyable chip in the inbox · a custom address builder with a domain picker
and live preview · an on-device QR code for the address with copy, share and save · instant addresses with
domain switching · searchable inbox with optional 15-second auto-refresh · attachment
download over HTTPS only · AES-GCM credential storage in Android Keystore · 48dp copy target with automatic
verification-code copy · on-device translation into ten languages with an original/translated toggle ·
Arabic, English, Russian, Turkish, German, Chinese, Japanese and Hindi UI with full RTL · Material 3 light and dark themes · a 34 MB APK, mostly the
translation engine, that requests `INTERNET` and `ACCESS_NETWORK_STATE`, plus `POST_NOTIFICATIONS` only when
you turn mail alerts on.

</div>

---

**التحديثات** — فحص هادئ في الخلفية كل ست ساعات من صفحة إصدارات المستودع، ونافذة «لديك تحديث جديد» تظهر وحدها بزرّي **«تحديث الآن»** و**«لاحقًا»**؛ «تحديث الآن» يفتح صفحة الإصدارات في المتصفح، والتطبيق لا ينزّل ولا يثبّت شيئًا بنفسه.

## ٣. لقطات الشاشة · Screenshots

<div dir="rtl">

**شاشة الترحيب** — عند أول تشغيل للتثبيت الجديد فقط (من عنده عنوان محفوظ يذهب إلى صندوقه مباشرة): أيقونة التطبيق، ثم «مرحبًا بك في بريد مؤقّت برو»، ثم ثلاث خطوات مرقّمة تشرح كيف يعمل التطبيق، ثم وعد الخصوصية في بطاقة واحدة، ثم زر **«ابدأ الآن»** وتحته سطر «تظهر هذه الشاشة مرة واحدة فقط». لا بوابة ولا خطوة ثانية: الضغط على الزر يفتح الصندوق، وكل فتح بعدها يذهب إليه مباشرة.

**الشاشة الرئيسية** — بطاقة العنوان في الأعلى: العنوان في سطر واحد، وأزرار النسخ ورمز QR والتخصيص، وزرّا «عنوان جديد» و«مشاركة»، ثم صندوق الوارد أسفلها حيث تحمل كل رسالة أول حرف من اسم المرسل، ونقطة «غير مقروءة»، وشارة رمز التحقق مع زر نسخها.

**شاشة الرسالة** — الموضوع بخط بارز، وبطاقة ترويسة (من / إلى / التاريخ) قابلة للطي، وبطاقة رمز التحقق مع عدّاد الصلاحية وزر نسخ، ثم نص الرسالة وزر الترجمة أسفلها.

**نافذة التحديث** — تظهر وحدها عند وجود إصدار أحدث، بلا أن تطلبها: أيقونة تحديث، ثم «لديك تحديث جديد»، ثم الإصدار الحالي والإصدار الجديد، ثم «ملاحظات الإصدار» في نافذة من خمسة أسطر قابلة للتمرير، وأسفلها زر **«تحديث الآن»** كبير وزر **«لاحقًا»**. «تحديث الآن» يفتح صفحة الإصدارات في المستودع داخل المتصفح لتُنزّل منها؛ التطبيق لا ينزّل ملفًا ولا يفتح مثبّتًا ولا يطلب إذن تثبيت. و«لاحقًا» يؤجّل النافذة يومًا كاملًا، ثم تعود وحدها.

**القائمة** — بطاقة واحدة بزوايا مستديرة: صفوف العنوان والنطاق والعناوين، ثم المفاتيح (التحديث التلقائي، نسخ الرمز، إشعارات البريد، التصنيف، قفل التطبيق)، ثم اللغة والمظهر والمدة، ثم النسخة الاحتياطية وحذف العنوان، وأخيرًا «كيف يعمل التطبيق؟» و«حول التطبيق».

</div>

<div align="center">

| شاشة الترحيب | شاشة الترحيب — داكنة |
| :---: | :---: |
| <img src="assets/screens/welcome.png" width="165" alt="شاشة الترحيب عند أول فتح"><br><sub>ثلاث خطوات مرقّمة، ووعد الخصوصية، وزر واحد للأمام</sub> | <img src="assets/screens/welcome-dark.png" width="165" alt="شاشة الترحيب في الوضع الداكن"><br><sub>نفس الشاشة على سطح داكن</sub> |
| <img src="assets/screens/welcome-en.png" width="165" alt="شاشة الترحيب بالإنجليزية"><br><sub>النصوص من `strings.xml` نفسها، لا نسخة ثانية</sub> | <img src="assets/screens/welcome-large.png" width="165" alt="شاشة الترحيب بخط نظام ٢٠٠٪"><br><sub>الخطوات تنمو وتُمرَّر بدل أن تُقتطع</sub> |

| صندوق الوارد | الوضع الداكن |
| :---: | :---: |
| <img src="assets/screens/inbox-light.png" width="165" alt="صندوق الوارد — الوضع الفاتح"><br><sub>أول حرف من المرسل، نقطة غير مقروءة، وشارة الرمز مع زر النسخ</sub> | <img src="assets/screens/inbox-dark.png" width="165" alt="صندوق الوارد — الوضع الداكن"><br><sub>نفس الواجهة بتباين داكن مريح</sub> |

| عنوان مخصص | رمز QR للعنوان |
| :---: | :---: |
| <img src="assets/screens/custom-address.png" width="165" alt="ورقة العنوان المخصص"><br><sub>اسم المستخدم والنطاق والمعاينة والبدائل المقترحة</sub> | <img src="assets/screens/qr-code.png" width="165" alt="حوار رمز QR"><br><sub>بطاقة واحدة بزوايا ٢٨dp: عنوان في الوسط، رمز على لوحة بيضاء، ثم نسخ ومشاركة وحفظ بثلاثة أزرار متساوية</sub> |

| قائمة الخيارات (⋮) | القائمة — داكن |
| :---: | :---: |
| <img src="assets/screens/home-menu.png" width="165" alt="قائمة الخيارات في الشاشة الرئيسية"><br><sub>بطاقة بزوايا ٢٢dp: أيقونة في قرص ٣٦dp، مفاتيح للتحديث والنسخ والإشعارات والقفل، وقيمة المدة بجوار «حذف البريد القديم»، وصفّا «كيف يعمل التطبيق؟» و«حول التطبيق» في الآخر، وفواصل بين المجموعات</sub> | <img src="assets/screens/rate-limited.png" width="165" alt="شاشة تمهّل الخادم"><br><sub>الخادم يطلب التمهّل: المدة ظاهرة وزر الإعادة جاهز</sub> | <img src="assets/screens/rate-limited-dark.png" width="165" alt="شاشة التمهّل داكنة"><br><sub>الرسالة نفسها على سطح داكن</sub> |
| <img src="assets/screens/message-gone.png" width="165" alt="رسالة محذوفة"><br><sub>رسالة حُذفت من الخادم: السبب واضح والزر «رجوع»</sub> | <img src="assets/screens/message-offline.png" width="165" alt="رسالة بلا اتصال"><br><sub>انقطاع أثناء فتح الرسالة: الزر «إعادة المحاولة»</sub> |
| <img src="assets/screens/accounts-expired.png" width="165" alt="شارة منتهي في قائمة العناوين"><br><sub>عنوان حُذف من الخادم موسوم «منتهي»</sub> | <img src="assets/screens/accounts-expired-dark.png" width="165" alt="الشارة في الوضع الداكن"><br><sub>الشارة نفسها على سطح داكن</sub> |
| <img src="assets/screens/dead-address.png" width="165" alt="شاشة العنوان المنتهي"><br><sub>عنوان حُذف من الخادم: شرح واضح وزر «عنوان جديد»</sub> | <img src="assets/screens/dead-address-dark.png" width="165" alt="نفس الشاشة في الوضع الداكن"><br><sub>نفس الشاشة على سطح داكن</sub> |
| <img src="assets/screens/filters.png" width="165" alt="شريط الوسوم فوق الصندوق"><br><sub>«الكل» ثم كل تصنيف بعدّاده</sub> | <img src="assets/screens/filters-selected.png" width="165" alt="الصندوق بعد تصفيته على الفواتير"><br><sub>اختيار «فواتير» يُظهر رسائله وحده</sub> |
| <img src="assets/screens/categories.png" width="165" alt="وسوم التصنيف على صفوف الصندوق"><br><sub>وسم ملوّن لكل رسالة: رمز، أمان، فواتير، تواصل، عروض، أخرى</sub> | <img src="assets/screens/categories-dark.png" width="165" alt="وسوم التصنيف في الوضع الداكن"><br><sub>نفس الوسوم على سطح داكن</sub> |
| <img src="assets/screens/home-menu-dark.png" width="165" alt="قائمة الخيارات في الوضع الداكن"><br><sub>نفس البطاقة على سطح داكن، و«حذف العنوان» بلون الخطأ</sub> |
| <img src="assets/screens/widget.png" width="300" alt="ودجت الشاشة الرئيسية"><br><sub>ودجت ٤×٢: العنوان بخط بارز، وعدد غير المقروء، وزر نسخ وزر تحديث</sub> | <img src="assets/screens/widget-dark.png" width="300" alt="الودجت في الوضع الداكن"><br><sub>نفس البطاقة على سطح داكن</sub> |
| <img src="assets/screens/lock.png" width="165" alt="شاشة قفل التطبيق"><br><sub>قفل التطبيق: قفل الشاشة قبل عرض الصندوق</sub> | <img src="assets/screens/lock-dark.png" width="165" alt="شاشة القفل في الوضع الداكن"><br><sub>نفس الشاشة على سطح داكن</sub> |
| <img src="assets/screens/accounts.png" width="165" alt="قائمة العناوين المحفوظة"><br><sub>عناوينك: حتى ٥ عناوين، علامة على النشط، وعدّاد غير مقروء لكل عنوان</sub> | <img src="assets/screens/accounts-dark.png" width="165" alt="قائمة العناوين في الوضع الداكن"><br><sub>نفس القائمة على سطح داكن</sub> |

| قراءة الرسالة | الرسالة — داكن |
| :---: | :---: |
| <img src="assets/screens/message-light.png" width="165" alt="قراءة الرسالة"><br><sub>الموضوع، الترويسة القابلة للطي، وبطاقة الرمز</sub> | <img src="assets/screens/message-dark.png" width="165" alt="الرسالة في الوضع الداكن"><br><sub>نفس البطاقات بتباين داكن</sub> |

| نافذة التحديث | نافذة التحديث — داكنة |
| :---: | :---: |
| <img src="assets/screens/update-prompt.png" width="165" alt="نافذة لديك تحديث جديد"><br><sub>الإصدار الحالي والجديد، وملاحظات الإصدار في خمسة أسطر، وزرّا «تحديث الآن» و«لاحقًا»</sub> | <img src="assets/screens/update-prompt-dark.png" width="165" alt="نافذة التحديث داكنة"><br><sub>نفس النافذة على سطح داكن</sub> |
| <img src="assets/screens/update-prompt-en.png" width="165" alt="نافذة التحديث بالإنجليزية"><br><sub>النصوص من `strings.xml` نفسها، لا نسخة ثانية</sub> | <img src="assets/screens/update-prompt-large.png" width="165" alt="نافذة التحديث بخط نظام ٢٠٠٪"><br><sub>العنوان والإصداران ينموان، والملاحظات تبقى في نافذة خمسة أسطر قابلة للتمرير</sub> |

| الترجمة على الجهاز | المرفقات |
| :---: | :---: |
| <img src="assets/screens/message-translated.png" width="165" alt="ترجمة الرسالة"><br><sub>النص مترجمًا وزر «عرض الأصل» ولغة الترجمة</sub> | <img src="assets/screens/message-attachments.png" width="165" alt="مرفقات الرسالة"><br><sub>صف المرفق مع حجمه وزر التنزيل</sub> |

<details>
<summary><b>المزيد من الشاشات — الخطأ، «حول التطبيق»، الترخيص، والبطاقة على الشاشات الصغيرة</b></summary>

<br>

| صندوق فارغ | لا يوجد اتصال |
| :---: | :---: |
| <img src="assets/screens/inbox-empty.png" width="165" alt="صندوق وارد فارغ"><br><sub>حالة الفراغ مع تلميح الانتظار</sub> | <img src="assets/screens/inbox-error.png" width="165" alt="لا يوجد اتصال"><br><sub>رسالة خطأ واضحة عند انقطاع الشبكة</sub> |

| حول التطبيق | حول التطبيق — داكن |
| :---: | :---: |
| <img src="assets/screens/about-light.png" width="165" alt="شاشة حول التطبيق"><br><sub>الإصدار والروابط والدعم</sub> | <img src="assets/screens/about-dark.png" width="165" alt="شاشة حول التطبيق داكنة"><br><sub>الوضع الداكن لشاشة «حول»</sub> |

| نص الترخيص | |
| :---: | :---: |
| <img src="assets/screens/license-dialog.png" width="165" alt="حوار نص الترخيص"><br><sub>حوار Material 3 بزوايا ٢٨dp</sub> | |

| الشاشة بخط نظام ٢٠٠٪ | الشاشة على 320dp بخط ١٥٠٪ |
| :---: | :---: |
| <img src="assets/screens/card-large-font.png" width="165" alt="الشاشة الرئيسية بخط نظام 200%"><br><sub>الأزرار تلتف وتنمو بدل أن تُقتطع</sub> | <img src="assets/screens/card-small.png" width="165" alt="الشاشة الرئيسية على 320dp بخط 150%"><br><sub>كل العناصر تدخل في 320dp</sub> |

| رمز QR بخط ٢٠٠٪ على 320dp | شاشة الرسالة بخط ٢٠٠٪ |
| :---: | :---: |
| <img src="assets/screens/qr-large-font.png" width="165" alt="حوار رمز QR بخط نظام 200% على شاشة 320dp"><br><sub>الأزرار تتسع للعنوان والأيقونة فوق النص بدل أن تُقتطع</sub> | <img src="assets/screens/message-large-font.png" width="165" alt="شاشة الرسالة بخط نظام 200%"><br><sub>بطاقة الرمز وزر النسخ يتكيّفان مع التكبير</sub> |

| قائمة الخيارات بخط ٢٠٠٪ | الوسوم في الوضع الداكن |
| :---: | :---: |
| <img src="assets/screens/home-menu-large-font.png" width="165" alt="قائمة الخيارات بخط نظام 200%"><br><sub>كل صف ينمو بسطرين بدل أن يُقتطع، والمفاتيح تبقى في مكانها</sub> | <img src="assets/screens/filters-dark.png" width="165" alt="شريط الوسوم في الوضع الداكن"><br><sub>«الكل» ثم كل تصنيف بعدّاده على سطح داكن</sub> |

| الودجت قبل إنشاء عنوان |
| :---: |
| <img src="assets/screens/widget-empty.png" width="300" alt="ودجت الشاشة الرئيسية بلا عنوان"><br><sub>حالته الأولى: «لا يوجد عنوان بعد»، والزرّان يفتحان التطبيق</sub> |

| رمز QR في الوضع الداكن |
| :---: |
| <img src="assets/screens/qr-dark.png" width="165" alt="حوار رمز QR في الوضع الداكن"><br><sub>البطاقة تتبع سِمة التطبيق واللوحة تبقى بيضاء ليُقرأ الرمز</sub> |

</details>

</div>

<sub>كل الصور مأخوذة من واجهة التطبيق نفسها بدقة 1080×2160 عبر تصيير آلي للشاشات (Robolectric)؛ العناوين والرسائل المعروضة بيانات تجريبية.</sub>

---

## ٤. التثبيت · Installation

<div dir="rtl">

1. نزّل ملف APK من [أحدث إصدار](../../releases/latest) — اسم الملف يبدأ بـ `TempMailPro-`.
2. افتح الملف من إشعار التنزيل أو من تطبيق «الملفات».
3. إن ظهر تحذير «التثبيت من مصادر غير معروفة»، اسمح للمتصفح أو مدير الملفات بالتثبيت مرة واحدة.
4. اضغط «تثبيت»، ثم افتح التطبيق — سيُنشئ لك عنوانًا تلقائيًا في أول تشغيل.
5. لا حاجة للعودة إلى هذه الصفحة بنفسك: التطبيق يفحص التحديثات في الخلفية، وعند صدور إصدار جديد تظهر نافذة «لديك تحديث جديد»، وزر «تحديث الآن» يفتح صفحة الإصدارات لتُنزّل منها. التثبيت فوق القديم **لا يحذف بياناتك** لأن التوقيع الرقمي واحد.

> إن رفض النظام التثبيت بسبب «توقيع مختلف»، فذلك يعني أن نسخة قديمة ثُبّتت من مصدر آخر — احذفها أولًا ثم ثبّت.

</div>

<div dir="ltr">

Download the APK from the [latest release](../../releases/latest), open it, allow install-from-unknown-sources
once if asked, then tap Install. The app checks for updates in the background and shows a "you have a new
update" dialog; "update now" opens the releases page so you can download from here. Every release is signed with
the same key, so newer versions install over older ones without losing your saved address.

</div>

---

## ٥. المتطلبات · Requirements

<div align="center">

| البند | القيمة |
| :--- | :--- |
| نظام التشغيل | Android 8.0 Oreo وأحدث (API 26+) |
| إصدار الاستهداف | Android 16 (API 36) |
| المعمارية | APK واحد يضم arm64-v8a وarmeabi-v7a — لا حاجة لاختيار، ولا نسخة لمحاكيات x86 |
| الحجم | 32.80 ميجابايت (32,802,481 بايت) — أغلبه محرّك الترجمة |
| الأذونات | `INTERNET` · `ACCESS_NETWORK_STATE` · `POST_NOTIFICATIONS` (اختياري) · `USE_BIOMETRIC` و`USE_FINGERPRINT` لقفل التطبيق — لا إذن تثبيت ولا خدمة أمامية ولا جدولة في الخلفية |
| الذاكرة | يعمل على أجهزة بذاكرة 2 جيجابايت |
| الاتصال | مطلوب لجلب الرسائل (HTTPS) |
| الحساب | لا يلزم تسجيل أو بريد حقيقي |
| Root | غير مطلوب |

</div>

---
## ٦. التنزيلات · Download center

<div align="center">

### ⬇️ أحدث إصدار: **1.10.12**

| | |
| :--- | :--- |
| **الملف** | [`TempMailPro-1.10.12.apk`](https://github.com/write2mustaf-cpu/tempmail-pro/releases/download/v1.10.12/TempMailPro-1.10.12.apk) |
| **الحجم** | 32,894,294 بايت (31.37 ميجابايت) |
| **SHA-256** | `f97c73bb9db48fb75292c98f16519aa9295abf67dbc2323ecd0cf11819e85636` — ونفسه في ملف [`SHA256SUMS`](https://github.com/write2mustaf-cpu/tempmail-pro/releases/download/v1.10.12/SHA256SUMS) المرفق مع الإصدار |
| **بيانات التحديث** | يقرأ التطبيق [`الإصدارات`](https://api.github.com/repos/write2mustaf-cpu/tempmail-pro/releases/latest) مباشرة؛ وملف `version.json` مرفق للتحقق اليدوي والأدوات |
| **التوقيع** | موقّع بمفتاح الإصدار الرسمي (CN=TempMail Pro) |
| **المتطلبات** | Android 8.0+ · APK عالمي |
| **Appteka** | [TempMail Pro 1.10.11](https://appteka.store/app/0ffr354250) — آخر نسخة منشورة هناك؛ نسخة 1.10.12 متاحة أعلاه على GitHub |

<a href="https://github.com/write2mustaf-cpu/tempmail-pro/releases/download/v1.10.12/TempMailPro-1.10.12.apk"><img src="https://img.shields.io/badge/%D8%AA%D8%AD%D9%85%D9%8A%D9%84%20APK%201.10.12-2ea043?style=for-the-badge&logo=android&logoColor=white" alt="تحميل APK 1.10.12"></a>
<a href="../../releases/latest"><img src="https://img.shields.io/badge/%D8%B5%D9%81%D8%AD%D8%A9%20%D8%A7%D9%84%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1-6750A4?style=for-the-badge&logo=github" alt="صفحة الإصدار"></a>

</div>

<div dir="rtl">

### نسخة iPhone · iOS

مشروع iOS أصلي بواجهة SwiftUI وWebKit موجود في [`ios/`](ios/README.md)، ويستخدم نفس
الموقع وواجهة API والبيانات. يحتاج بناؤه إلى macOS وXcode؛ لا يمكن إنتاج IPA موقّع
من Linux أو بدون شهادة Apple. يتوفر أيضاً تثبيت الموقع كتطبيق PWA على iPhone:

| | |
| :--- | :--- |
| **التطبيق الأصلي** | [`ios/`](ios/README.md) — XcodeGen + SwiftUI + WKWebView |
| **المتطلبات** | iOS 16+ · Xcode 15+ · حساب Apple للتوقيع |
| **البناء التلقائي** | [`.github/workflows/ios.yml`](.github/workflows/ios.yml) على macOS |
| **PWA الآن** | افتح الموقع في Safari ← مشاركة ← **إضافة إلى الشاشة الرئيسية** |
| **العنوان الافتراضي** | `https://write2mustaf-cpu.github.io/tempmail-pro/` — قابل للتغيير من `ios/TempMailPro/Info.plist` |

</div>

<div dir="rtl">

### التحديث داخل التطبيق

التطبيق لا يحدّث نفسه بنفسه، بل ينبّهك ثم يفتح هذه الصفحة لتُنزّل منها:

| | |
| :--- | :--- |
| **الفحص** | في الخلفية كل ست ساعات، وعند العودة إلى التطبيق، وعند فتحه — بلا زر، وبلا انتظار على الشاشة، وبلا رسالة خطأ إن انقطعت الشبكة |
| **المصدر** | [`/releases/latest`](https://api.github.com/repos/write2mustaf-cpu/tempmail-pro/releases/latest) من GitHub: الوسم، واسم الإصدار، ورابط صفحته، وقسم «ما الجديد» وحده من ملاحظاته — لا جدول التنزيل ولا خطوات التثبيت |
| **متى تظهر النافذة** | فقط حين يكون الوسم أحدث من النسخة المثبّتة، وألا تكون النافذة مفتوحة، ولا عملية جارية، ولا قفل تطبيق، ولا مسوّدة عنوان على الشاشة |
| **النافذة** | «لديك تحديث جديد»: الإصدار الحالي والإصدار الجديد، ثم ملاحظات الإصدار في خمسة أسطر قابلة للتمرير، ثم زر **«تحديث الآن»** وزر **«لاحقًا»** |
| **«تحديث الآن»** | يفتح صفحة الإصدار في المتصفح حيث ملف APK والبصمة وسجل التغييرات، ثم تُغلق النافذة |
| **«لاحقًا»** | يؤجّل النافذة ٢٤ ساعة كاملة، وتعود وحدها بعدها — لا تظهر مرتين في الجلسة نفسها |
| **ما لم يعد موجودًا** | لا تنزيل داخل التطبيق، ولا خدمة أمامية، ولا مثبّت، ولا إذن `REQUEST_INSTALL_PACKAGES`، ولا إشعارات تحديث، ولا قسم تحديثات في القائمة |
| **الأذونات** | `INTERNET` و`ACCESS_NETWORK_STATE` فقط، مع `POST_NOTIFICATIONS` إن شغّلت إشعارات البريد |

الردّ الذي يقرأه التطبيق من GitHub (مختصرًا إلى ما يستخدمه):

```json
{
  "tag_name": "v1.9.3",
  "name": "1.9.3 — النسخة الاحتياطية تفتح نفسها",
  "body": "• …",
  "html_url": "https://github.com/write2mustaf-cpu/tempmail-pro/releases/tag/v1.9.3",
  "draft": false,
  "prerelease": false
}
```

`version.json` يبقى مرفقًا مع كل إصدار: يقرأه من يريد التحقق يدويًا، وتستخدمه الأدوات، لكن التطبيق نفسه لم يعد
يعتمد عليه.

### كيف يُنشر إصدار جديد

```bash
# ١. ارفع رقم الإصدار في app/build.gradle، ثم أضف قائمة الجديد في updates/<الإصدار>.json
# ٢. ادفع الوسم — البناء والتوقيع والنشر كلها في CI
git tag -a v1.9.3 -m "1.9.3" && git push origin v1.9.3
```

سير العمل `.github/workflows/release.yml` يبني APK موقّعًا بمفتاح الإصدار المحفوظ في أسرار المستودع، ويتحقق من
التوقيع بـ `apksigner`، ثم ينشر الإصدار ومعه `version.json` و`SHA256SUMS`. لا يُنشر أي ملف يدويًا، ولا يُرفع أي
APK إلى المستودع.

### التحقق من سلامة الملف

نزّل مع الـ APK ملف `SHA256SUMS` من صفحة الإصدار نفسها، ثم تحقّق:

```bash
# Linux / macOS
sha256sum -c SHA256SUMS

# Windows (PowerShell)
(Get-FileHash .\TempMailPro-1.9.3.apk -Algorithm SHA256).Hash.ToLower()
Get-Content .\SHA256SUMS
```

وللتأكد من أن الملف موقّع بالشهادة الرسمية:

```bash
apksigner verify --print-certs TempMailPro-1.9.3.apk
```

</div>

<details>
<summary><b>كل الإصدارات — الأحجام والبصمات (44 إصدارًا)</b></summary>

<br>

<div align="center">

| الإصدار | الحجم (بايت) | SHA-256 (أول 16 حرفًا) | التنزيل |
| :--- | ---: | :--- | :---: |
| **1.9.3** | 36,515,139 | `4c70d8cdb8e4e519` | [تحميل](../../releases/download/v1.9.3/TempMailPro-1.9.3.apk) |
| **1.9.2** | 36,515,135 | `0707550fe1afc87b` | [تحميل](../../releases/download/v1.9.2/TempMailPro-1.9.2.apk) |
| **1.9.1** | 36,515,139 | `4525bf3bce7206b1` | [تحميل](../../releases/download/v1.9.1/TempMailPro-1.9.1.apk) |
| **1.9.0** | 36,515,139 | `bef8523d0e129f9f` | [تحميل](../../releases/download/v1.9.0/TempMailPro-1.9.0.apk) |
| **1.8.3** | 36,515,139 | `ca529ffe8faf0dda` | [تحميل](../../releases/download/v1.8.3/TempMailPro-1.8.3.apk) |
| **1.8.2** | 36,515,139 | `b60cd53201fed775` | [تحميل](../../releases/download/v1.8.2/TempMailPro-1.8.2.apk) |
| **1.8.1** | 36,515,139 | `c9c301a96b3be61` | [تحميل](../../releases/download/v1.8.1/TempMailPro-1.8.1.apk) |
| **1.8.0** | 36,514,919 | `b508659d871d7847` | [تحميل](../../releases/download/v1.8.0/TempMailPro-1.8.0.apk) |
| **1.7.1** | 36,511,954 | `beb541838e76f42e` | [تحميل](../../releases/download/v1.7.1/TempMailPro-1.7.1.apk) |
| **1.7.0** | 36,511,954 | `f92cb3e9eeb2528e` | [تحميل](../../releases/download/v1.7.0/TempMailPro-1.7.0.apk) |
| **1.6.35** | 36,568,539 | `e9e30e07eb365197` | [تحميل](../../releases/download/v1.6.35/TempMailPro-1.6.35.apk) |
| **1.6.34** | 36,568,399 | `39e6ce627a80fa70` | [تحميل](../../releases/download/v1.6.34/TempMailPro-1.6.34.apk) |
| **1.6.33** | 36,567,863 | `5a54ba6d8ab5207a` | [تحميل](../../releases/download/v1.6.33/TempMailPro-1.6.33.apk) |
| **1.6.32** | 36,567,863 | `caf01f73b6b8747a` | [تحميل](../../releases/download/v1.6.32/TempMailPro-1.6.32.apk) |
| **1.6.31** | 36,567,951 | `86a45fe5e23ca2b2` | [تحميل](../../releases/download/v1.6.31/TempMailPro-1.6.31.apk) |
| **1.6.30** | 36,569,795 | `5dd96f657cba1488` | [تحميل](../../releases/download/v1.6.30/TempMailPro-1.6.30.apk) |
| **1.6.29** | 36,569,635 | `614648c06e6fd546` | [تحميل](../../releases/download/v1.6.29/TempMailPro-1.6.29.apk) |
| **1.6.28** | 36,568,323 | `b68326f99c319f51` | [تحميل](../../releases/download/v1.6.28/TempMailPro-1.6.28.apk) |
| **1.6.27** | 36,567,303 | `88d36d1aa2a1f8c2` | [تحميل](../../releases/download/v1.6.27/TempMailPro-1.6.27.apk) |
| **1.6.26** | 36,550,919 | `d8dd69171ba6fd8c` | [تحميل](../../releases/download/v1.6.26/TempMailPro-1.6.26.apk) |
| **1.6.25** | 36,550,239 | `9e9d3cc383828883` | [تحميل](../../releases/download/v1.6.25/TempMailPro-1.6.25.apk) |
| **1.6.24** | 36,548,907 | `d5e9ae7a709cb377` | [تحميل](../../releases/download/v1.6.24/TempMailPro-1.6.24.apk) |
| **1.6.23** | 36,548,907 | `131f32c66142c529` | [تحميل](../../releases/download/v1.6.23/TempMailPro-1.6.23.apk) |
| **1.6.22** | 36,548,707 | `a7324b4068c490ae` | [تحميل](../../releases/download/v1.6.22/TempMailPro-1.6.22.apk) |
| **1.6.21** | 36,547,663 | `019d42c5da098683` | [تحميل](../../releases/download/v1.6.21/TempMailPro-1.6.21.apk) |
| **1.6.20** | 36,547,663 | `d8b9be1196aaec18` | [تحميل](../../releases/download/v1.6.20/TempMailPro-1.6.20.apk) |
| **1.6.19** | 36,544,899 | `af99f46219356daa` | [تحميل](../../releases/download/v1.6.19/TempMailPro-1.6.19.apk) |
| **1.6.18** | 36,537,113 | `19dd1d06013213ea` | [تحميل](../../releases/download/v1.6.18/TempMailPro-1.6.18.apk) |
| **1.6.17** | 36,506,921 | `f8f654704f6d6440` | [تحميل](../../releases/download/v1.6.17/TempMailPro-1.6.17.apk) |
| **1.6.16** | 36,490,001 | `84d9d86507194a3f` | [تحميل](../../releases/download/v1.6.16/TempMailPro-1.6.16.apk) |
| **1.6.15** | 36,489,653 | `8100cdad882aa948` | [تحميل](../../releases/download/v1.6.15/TempMailPro-1.6.15.apk) |
| **1.6.14** | 36,489,057 | `8168349184e1deaa` | [تحميل](../../releases/download/v1.6.14/TempMailPro-1.6.14.apk) |
| **1.6.13** | 36,488,089 | `ce085b30f567611a` | [تحميل](../../releases/download/v1.6.13/TempMailPro-1.6.13.apk) |
| **1.6.12** | 36,487,293 | `e7a9d52170d44677` | [تحميل](../../releases/download/v1.6.12/TempMailPro-1.6.12.apk) |
| **1.6.11** | 36,484,300 | `aaf7472458298970` | [تحميل](../../releases/download/v1.6.11/TempMailPro-1.6.11.apk) |
| **1.6.10** | 36,478,756 | `84fc9bf24b10f56b` | [تحميل](../../releases/download/v1.6.10/TempMailPro-1.6.10.apk) |
| **1.6.9** | 36,459,228 | `6aa8d735e46e6053` | [تحميل](../../releases/download/v1.6.9/TempMailPro-1.6.9.apk) |
| **1.6.8** | 36,456,804 | `569d69870d3c5767` | [تحميل](../../releases/download/v1.6.8/TempMailPro-1.6.8.apk) |
| **1.6.7** | 36,401,535 | `0d08645f41215372` | [تحميل](../../releases/download/v1.6.7/TempMailPro-1.6.7.apk) |
| **1.6.6** | 36,035,602 | `54fd4cdb5729784d` | [تحميل](../../releases/download/v1.6.6/TempMailPro-1.6.6.apk) |
| **1.6.5** | 36,030,969 | `af07d8f7a2cc3f20` | [تحميل](../../releases/download/v1.6.5/TempMailPro-1.6.5.apk) |
| **1.6.4** | 36,004,208 | `16df6146f553521b` | [تحميل](../../releases/download/v1.6.4/TempMailPro-1.6.4.apk) |
| **1.6.3** | 36,002,932 | `4d0dd36e98683727` | [تحميل](../../releases/download/v1.6.3/TempMailPro-1.6.3.apk) |
| **1.6.2** | 36,002,932 | `9ae9624ff65557e7` | [تحميل](../../releases/download/v1.6.2/TempMailPro-1.6.2.apk) |
| **1.6.1** | 36,002,964 | `7fd48750843ccf3a` | [تحميل](../../releases/download/v1.6.1/TempMailPro-1.6.1.apk) |
| **1.6.0** | 36,002,964 | `3f8a62b64acc9b00` | [تحميل](../../releases/download/v1.6.0/TempMailPro-1.6.0.apk) |
| **1.5.0** | 35,758,004 | `b22e88c91efce7dc` | [تحميل](../../releases/download/v1.5.0/TempMailPro-1.5.0.apk) |
| **1.4.9** | 5,046,889 | `a38afce9ce611315` | [تحميل](../../releases/download/v1.4.9/TempMailPro-1.4.9.apk) |
| **1.4.8** | 5,046,901 | `22787bbff79198bd` | [تحميل](../../releases/download/v1.4.8/TempMailPro-1.4.8.apk) |
| 1.4.7 | 5,045,097 | `10d88f07b815f44a` | [تحميل](../../releases/download/v1.4.7/TempMailPro-1.4.7.apk) |
| 1.4.6 | 5,044,425 | `8f6e1c42401d6304` | [تحميل](../../releases/download/v1.4.6/TempMailPro-1.4.6.apk) |
| 1.4.5 | 5,042,949 | `52fc92e20b782468` | [تحميل](../../releases/download/v1.4.5/TempMailPro-1.4.5.apk) |
| 1.4.4 | 5,042,853 | `e9ee64c3ce5e2b37` | [تحميل](../../releases/download/v1.4.4/TempMailPro-1.4.4.apk) |
| 1.4.3 | 5,042,433 | `7875206236866c62` | [تحميل](../../releases/download/v1.4.3/TempMailPro-1.4.3.apk) |
| 1.4.2 | 5,041,021 | `2c522855d57f7ad2` | [تحميل](../../releases/download/v1.4.2/TempMailPro-1.4.2.apk) |
| 1.4.1 | 5,040,697 | `f723ee59fe8bb1c6` | [تحميل](../../releases/download/v1.4.1/TempMailPro-1.4.1.apk) |
| 1.4.0 | 5,039,497 | `95fe1859c11ed070` | [تحميل](../../releases/download/v1.4.0/TempMailPro-1.4.0.apk) |
| 1.3.1 | 5,029,409 | `23c11ac5a66b9319` | [تحميل](../../releases/download/v1.3.1/TempMailPro-1.3.1.apk) |
| 1.3.0 | 5,027,793 | `08d3cf6d86cba7f2` | [تحميل](../../releases/download/v1.3.0/TempMailPro-1.3.0.apk) |
| 1.2.0 | 4,203,683 | `d04344d5a7571738` | [تحميل](../../releases/download/v1.2.0/TempMailPro-1.2.0.apk) |
| 1.1.0 | 4,189,031 | `ea79a9e18eca5001` | [تحميل](../../releases/download/v1.1.0/TempMailPro-1.1.0.apk) |
| 1.0.0 | 4,178,515 | `8110c2f050c09292` | [تحميل](../../releases/download/v1.0.0/TempMailPro-1.0.0.apk) |

</div>

</details>

<div dir="rtl">

### الحزمة على GitHub Packages (GHCR)

الإصدار متاح أيضًا كصورة حاوية على GitHub Packages — مفيدة للتحميل الآلي وللتأكد من أن الملف الذي تحصل عليه
هو نفسه الملف الموقّع، بلا وسيط. الصورة لا تشغّل التطبيق (التطبيق يعمل على أندرويد فقط)؛ إنها ناقل موثوق
للـ APK: nginx داخلها يقدّم الملف وبصمته وصفحة صغيرة تصفه.

```bash
# 1) التشغيل (amd64 أو arm64 — تُسحب النسخة المناسبة تلقائيًا)
docker run --rm -p 8080:80 ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3

# 2) التحميل من الصورة نفسها
curl -LO http://localhost:8080/TempMailPro-1.9.3.apk
sha256sum TempMailPro-1.9.3.apk
# 4c70d8cdb8e4e51927aef2e71b06c8a515e774b41c4196c8816c52c0cbae3dbe
```

| | |
| :--- | :--- |
| الصورة | `ghcr.io/write2mustaf-cpu/tempmail-pro` |
| الوسوم | `1.9.3` (ثابت لا يتغيّر) · `latest` (يشير لأحدث إصدار) |
| المنصّات | `linux/amd64` · `linux/arm64` |
| صفحة الحزمة | [github.com/write2mustaf-cpu/tempmail-pro/pkgs/container/tempmail-pro](https://github.com/write2mustaf-cpu/tempmail-pro/pkgs/container/tempmail-pro) |

**كيف تُنشر تلقائيًا:** عند نشر أي Release جديد (أو دفع وسم `v*`) يشغّل GitHub سير العمل
[`package.yml`](../../actions/workflows/package.yml) الذي:

1. يشغّل اختبارات الوحدة و`ktlint` و`lint` على وسم الإصدار، **ولا ينشر شيئًا إن فشل أي منها**؛
2. ينزّل ملف APK المرفق بالإصدار ويتحقق من توقيعه (`CN=TempMail Pro`) ومن أن بصمته تطابق البصمة المكتوبة في
   ملاحظات الإصدار؛
3. يبني الصورة لمعماريتين ويدفعها إلى GHCR بوسم رقم الإصدار، مع وصف وترخيص ورابط المستودع في ترويسات OCI؛
4. يرفض استبدال وسم إصدار موجود مسبقًا — كل رقم إصدار يبقى كما نُشر.

للتحقق من الصورة قبل استخدامها:

```bash
docker pull ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3
docker inspect ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3 \
  --format '{{index .Config.Labels "org.opencontainers.image.version"}}'
# 1.9.3
```

الحزمة **عامة**: السحب يعمل بلا تسجيل دخول. إن جعلتها خاصة يومًا، سجّل الدخول مرة واحدة قبل السحب:
`echo "$TOKEN" | docker login ghcr.io -u <اسمك> --password-stdin` برمز يملك صلاحية `read:packages`.

### ملفات المصدر والبناء

| الملف | الرابط |
| :--- | :--- |
| الشفرة الكاملة (zip) | [`main.zip`](https://github.com/write2mustaf-cpu/tempmail-pro/archive/refs/heads/main.zip) |
| الشفرة الكاملة (tar.gz) | [`main.tar.gz`](https://github.com/write2mustaf-cpu/tempmail-pro/archive/refs/heads/main.tar.gz) |
| مخرجات البناء الآلي (APK debug وrelease) | [Artifacts في Actions](../../actions/workflows/android.yml) |
| ملفات APK المنشورة في المستودع | [`dist/`](dist/) |
| بصمات SHA-256 لكل ملفات APK | [`dist/SHA256SUMS`](dist/SHA256SUMS) |

</div>

---

## ٧. الشفرة المصدرية · Source code

<div dir="rtl">

المشروع مفتوح بالكامل: كل ما يلزم لإعادة بناء التطبيق موجود في المستودع — لا ملفات مخفية ولا خطوة بناء سرّية.

</div>

```text
tempmail-pro/
├── app/
│   ├── build.gradle                  إعدادات الوحدة، الإصدار، التوقيع
│   ├── lint.xml                      إعدادات Android Lint
│   └── src/
│       ├── main/
│       │   ├── AndroidManifest.xml   الأذونات والأنشطة
│       │   ├── java/com/bhnsoftech/tempmailpro/
│       │   │   ├── MainActivity.kt           الشاشة الرئيسية
│       │   │   ├── MessageActivity.kt        قراءة الرسالة والمرفقات
│       │   │   ├── AboutActivity.kt          شاشة «حول التطبيق»
│       │   │   ├── Api.kt                    عميل mail.tm
│       │   │   ├── Prefs.kt                  التخزين المشفّر
│       │   │   ├── AutoFitTextView.kt        عنوان في سطر واحد
│       │   │   ├── MessageAdapter.kt         بطاقة الرسالة، الشارة، والنسخ
│       │   │   ├── CodeExtractor.kt          استخراج رمز التحقق بدقة
│       │   │   ├── CustomAddressSheet.kt     ورقة العنوان المخصص
│       │   │   ├── DomainStore.kt            نطاقات محفوظة مع بديل محلي
│       │   │   ├── QrCode.kt · QrDialog.kt   توليد رمز QR وعرضه
│       │   │   ├── RateGate.kt               تنظيم الطلبات (٨/ثانية)
│       │   │   ├── UpdateApi.kt · UpdateRelease.kt   مصدر الإصدارات وقارئ ردّ GitHub
│       │   │   ├── UpdateChecker.kt · UpdateGate.kt  الفحص الهادئ ومنع تكراره
│       │   │   ├── UpdatePrompt.kt · UpdatePromptViewModel.kt  نافذة «لديك تحديث جديد»
│       │   │   └── Dialogs.kt                حوارات Material 3
│       │   └── res/                          التخطيطات والأنماط والأيقونات
│       └── test/java/…/                      اختبارات الوحدة
├── scripts/verify-project.sh         فحص بنية المشروع في CI
├── gradlew · gradle/wrapper/         Gradle Wrapper 8.14.9
├── dist/                             ملفات APK للإصدارات المنشورة
├── .github/workflows/                البناء والاختبارات والفحص
└── LICENSE
```

<div align="center">

| التقنية | الإصدار |
| :--- | :--- |
| Kotlin | 2.2.21 |
| Android Gradle Plugin | 8.13.2 |
| Gradle | 8.14.9 |
| compileSdk / targetSdk | 36 |
| minSdk | 26 (Android 8.0) |
| Material Components | 1.14.0 |
| اختبارات الوحدة | JUnit 4.13.2 · 302 اختبارًا |

</div>

---

## ٨. البناء من المصدر · Build instructions

<div dir="rtl">

**المتطلبات:** JDK 17 أو 21، وAndroid SDK مع platform 36. لا حاجة لتثبيت Gradle — الـ wrapper يكفي.

```bash
git clone https://github.com/write2mustaf-cpu/tempmail-pro.git
cd tempmail-pro

# اختبارات الوحدة
./gradlew :app:testDebugUnitTest

# Android Lint (يجب أن ينتهي بلا أخطاء ولا تحذيرات)
./gradlew :app:lintDebug

# فحص نمط كود Kotlin
./gradlew :app:ktlintCheck

# بناء APK موقّع
./gradlew :app:assembleRelease
# الناتج: app/build/outputs/apk/release/app-release.apk
```

التوقيع: يقرأ `app/build.gradle` مفتاح `keystore/release.jks` إن وُجد (المفتاح غير مُضمَّن في المستودع)،
وكلمة المرور تُمرَّر عبر `KS_PASS` والاسم المستعار عبر `KS_ALIAS`. بدون المفتاح يُبنى APK غير موقّع — وهذا ما يفعله CI.

</div>

<div dir="ltr">

```bash
./gradlew :app:assembleDebug      # debug APK
./gradlew :app:assembleRelease    # signed release APK
./gradlew :app:testDebugUnitTest  # 41 unit tests
./gradlew :app:lintDebug          # Android Lint, must stay at zero issues
./gradlew :app:ktlintCheck        # Kotlin style check
```

</div>

<div dir="rtl">

### الفحص التلقائي على GitHub Actions

أربعة مسارات مستقلة، وكل شارة في أعلى الصفحة تقرأ نتيجة أحدها فعليًا:

| المسار | ما يفعله | الشارة |
| :--- | :--- | :--- |
| [`android.yml`](../../actions/workflows/android.yml) | فحص بنية المشروع، بناء APK debug وrelease، ونشر الحجم والبصمة في ملخّص التشغيل | **Build** |
| [`tests.yml`](../../actions/workflows/tests.yml) | تشغيل اختبارات الوحدة وجدول نتائج لكل مجموعة | **Tests** |
| [`lint.yml`](../../actions/workflows/lint.yml) | Android Lint، ويفشل عند أي تحذير أو خطأ | **Android Lint** |
| [`quality.yml`](../../actions/workflows/quality.yml) | فحص نمط Kotlin عبر ktlint | **Code Quality** |

</div>

---

## ٩. الأسئلة الشائعة · FAQ

<div dir="rtl">
### لماذا لا يظهر عنواني «منتهيًا» عند انقطاع الإنترنت؟

لأن الانقطاع لا يقول شيئًا عن العنوان. في 1.6.15 كان أي فشل — حتى ثانية واحدة بلا شبكة أثناء تحديث في الخلفية —
يكفي لوسم العنوان «منتهي»، وهو خطأ. منذ 1.6.16 لا يتغيّر شيء محفوظ إلا بردّ **401** من الخادم؛ أما الانقطاع
والمهلة و429 و503 فتُترك كما هي ويُعاد المحاولة. وعندما يطلب الخادم التمهّل صراحةً (`Retry-After`) يحترم
التطبيق المدة بدل أن يكرّر الطلب كل 15 ثانية.



<details>
<summary><b>هل التطبيق مجاني فعلًا؟ وهل فيه إعلانات؟</b></summary>

مجاني بالكامل، بلا إعلانات ولا اشتراكات ولا تحليلات. لا توجد أي مكتبة تتبّع داخل التطبيق.
</details>

<details>
<summary><b>أين تُحفظ رسائلي وعنواني؟</b></summary>

العنوان وكلمة المرور مشفّران على جهازك عبر Android Keystore (AES-GCM). الرسائل تُجلب من mail.tm عند الطلب
وتُعرض في الذاكرة، ولا يمرّ أي شيء عبر خادم يملكه المشروع.
</details>

<details>
<summary><b>لماذا يرفض الهاتف تثبيت التحديث؟</b></summary>

غالبًا لأن نسخة سابقة ثُبّتت من مصدر آخر بتوقيع مختلف. احذف النسخة القديمة ثم ثبّت الجديدة. كل إصدارات هذا
المستودع موقّعة بالمفتاح نفسه، لذا تُثبَّت فوق بعضها دون مشكلة.
</details>

<details>
<summary><b>التنزيل داخل التطبيق يفشل دائمًا ولا يتقدّم (إصدار 1.6.19 أو أقدم)؟</b></summary>

النسخ حتى 1.6.19 كانت تثق بملف ناقص في الذاكرة المؤقتة وتستأنف من نقطة خاطئة، فيردّ الخادم بالرمز **416** ويتكرّر
الفشل في كل محاولة. الحل مرة واحدة: نزّل الـAPK من [أحدث إصدار](../../releases/latest) وثبّته يدويًا فوق نسختك (أو
امسح «ذاكرة التخزين المؤقت» للتطبيق من إعدادات أندرويد). منذ 1.6.20 يتحقق التطبيق من أي ملف سابق ويبدأ من الصفر
عند الشك، فلا يعود يعلق.

</details>

<details>
<summary><b>كيف أختار عنوانًا بنفسي بدل العنوان العشوائي؟</b></summary>

اضغط أيقونة القلم بجانب «عنوان جديد» في بطاقة العنوان. اكتب اسم المستخدم (٣–٣٠ حرفًا: أحرف وأرقام ونقطة وشرطة
سفلية)، اختر النطاق من القائمة أو اضغط «عشوائي»، ثم «إنشاء». إن كان الاسم محجوزًا ستظهر ثلاثة بدائل بأرقام
مضافة تضغط واحدًا منها مباشرة.
</details>

<details>
<summary><b>ظهرت رسالة «حدث خطأ ما (401)» ولا تصل الرسائل. لماذا؟</b></summary>

خادم mail.tm يحذف العناوين الخاملة ويسحب النطاقات القديمة، فيصبح العنوان المحفوظ على جهازك غير موجود على الخادم،
ورفض الخادم يأتي بالرمز 401. منذ 1.6.16 يتعرّف التطبيق على هذه الحالة ويُنشئ لك عنوانًا جديدًا على نطاق حيّ
تلقائيًا ويخبرك بالعنوان الجديد، بدل أن يعرض خطأً بلا مخرج. وإن تعذّر ذلك تظهر شاشة تشرح السبب وزر «عنوان جديد».
العناوين المحفوظة الأخرى لا تُستبدل تلقائيًا: تُوسم «منتهي» في قائمة العناوين، ولا يُبدَّل إليها، ويمكنك حذفها من
زر سلة المهملات.
</details>

<details>
<summary><b>لماذا لا يظهر رمز التحقق في بعض الرسائل؟</b></summary>

الشارة لا تظهر إلا عندما تجد كلمات مثل «رمز» أو «code» أو «OTP» قريبة من رقم من ٤ إلى ٨ خانات. الأرقام التي
تشبه السنوات أو أرقام الهاتف أو أجزاء الروابط تُستبعد عمدًا حتى لا يُنسخ رقم خاطئ. يمكنك دائمًا نسخ الرمز من
شاشة الرسالة نفسها.
</details>

<details>
<summary><b>لماذا لا يمسح رمز QR من شاشة أخرى؟</b></summary>

الرمز يُولَّد بدقة عالية وتصحيح أخطاء قوي، لكنه يحتاج حجمًا كافيًا على الشاشة. افتح الحوار وزد سطوع الشاشة، أو
اضغط «حفظ كصورة» ثم اعرض الصورة على شاشة أكبر.
</details>

<details>
<summary><b>العنوان لا يستقبل الرسائل، ما الحل؟</b></summary>

تأكّد من الاتصال بالإنترنت، ثم اسحب لأسفل للتحديث. بعض المواقع ترفض نطاقات البريد المؤقّت من جهتها — جرّب
تغيير النطاق من قائمة النطاقات في التطبيق.
</details>

<details>
<summary><b>هل يمكن استرجاع رسالة بعد حذف العنوان؟</b></summary>

لا. حذف العنوان يحذفه من mail.tm مع كل رسائله نهائيًا، ولا يمكن التراجع.
</details>

<details>
<summary><b>هل يعمل على أندرويد 8؟</b></summary>

نعم، الحد الأدنى Android 8.0 (API 26)، ويعمل حتى Android 16.
</details>

<details>
<summary><b>كيف أبني التطبيق بنفسي؟</b></summary>

اتبع قسم [البناء من المصدر](#٨-البناء-من-المصدر--build-instructions): استنسخ المستودع ثم `./gradlew :app:assembleRelease`.
</details>

<details>
<summary><b>أين تفاصيل كل إصدار؟</b></summary>

في صفحة الإصدار نفسها على GitHub — كل إصدار له صفحته وملاحظاته وملف APK الخاص به.
</details>

</div>

---

## ١٠. الدعم والتواصل · Support & Contact

<div align="center">

| القناة | الرابط | الاستخدام |
| :--- | :--- | :--- |
| 📢 قناة التحديثات | [t.me/SourceForging](https://t.me/SourceForging) | إعلانات الإصدارات أولًا بأول |
| 💬 مجموعة الدعم | [t.me/+ZXt8aHvs5ok2ZjM0](https://t.me/+ZXt8aHvs5ok2ZjM0) | أسئلة الاستخدام السريعة |
| 🐞 البلاغات | [Issues](../../issues/new/choose) | خطأ، انهيار، توافق، ميزة، تصميم |
| ✉️ البريد | mwings740@gmail.com | أمور خاصة أو أمنية |
| 🔐 سياسة الأمان | [SECURITY.md](SECURITY.md) | كيف تُبلَّغ الثغرات وما هو نطاقها |

</div>

<div dir="rtl">

### المساهمة

الدليل الكامل في [CONTRIBUTING.md](CONTRIBUTING.md) — قواعد الكود، الرموز المعتمدة، ولغات النصوص. باختصار:

1. افتح بلاغًا أو اقتراحًا من [نماذج البلاغات](../../issues/new/choose) قبل العمل على تغيير كبير.
2. أنشئ فرعًا من `main`، واكتب تغييرًا مركّزًا واحدًا.
3. شغّل قبل الدفع: `./gradlew :app:testDebugUnitTest :app:lintDebug :app:ktlintCheck` — يجب أن تبقى النتائج نظيفة.
4. أرسل Pull Request واشرح المشكلة التي يحلّها؛ القالب يذكّر بالخطوات.

### الترخيص

التطبيق منشور تحت **TempMail Pro Free License 1.0** — راجع [LICENSE](LICENSE) للنص الكامل.
الاستخدام الشخصي والتعليمي مجاني، مع الإبقاء على الإسناد واسم الحزمة.

</div>


---

## ١١. منصة النشر · Delivery platform

<div dir="rtl">

قسم **عمليات النشر** صار منصة نشر كاملة داخل المشروع نفسه: يبني الموقع الإلكتروني،
يتحقق من حزمة Android الموقّعة وينشرها، ويشغّل الخدمات الخلفية على Docker — من لوحة
واحدة، مع سجل حقيقي لكل عملية وروابط مباشرة.

| الهدف | الرابط العام | ما يحدث فعليًا |
| :--- | :--- | :--- |
| الموقع | [`/site/`](https://work-1-vgwgdramfhdvipuh.prod-runtime.all-hands.dev/site/) | تجميع `platform/web/` في نسخة مؤرَّخة، التحقق من الملفات، وحساب بصمة SHA-256 |
| الموقع عبر المستودع | [write2mustaf-cpu.github.io/tempmail-pro](https://write2mustaf-cpu.github.io/tempmail-pro/) | نشر تلقائي لمجلد `platform/web/` عبر GitHub Pages، ويقرأ عنوان الـAPI من متغيّر المستودع `TEMPMAIL_API_BASE` |
| تطبيق Android | [`/downloads/android/TempMailPro-1.10.2.apk`](https://work-1-vgwgdramfhdvipuh.prod-runtime.all-hands.dev/downloads/android/TempMailPro-1.10.2.apk) | بناء APK موقّع من شفرة Kotlin داخل حاوية JDK، ثم التحقق من التوقيع والبصمة وبنية الـ APK قبل النشر |
| الخدمات الخلفية | [work-2](https://work-2-vhmserxphhsemrey.prod-runtime.all-hands.dev) | `docker pull` ثم `docker run` مع متغيّرات البيئة والمنفذ 12001، ثم فحص `/healthz` |
| لوحة النشر | [`/deploy/`](https://work-1-vgwgdramfhdvipuh.prod-runtime.all-hands.dev/deploy/) | حالة كل هدف، السجلات، إعادة البناء، وإدارة الإصدارات |
| واجهة API | [`/api/v1/mail`](https://work-1-vgwgdramfhdvipuh.prod-runtime.all-hands.dev/api/v1/mail/domains) | واجهة بريد موحّدة بين الموقع والتطبيق بنفس عقد mail.tm |

**واجهات النطاقات والموثوقية (إضافية ومتوافقة مع العملاء الحاليين):**

| المسار | الطريقة | الناتج |
| :--- | :--- | :--- |
| `/api/v1/mail/domains` | `GET` | قائمة النطاقات مرتّبة حسب الصحة والمصدر والموثوقية، مع `score` و`quarantined` وإحصاءات النجاح والفشل |
| `/api/v1/mail/domains/health` | `GET` | فحص DNS MX لكل نطاق مع ملخص `healthy/degraded/unknown/unreachable/quarantined` |
| `/api/v1/mail/domains/best` | `GET` | النطاق الموصى به الآن، أو `503` إذا لم يبقَ نطاق صالح |
| `/api/v1/mail/domains/{domain}` | `GET` | تفاصيل نطاق واحد: الصحة، المصدر، البصمة، الإحصاءات، سبب العزل |
| `/api/v1/mail/domains/refresh` | `POST` | إجبار تحديث فحص DNS وإعادة ترتيب النطاقات |
| `/api/v1/mail/domains/{domain}/check` | `POST` | إجبار فحص نطاق واحد وإرجاع نتيجته |
| `/api/v1/mail/providers` | `GET` | صحة جميع المزوّدين وقدرات الـAPI، بما فيها 1Time Mail (سيرفران) وtemp-mail.io |
| `/api/v1/mail/status` | `GET` | الحالة الكاملة مع `recommendedDomain` وإحصاءات النطاقات |

**عزل النطاقات تلقائيًا:** كل فشل حقيقي في إنشاء صندوق أو جلب رسائل يُسجَّل ضد النطاق.
بعد ثلاثة إخفاقات متتالية يُعزل النطاق 30 دقيقة ويُستبعد من الترتيب، ثم يعود تلقائيًا.
أي نجاح لاحق يصفّر سلسلة الإخفاقات. هذا يمنع بقاء النطاقات المعطّلة في مقدمة القائمة
دون حذفها من الـAPI أو كسر عقد mail.tm.

**نسخة الويب المحسّنة:** تطبيق ويب قابل للتثبيت (PWA) عبر `manifest.webmanifest` و`sw.js`؛
هيكل الواجهة يعمل دون اتصال بينما لا تُخزَّن استجابات الـAPI أو الرسائل أبدًا. يظهر شريط
حالة عند انقطاع الشبكة، ويُبلَّغ المستخدم عند توفّر تحديث. الصور البعيدة في الرسائل محجوبة
افتراضيًا لحماية الخصوصية، ولا يُرسَل رمز الجلسة إلى نطاقات المرفقات الخارجية. تتضمّن
الصفحة بيانات Open Graph وJSON-LD، ويولّد نشر Pages ملفّي `robots.txt` و`sitemap.xml`.
تفرض الصفحة سياسة CSP مقيّدة بأصل الـAPI، وتعرض نتائج البحث مع زر لمسحها، وتتحقق من
اسم العنوان داخل النموذج مع `aria-invalid`، وترفض النسخ الاحتياطية الأكبر من 2 ميغابايت.

</div>

<div dir="ltr">

```bash
pip install -r platform/requirements.txt
platform/run.sh                                   # dashboard, site and API on :12000
curl -X POST localhost:12000/api/v1/deployments/web      -d '{"version":"1.9.3"}' -H 'Content-Type: application/json'
curl -X POST localhost:12000/api/v1/deployments/android  -d '{"version":"1.9.3"}' -H 'Content-Type: application/json'
curl -X POST localhost:12000/api/v1/deployments/backend  -d '{"version":"1.9.3"}' -H 'Content-Type: application/json'
```

Full contract and configuration: [`platform/README.md`](platform/README.md) · interactive schema at `/docs`.

The same `platform/web` folder is published to GitHub Pages by `.github/workflows/pages.yml`; set the repository variable `TEMPMAIL_API_BASE` to the public `/api/v1` URL the site should call. The workflow also writes `sitemap.xml` and `robots.txt`, and the web build is an installable PWA whose service worker caches only the app shell — never API responses or mail. A deploy-time CSP pins `connect-src`/`img-src` to the configured API origin, search reports result counts with a clear action, and the custom-address form validates inline.

</div>

<div dir="rtl">

**بناء APK من المصدر:** عند نشر إصدار Android جديد تبني المنصة الحزمة فعليًا من شفرة Kotlin:
تشغّل حاوية `eclipse-temurin:21-jdk` مؤقتة، تربط المستودع وAndroid SDK وذاكرة Gradle، ثم تنفّذ
`./gradlew :app:assembleRelease` مع `versionCode` و`versionName` وبصمة الشهادة وعنوان API
المشترك. بعد البناء يتحقق `apksigner` من التوقيع، ثم تُنشر الحزمة ويُسجَّل SHA-256 والحجم.

- يتطلب البناء مفتاح `keystore/release.jks` (غير مُضمَّن في المستودع) وملف
  `updates/<version>.json` يحمل `versionCode`.
- في Compose تُضبط المسارات عبر `BUILD_REPO_DIR` و`HOST_REPO_ROOT` و`HOST_ANDROID_SDK`
  و`HOST_ANDROID_GRADLE_HOME`؛ راجع `docker-compose.yml`.
- لتعطيل البناء من المصدر والاكتفاء بحزمة `dist/` الموجودة اضبط `ANDROID_BUILD_ENABLED=0`.
- الحزم القديمة التي لها ملف في `dist/` تُنشر كما هي دون إعادة بناء.

</div>

<div align="center">

<sub>صُنع بعناية لمستخدمي أندرويد العرب · Built with care for Android users</sub>

<img src="assets/logo.png" width="56" alt="شعار التطبيق">

</div>

---

## حقوق الملكية / Copyright

© 2026 **مصطفى أبو محمد** — جميع الحقوق محفوظة. / All rights reserved.

المطور والمالك الأصلي: **مصطفى أبو محمد**. يُمنع انتحال هوية المطور الأصلي أو إزالة إشعارات
حقوق الملكية أو الادعاء بأن هذا المشروع من تطوير شخص آخر.
الاستخدام يخضع لشروط ملف الترخيص في هذا المستودع. التفاصيل الكاملة في
[COPYRIGHT.md](COPYRIGHT.md).
