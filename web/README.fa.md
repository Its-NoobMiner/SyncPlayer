# Sync Player Web — اول موبایل، با ظاهر اپ

نسخه: `1.10.0-web.2` — ۲۰۲۶-۱۱-۱۱

این کلاینت مرورگر از روی سورس و اسکرین‌شات‌های اپ موبایل ساخته شده: پس‌زمینهٔ تیره، رنگ بنفش، فونت و آیکون‌های بومی، پلیر با کنترل‌های زیر تصویر، منوی روی تصویر، تنظیمات به شکل bottom sheet، پنل اعضا و گفتگو و اعلان‌های شیشه‌ای مستقل. طراحی از عرض ۳۲۰ شروع می‌شود و در دسکتاپ پنل اعضا کنار پلیر قرار می‌گیرد.

## اجرا و ساخت

داخل پوشهٔ `web`، Node.js 22 یا بالاتر:

```powershell
npm ci
npm run dev
# http://127.0.0.1:4173
npm run build
```

`dist` شامل تمام فایل‌های آمادهٔ میزبانی است. خود برنامه به npm، Node، CDN یا build server روی Ubuntu نیاز ندارد؛ Nginx فایل‌های ایستا را سرو می‌کند و مسیر `/ws` را به هماهنگ‌کنندهٔ موجود وصل می‌کند. Node فقط برای توسعه و ساخت است. فونت‌ها، کاتالوگ مشترک، آیکون‌ها و LiveKit SDK همگی داخل بسته هستند.

در توسعه، آدرس سرور در «تنظیمات اتصال» برابر `ws://127.0.0.1:8765` است. در دامنهٔ عمومی، پیش‌فرض `wss://HOST/ws` است. می‌توان آدرس را تغییر داد. برای اجرای هماهنگ‌کنندهٔ محلی، از ریشهٔ سورس کامل پروژه:

```powershell
.\.venv\Scripts\python.exe -m syncplayer.server --host 127.0.0.1 --port 8765
```

اگر محیط پایتون موجود نیست، طبق README اصلی پروژه با Python 3.11 یک venv بسازید و dependencyهای پروژه را نصب کنید. سورس کامل `SyncPlayer-Source.zip` آن را دارد.

## قابلیت‌ها و مسیر داده

- ساخت اتاق ۲ تا ۸ نفره، ورود با کد، اتاق عمومی، درخواست ورود و پذیرش/رد میزبان؛ هویت و resume ticket به تفکیک سرور و اتاق در localStorage نگه داشته می‌شود.
- مجوز پخش و میکروفن را state معتبر سرور تعیین می‌کند. حرکت لمسی و میانبر هم مجوز را دور نمی‌زنند.
- چت، تاریخچه و پاسخ به پیام، صدای هر عضو، خاموش‌کردن صدای اعضا و انتخاب دستگاه در مرورگرهای پشتیبان.
- فایل محلی با Blob داخل مرورگر باز می‌شود؛ فایل، مسیر محلی و بایت‌های فیلم به هماهنگ‌کننده آپلود نمی‌شوند.
- لینک مستقیم با Range/206 و CORS از میزبان اصلی خوانده می‌شود. fingerprint نمونه‌ای `SPContent/1` دقیقاً با پایتون یکسان است. تطبیق فیلم طبق مدت نمایش‌داده‌شده و state اتاق است؛ اسم و encoding متفاوت، به‌تنهایی مانع نیستند.
- Hybrid نسخهٔ محلی سازگار مهمان را با انتخاب لینک میزبان جایگزین نمی‌کند. مهمان می‌تواند لینک شخصی خودش را انتخاب کند.
- پخش، مکث و seek مشترک با ساعت monotonic همگام‌شده و timeline سرور؛ اسلایدر پیوسته از ضداسپم فرمان گسسته معاف است.
- دوبار لمس چپ/راست، ده ثانیه عقب/جلو؛ وسط پخش/مکث. در نمای بزرگ، کشیدن عمودی چپ روشنایی بصری فیلم و راست صدای همان فیلم را تغییر می‌دهد. pinch تا ۳ برابر، Fit/Fill و زیرنویس مستقل از زوم.
- میکروفن فقط با لمس صریح کاربر و مجوز سرور و مرورگر فعال می‌شود. وویس از LiveKit/TURN خودمان و `voice_config` هماهنگ‌کننده استفاده می‌کند؛ endpoint عمومی یا STUN شخص ثالث اضافه نشده است.
- ضداسپم فقط در متد درخواست سرور: ۵۰۰ میلی‌ثانیه و بیش از ۵ تلاش در ۵ ثانیه، توقف همان درخواست برای یک دقیقه. منو، زبان، ولوم، زیرنویس، dismiss و ورودی پیوسته آزادند.

## آیفون و محدودیت‌های واقعی

- `playsinline`، ورودی‌های حداقل 16px، محدودهٔ امن بریدگی و home indicator، ارتفاع پویا، کیبورد چت، پنل پایین صفحه و نقاط لمس حداقل 44px در طراحی لحاظ شده‌اند.
- Safari ممکن است شروع پخش/صدای اعضا را تا لمس کاربر مسدود کند. دکمهٔ مستقل فعال‌کردن پخش/صدای اعضا، بدون بازکردن میکروفن، موجود است. مبنا: [WebKit video policies](https://webkit.org/blog/6784/new-video-policies-for-ios/).
- صدای فیلم با GainNode محلی Web Audio پس از تعامل کاربر تنظیم می‌شود؛ به تغییر صدای کل گوشی متکی نیست. mute واقعی `muted` است. برای صدای هر عضو، `volume` مرورگر در iOS ممکن است محدود باشد؛ mute/deafen همچنان واقعی است.
- Fullscreen استاندارد در صورت وجود استفاده می‌شود؛ اگر مرورگر درخواست را پشتیبانی نکند، نمای بزرگِ داخل صفحه با کنترل‌های اختصاصی باز می‌شود. این حالت، نوارهای خود Safari را به‌زور پنهان نمی‌کند. قفل جهت در همهٔ نسخه‌های iOS در اختیار صفحه نیست؛ دکمهٔ چرخش در صورت نبود API پنهان و در صورت رد درخواست پیام روشن نمایش داده می‌شود. این تفاوت با اپ بومی است.
- روشنایی فقط فیلتر تصویر فیلم است، نه روشنایی سیستم یا کل پنجره. خروج از نمای بزرگ/پس‌زمینه آن را بازیابی می‌کند.
- کدک‌های مرورگر جای mpv/Media3 را نمی‌گیرند: MP4/H.264 انتخاب مطمئن‌تری برای تست است؛ پشتیبانی MKV/HEVC/DTS تضمین نشده است. ترک صوتی فقط با وجود API واقعی `audioTracks` قابل انتخاب است؛ دکمه در مرورگر فاقد پشتیبانی غیرفعال می‌شود.
- زیرنویس SRT و VTT متنی پشتیبانی می‌شود؛ ASS/SSA با استایل اصلی و زیرنویس تصویری پشتیبانی نشده است. یوتیوب آنلاین طبق تصمیم قبلی معوق است.
- بعد از reload، فایل محلی باید دوباره انتخاب شود. ticket در localStorage همان origin است؛ معادل Keystore/DPAPI نیست. میزبانی عمومی برای وویس به HTTPS نیاز دارد.
- manifest و آیکون برای Add to Home Screen وجود دارد؛ cache آفلاین یا ادعای پخش آفلاین اتاق وجود ندارد.

## تست

از پوشهٔ `web`، با سورس کامل پایتون در پوشهٔ والد و venv آماده:

```powershell
npm ci
npx playwright install webkit
npm test
npm run test:voice
npm run test:webkit
node tests/production.mjs
```

تست Chrome از Chrome نصب‌شده و FFmpeg در `C:\FFmpeg\bin\ffmpeg.exe` استفاده می‌کند. تست‌ها هماهنگ‌کنندهٔ موقت با state جدا می‌سازند، فایل نمونه تولید می‌کنند و به سرور عمومی وصل نمی‌شوند. تست native از `open_connection` و `join_room` واقعی ویندوز استفاده می‌کند، نه اجرای پنجرهٔ mpv یا APK. نتیجهٔ فعلی و مرزهای تأیید در `qa/results.json` و `qa/webkit-results.json` ثبت می‌شود. تصاویر QA محلی‌اند و برای سبک نگه‌داشتن بستهٔ سورس داخل ZIP نیستند.

**هیچ تست موتور مرورگر روی ویندوز، معادل Safari فیزیکی روی آیفون نیست.** گوش‌دادن واقعی به وویس وب/اندروید/ویندوز، TURN روی دو اینترنت مستقل، قفل چرخش iOS و رفتار صفحهٔ خاموش نیازمند تست واقعی‌اند. این موارد را بدون اجرا تأییدشده اعلام نکنید. در این نوبت میکروفن باز نشده و استقرار زنده انجام نشده است.

## نگهداری و خروجی

- `src/app.js`: state و تعامل، بدون تغییر پروتکل؛ `coordinator.js`: wire v1 و gate؛ `media.js`: fingerprint و caption؛ `movie-audio.js`: GainNode فیلم؛ `voice.js`: LiveKit؛ `app.css`: چیدمان از موبایل به دسکتاپ.
- `scripts/prepare_assets.py` فقط برای تازه‌کردن فونت/آیکون/کاتالوگ از سورس اپ است. نسخهٔ مستقل وب فایل‌های آماده را دارد و برای ساخت عادی لازم نیست آن را اجرا کنید.
- `npm run build` خروجی تمیز و revision محتوایی برای HTML/CSS/importهای JS می‌سازد تا cache قبلی بعد از آپدیت نماند.
- `npm run package` بستهٔ واحد اوبونتو را می‌سازد. هیچ کلید امضا، token واقعی، config خصوصی voice یا دادهٔ مرورگر وارد بسته نمی‌شود.

## بستهٔ سرور

فایل SyncPlayer-Ubuntu-Server.zip شامل هماهنگ‌کننده، سایت آماده و فایل‌های وویس است. روی نصب موجود، deploy/UPDATE-COMMAND.txt داخل همان بسته را اجرا کن. تبدیل ویدیو در خود مرورگر انجام می‌شود و فایل فیلم به سرور فرستاده نمی‌شود. ورودی تبدیل حداکثر ۲۵۶ مگابایت است و لینک مستقیم باید Range و CORS داشته باشد.


## Browser media compatibility

H.264/AAC MKV inputs that fail native playback are repackaged on the viewer’s device using Mediabunny 1.66.0 (MPL-2.0). The original media identity remains unchanged for room synchronization. Output is written incrementally to temporary origin-private device storage, avoiding the old 256 MiB in-memory conversion limit; playback starts after preparation completes. Progress and cancellation are available. Temporary output is removed on cancellation or changing/leaving the source. Embedded MKV subtitles are not extracted; external SRT/VTT remains available. Other codecs retain the existing small-file FFmpeg fallback.

No media download, proxy, or conversion endpoint is added to the Sync Player server. Direct network sources still require valid HTTPS and CORS exposing Content-Range. When the source does not meet browser requirements, the error offers opening the original download URL and selecting a file downloaded on the viewer’s device. This does not bypass the source’s TLS or CORS restrictions.

The unmodified browser dependency, license, corresponding source, and provenance are bundled in vendor/mediabunny*. Run npm run test:media-access and npm run test:remux with the dev server running; remux fixtures use C:/FFmpeg/bin/ffmpeg.exe and Playwright Edge. The size regression uses a short real MKV with padding, not a full feature film.
