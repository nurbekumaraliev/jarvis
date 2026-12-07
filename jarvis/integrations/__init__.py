"""Integratsiyalar katalogi: Integratsiyalar sahifasi uchun kartochkalar, holat va tekshiruvlar."""
from __future__ import annotations

import shutil
from collections.abc import Awaitable, Callable
from typing import Any

from .. import config, llm_extra, settings


def _llm_key(name: str) -> bool:
    return bool(settings.get("llm", name, "api_key"))


def public_url() -> str:
    return (settings.get("integrations", "tunnel", "public_url") or "").rstrip("/")


def connected_map() -> dict[str, bool]:
    from . import bitrix24, faceid, gsheets, meta, notion_api, ovozxona, telegram, telegram_user, youtube

    return {
        "gemini": _llm_key("gemini"), "groq": _llm_key("groq"), "openrouter": _llm_key("openrouter"),
        "cloudflare": _llm_key("cloudflare") and bool(settings.get("llm", "cloudflare", "account_id")),
        "nvidia": _llm_key("nvidia"), "mistral": _llm_key("mistral"),
        "ollama": bool(settings.get("llm", "ollama", "enabled", default=False)),
        "telegram": telegram.connected(), "whatsapp": meta.wa_connected(), "instagram": meta.ig_connected(),
        "telegram_user": telegram_user.connected(),
        "telegram_caller": __import__("jarvis.integrations.tg_caller", fromlist=["x"]).connected(),
        "ovozxona": ovozxona.reachable(),
        "faceid": faceid.connected(),
        "tiktok": False, "bitrix24": bitrix24.connected(), "google_sheets": gsheets.connected(),
        "notion": notion_api.connected(),
        "pexels": bool(settings.get("integrations", "pexels", "api_key")),
        "tunnel": bool(public_url()),
        "youtube": youtube.connected(),
        "saas": bool(settings.get("saas", "signup_bot_token")),
        **{x: (bool(settings.get("llm", x, "enabled", default=False)) if llm_extra.BY_ID[x].get("keyless")
               else _llm_key(x)) for x in llm_extra.IDS},
    }


TITLES = {"faceid": "Face ID davomat biznesi (faqat o'qish: faceid_stats)",
          "ovozxona": "Ovozxona (foydalanuvchining klon ovozi: cloned_voice_* vositalari)",
          "telegram": "Telegram bot", "telegram_user": "Telegram (shaxsiy akkaunt)", "whatsapp": "WhatsApp",
          "instagram": "Instagram", "bitrix24": "Bitrix24",
          "google_sheets": "Google Sheets", "notion": "Notion", "pexels": "Pexels (stok video)",
          "youtube": "YouTube kanali (youtube_my_channel, youtube_upload)"}


def summary() -> str:
    on = [TITLES[k] for k, v in connected_map().items() if v and k in TITLES]
    return ", ".join(on) if on else "hali hech biri (Integratsiyalar sahifasida ulanadi)"


def F(key: str, label: str, kind: str = "text", **extra: Any) -> dict[str, Any]:
    return {"key": key, "label": label, "type": kind, **extra}


def _tg_user_status() -> str:
    from .telegram_user import account

    return account.status_text()


def _caller_status() -> str:
    from .tg_caller import caller

    return caller.status_text()


def _yt_status() -> str:
    from .youtube import status_text

    return status_text()


def _ap_status() -> str:
    from ..yt_autopilot import status_text

    return status_text()


def cards() -> list[dict[str, Any]]:
    from . import gsheets
    from . import telegram as tg

    hook = public_url()
    wa_hook = f"{hook}/hook/whatsapp" if hook else "Avval «Ommaviy manzil» kartasini sozlang"
    ig_hook = f"{hook}/hook/instagram" if hook else "Avval «Ommaviy manzil» kartasini sozlang"
    return [
        # ---------- Bepul AI ----------
        {"id": "gemini", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "gemini"],
         "title": "Google Gemini — asosiy miya", "badge": "Bepul",
         "desc": "Eng aqlli bepul model, o'zbek tilini yaxshi biladi, tez. Avval shuni ulang.",
         "steps": ["aistudio.google.com/apikey saytiga Google akkauntingiz bilan kiring.",
                   "«Create API key» tugmasini bosing va kalitni nusxalang.",
                   "Kalitni pastga qo'yib, «Saqlash» va «Tekshirish» ni bosing."],
         "note": "Bepul rejimda Google so'rovlardan o'z xizmatlarini yaxshilash uchun foydalanadi. "
                 "Maxfiy ma'lumot (parol, karta) yubormang.",
         "fields": [F("api_key", "API kalit", "secret"),
                    F("model", "Asosiy model (bo'sh = avtomatik)", placeholder="gemini-3.8-flash")]},
        {"id": "groq", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "groq"],
         "title": "Groq — zaxira miya va ovozli xabarlar", "badge": "Bepul",
         "desc": "Gemini limiti tugasa avtomatik ishlaydi. Mijozlarning ovozli xabarlarini matnga aylantiradi.",
         "steps": ["console.groq.com saytida ro'yxatdan o'ting (Google bilan kirish mumkin).",
                   "API Keys → «Create API Key».", "Kalitni pastga qo'ying."],
         "fields": [F("api_key", "API kalit", "secret")]},
        {"id": "cloudflare", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "cloudflare"],
         "title": "Cloudflare Workers AI — maxfiylik uchun eng yaxshisi", "badge": "Bepul",
         "desc": "Kuniga ~100–150 ming so'zgacha bepul (10 000 «neyron»). Cloudflare so'rovlaringizdan AI "
                 "o'rgatishda foydalanmaydi va ularni saqlamaydi — mijozlar suhbati uchun eng xavfsiz bepul variant. "
                 "Groq limiti tugasa, ovozli xabarlar va qo'ng'iroqdagi gaplarni ham matnga aylantiradi "
                 "(kuniga ~200 daqiqagacha bepul).",
         "steps": ["dash.cloudflare.com da bepul ro'yxatdan o'ting (email bilan, karta shart emas).",
                   "Chap menyu → «AI» → «Workers AI» → «Use REST API».",
                   "«Account ID» ni nusxalang.",
                   "Shu sahifada «Create a Workers AI API Token» → yarating va tokenni nusxalang.",
                   "Ikkalasini pastga qo'yib, «Saqlash» va «Tekshirish» ni bosing."],
         "fields": [F("account_id", "Account ID"), F("api_key", "API token", "secret")]},
        {"id": "nvidia", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "nvidia"],
         "title": "NVIDIA NIM — kuchli modellar (faqat Jarvis uchun)", "badge": "Bepul, sinov uchun",
         "desc": "Kimi K2, DeepSeek, GPT-OSS kabi kuchli modellar bepul (daqiqasiga ~40 so'rov). "
                 "Faqat Jarvis chatida ishlatiladi — AI sotuvchi undan foydalanmaydi.",
         "steps": ["build.nvidia.com saytiga kiring va NVIDIA Developer akkaunt oching (SMS tasdiq so'ralishi mumkin).",
                   "Istalgan model sahifasida «Get API Key» → «nvapi-…» bilan boshlanadigan kalitni nusxalang.",
                   "Kalitni pastga qo'ying."],
         "note": "NVIDIA bepul API faqat sinov uchun beriladi va so'rovlardan o'z modellarini yaxshilashda "
                 "foydalanadi. Shuning uchun mijozlar ma'lumoti unga yuborilmaydi; maxfiy narsa yozmang.",
         "fields": [F("api_key", "API kalit (nvapi-…)", "secret")]},
        {"id": "mistral", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "mistral"],
         "title": "Mistral — katta bepul limit (faqat Jarvis uchun)", "badge": "Bepul",
         "desc": "Oyiga juda katta bepul limit (Experiment rejasi). Faqat Jarvis chatida va sizning "
                 "qo'ng'iroqlaringizda ishlatiladi — AI sotuvchi mijozlar suhbatini unga yubormaydi.",
         "steps": ["console.mistral.ai saytida ro'yxatdan o'ting (karta shart emas).",
                   "«Experiment» (bepul) rejani tanlang va telefon raqamingizni SMS bilan tasdiqlang.",
                   "API Keys → «Create new key» → kalitni nusxalang.",
                   "Kalitni pastga qo'yib, «Saqlash» va «Tekshirish» ni bosing."],
         "note": "Bepul rejada Mistral so'rovlardan o'z modellarini yaxshilashda foydalanadi. "
                 "Shuning uchun mijozlar ma'lumoti unga yuborilmaydi; maxfiy narsa yozmang.",
         "fields": [F("api_key", "API kalit", "secret")]},
        {"id": "openrouter", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "openrouter"],
         "title": "OpenRouter — ikkinchi zaxira", "badge": "Bepul",
         "desc": "Bepul modellar (kuniga ~50 so'rov). Ixtiyoriy.",
         "steps": ["openrouter.ai saytida ro'yxatdan o'ting.", "Keys → «Create Key».", "Kalitni pastga qo'ying."],
         "fields": [F("api_key", "API kalit", "secret")]},
        {"id": "ollama", "group": "Bepul AI (Jarvisning miyasi)", "section": ["llm", "ollama"],
         "title": "Ollama — internetsiz rejim", "badge": "Ixtiyoriy",
         "desc": "Internet bo'lmasa ham ishlaydi, lekin sizning kompyuteringizda sekin va o'zbekchasi zaif.",
         "steps": ["ollama.com dan Windows uchun o'rnating.", "PowerShell: ollama pull qwen2.5:7b",
                   "Pastdagi tugmani yoqing."],
         "fields": [F("enabled", "Ollama'dan zaxira sifatida foydalanish", "toggle")]},
        *[llm_extra.card(x, F) for x in llm_extra.EXTRA],
        # ---------- Kanallar ----------
        {"id": "telegram", "group": "Mijoz kanallari (AI sotuvchi)", "section": ["integrations", "telegram"],
         "title": "Telegram bot", "badge": "Bepul",
         "desc": "Mijozlar botga yozadi — AI sotuvchi javob beradi. Buyurtmalar va eslatmalar sizning Telegramingizga keladi.",
         "steps": ["Telegramda @BotFather ga /newbot yozing, nom bering va tokenni oling.",
                   "Tokenni pastga qo'yib saqlang.",
                   f"O'z telefoningizdan botga yozing:  /start {tg.PAIR_CODE}   (siz egasi sifatida bog'lanasiz)",
                   "«AI sotuvchi yoqilgan» ni yoqing."],
         "fields": [F("bot_token", "Bot token", "secret"),
                    F("owner_chat_id", "Egasining chat ID (avtomatik)", "readonly"),
                    F("seller_enabled", "AI sotuvchi yoqilgan", "toggle")]},
        {"id": "telegram_user", "group": "Mijoz kanallari (AI sotuvchi)",
         "section": ["integrations", "telegram_user"],
         "title": "Telegram — shaxsiy akkauntingiz (o'rningizga javob)", "badge": "Bepul",
         "desc": "Sizga yozganlarga Jarvis yordamchingiz sifatida javob beradi va yordam qiladi; qo'ng'iroq qilishsa — "
                 "ko'tarib gaplashadi, so'ng sizga hisobot beradi. O'zingiz biror suhbatga yozsangiz, Jarvis o'sha "
                 "suhbatda bir muddat jim turadi. «Saqlangan xabarlar» (Избранное) ga yozganingiz — Jarvisga buyruq.",
         "steps": ["api_id va api_hash: «Jarvis qo'ng'irog'i» kartasiga kiritgan bo'lsangiz — shu yetadi, bu yerga "
                   "qayta yozish shart emas. Bo'lmasa: my.telegram.org → «API development tools» → ilova yarating.",
                   "Asosiy telefon raqamingizni (+998…) yozing → «Saqlash».",
                   "«Kod yuborish» → Telegramga kelgan kodni «Kod» maydoniga yozing (2 bosqichli parolingiz bo'lsa, "
                   "uni ham) → «Kirish».",
                   "«Yozganlarga javob berish» va «Qo'ng'iroqlarni ko'tarish» ni yoqing → «Saqlash»."],
         "note": "Bu akkauntingizga to'liq kirish beradi: api_hash, kod va parolni hech kimga bermang. Sessiya faqat "
                 "shu kompyuterda saqlanadi, kod va parol esa umuman saqlanmaydi. AI faqat sizga yozganlarga "
                 "javob beradi, o'zi birinchi bo'lib hech kimga yozmaydi. Shunda Telegram akkauntni spam deb "
                 "bloklamaydi.",
         "fields": [F("api_id", "App api_id"), F("api_hash", "App api_hash", "secret"),
                    F("phone", "Telefon raqam", placeholder="+998901234567"),
                    F("_status", "Holat", "copy", value=_tg_user_status()),
                    F("login_code", "Kod (Telegramdan)", "transient"),
                    F("login_password", "2 bosqichli parol (bo'lsa)", "transient_secret"),
                    F("seller_enabled", "Yozganlarga javob berish (o'rningizga)", "toggle"),
                    F("answer_calls", "Qo'ng'iroqlarni ko'tarish va gaplashish", "toggle"),
                    F("only_non_contacts", "Faqat kontaktlarimda yo'q odamlarga javob berish", "toggle"),
                    F("owner_pause_minutes", "O'zim yozsam, Jarvis necha daqiqa jim tursin", placeholder="30"),
                    F("saved_messages_commands", "«Saqlangan xabarlar» orqali Jarvisga buyruq berish", "toggle")],
         "actions": [{"id": "tguser_send_code", "label": "Kod yuborish", "available": True},
                     {"id": "tguser_sign_in", "label": "Kirish", "available": True,
                      "with": ["login_code", "login_password"]},
                     {"id": "tguser_logout", "label": "Chiqish", "available": True}]},
        {"id": "telegram_caller", "group": "Mijoz kanallari (AI sotuvchi)",
         "section": ["integrations", "telegram_caller"],
         "title": "Jarvis qo'ng'irog'i (hisobot ovozda)", "badge": "Bepul",
         "desc": "Jarvis o'zining alohida Telegram akkauntidan sizga qo'ng'iroq qiladi. Avval «o'zbek tilidami yoki "
                 "rus tilidami?» deb so'raydi, keyin siz aytgan tilda hisobot beradi va «savolingiz bormi?» deb "
                 "so'raydi — ovozda savol berasiz yoki topshiriq berasiz, Jarvis bajarib, javobini aytadi. Istalgan "
                 "payt o'zingiz Jarvisning raqamiga qo'ng'iroq qilsangiz ham ko'tarib gaplashadi (faqat sizning "
                 "akkauntingizdan). Ko'tarmasangiz, hisobot matn bo'lib keladi.",
         "steps": ["Jarvis uchun ikkinchi SIM-kartaga yangi Telegram akkaunt oching.",
                   "Shaxsiy akkaunt bo'limidagi api_id/api_hash shu yerda ham ishlaydi (bo'sh qoldirsangiz o'sha olinadi).",
                   "«Jarvis akkaunti raqami» ga ikkinchi raqamni, «Kimga qo'ng'iroq» ga o'z @username'ingizni yozing → "
                   "«Saqlash».",
                   "«Kod yuborish» → ikkinchi akkauntga kelgan kodni yozing → «Kirish».",
                   "«Qo'ng'iroq qilib hisobot berish» ni yoqing va «Sinov qo'ng'irog'i» ni bosing."],
         "note": "Kod va parol saqlanmaydi; sessiya faqat shu kompyuterda. Jarvis faqat sizga qo'ng'iroq qiladi.",
         "fields": [F("phone", "Jarvis akkaunti raqami", placeholder="+998…"),
                    F("owner", "Kimga qo'ng'iroq (sizning @username)", placeholder="@username"),
                    F("api_id", "App api_id (ixtiyoriy)"), F("api_hash", "App api_hash (ixtiyoriy)", "secret"),
                    F("_status", "Holat", "copy", value=_caller_status()),
                    F("login_code", "Kod (Telegramdan)", "transient"),
                    F("login_password", "2 bosqichli parol (bo'lsa)", "transient_secret"),
                    F("enabled", "Qo'ng'iroq qilib hisobot berish", "toggle")],
         "actions": [{"id": "caller_send_code", "label": "Kod yuborish", "available": True},
                     {"id": "caller_sign_in", "label": "Kirish", "available": True,
                      "with": ["login_code", "login_password"]},
                     {"id": "caller_test", "label": "Sinov qo'ng'irog'i", "available": True},
                     {"id": "caller_logout", "label": "Chiqish", "available": True}]},
        {"id": "whatsapp", "group": "Mijoz kanallari (AI sotuvchi)", "section": ["integrations", "whatsapp"],
         "title": "WhatsApp Business", "badge": "1000 javob/oy bepul",
         "desc": "Rasmiy WhatsApp Cloud API. Mijoz yozgandan keyin 24 soat ichida javob beriladi.",
         "steps": ["developers.facebook.com → «Create App» → turi «Business» → WhatsApp mahsulotini qo'shing.",
                   "WhatsApp → API Setup: «Phone number ID» va tokenni nusxalang (doimiy token uchun: "
                   "Business Settings → System users → token, ruxsatlar: whatsapp_business_messaging, "
                   "whatsapp_business_management).",
                   "App Settings → Basic → «App secret» ni nusxalang.",
                   "WhatsApp → Configuration → Webhook: Callback URL va Verify token ni pastdan nusxalab qo'ying, "
                   "«messages» maydoniga obuna bo'ling.",
                   "Haqiqiy raqamingizni qo'shing (Meta biznesingizni tasdiqlashni so'rashi mumkin)."],
         "note": "2026-yil oktyabrdan har bir raqamga oyiga 1000 ta javob bepul; undan ortig'i pullik va "
                 "Meta'da to'lov usuli bo'lishi kerak. Ommaviy manzil (tunnel) shart.",
         "fields": [F("access_token", "Access token", "secret"), F("phone_number_id", "Phone number ID"),
                    F("app_secret", "App secret", "secret"), F("verify_token", "Verify token", "readonly"),
                    F("_webhook", "Callback URL", "copy", value=wa_hook),
                    F("seller_enabled", "AI sotuvchi yoqilgan", "toggle")]},
        {"id": "instagram", "group": "Mijoz kanallari (AI sotuvchi)", "section": ["integrations", "instagram"],
         "title": "Instagram Direct", "badge": "Bepul, Meta tasdig'i kerak",
         "desc": "Direct xabarlarga AI sotuvchi javob beradi; akkauntingiz statistikasini tahlil qiladi.",
         "steps": ["Instagram akkauntingizni Professional (Business/Creator) qiling.",
                   "developers.facebook.com → ilovangiz → Сценарии использования → Instagram → «Настройка API для "
                   "входа в Instagram» (API setup with Instagram login).",
                   "«2. Сгенерируйте маркеры доступа» da akkaunt yonidagi «Сгенерировать маркер» ni bosing, "
                   "Instagram'ga kiring, chiqqan kalitni nusxalab shu yerga qo'ying. Ikkinchi akkaunt — pastki maydonga.",
                   "Kalit 60 kun yashaydi — Jarvis uni o'zi yangilab turadi.",
                   "Direct'ga javob berish uchun: Webhooks'ga Callback URL va Verify token ni pastdan qo'ying, "
                   "«messages» ga obuna bo'ling; Meta ilovani «Опубликовано» (Live) qilishni talab qiladi."],
         "note": "Faqat sizning o'z akkauntlaringiz (2 tagacha). Tahlil uchun tunnel kerak emas; Direct javoblari "
                 "uchun ommaviy manzil (tunnel) shart.",
         "fields": [F("access_token", "1-akkaunt: access token", "secret"),
                    F("ig_user_id", "1-akkaunt ID (avtomatik)"),
                    F("access_token_2", "2-akkaunt: access token (ixtiyoriy)", "secret"),
                    F("ig_user_id_2", "2-akkaunt ID (avtomatik)"),
                    F("app_secret", "App secret", "secret"), F("verify_token", "Verify token", "readonly"),
                    F("_webhook", "Callback URL", "copy", value=ig_hook),
                    F("seller_enabled", "AI sotuvchi yoqilgan", "toggle")]},
        {"id": "tiktok", "group": "Mijoz kanallari (AI sotuvchi)", "section": ["integrations", "tiktok"],
         "title": "TikTok", "badge": "Cheklangan",
         "desc": "TikTok Direct xabarlariga javob berish API'si faqat TikTok tasdiqlagan biznes ilovalarga "
                 "beriladi va hamma davlatlarda ishlamaydi.",
         "steps": ["Hozircha tavsiya: profil bio'siga Telegram botingiz havolasini qo'ying — mijozlar u yerda "
                   "AI sotuvchi bilan gaplashadi.",
                   "TikTok profilingiz va videolaringiz statistikasi: Jarvisga «TikTok profilimni tahlil qil: "
                   "havola» deb yozing (ochiq ma'lumotlar bo'yicha).",
                   "TikTok Business Messaging API'ga ruxsat olsangiz (business-api.tiktok.com), Jarvisga ulab beramiz."],
         "fields": []},
        # ---------- Biznes ----------
        {"id": "bitrix24", "group": "Biznes tizimlari", "section": ["integrations", "bitrix24"],
         "title": "Bitrix24 CRM", "badge": "Pullik tarif kerak",
         "desc": "Sotuv dashbordi, lidlar va bitimlar. AI sotuvchi buyurtmalarni lid qilib yozadi.",
         "steps": ["Bitrix24 → «Dasturchilar uchun» (Developer resources) → «Boshqa» → «Kiruvchi webhook».",
                   "Ruxsatlar: CRM (crm), Foydalanuvchilar (user), Vazifalar (task) — belgilang.",
                   "«Saqlash» → webhook manzilini (https://...bitrix24.../rest/1/.../) nusxalang va pastga qo'ying."],
         "note": "Bitrix24 REST API faqat pullik tariflarda ishlaydi (bepul tarifda webhook yo'q; 15 kunlik "
                 "sinov muddati bor).",
         "fields": [F("webhook_url", "Webhook manzili", "secret")]},
        {"id": "google_sheets", "group": "Biznes tizimlari", "section": ["integrations", "google_sheets"],
         "title": "Google Sheets", "badge": "Bepul",
         "desc": "Jadvallarni o'qish/yozish, hisobotlar; buyurtmalarni jadvalga ham yozish.",
         "steps": ["console.cloud.google.com → yangi loyiha → «APIs & Services» → «Google Sheets API» ni yoqing.",
                   "«Credentials» → «Create credentials» → «Service account» → yarating.",
                   "Service account → «Keys» → «Add key» → JSON — faylni yuklab oling va pastda tanlang.",
                   "Jadvalingizni «Share» orqali quyida ko'rsatilgan email'ga Editor qilib ulashing."],
         "fields": [F("_key_file", "JSON kalit fayl", "file", value=gsheets.service_email() or ""),
                    F("default_sheet_url", "Asosiy jadval havolasi (ixtiyoriy)"),
                    F("leads_sheet_url", "Buyurtmalar yoziladigan jadval (ixtiyoriy)")]},
        {"id": "notion", "group": "Biznes tizimlari", "section": ["integrations", "notion"],
         "title": "Notion — bilim bazasi", "badge": "Bepul",
         "desc": "AI sotuvchi mahsulotlar, narxlar, savol-javoblar va qoidalarni shu yerdan o'qiydi. "
                 "Notion'da o'zgartirsangiz — 5 daqiqada sotuvchi ham biladi.",
         "steps": ["notion.so/profile/integrations → «New integration» → Internal → token (secret) ni nusxalang.",
                   "Notion'dagi «Jarvis — Bilim bazasi» sahifasini oching → ••• → «Connections» → integratsiyangizni qo'shing.",
                   "Sahifa havolasini («Copy link») pastga qo'ying."],
         "fields": [F("token", "Integration token", "secret"), F("kb_page_url", "Bilim bazasi sahifasi havolasi")]},
        {"id": "faceid", "group": "Sizning loyihalaringiz", "section": ["integrations", "faceid"],
         "title": "Face ID davomat — biznesingiz", "badge": "Faqat o'qish",
         "desc": "Jarvis mijoz kompaniyalaringizni, obunalarni, yangi ro'yxatlarni va tushumni ko'radi, loyiha "
                 "hujjatlarini biladi. Hech narsani o'zgartirmaydi: uzaytirish va bloklash — Ega kabinetida o'zingiz.",
         "steps": ["Jarvisdagi «Face ID» bo'limini oching — raqamlar va Ega kabineti tugmasi o'sha yerda.",
                   "Jarvisga yozing: «Face ID'da nechta mijoz bor?», «Kimning muddati tugayapti?», "
                   "«Face ID loyihasida nima ishlar qoldi?»"],
         "note": "Jarvisning maxfiy kaliti shu kompyuterda; bazada faqat uning izi (sha256) saqlanadi. Hisobot funksiyasi "
                 "bazaga hech narsa yozmaydi va Real Biznes ma'lumotlarini qaytarmaydi.",
         "fields": [F("url", "Supabase manzili", "readonly"), F("docs_folder", "Hujjatlar papkasi", "readonly")]},
        {"id": "saas", "group": "Sizning loyihalaringiz", "section": ["saas"],
         "title": "AI Sotuvchi xizmati — oylik obuna (pul keltiradi)", "badge": "Daromad",
         "desc": "Boshqa bizneslar xizmat botingizga kirib, 5 daqiqada o'z AI sotuvchi botini ulaydi: ma'lumot va "
                 "narxlarni yuboradi, @BotFather tokenini beradi — AI ularning mijozlariga 24/7 javob beradi, "
                 "buyurtma oladi. Birinchi kunlar bepul, keyin oylik to'lov. Muddati tugasa AI o'zi to'xtaydi va "
                 "to'lov eslatiladi.",
         "steps": ["@BotFather → /newbot → xizmat botingizni yarating (masalan «AI Sotuvchi Uz», "
                   "username: aisotuvchi_uz_bot). Tokenni pastga qo'ying.",
                   "Telegram bot kartasida o'zingizni ega sifatida bog'lagan bo'lsangiz — admin avtomatik siz "
                   "bo'lasiz (cheklar va yordam so'rovlari sizga keladi).",
                   "To'lov: kartangiz raqamini yozing (mijoz o'tkazib chek yuboradi, siz bitta tugma bilan "
                   "tasdiqlaysiz). Click/Payme merchant bo'lsangiz — BotFather → Payments'dan olingan provider "
                   "tokenini qo'ying, to'lov to'liq avtomatik bo'ladi.",
                   "Saqlash → Tekshirish. So'ng xizmat botiga o'zingiz yozib, sinov biznes yaratib ko'ring.",
                   "Xizmat botida admin buyruqlari: /stats, /list, /give <id> <kun>, /block <id>, /msg <id> matn."],
         "note": "Hamma botlar shu kompyuterdan ishlaydi: kompyuter o'chsa, mijozlarning botlari ham javob bermaydi. "
                 "Bepul AI limitlari cheklangan — mijozlar ko'paysa (taxminan 10+) pullik arzon AI kalit kerak "
                 "bo'ladi; uning xarajati obuna tushumidan ancha kam.",
         "fields": [F("signup_bot_token", "Xizmat boti tokeni", "secret"),
                    F("_status", "Holat", "copy", value=_saas_status()),
                    F("brand", "Xizmat nomi"),
                    F("price", "Oylik narx (so'm)", "number"),
                    F("trial_days", "Bepul sinov (kun)", "number"),
                    F("period_days", "Bitta to'lov necha kunga", "number"),
                    F("monthly_reply_limit", "Bitta biznesga oyiga AI javoblari limiti", "number"),
                    F("card_number", "To'lov uchun karta raqami"),
                    F("card_holder", "Karta egasi (ism familiya)"),
                    F("payment_provider_token", "Click/Payme provider token (ixtiyoriy)", "secret"),
                    F("admin_chat_id", "Admin chat ID (bo'sh = Telegram bot egasi)"),
                    F("enabled", "Xizmat yoqilgan", "toggle")]},
        {"id": "youtube", "group": "Sizning loyihalaringiz", "section": ["integrations", "youtube"],
         "title": "YouTube kanali — My Engineering Channel", "badge": "Bepul",
         "desc": "Jarvis kanalingiz statistikasini (yopiq videolar, tomosha soatlari, obunachilar) ko'radi va tayyor "
                 "videoni kanalga yuklaydi. Yuklangan video avval yopiq (private) bo'ladi — Studio'da ko'rib, o'zingiz "
                 "ochasiz.",
         "steps": ["console.cloud.google.com → yangi loyiha (masalan «Jarvis YouTube»).",
                   "APIs & Services → Library: «YouTube Data API v3» va «YouTube Analytics API» → Enable.",
                   "Google Auth Platform → Branding: ilova nomi «Jarvis», emailingiz. Audience: External → "
                   "«Publish app» (aks holda kirish 7 kunda o'chib qoladi).",
                   "Clients → Create client → turi «Desktop app» → Client ID va Client secret ni pastga qo'ying → Saqlash.",
                   "«Google bilan kirish» → kanalingizni (My Engineering Channel) tanlang → «Advanced → Go to Jarvis» → "
                   "barcha ruxsatlarga belgi qo'yib «Continue»."],
         "note": "Kalit faqat shu kompyuterda saqlanadi, parolingiz Jarvisga kelmaydi. Google tasdiqlamagan shaxsiy "
                 "ilovadan yuklangan videolar yopiq bo'ladi — ommaga chiqarishni Studio'da o'zingiz qilasiz. "
                 "Kuniga ~6 ta video yuklash mumkin (bepul limit).",
         "fields": [F("client_id", "Client ID"), F("client_secret", "Client secret", "secret"),
                    F("_status", "Holat", "copy", value=_yt_status()),
                    F("autopilot", "Avtopilot: har kuni 2 ta Shorts (12:00 va 17:00 ET, ssenariylar bankidan)", "toggle"),
                    F("auto_comments", "Yangi videolarga kanal nomidan izoh (Shorts → to'liq video havolasi, savol)", "toggle"),
                    F("publish_hour_et", "Chiqish soati (AQSh sharqiy vaqti, 0–23; standart 17)", "number"),
                    F("video_voice", "Uzun videolar ovozi: kokoro:af_heart (tez) yoki chatterbox:0.6 (ifodali, sekin)"),
                    F("_autopilot", "Avtopilot holati", "copy", value=_ap_status())],
         "actions": [{"id": "youtube_login", "label": "Google bilan kirish", "available": True},
                     {"id": "youtube_autopilot_run", "label": "Avtopilotni hozir ishga tushirish", "available": True},
                     {"id": "youtube_logout", "label": "Chiqish", "available": True}]},
        {"id": "ovozxona", "group": "Kompyuterdagi dasturlaringiz", "section": ["integrations", "ovozxona"],
         "title": "Ovozxona — o'z ovozingiz (klon)", "badge": "Bepul, internetsiz",
         "desc": "Sizning lokal ovoz studiyangiz (D:\\Ovozxona). Jarvis videolarga diktor ovozini, ovozli xabarlarni "
                 "va audiolarni SIZNING klonlangan ovozingizda yozadi; ovozdan ovozga o'tkazadi, shovqinni tozalaydi.",
         "steps": ["D:\\Ovozxona\\Ovozxona.bat ni ishga tushiring (Jarvis bilan birga ochiq tursin).",
                   "Ovozxona oynasida ovozingizni klonlang (1–2 daqiqalik toza yozuv eng yaxshisi).",
                   "Pastda asosiy ovozni tanlang (nomini yozing) → «Saqlash» → «Tekshirish».",
                   "Jarvisga yozing: «Shu matnni mening ovozimda o'qib ber» yoki «Reels yasa, mening ovozimda»."],
         "note": "Bu kompyuterda tabiiy ovoz sekin yaratiladi: 1 daqiqalik audio ≈ 5–7 daqiqa (tez rejim ≈ 1,5 "
                 "daqiqa, lekin robotga o'xshaydi). Faqat o'zbek va rus tili.",
         "fields": [F("url", "Manzil", placeholder="http://127.0.0.1:7860"),
                    F("default_voice", "Asosiy ovoz nomi (bo'sh = eng yangisi)"),
                    F("video_mode", "Videolar uchun rejim: expressive (tabiiy) yoki fast (tez)")]},
        {"id": "pexels", "group": "Biznes tizimlari", "section": ["integrations", "pexels"],
         "title": "Pexels — videolar uchun stok kadrlar", "badge": "Bepul",
         "desc": "Video yasaganda mavzuga mos professional video/rasmlar qo'yiladi.",
         "steps": ["pexels.com/api saytida ro'yxatdan o'ting.", "«Your API Key» ni nusxalang va pastga qo'ying."],
         "fields": [F("api_key", "API kalit", "secret")]},
        {"id": "tunnel", "group": "Biznes tizimlari", "section": ["integrations", "tunnel"],
         "title": "Ommaviy manzil (WhatsApp/Instagram uchun)", "badge": "Bepul",
         "desc": "Meta xabarlarni kompyuteringizga yetkazishi uchun internetdan ko'rinadigan manzil kerak.",
         "steps": ["Eng oson: «Tez tunnel» tugmasi (Cloudflare, ro'yxatdan o'tmasdan). Manzil har ishga "
                   "tushganda o'zgaradi — Meta'da qayta yangilash kerak bo'ladi.",
                   "Doimiy manzil: ngrok.com (bepul 1 ta doimiy domen) → ngrok http 8765 --url=<domeningiz> "
                   "→ manzilni pastga yozing."],
         "fields": [F("public_url", "Ommaviy manzil (https://...)")],
         "actions": [{"id": "tunnel_start", "label": "Tez tunnelni ishga tushirish",
                      "available": bool(shutil.which("cloudflared")),
                      "hint": "cloudflared o'rnatilmagan: PowerShell → winget install Cloudflare.cloudflared"}]},
    ]


def seller_card() -> dict[str, Any]:
    return {"id": "seller", "section": ["seller"], "title": "AI sotuvchi sozlamalari",
            "fields": [F("business_name", "Kompaniya nomi"),
                       F("about", "Kompaniya haqida (manzil, ish vaqti, yetkazib berish, to'lov)", "textarea"),
                       F("reply_delay_seconds", "Javobdan oldin kutish (soniya)", "number"),
                       F("notify_owner", "Buyurtmalarni Telegramga yuborish", "toggle")]}


def tests() -> dict[str, Callable[[], Awaitable[str]]]:
    from . import bitrix24, faceid, gsheets, meta, notion_api, ovozxona, youtube
    from . import telegram as tg

    async def llm_test(name: str) -> str:
        from ..llm import router

        provs = [p for p in await router.providers() if p.name == name]
        cat = llm_extra.BY_ID.get(name)
        if cat and cat.get("discover"):  # qo'shimcha xizmat: modellar ro'yxatini hozir o'qiymiz
            from ..llm import CATALOG

            user = settings.get("llm", name) or {}
            base = (user.get("base_url") or cat["base_url"]).strip()
            key = (user.get("api_key") or "").strip() or "none"
            if base and (key != "none" or cat.get("keyless")):
                await router._discover(name, base, key, CATALOG[name])
                provs = [p for p in await router.providers() if p.name == name]
        if not provs:
            if cat and not ((settings.get("llm", name, "base_url") or cat["base_url"]).strip()):
                raise RuntimeError("«API manzili» yozilmagan — saytdagi hujjatdan …/v1 manzilni nusxalang.")
            raise RuntimeError("Kalit kiritilmagan yoki xizmat topilmadi.")
        errors = []
        for p in provs[:3]:
            try:
                res = await router.probe(p)
                return f"Ishlayapti: {p.title} · {p.model} → «{res.strip()[:40]}»"
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{p.model}: {exc}")
        raise RuntimeError("; ".join(errors))

    return {
        "gemini": lambda: llm_test("gemini"), "groq": lambda: llm_test("groq"),
        "cloudflare": lambda: llm_test("cloudflare"), "nvidia": lambda: llm_test("nvidia"),
        "mistral": lambda: llm_test("mistral"),
        "openrouter": lambda: llm_test("openrouter"), "ollama": lambda: llm_test("ollama"),
        "telegram": tg.test, "whatsapp": meta.wa_test, "instagram": meta.ig_test, "bitrix24": bitrix24.test,
        "google_sheets": gsheets.test, "notion": notion_api.test, "ovozxona": ovozxona.test, "faceid": faceid.test,
        "youtube": youtube.test, "saas": _saas_test,
        **{x: (lambda x=x: llm_test(x)) for x in llm_extra.IDS},
    }


async def _saas_test() -> str:
    from .. import saas

    return await saas.test()


def _saas_status() -> str:
    from .. import saas

    return saas.status_text()


_ = config
