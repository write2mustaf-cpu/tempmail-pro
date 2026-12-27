# TempMail Pro — iOS

تطبيق iPhone/iPad بواجهة SwiftUI وWebKit. يعرض نفس موقع TempMail Pro المتجاوب،
ويستخدم نفس واجهة API والخدمات الخلفية، مع تخزين WebKit دائم للجلسات المحلية.

## المتطلبات

- macOS مع Xcode 15 أو أحدث.
- <a href="https://github.com/yonaskolb/XcodeGen"><img src="https://img.shields.io/badge/XcodeGen-181717?style=flat-square&logo=swift&logoColor=white" alt="XcodeGen"></a> — `brew install xcodegen`.
- حساب Apple Developer للتوقيع والتثبيت على جهاز حقيقي.

## التوليد والتشغيل

```bash
cd ios
xcodegen generate
open TempMailPro.xcodeproj
```

اختر جهاز المحاكي ثم Run. لتغيير عنوان الموقع عدّل `TMPL_SITE_URL` في
`TempMailPro/Info.plist`، أو غيّره من Build Settings قبل البناء.

## البناء من سطر الأوامر

محاكي:

```bash
xcodebuild -project ios/TempMailPro.xcodeproj \
  -scheme TempMailPro -sdk iphonesimulator \
  -configuration Release CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build
```

جهاز حقيقي: افتح المشروع في Xcode واختر Team وBundle Identifier، ثم
Product → Archive. لا يمكن إنشاء IPA موقّع من Linux أو بدون شهادة Apple.

## GitHub Actions

`.github/workflows/ios.yml` يبني نسخة المحاكي ونسخة جهاز غير موقّعة على
macOS عند تعديل `ios/**`. التثبيت على iPhone يحتاج توقيعاً بـApple Developer
أو أداة Sideload مثل AltStore.

## الميزات

- واجهة الموقع الكاملة: صندوق مؤقت، رسائل، OTP، مرفقات، تعدد الحسابات.
- سحب للتحديث، إعادة تحميل عند استعادة التطبيق، ومعالجة فقدان الشبكة.
- فتح الروابط الخارجية في Safari، ودعم mailto/tel.
- دعم iPhone وiPad والوضعين الأفقي والعمودي.
- PWA الموقع يعمل أيضاً على iPhone عبر Safari → مشاركة → إضافة إلى الشاشة الرئيسية.
