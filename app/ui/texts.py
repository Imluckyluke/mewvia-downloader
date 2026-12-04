"""All user-facing strings, in one place.

Persian is the only locale for now, but the lookup goes through `t()` so adding
a second language later means adding a dict, not touching handlers.
"""

from __future__ import annotations

from app.ui.emoji import EmojiRegistry

DEFAULT_LOCALE = "fa"

_FA: dict[str, str] = {
    # ---- generic ----
    "start.greeting": (
        "سلام {name} جان! 👋\n\n"
        "من <b>دانلودر</b>م — دانلود رسانه توی تلگرام.\n"
        "هر استیکر، گیف، عکس یا ویدیویی بفرست تا برات تبدیلش کنم."
    ),
    "start.pick_action": "یکی از گزینه‌ها رو انتخاب کن:",
    "start.deeplink_convert": (
        "⚡ <b>تبدیل سریع مدیا</b>\n\n"
        "عکس، ویدیو، گیف، استیکر یا ویدیومسیجت رو بفرست تا همون لحظه تبدیلش کنم."
    ),
    "start.deeplink_newpack": (
        "📦 <b>ساخت استیکرپک جدید</b>\n\n"
        "عکس، استیکر یا ویدیویی که می‌خوای اولین استیکر پک جدیدت باشه رو بفرست."
    ),
    "start.deeplink_addpack": (
        "📌 <b>افزودن استیکر به پک {pack_name}</b>\n\n"
        "عکس، استیکر یا ویدیویی که می‌خوای به این پک اضافه بشه رو بفرست."
    ),
    "common.back": "بازگشت",
    "common.refresh": "رفرش",
    "common.cancel": "لغو",
    "common.next": "بعد »",
    "common.prev": "« قبل",
    "common.done": "انجام شد",
    "common.processing": "در حال پردازش…",
    "common.unknown_command": "این دستور رو نمی‌شناسم. /start رو بزن.",
    "common.page": "{current} / {total}",
    "common.yes": "بله",
    "common.no": "خیر",
    "common.soon": "این بخش توی فاز بعدی فعال می‌شه.",
    "common.stale_button": "این دکمه منقضی شده؛ /start رو بزن.",
    # ---- main menu ----
    "menu.title": "منوی اصلی",
    "menu.admin": "پنل ادمین",
    "menu.help": "راهنما",
    "menu.start_over": "شروع مجدد",
    "menu.placeholder": "یک فایل بفرست یا از منو انتخاب کن…",
    "menu.empty": "هنوز قابلیتی فعال نشده — فاز بعدی مبدل مدیا رو اضافه می‌کنه.",
    "menu.convert": "تبدیل مدیا",
    "menu.stickerpack": "استیکرپک‌های من",
    "menu.videotools": "ابزارهای ویدیو",
    "menu.audio": "ابزارهای صدا",
    "menu.music_search": "جستجوی موزیک",
    "menu.games": "بازی و سرگرمی",
    "menu.imagetools": "ابزارهای عکس",
    # ---- stickerpack ----
    "spack.title": "<b>استیکرپک‌های من</b>",
    "spack.empty": "هنوز هیچ استیکرپکی نساختی.",
    "spack.delete": "حذف از ربات",
    "spack.deleted": "استیکرپک با موفقیت حذف شد.",
    "spack.delete_confirm": "مطمئنی می‌خوای استیکرپک <b>{title}</b> رو حذف کنی؟",
    "spack.view": "{title} ({count})",
    # ---- UI showcase (/ui) ----
    "ui.menu_entry": "مدیریت ایموجی‌ها",
    "ui.title": "<b>مدیریت و پیش‌نمایش ایموجی‌های ربات</b>",
    "ui.styles_note": (
        "از این بخش می‌تونی ایموجی پریمیوم یا یونیکد هر اسلات رو عوض کنی.\n"
        "<i>تغییرات همون لحظه توی کل ربات اعمال می‌شن.</i>"
    ),
    "ui.inline_emoji_note": "این خط پیش‌نمایش ایموجی درون متن است.",
    "ui.premium_on": "ایموجی پریمیوم: <b>روشن</b> — {count} از {total} اسلات تنظیم شده.",
    "ui.premium_off": "ایموجی پریمیوم: <b>خاموش</b> — همه‌جا از ایموجی یونیکد استفاده می‌شه.",
    "ui.premium_now_on": "ایموجی پریمیوم روشن شد.",
    "ui.premium_now_off": "ایموجی پریمیوم خاموش شد.",
    "ui.primary": "اصلی",
    "ui.confirm": "تایید",
    "ui.destructive": "حذف",
    "ui.neutral": "بی‌رنگ",
    "ui.edit": "ویرایش",
    "ui.delete": "حذف",
    "ui.toggle_premium": "تغییر وضعیت ایموجی پریمیوم",
    "ui.tapped": "دکمه «{label}» زده شد.",
    "ui.prompt_edit": (
        "ویرایش ایموجی اسلات <code>{slot}</code> ({title})\n\n"
        "مقدار فعلی: {current}\n\n"
        "ایموجی جدیدی که می‌خوای جایش بذاری رو بفرست.\n"
        "می‌تونی یه <b>ایموجی پریمیوم</b> یا یه <b>ایموجی عادی یونیکد</b> بفرستی.\n\n"
        "برای انصراف دکمه زیر رو بزن."
    ),
    "ui.edit_success": "ایموجی اسلات <code>{slot}</code> با موفقیت عوض شد.",
    "ui.edit_cancelled": "ویرایش لغو شد.",
    "ui.edit_invalid": "فقط یه ایموجی (پریمیوم یا یونیکد) بفرست.",
    "ui.delete_success": "ایموجی پریمیوم اسلات <code>{slot}</code> حذف شد و برگشت به یونیکد.",
    # ---- group media assistant ----
    "group.no_reply": (
        "<b>⚠️ راهنمای استفاده در گروه</b>\n\n"
        "برای استفاده از ابزارهای مدیا توی گروه، این دستور رو در <b>پاسخ (ریپلای)</b> "
        "به یه عکس، ویدیو، گیف، استیکر، ویدیومسیج یا ویس بفرست."
    ),
    "group.unsupported_reply": (
        "<b>❌ مدیا پشتیبانی نمی‌شود</b>\n\n"
        "پیامی که بهش ریپلای کردی مدیای قابل پردازش نداره.\n"
        "روی عکس، ویدیو، گیف، استیکر، ویدیومسیج، ویس یا موزیک ریپلای کن."
    ),
    "group.panel_title": (
        "<b>🎬 دانلودر برای {name}</b>\n\nعملیات مورد نظرت رو از دکمه‌های زیر انتخاب کن:"
    ),
    # ---- conversion flow ----
    "convert.choose_target": "فرمت خروجی مورد نظرت رو انتخاب کن:",
    "convert.guide_body": (
        "<b>تبدیل مدیا در دانلودر</b>\n\n"
        "برای تبدیل هر مدیایی، کافیه فایلت رو "
        "(عکس، ویدیو، گیف، استیکر، ویدیومسیج یا ویس و موزیک) "
        "مستقیم برای پیشی بفرستی.\n\n"
        "پیشی همون لحظه فرمت‌های خروجی ممکن رو با دکمه‌های شیشه‌ای برات می‌فرسته:)"
    ),
    "target.webp": "استیکر استاتیک (WEBP)",
    "target.webm_sticker": "استیکر ویدیویی (WEBM)",
    "target.png": "عکس (PNG)",
    "target.gif": "گیف (GIF)",
    "target.mp4": "ویدیو (MP4)",
    # ---- text overlay ----
    "text_overlay.prompt_text": (
        "<b>افزودن متن به مدیا</b>\n\nمتنی که می‌خوای روی فایل بیاد رو بفرست:"
    ),
    "text_overlay.menu_title": (
        "<b>تنظیمات متن و استیکرمانی</b>\n\n"
        "• متن: <code>{text}</code>\n"
        "• فونت: <b>{font_name}</b>\n"
        "• سایز: <b>{size_label}</b>\n"
        "• رنگ متن: <b>{color_label}</b>\n"
        "• موقعیت: <b>{pos_label}</b>\n\n"
        "با دکمه‌های زیر می‌تونی فونت، سایز، رنگ و محل متن رو عوض کنی:"
    ),
    "text_overlay.font_vazir": "وزیرمتن (دیفالت)",
    "text_overlay.font_lalezar": "لاله‌زار",
    "text_overlay.font_samim": "صمیم",
    "text_overlay.font_sahel": "ساحل",
    "text_overlay.size_small": "کوچک",
    "text_overlay.size_medium": "متوسط",
    "text_overlay.size_large": "بزرگ",
    "text_overlay.size_xlarge": "خیلی بزرگ",
    "text_overlay.pos_top": "⬆️ بالا",
    "text_overlay.pos_center": "↔️ وسط",
    "text_overlay.pos_bottom": "⬇️ پایین",
    "text_overlay.render_btn": "ساخت و ارسال",
    # ---- errors (keyed by MewviaError.code) ----
    "error.unknown": "یه خطای پیش‌بینی‌نشده پیش اومد. بعداً دوباره امتحان کن.",
    "error.media_error": "نتونستم این فایل رو پردازش کنم.",
    "error.unsupported_media": "این نوع فایل پشتیبانی نمی‌شه.",
    "error.probe_failed": "نتونستم مشخصات این فایل رو بخونم. احتمالاً فایل سالم نیست.",
    "error.conversion_failed": "تبدیل نشد. یه فایل دیگه امتحان کن.",
    "error.conversion_timeout": "تبدیل خیلی طول کشید و متوقف شد.",
    "error.size_limit": "خروجی توی محدودیت حجم تلگرام جا نشد.",
    "error.file_too_large": "حجم فایل از حد مجاز بیشتره (حداکثر {limit}).",
    "error.duration_too_long": "مدت این فایل از حد مجاز بیشتره (حداکثر {limit} ثانیه).",
    "error.throttled": "کمی آرام‌تر! {seconds} ثانیه صبر کن.",
    "error.maintenance": "ربات موقتاً در حال تعمیره. کمی بعد دوباره سر بزن.",
    # ---- phase 0 diagnostics ----
    "ping.pong": "زنده‌ام!\nتأخیر: <code>{latency_ms} ms</code>",
    "health.title": "<b>وضعیت سیستم</b>",
    "health.section_api": "<b>ارتباط با تلگرام</b>",
    "health.section_runtime": "<b>اجرا</b>",
    "health.section_data": "<b>لایه داده</b>",
}

_CATALOG: dict[str, dict[str, str]] = {"fa": _FA}


def t(key: str, locale: str = DEFAULT_LOCALE, /, **kwargs: object) -> str:
    """Look up `key`; formats with kwargs. Missing keys surface loudly."""
    table = _CATALOG.get(locale) or _CATALOG[DEFAULT_LOCALE]
    template = table.get(key)
    if template is None:
        template = _CATALOG[DEFAULT_LOCALE].get(key)
    if template is None:
        return f"⟨{key}⟩"
    return template.format(**kwargs) if kwargs else template


def get_help_body(registry: EmojiRegistry) -> str:
    """Format comprehensive help text with dynamic EmojiRegistry icons."""
    idea = registry.text("idea")
    paw = registry.text("paw")
    bullet = registry.text("bullet")
    gif = registry.text("gif")
    dl = registry.text("download")
    shazam = registry.text("shazam")
    music = registry.text("music")
    video = registry.text("video")
    audio = registry.text("audio")
    pack = registry.text("pack")
    tool = registry.text("tool")
    return (
        f"{idea} <b>راهنمای کار با دانلودر</b> {paw}\n\n"
        "میوویا جعبه‌ابزار همه‌کاره مدیای توئه! کار با پیشی فوق‌العاده راحته:\n\n"
        f"{gif} <b>مبدل فایل‌ها و جادوی گیف (هسته اصلی ربات):</b>\n"
        "هر فایلی رو بدون هیچ دستوری مستقیم برای ربات بفرست:\n"
        "• <b>ویدیو به گیف (GIF):</b> تبدیل سریع ویدیو به گیف لوپ تلگرام با حجم کم\n"
        "• <b>گیف به ویدیو (MP4):</b> تبدیل فوری گیف تلگرام به فیلم قابل ذخیره در گالری\n"
        "• <b>استیکر به گیف و عکس:</b> استخراج استیکر متحرک به گیف و استیکر عادی به عکس (PNG)\n"
        "• <b>عکس به استیکر:</b> تبدیل فوری عکس به استیکر رسمی تلگرام (WEBP)\n"
        "• <b>استیکر متحرک (WEBM):</b> تبدیل قطعه‌های ویدیویی و گیف به استیکر متحرک استاندارد\n\n"
        f"{pack} <b>استیکرساز و استیکرپک شخصی:</b>\n"
        "استیکرهای ساخته‌شده رو به پک خودت اضافه کن و پک رسمی تلگرام با لینک مستقیم بساز.\n\n"
        f"{dl} <b>دانلود از شبکه‌های اجتماعی:</b>\n"
        "کافیه لینک پست یا ریلز اینستاگرام، ویدیو یا شورتس یوتیوب، آلبوم اسپاتیفای، "
        "ساندکلاد، پینترست یا تیک‌تاک رو بفرستی تا با کیفیت عالی دانلود بشه.\n\n"
        f"{shazam} <b>تشخیص هوشمند آهنگ (Shazam):</b>\n"
        "روی هر ویس، ویدیو، ویدیومسیج یا موزیک ریپلای کن و بنویس <code>/shazam</code> "
        "یا فایل رو بفرست و دکمه شزم رو بزن تا اسم آهنگ، خواننده، "
        "دانلود ۳۲۰ و متن ترانه (Lyrics) رو بگیری!\n\n"
        f"{music} <b>جستجوی مستقیم موزیک:</b>\n"
        "توی پی‌وی یا گروه‌ها دستور <code>/music &lt;نام آهنگ&gt;</code> رو بفرست تا مستقیم "
        "از اسپاتیفای و ساندکلاد سرچ و دانلود کنی.\n\n"
        f"{video} <b>ابزارهای ویدیو و ویدیومسیج:</b>\n"
        "• ساخت ویدیومسیج گرد دایره‌ای (Video Note) استاندارد تلگرام\n"
        "• فشرده‌سازی ویدیو در ۳ سطح بدون افت محسوس کیفیت\n"
        "• استخراج صدای ویدیو به MP3، معکوس کردن (Reverse) و بی‌صدا کردن\n\n"
        f"{audio} <b>ابزارهای صدا و موزیک:</b>\n"
        "• ویرایشگر تگ و کاور آهنگ (تغییر نام خواننده، آلبوم و عکس کاور)\n"
        "• تبدیل موزیک به ویس تلگرام (Voice) و برعکس\n"
        "• تغییر سرعت پخش از 0.5x تا 2.0x\n\n"
        f"{tool} <b>ابزارهای بصری و ادیت عکس:</b>\n"
        "• افزودن متن روی عکس (استیکرمانی) با فونت‌های شیک وزیر، لاله‌زار و صمیم\n"
        "• واید کردن (پهنش کن!) برای ساخت میم‌های خنده‌دار\n"
        "• فیلترهای رنگی جذاب (سیاه و سفید، نگاتیو، سپیا و بلور)\n"
        "• تغییرات دسته‌ای (اعمال همزمان چند فیلتر و متن روی یک فایل)\n\n"
        f"{bullet} <b>دستیار مدیا در گروه‌ها:</b>\n"
        "پیشی رو به گروهت اد کن! لینک‌های مدیا اتوماتیک دانلود میشن و با ارسال <code>/music</code> "
        "می‌تونی موزیک سرچ کنی، یا با ریپلای دستور <code>/media</code> "
        "روی هر فایلی منوی کامل ابزارها رو باز کنی!"
    )


def has(key: str, locale: str = DEFAULT_LOCALE) -> bool:
    return key in _CATALOG.get(locale, {}) or key in _FA


def error_text(code: str, locale: str = DEFAULT_LOCALE, /, **kwargs: object) -> str:
    """Message for a MewviaError code, falling back to the generic one."""
    key = f"error.{code}"
    if not has(key, locale):
        key = "error.unknown"
        kwargs = {}
    return t(key, locale, **kwargs)
