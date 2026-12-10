"""
TMSITI CRM — add_account_bot

Xodimning Telegram hisobini CRM profiliga bog'laydi. Xavfsizlik uchun xodim
ochiq deep-linkda o'z telefon raqami yoki paroli orqali emas, balki CRM
profilida (autentifikatsiyadan o'tgan holda) yaratilgan BIR MARTALIK, tez
muddati tugaydigan `token` orqali aniqlanadi — shuning uchun botga telefon
yoki eski parolni qayta kiritish shart emas.

Oqim:
  1. CRM profili "Telefon va parolni tasdiqlash" tugmasini bosadi → backend
     token yaratadi → https://t.me/<bot>?start=link_<token> ochiladi.
  2. Bot namuna surat bilan birga oq fondagi selfi so'raydi — bu profil
     rasmi sifatida saqlanadi.
  3. Bot Telegramning "Kontakt yuborish" tugmasi orqali HAQIQIY (Telegramga
     ro'yxatdan o'tgan) telefon raqamini so'raydi — qo'lda yozilgan raqam
     qabul qilinmaydi.
  4. Bot yangi parol so'raydi.
  5. Bot backendga {token, verified_phone, new_password, photo_base64,
     telegram_id, telegram_username} yuboradi. Backend token orqali xodimni
     topadi, CRM telefon raqamini haqiqiy raqamga yangilaydi, yangi parolni
     o'rnatadi, profil rasmini saqlaydi va telegram_id/username'ni bog'laydi.
  6. Keyingi safar parolni almashtirish uchun (token shart emas — Telegram
     hisobi allaqachon tasdiqlangan): https://t.me/<bot>?start=reset

Muhit o'zgaruvchilari:
  TELEGRAM_BOT_TOKEN   — @BotFather bergan token
  BACKEND_URL          — masalan http://backend:8000 (docker tarmog'ida)
  BOT_INTERNAL_SECRET  — backenddagi BOT_INTERNAL_SECRET bilan bir xil bo'lishi shart
"""
import base64
import datetime as dt
import logging
import os
import re

from dotenv import load_dotenv
load_dotenv()  # mahalliy ishga tushirishda shu papkadagi .env'ni o'qiydi (Dockerda muhit o'zgaruvchilari orqali beriladi)

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.error import TelegramError
from telegram.ext import (
    Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler, ContextTypes,
    ConversationHandler, MessageHandler, filters,
)

from reminder_image import build_reminder_image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("add_account_bot")

BOT_TOKEN       = os.environ["TELEGRAM_BOT_TOKEN"]
BACKEND_URL     = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")
BOT_SECRET      = os.environ["BOT_INTERNAL_SECRET"]
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")  # kunlik eslatma yuboriladigan guruh

SAMPLE_PHOTO_PATH = os.path.join(os.path.dirname(__file__), "sample_photo.jpg")

TZ_UZ = dt.timezone(dt.timedelta(hours=5))  # O'zbekiston vaqti (DST yo'q, doim UTC+5)

_WEEKDAYS_UZ = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]

PHOTO, CONTACT, NEW_PASSWORD_LINK, NEW_PASSWORD_RESET = range(4)

_HEADERS = {"X-Bot-Secret": BOT_SECRET}

_CONTACT_KEYBOARD = ReplyKeyboardMarkup(
    [[KeyboardButton("📱 Telefon raqamni yuborish", request_contact=True)]],
    resize_keyboard=True, one_time_keyboard=True,
)


def _clean_phone(text: str) -> str:
    """Faqat raqam va boshidagi '+' ni qoldiradi: '+998 90 123-45-67' -> '+998901234567'."""
    digits = re.sub(r"[^0-9]", "", text.strip())
    return f"+{digits}" if digits else ""


async def _try_delete(update: Update):
    """Parol yozilgan xabarni suhbatdan o'chiradi (maxfiylik uchun) — muvaffaqiyatsiz bo'lsa jim o'tkaziladi."""
    try:
        await update.message.delete()
    except Exception:
        pass


# ─── /start ────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    payload = context.args[0] if context.args else ""

    if payload == "reset":
        await update.message.reply_text(
            "🔑 Parolni o'zgartirish\n\n"
            "Yangi parolingizni yozing (kamida 4 belgi):"
        )
        return NEW_PASSWORD_RESET

    if payload.startswith("relink_") and len(payload) > len("relink_"):
        # "Telegramni qayta ulash" — telegram_id darhol shu akkauntga qayta yoziladi
        user = update.effective_user
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(f"{BACKEND_URL}/bot/relink-account", headers=_HEADERS, json={
                    "token": payload[len("relink_"):],
                    "telegram_id": user.id,
                    "telegram_username": user.username,
                })
            res = resp.json()
        except Exception:
            log.exception("relink-account xatosi")
            res = {"ok": False, "detail": "Server bilan bog'lanishda xatolik. Birozdan so'ng qayta urinib ko'ring."}
        if res.get("ok"):
            await update.message.reply_text(
                f"✅ {res.get('full_name')}, Telegram akkauntingiz CRM'ga qayta ulandi.\n\n"
                "Endi eslatmalar va xabarlar shu akkauntga keladi. Ishga kelganingizni "
                "belgilash uchun quyidagi tugmani bosing 👇",
                reply_markup=KELDIM_KEYBOARD,
            )
        else:
            await update.message.reply_text("⚠️ " + (res.get("detail") or "Qayta ulab bo'lmadi."))
        return ConversationHandler.END

    if payload.startswith("link_") and len(payload) > len("link_"):
        context.user_data["token"] = payload[len("link_"):]
        caption = (
            "👋 TMSITI CRM — hisobni bog'lash\n\n"
            "📸 Avval profilingiz uchun surat kerak. Namunadagi kabi — "
            "oq (yoki och) fonda, yuzingiz aniq ko'rinadigan selfi yuboring:"
        )
        if os.path.isfile(SAMPLE_PHOTO_PATH):
            with open(SAMPLE_PHOTO_PATH, "rb") as f:
                await update.message.reply_photo(photo=f, caption=caption)
        else:
            log.warning("sample_photo.jpg topilmadi — namunasiz davom etilmoqda")
            await update.message.reply_text(caption)
        return PHOTO

    # Oddiy /start — hisob bog'langan bo'lsa "📍 Ishga keldim" tugmasi (09:01 eslatmasidan
    # oldin, erta keladiganlar ham belgilay olsin)
    info = {}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{BACKEND_URL}/bot/whoami",
                                    params={"telegram_id": update.effective_user.id}, headers=_HEADERS)
        info = resp.json()
    except Exception:
        log.exception("bot/whoami xatosi")
    if info.get("linked"):
        done = info.get("checked_in_at")
        text = (f"👋 Assalomu alaykum, {info.get('full_name')}!\n\n"
                + (f"✅ Bugun kelganingiz {done} da belgilangan." if done
                   else "Ishga kelganingizni belgilash uchun quyidagi tugmani bosing 👇"))
        await update.message.reply_text(text, reply_markup=None if done else KELDIM_KEYBOARD)
        return ConversationHandler.END

    await update.message.reply_text(
        "⚠️ Bu botni to'g'ridan-to'g'ri emas, CRM profilingiz sahifasidagi "
        "\"Telefon va parolni tasdiqlash\" tugmasi orqali oching."
    )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
    context.user_data.clear()
    return ConversationHandler.END


# ─── Profil surati ────────────────────────────────────────────────────────────

async def receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    photo = update.message.photo[-1]  # eng katta o'lchamdagisi
    tg_file = await photo.get_file()
    photo_bytes = await tg_file.download_as_bytearray()
    b64 = base64.b64encode(photo_bytes).decode()
    context.user_data["photo_base64"] = f"data:image/jpeg;base64,{b64}"

    await update.message.reply_text(
        "✅ Surat qabul qilindi.\n\n"
        "📱 Endi Telegramda ro'yxatdan o'tgan telefon raqamingizni tasdiqlash uchun "
        "pastdagi tugmani bosing:",
        reply_markup=_CONTACT_KEYBOARD,
    )
    return CONTACT


async def remind_send_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Iltimos, rasm (selfi) yuboring — matn emas.")
    return PHOTO


# ─── Hisobni bog'lash oqimi ──────────────────────────────────────────────────

async def receive_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    contact = update.message.contact
    # Faqat foydalanuvchining o'z kontakti qabul qilinadi (boshqa birovning
    # vizitkasini ulashishi bilan hisob bog'lanib qolmasligi uchun).
    if contact.user_id and contact.user_id != update.effective_user.id:
        await update.message.reply_text("Iltimos, faqat o'zingizning telefon raqamingizni yuboring.", reply_markup=_CONTACT_KEYBOARD)
        return CONTACT

    verified_phone = _clean_phone(contact.phone_number)
    if len(verified_phone) < 10:
        await update.message.reply_text("Telefon raqamini o'qib bo'lmadi. Qaytadan urinib ko'ring:", reply_markup=_CONTACT_KEYBOARD)
        return CONTACT

    context.user_data["verified_phone"] = verified_phone
    await update.message.reply_text(
        "🔑 Endi yangi parolingizni o'rnating (kamida 4 belgi):",
        reply_markup=ReplyKeyboardRemove(),
    )
    return NEW_PASSWORD_LINK


async def remind_use_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Foydalanuvchi qo'lda matn yozsa — qabul qilinmaydi, faqat tugma orqali."""
    await update.message.reply_text(
        "Iltimos, telefon raqamingizni qo'lda yozmang — pastdagi tugmani bosib yuboring:",
        reply_markup=_CONTACT_KEYBOARD,
    )
    return CONTACT


async def receive_new_password_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    new_password = update.message.text
    await _try_delete(update)

    if len(new_password) < 4:
        await update.message.reply_text("Parol juda qisqa. Kamida 4 belgidan iborat parol kiriting:")
        return NEW_PASSWORD_LINK

    token          = context.user_data.get("token", "")
    verified_phone = context.user_data.get("verified_phone", "")
    photo_base64   = context.user_data.get("photo_base64")
    user = update.effective_user
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{BACKEND_URL}/bot/link-account",
                headers=_HEADERS,
                json={
                    "token": token,
                    "verified_phone": verified_phone,
                    "new_password": new_password,
                    "photo_base64": photo_base64,
                    "telegram_id": user.id,
                    "telegram_username": user.username,
                },
            )
        data = resp.json()
    except Exception:
        log.exception("link-account so'rovida xatolik")
        await update.message.reply_text("⚠️ Serverga ulanishda xatolik yuz berdi. Birozdan so'ng qayta urinib ko'ring.")
        return ConversationHandler.END

    if data.get("ok"):
        await update.message.reply_text(
            f"✅ Tabriklaymiz, {data.get('full_name', '')}!\n"
            "Hisobingiz Telegramga bog'landi.\n\n"
            f"📱 Login (telefon): {data.get('phone', verified_phone)}\n"
            f"🔑 Parol: {new_password}"
        )
    else:
        await update.message.reply_text(f"❌ {data.get('detail', 'Xatolik yuz berdi')}.")

    context.user_data.clear()
    return ConversationHandler.END


# ─── Parolni o'zgartirish oqimi (allaqachon bog'langan xodim uchun) ──────────

async def receive_new_password_reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    new_password = update.message.text
    await _try_delete(update)

    if len(new_password) < 4:
        await update.message.reply_text("Parol juda qisqa. Kamida 4 belgidan iborat parol kiriting:")
        return NEW_PASSWORD_RESET

    user = update.effective_user
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{BACKEND_URL}/bot/reset-password",
                headers=_HEADERS,
                json={"telegram_id": user.id, "new_password": new_password},
            )
        data = resp.json()
    except Exception:
        log.exception("reset-password so'rovida xatolik")
        await update.message.reply_text("⚠️ Serverga ulanishda xatolik yuz berdi. Birozdan so'ng qayta urinib ko'ring.")
        return ConversationHandler.END

    if data.get("ok"):
        await update.message.reply_text(
            "✅ Parolingiz muvaffaqiyatli yangilandi!\n\n"
            f"📱 Login (telefon): {data.get('phone')}\n"
            f"🔑 Parol: {new_password}"
        )
    else:
        await update.message.reply_text(
            f"❌ {data.get('detail', 'Xatolik yuz berdi')}.\n\n"
            "Avval CRM profilingizdagi \"Telefon va parolni tasdiqlash\" tugmasi orqali hisobingizni bog'lang."
        )

    context.user_data.clear()
    return ConversationHandler.END


# ─── Har kuni 09:01'da avtomatik davomat eslatmasi ────────────────────────────

async def send_daily_attendance_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Har kuni ertalab soat 09:01 (UTC+5) — 'Ishga keldim' bosmagan xodimlarning
    har biriga shaxsan, va guruhga umumiy ro'yxat sifatida xabar yuboradi."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{BACKEND_URL}/bot/attendance-reminder", headers=_HEADERS)
        data = resp.json()
    except Exception:
        log.exception("attendance-reminder ma'lumotini olishda xatolik")
        return

    if not data.get("count"):
        log.info("Bugun dam olish/bayram kuni yoki barcha faol xodimlar 'Ishga keldim' bosgan — eslatma yuborilmadi.")
        return

    personal_text = ("⏰ Assalomu alaykum! Bugun hali ‘Ishga keldim’ tugmasini bosmadingiz. Iltimos, tizimga kirib "
                     "belgilang yoki shu yerda jonli lokatsiya yuboring 👇")
    for emp in data.get("personal", []):
        try:
            await context.bot.send_message(chat_id=emp["telegram_id"], text=personal_text, reply_markup=KELDIM_KEYBOARD)
        except TelegramError:
            log.warning("Shaxsiy eslatma yuborilmadi: %s (telegram_id=%s)", emp.get("full_name"), emp.get("telegram_id"))

    if TELEGRAM_CHAT_ID:
        try:
            date_obj = dt.datetime.strptime(data["date"], "%Y-%m-%d")
            image_bytes = build_reminder_image(
                date_str=date_obj.strftime("%d-%m-%Y"),
                weekday=_WEEKDAYS_UZ[date_obj.weekday()],
                count=data.get("count", 0),
                names=data.get("names", []),
            )
            await context.bot.send_photo(chat_id=TELEGRAM_CHAT_ID, photo=image_bytes)
        except Exception:
            log.exception("Guruhga eslatma rasmi yuborilmadi")
    else:
        log.warning("TELEGRAM_CHAT_ID sozlanmagan — guruhga eslatma yuborilmadi")


# ─── Davomat arizasi: inline "Tasdiqlash" / "Rad etish" tugmalari ─────────────

async def attendance_note_decision(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """callback_data: "an:<note_id>:<bosqich>:<a|r>". Qaror backendda (saytdagi
    bilan bir xil mantiq) qabul qilinadi; xabarlarni tahrirlash va keyingi
    bosqichga yuborishni ham backend bajaradi — bu yerda faqat javob beramiz."""
    q = update.callback_query
    try:
        _, note_id, stage, action = q.data.split(":")
        payload = {"telegram_id": q.from_user.id, "note_id": int(note_id),
                   "stage": stage, "approve": action == "a"}
    except (ValueError, AttributeError):
        await q.answer("Noto'g'ri tugma", show_alert=True)
        return
    if action == "r":
        # Rad etishda sabab majburiy — avval turini tanlaydi, keyin sababni yozadi
        await q.answer()
        await q.message.reply_text(
            "❌ <b>Rad etish</b>\n\nTanlang:\n"
            "• <b>Rad etish</b> — ariza darhol «Sababsiz» bo'ladi\n"
            "• <b>Hujjat so'rash</b> — xodim asos hujjat/rasm yuklaydi, keyin qayta qaror qilasiz",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Rad etish", callback_data=f"ar:{note_id}:{stage}:r"),
                 InlineKeyboardButton("📎 Hujjat so'rash", callback_data=f"ar:{note_id}:{stage}:d")],
                [InlineKeyboardButton("↩️ Bekor qilish", callback_data=f"ar:{note_id}:{stage}:x")],
            ]),
        )
        return
    await _send_note_review(q, payload)


async def _send_note_review(q, payload: dict) -> dict | None:
    """Qarorni backendga yuboradi va callback'ga javob beradi."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{BACKEND_URL}/bot/attendance-notes/review", json=payload, headers=_HEADERS)
        data = resp.json()
    except Exception:
        log.exception("attendance-notes/review xatosi")
        await q.answer("Server bilan bog'lanib bo'lmadi. Keyinroq urinib ko'ring.", show_alert=True)
        return None
    if data.get("ok"):
        await q.answer(data.get("message") or "Qabul qilindi")
    else:
        await q.answer(data.get("message") or "Xatolik", show_alert=True)
        # Bosqich allaqachon yopilgan bo'lsa — eski tugmalarni olib tashlaymiz
        if "allaqachon" in (data.get("message") or ""):
            try:
                await q.edit_message_reply_markup(reply_markup=None)
            except TelegramError:
                pass
    return data


async def note_reject_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """callback_data: "ar:<note_id>:<bosqich>:<r|d|x>" — rad etish turi tanlandi;
    keyingi matnli xabar sabab sifatida olinadi (note_reason_text)."""
    q = update.callback_query
    try:
        _, note_id, stage, mode = q.data.split(":")
    except (ValueError, AttributeError):
        await q.answer("Noto'g'ri tugma", show_alert=True)
        return
    await q.answer()
    if mode == "x":
        context.user_data.pop("note_reject", None)
        try:
            await q.message.delete()
        except TelegramError:
            await q.edit_message_text("↩️ Bekor qilindi")
        return
    context.user_data["note_reject"] = {"note_id": int(note_id), "stage": stage, "doc": mode == "d"}
    await q.edit_message_text(
        ("📎 <b>Hujjat so'rash</b>\n\n✍️ Xodimdan qanday hujjat kerakligini yozing "
         "(masalan: <i>shifokor ko'rigi ma'lumotnomasini rasmga olib yuboring</i>):") if mode == "d"
        else "❌ <b>Rad etish</b>\n\n✍️ Rad etish sababini yozing:",
        parse_mode="HTML",
    )


async def note_reason_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Rad etish / hujjat so'rash sababi (note_reject_mode'dan keyingi matn)."""
    pending = context.user_data.get("note_reject")
    msg = update.effective_message
    if not pending or msg is None or msg.chat.type != "private":
        return
    reason = (msg.text or "").strip()
    if len(reason) < 3:
        await msg.reply_text("Sababni to'liqroq yozing.")
        return
    context.user_data.pop("note_reject", None)
    payload = {"telegram_id": update.effective_user.id, "note_id": pending["note_id"], "stage": pending["stage"],
               "approve": False, "comment": reason, "request_doc": pending["doc"]}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{BACKEND_URL}/bot/attendance-notes/review", json=payload, headers=_HEADERS)
        data = resp.json()
    except Exception:
        log.exception("attendance-notes/review xatosi")
        await msg.reply_text("Server bilan bog'lanib bo'lmadi. Keyinroq urinib ko'ring.")
        return
    await msg.reply_text(data.get("message") or ("Qabul qilindi" if data.get("ok") else "Xatolik"))


# ─── Xodim: kadr so'ragan asos hujjatni yuklash ──────────────────────────────

PROOF_MAX = 5 * 1024 * 1024


async def note_proof_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """callback_data: "nd:<note_id>" — "📎 Hujjat yuklash" tugmasi."""
    q = update.callback_query
    try:
        note_id = int(q.data.split(":")[1])
    except (ValueError, IndexError, AttributeError):
        await q.answer("Noto'g'ri tugma", show_alert=True)
        return
    context.user_data["proof_note"] = note_id
    await q.answer()
    await q.message.reply_text(
        "📎 Hujjat yoki rasmni shu chatga yuboring (5 MB gacha).\n"
        "Izoh bo'lsa — rasm/fayl ostiga (caption) yozing."
    )


async def note_proof_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Xodim rasm yoki hujjat yubordi — hujjat so'ralgan arizasiga asos sifatida biriktiriladi."""
    msg = update.effective_message
    if msg is None or msg.chat.type != "private":
        return
    if msg.photo:
        tg_file_ref, name, size = msg.photo[-1], f"rasm_{dt.datetime.now(TZ_UZ):%Y%m%d_%H%M%S}.jpg", msg.photo[-1].file_size
    elif msg.document:
        tg_file_ref, name, size = msg.document, msg.document.file_name or "hujjat", msg.document.file_size
    else:
        return
    if size and size > PROOF_MAX:
        await msg.reply_text("❌ Fayl hajmi 5 MB dan oshmasligi kerak.")
        return
    try:
        f = await tg_file_ref.get_file()
        raw = bytes(await f.download_as_bytearray())
    except TelegramError:
        log.exception("Asos faylini yuklab bo'lmadi")
        await msg.reply_text("❌ Faylni olib bo'lmadi. Qayta yuboring.")
        return
    payload = {"telegram_id": update.effective_user.id, "note_id": context.user_data.get("proof_note"),
               "file_name": name, "file_data": base64.b64encode(raw).decode(), "text": msg.caption}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(f"{BACKEND_URL}/bot/attendance-notes/proof", json=payload, headers=_HEADERS)
        data = resp.json()
    except Exception:
        log.exception("attendance-notes/proof xatosi")
        await msg.reply_text("Server bilan bog'lanib bo'lmadi. Keyinroq urinib ko'ring.")
        return
    if data.get("ok"):
        context.user_data.pop("proof_note", None)
    await msg.reply_text(data.get("message") or ("Qabul qilindi" if data.get("ok") else "Xatolik"))


async def correction_decision(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """callback_data: "dc:<ok|no>:<tuzatish_id>" — zamdirektor kadr to'g'rilagan
    kelish vaqtini tasdiqlaydi yoki bekor qiladi. Qaror va xabarlarni yangilash backendda."""
    q = update.callback_query
    try:
        _, action, corr_id = q.data.split(":")
        payload = {"telegram_id": q.from_user.id, "correction_id": int(corr_id), "approve": action == "ok"}
    except (ValueError, AttributeError):
        await q.answer("Noto'g'ri tugma", show_alert=True)
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{BACKEND_URL}/bot/attendance-corrections/review", json=payload, headers=_HEADERS)
        data = resp.json()
    except Exception:
        log.exception("attendance-corrections/review xatosi")
        await q.answer("Server bilan bog'lanib bo'lmadi. Keyinroq urinib ko'ring.", show_alert=True)
        return
    await q.answer(data.get("message") or ("Qabul qilindi" if data.get("ok") else "Xatolik"), show_alert=not data.get("ok"))
    if not data.get("ok") and "allaqachon" in (data.get("message") or ""):
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except TelegramError:
            pass


# ─── "Ishga keldim" — jonli lokatsiya orqali ─────────────────────────────────

KELDIM_HELP = (
    "📍 <b>Ishga keldim — jonli lokatsiya orqali</b>\n\n"
    "1. Shu chatda 📎 (biriktirish) tugmasini bosing\n"
    "2. «Joylashuv» → <b>«Jonli joylashuvni ulashish»</b> ni tanlang (15 daqiqa yetarli)\n"
    "3. Ish joyi hududida bo'lsangiz — kelgan vaqtingiz darhol yoziladi\n\n"
    "ℹ️ Oddiy (bir martalik) yoki forward qilingan lokatsiya qabul qilinmaydi. "
    "Yo'lda yoqib qo'ysangiz — hududga kirgan paytingiz yoziladi."
)


KELDIM_KEYBOARD = InlineKeyboardMarkup([[InlineKeyboardButton("📍 Ishga keldim", callback_data="keldim")]])
KELDIM_VIDEO = os.path.join(os.path.dirname(__file__), "assets", "keldim.mp4")
_keldim_file_id: str | None = None   # birinchi yuborilgandan keyin Telegram file_id qayta ishlatiladi


async def send_keldim_help(message) -> None:
    """Jonli lokatsiya yuborish yo'riqnomasi — animatsiya (ovozsiz mp4 = GIF) + matn."""
    global _keldim_file_id
    try:
        if _keldim_file_id:
            await message.reply_animation(animation=_keldim_file_id, caption=KELDIM_HELP, parse_mode="HTML")
            return
        with open(KELDIM_VIDEO, "rb") as f:
            sent = await message.reply_animation(animation=f, caption=KELDIM_HELP, parse_mode="HTML",
                                                 width=432, height=960, filename="keldim.mp4")
        if sent.animation:
            _keldim_file_id = sent.animation.file_id
        elif sent.video:
            _keldim_file_id = sent.video.file_id
    except Exception:
        log.exception("Yo'riqnoma animatsiyasi yuborilmadi — matn yuboriladi")
        await message.reply_text(KELDIM_HELP, parse_mode="HTML")


async def keldim_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_keldim_help(update.effective_message)


async def keldim_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """"📍 Ishga keldim" inline tugmasi — jonli lokatsiyani tugma orqali so'rab
    bo'lmaydi (Telegram ruxsat bermaydi), shuning uchun yo'riqnoma yuboramiz."""
    q = update.callback_query
    await q.answer("Jonli lokatsiya yuboring 📍")
    await send_keldim_help(q.message)


async def live_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Lokatsiya xabari (yangi yoki jonli lokatsiya yangilanishi — edited_message).
    Tekshiruv backendda: jonlimi, forward emasmi, yangimi, aniqligi, hududdami."""
    msg = update.effective_message
    if msg is None or msg.location is None or msg.chat.type != "private":
        return
    loc = msg.location
    is_update = update.edited_message is not None
    sent = msg.edit_date if (is_update and msg.edit_date) else msg.date
    forwarded = bool(getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None))
    payload = {
        "telegram_id": update.effective_user.id,
        "latitude": loc.latitude, "longitude": loc.longitude,
        "live_period": loc.live_period, "horizontal_accuracy": loc.horizontal_accuracy,
        "sent_at": int(sent.timestamp()), "is_forwarded": forwarded, "is_update": is_update,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{BACKEND_URL}/bot/attendance/live-location", json=payload, headers=_HEADERS)
        data = resp.json()
    except Exception:
        log.exception("attendance/live-location xatosi")
        if not is_update:
            await msg.reply_text("Server bilan bog'lanib bo'lmadi. Birozdan so'ng qayta urinib ko'ring.")
        return
    if data.get("reply"):
        await msg.reply_text(data.get("message") or "Qabul qilindi")


async def _set_commands(app: Application) -> None:
    """Bot menyusi (chap pastdagi "Menu" tugmasi)."""
    from telegram import BotCommand
    try:
        await app.bot.set_my_commands([
            BotCommand("start", "📍 Ishga keldim tugmasi"),
            BotCommand("keldim", "Jonli lokatsiya yuborish yo'riqnomasi"),
        ])
    except TelegramError:
        log.exception("Bot buyruqlari o'rnatilmadi")


def build_app() -> Application:
    app = ApplicationBuilder().token(BOT_TOKEN).post_init(_set_commands).build()

    app.job_queue.run_daily(
        send_daily_attendance_reminder,
        time=dt.time(hour=9, minute=1, tzinfo=TZ_UZ),
        # Har kuni ishga tushadi — bugun ish kunimi, backend hal qiladi
        # (/bot/attendance-reminder): dam olish va bayram kunlari bo'sh ro'yxat
        # qaytadi (eslatma yuborilmaydi), kadr kalendarda ish kuni deb belgilagan
        # shanba/yakshanba — oddiy ish kuni kabi eslatma yuboriladi.
        # (PTB 20.0+ da 0-6 = yakshanba—shanba.)
        days=(0, 1, 2, 3, 4, 5, 6),
        name="daily_attendance_reminder",
    )

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            PHOTO: [
                MessageHandler(filters.PHOTO, receive_photo),
                MessageHandler(filters.TEXT & ~filters.COMMAND, remind_send_photo),
            ],
            CONTACT: [
                MessageHandler(filters.CONTACT, receive_contact),
                MessageHandler(filters.TEXT & ~filters.COMMAND, remind_use_button),
            ],
            NEW_PASSWORD_LINK:  [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_new_password_link)],
            NEW_PASSWORD_RESET: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_new_password_reset)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(attendance_note_decision, pattern=r"^an:"))
    app.add_handler(CallbackQueryHandler(note_reject_mode, pattern=r"^ar:"))
    app.add_handler(CallbackQueryHandler(note_proof_button, pattern=r"^nd:"))
    # Selfi (ro'yxatdan o'tish) suhbati yuqorida — u faol bo'lsa rasmni o'zi oladi
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & (filters.PHOTO | filters.Document.ALL), note_proof_file))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, note_reason_text))
    app.add_handler(CallbackQueryHandler(correction_decision, pattern=r"^dc:"))
    app.add_handler(CommandHandler("keldim", keldim_help))
    app.add_handler(CallbackQueryHandler(keldim_button, pattern=r"^keldim$"))
    # Yangi lokatsiya xabari ham, jonli lokatsiya yangilanishi (edited_message) ham
    app.add_handler(MessageHandler(filters.LOCATION, live_location))
    return app


if __name__ == "__main__":
    log.info("add_account_bot ishga tushmoqda...")
    build_app().run_polling(allowed_updates=Update.ALL_TYPES)
