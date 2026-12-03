# دانلودر تلگرام

ربات مستقل تلگرام برای دانلود رسانه و دریافت متن آهنگ؛ برای اجرا به مخزن، دیتابیس، توکن یا سرویس‌های دیگری نیاز ندارد.

## قابلیت‌ها

- ارسال مستقیم لینک در پی‌وی یا `/dl <link>`: یوتیوب، اینستاگرام، تیک‌تاک، X، پینترست، ساندکلاد، اسپاتیفای، ردیت، آپارات، فیسبوک و فایل‌های مستقیم صوتی/ویدیویی.
- ویدیو، MP3، پست چندرسانه‌ای و دانلود تکی یا پلی‌لیست/آلبوم (در پلتفرم‌های پشتیبانی‌شده). گزینه‌های هر لینک به اطلاعاتی که سرویس ارائه می‌کند بستگی دارند.
- `/music <query>` برای جست‌وجو در Spotify و SoundCloud. لینک Spotify برای فراداده استفاده می‌شود؛ نسخهٔ قابل‌دریافت آهنگ با جست‌وجو در سرویس‌های دیگر پیدا می‌شود و ممکن است یافت نشود.
- زیر ویدیو و فایل صوتی دانلودشده، دکمه‌های «🎵 آهنگ» و «📝 متن آهنگ» هستند. برای ویدیو، ربات آهنگ را با Shazam شناسایی می‌کند و در صورت دسترسی فایل آهنگ یا متن آن را می‌فرستد. در گروه فقط فرستندهٔ لینک می‌تواند دکمه‌ها را بزند. دکمه‌های ویدیوهای آلبوم در پیام جداگانه زیر آلبوم می‌آیند.
- `/lyrics Artist | Song` برای جست‌وجوی مستقل متن آهنگ. متنِ پیدا شده در برچسب MP3 هم ذخیره می‌شود. منابع: LRCLIB و lyrics.ovh.
- `/shazam` در پاسخ به پیام صوتی یا ویدیو برای شناسایی آهنگ، با گزینه‌های متن و دانلود در صورت دسترسی.
- `/cookies` برای مدیریت کوکی اینستاگرام، فقط در پی‌وی و برای `ADMIN_IDS`؛ مدیریت کوکی را به کاربران عادی ندهید.

## اجرای مستقیم

۱. از [BotFather](https://t.me/BotFather) توکن جدا بگیرید. هر توکن فقط در یک پردازش polling اجرا شود.
۲. Python 3.12، FFmpeg (`ffmpeg` و `ffprobe` در PATH) و Deno (یا Node.js 24+) نصب کنید. زمان اجرا، سرویس‌های رسانه و Telegram باید از میزبان قابل دسترسی باشند.
۳. از ریشهٔ مخزن اجرا کنید:

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
# BOT_TOKEN و در صورت نیاز ADMIN_IDS را در .env وارد کنید.
python -m app.doctor
python -m app
```

تست آفلاین: `python -m pip install -r requirements-dev.txt` سپس `python -m pytest -q`.

## استقرار Linux با systemd

نسخهٔ آماده: [`deploy/mewvia-downloader.service`](deploy/mewvia-downloader.service). نمونه برای Debian/Ubuntu با Python 3.12 و Deno/Node از پیش نصب‌شده. پس از آماده‌سازی پروژه و virtualenv در `/opt/mewvia-downloader` (با مسیر مطلق همان محل)، این دستورها را اجرا کنید:

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin mewvia-downloader
sudo chown root:mewvia-downloader /opt/mewvia-downloader/.env
sudo chmod 640 /opt/mewvia-downloader/.env
sudo install -m 644 deploy/mewvia-downloader.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mewvia-downloader
sudo journalctl -u mewvia-downloader -f
```

کد و virtualenv برای کاربر سرویس باید قابل‌خواندن و اجرا باشند. داده‌ها زیر `/var/lib/mewvia-downloader` ایجاد می‌شوند. برای به‌روزرسانی، سرویس را متوقف کنید، کد/وابستگی‌ها را به‌روز کنید، تست بگیرید و سرویس را بالا بیاورید.

## تنظیمات و نگهداری

| متغیر | کاربرد |
|---|---|
| `BOT_TOKEN` | الزامی؛ توکن ربات جدید |
| `ADMIN_IDS`, `ALLOWED_USER_IDS` | شناسه‌های عددی با کاما؛ برای استفادهٔ خصوصی، allowlist را خالی نگذارید |
| `ALLOW_GROUPS` | پیش‌فرض خاموش؛ برای فعال‌سازی گروه، Privacy Mode تلگرام را متناسب با فرمان‌ها یا تشخیص خودکار لینک تنظیم کنید |
| `DATA_DIR` | SQLite و کوکی‌ها؛ پیش‌فرض `./data` |
| `MAX_CONCURRENT_JOBS`, `JOB_TIMEOUT`, `DAILY_QUOTA` | هم‌زمانی، مهلت کار سنگین (ثانیه)، سهمیهٔ کاربر (صفر = بدون سهمیه) |
| `MEDIA_PROXY` | پراکسی اختیاری برای استخراج‌کننده‌های رسانه؛ پیش‌فرض اتصال مستقیم |
| `REDIS_URL` | اختیاری؛ بدون آن وضعیت موقت دکمه‌ها بعد از ری‌استارت از بین می‌رود |
| `TELEGRAM_API_URL` | اختیاری؛ آدرس سرور Telegram Bot API در حالت `--local`، با دسترسی به فایل‌های مشترک در صورت نیاز |

- سقف Bot API عادی: ارسال ۵۰ MiB، دریافت فایل از تلگرام ۲۰ MiB. برای فایل بزرگ‌تر، Bot API محلی را جداگانه راه‌اندازی کنید. آن سرویس نباید عمومی باشد.
- برای نسخهٔ پشتیبان، ربات را متوقف و `DATA_DIR` را یکجا در محل محرمانه ذخیره کنید. SQLite و فایل کوکی اطلاعات خصوصی دارند؛ `.env` را هم جداگانه و امن نگه دارید. فایل کوکی را در گیت یا لاگ قرار ندهید.
- نتیجهٔ سرویس‌های بیرونی تضمینی نیست: محدودیت جغرافیایی، لاگین، CAPTCHA، تغییر سایت و عدم وجود متن می‌تواند مانع کار شود. فقط رسانه‌ای را دانلود کنید که حق دسترسی و ذخیرهٔ آن را دارید. برای یک نمونهٔ عمومی، دسترسی شبکه به سرویس‌های داخلی را در سطح میزبان محدود کنید.
- استقرار کانتینری: [مخزن Docker](https://github.com/Imluckyluke/mewvia-downloader-docker).

منشأ: [Mewvia](https://github.com/mhm-hossein/mewvia)، نسخهٔ `4f44b911d8b903183505d5a72dce33f5516e6d33`.
