# Application entry points are kept by the Android Gradle plugin through the manifest.
# Everything else is obfuscated and shrunk; these are the reflective boundaries R8 cannot see.
-keepattributes SourceFile,LineNumberTable,Signature,Exceptions,InnerClasses,EnclosingMethod,*Annotation*

# WorkManager persists class names in its database and instantiates workers by reflection.
-keep class * extends androidx.work.ListenableWorker { <init>(...); }

# ViewModelProvider resolves the no-argument constructor reflectively.
-keep class * extends androidx.lifecycle.ViewModel { <init>(...); }

# AndroidX and ML Kit contain JNI/native callback names and service metadata.
-keep class com.google.mlkit.** { *; }
-keep class com.google.android.gms.internal.mlkit_** { *; }
-keep class com.google.android.play.core.integrity.** { *; }
-keep class com.google.zxing.** { *; }
-dontwarn com.google.mlkit.**
-dontwarn com.google.android.gms.**

# Keep the app widget provider reachable from the launcher process.
-keep class com.bhnsoftech.tempmailpro.MailWidgetProvider { *; }

# Do not keep user data classes: their field names are never read by reflection.
