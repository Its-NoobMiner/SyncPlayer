# Changelog

## SyncPlayer 1.11.2 · Android

### فارسی

**نصب از نسخه‌های قبلی** — کلید امضای اندروید عوض شده است. ابتدا APK را دانلود کنید. اگر نسخهٔ ۱.۱۱.۱ یا قدیمی‌تر دارید، تنظیمات موردنیاز را یادداشت کنید و برنامهٔ قبلی را حذف کنید. با حذف برنامه، داده‌های محلی آن پاک می‌شوند. سپس APK جدید را نصب کنید.

- هنگام بررسی لینک مستقیم، اگر دریافت بخشی از فیلم موقتاً قطع شود، پلیر دوباره همان بخش را درخواست می‌کند. لازم نیست لینک را دوباره وارد کنید. لینک باید معتبر باشد و سرور امکان دریافت بخشی از فایل را بدهد.
- زیرنویس‌های خارجی فارسی با کدگذاری Windows-1256 و فایل‌های UTF-8 و UTF-16 به‌صورت خودکار خوانده می‌شوند. فایل اصلی تغییر نمی‌کند.
- با وارد کردن زیرنویس خارجی، پلیر آن را حتی در صورت وجود زیرنویس داخلی پیش‌فرض انتخاب می‌کند. همچنان می‌توانید ترک را عوض کنید یا زیرنویس را ببندید.

### English

**Upgrading from 1.11.1 or earlier** — The Android signing key has changed. Download the APK first. Save any settings you need, then uninstall the old app and install this APK. Uninstalling clears local app data.

- Direct links now retry interrupted byte ranges during verification. The link must still be valid and the host must support range requests.
- External subtitles now support Persian Windows-1256, UTF-8 and UTF-16. The original file stays untouched.
- Imported subtitles take priority over an embedded default track. You can still select another track or turn subtitles off.

## 1.11.1-web.3

- Fixed the color of the GitHub icon beside the language button so the mark visibly renders.

### فارسی

- نمایش آیکون گیت‌هاب کنار دکمهٔ زبان اصلاح شد.

## 1.11.1-web.2

- Moved the GitHub link beside the language button and removed connection settings from the web interface.

### فارسی

- لینک گیت‌هاب کنار دکمهٔ زبان قرار گرفت و تنظیمات اتصال از رابط وب حذف شد.

## 1.11.1-web.1

- The live lobby now introduces SyncPlayer with an in-product screenshot and direct links to native downloads and GitHub releases.
- The live download menu offers Android 1.11.1. The footer displays the actual web build version.

### فارسی

- صفحهٔ اصلی وب‌پلیر با تصویر واقعی محصول و دسترسی مستقیم به دانلود و نسخه‌های گیت‌هاب به‌روز شد.
- منوی دانلود نسخهٔ ۱.۱۱.۱ اندروید را ارائه می‌کند و پایین صفحه نسخهٔ واقعی وب نمایش داده می‌شود.

## 1.11.1 · Android maintenance

- Fullscreen brightness can reach the phone's lowest supported brightness without changing system preferences.
- Playback pauses when the app goes into the background. Press Play after returning to resume. In a shared room, other viewers keep playing.
- Added an isolated Next.js and TypeScript preview for the site and release studio, with per-platform drafts, bilingual alert previews, publish and withdrawal, and activity history.

### فارسی

- تنظیم نور در حالت تمام‌صفحه تا پایین‌ترین حد گوشی می‌رسد و به تنظیمات عمومی دستگاه دست نمی‌زند.
- با رفتن به برنامه‌ای دیگر پخش مکث می‌کند. پس از بازگشت با Play ادامه بدهید. در اتاق مشترک، پخش بقیه ادامه دارد.
- پیش‌نمایش جداگانهٔ سایت و پنل مدیریت با Next.js و TypeScript اضافه شد. پنل پیش‌نویس هر پلتفرم، پیش‌نمایش اعلان فارسی و انگلیسی، انتشار آزمایشی و تاریخچه را دارد.


## 1.11.0

- Added manual update checks in Settings and startup notifications on Windows, Android and web.
- Windows and Android verify downloads with SHA-256 before installation. Optional updates can be snoozed, and administrators can set a minimum supported version.
- Introduced a single-administrator release dashboard for Windows, Android and web, with per-platform drafts, bilingual notes and official GitHub or website downloads.

### فارسی

- بررسی دستی به‌روزرسانی از تنظیمات و اعلان هنگام شروع برنامه در ویندوز، اندروید و وب اضافه شد.
- ویندوز و اندروید فایل دانلودشده را با SHA-256 بررسی می‌کنند. برای آپدیت اختیاری یادآوری و برای آپدیت اجباری حداقل نسخهٔ قابل‌پشتیبانی در دسترس است.
- پنل مدیر برای هر پلتفرم پیش‌نویس، یادداشت فارسی و انگلیسی و لینک دانلود GitHub یا سایت رسمی دارد.


## 1.10.9

- Updated desktop connection, room list and player/settings transitions.
- Expanded Windows subtitle color presets and custom color controls.
- Updated Android audio/subtitle menus and web server settings/player transitions.
- Initial public source publication: development documentation, contribution guidance, security policy and automated Python test workflow.

The public source snapshot excludes private deployment settings and generated application builds. Binary releases are distributed separately.
