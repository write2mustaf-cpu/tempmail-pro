# المساهمة · Contributing

<div dir="rtl">

شكرًا لاهتمامك بالمساهمة في **بريد مؤقت برو**. هذا المستودع صغير ومقصود: تغيير واحد مركّز يُراجَع أسرع من عشرة تغييرات مختلطة.

## قبل أن تبدأ

1. ابحث في البلاغات المفتوحة والمغلقة عن نفس الموضوع.
2. إن كان تغييرك كبيرًا (ميزة جديدة، إعادة تصميم شاشة، تغيير في البنية) فافتح بلاغًا أولًا باستخدام نموذج طلب ميزة أو نموذج اقتراح تصميم، وانتظر موافقة قبل كتابة الكود.
3. الأخطاء الصغيرة (سطر خاطئ، نص غير واضح، رابط معطّل) لا تحتاج بلاغًا مسبقًا — أرسل الـ Pull Request مباشرة.

## خطوات العمل

```bash
git clone https://github.com/write2mustaf-cpu/tempmail-pro.git
cd tempmail-pro
git checkout -b fix/short-description
```

اكتب تغييرك، ثم شغّل الفحوصات الأربعة قبل الدفع:

```bash
./gradlew :app:testDebugUnitTest   # 422 اختبارًا
./gradlew :app:lintDebug           # يجب أن ينتهي بلا أخطاء ولا تحذيرات
./gradlew :app:ktlintCheck         # نمط كود Kotlin
./gradlew :app:assembleDebug       # تأكيد أن البناء يعمل
```

## قواعد الكود

| القاعدة | التفصيل |
| :--- | :--- |
| اللغة | Kotlin فقط، بلا مكتبات جديدة إلا لضرورة مبرَّرة في وصف الـ PR |
| التصميم | Material 3، واستخدم رموز `dimens.xml` (`space_card`, `space_button`, `touch_target`) بدل أرقام مكتوبة مباشرة |
| الأزرار | كل زر يرث من `Widget.TempMailPro.Button` أو `.Icon`، وأي زر أيقوني لا يقل عن 48dp |
| النصوص | كل نص واجهة يُضاف إلى `values/strings.xml` **و** `values-ar` **و** `values-ru` |
| الخصوصية | لا إعلانات، لا تحليلات، لا مكتبة تتبّع، ولا أذونات جديدة بلا نقاش مسبق |
| الاختبارات | أي إصلاح سلوكي يُرفَق باختبار يفشل قبل الإصلاح وينجح بعده |

## الترخيص

المساهمات تُقدَّم بموجب `COPYRIGHT.md` و`LICENSE`. بإرسال Pull Request أنت تؤكد ملكيتك للمساهمة وتمنح مالك المشروع حق استخدامها وتعديلها وتوزيعها وإعادة ترخيصها.

## وصف الـ Pull Request

- عنوان واضح يصف المشكلة التي يحلّها، لا الملفات التي لمسها.
- اشرح **لماذا** التغيير ضروري، وأرفق لقطة شاشة قبل/بعد لأي تغيير بصري.
- اذكر رقم البلاغ إن وُجد (`Closes #12`).
- لا تُخلط إعادة تنسيق الملفات مع تغيير السلوك في نفس الـ PR.

## المراجعة

يُراجَع كل PR آليًا عبر أربعة مسارات (Build · Tests · Android Lint · Code Quality). الـ PR الذي لا تكون مساراته الأربعة خضراء لا يُدمج.
قد أطلب تعديلات، أو أرفض اقتراحًا لا يناسب نطاق المشروع — وهذا لا يقلّل من قيمة مساهمتك.

</div>

---

<div dir="ltr">

Thanks for contributing to **TempMail Pro**. The repository is deliberately small: one focused change is reviewed faster than ten mixed ones.

- **Before you start**: search the open and closed issues. For anything larger than a bug fix, open a feature or design issue and wait for agreement before writing code.
- **Branch** from `main`, and run the four checks before pushing: `testDebugUnitTest`, `lintDebug` (must stay at zero issues), `ktlintCheck`, `assembleDebug`.
- **Code rules**: Kotlin only; Material 3 with the existing dimension tokens (`space_card`, `space_button`, `touch_target`); every button inherits from `Widget.TempMailPro.Button` or `.Icon`; icon buttons stay at least 48dp; every user-visible string lands in `values/`, `values-ar/` and `values-ru/`; no ads, analytics, tracking SDKs or new permissions.
- **Tests**: a behaviour fix ships with a test that fails before the fix.
- **Pull requests**: title the problem, not the files; explain why; attach before/after screenshots for UI changes; reference the issue; never mix reformatting with behaviour changes.

All pull requests run Build, Tests, Android Lint and Code Quality. All four must be green before merge.

</div>
