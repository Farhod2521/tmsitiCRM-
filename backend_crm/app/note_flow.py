"""Davomat arizalari (AttendanceNote) tasdiqlash oqimi va Telegram xabarlari.

Bosqichlar:
  Kim yozmasin (oddiy xodim ham, bo'lim boshlig'i ham) — ariza to'g'ridan-to'g'ri
  kadrga tushadi: kutilmoqda -> (kadr) -> sababli | sababsiz.
  Bo'lim boshlig'i bosqichi yo'q: kadr qaror qilgach, oddiy xodimning bo'lim
  boshlig'iga Telegram'da faqat MA'LUMOT uchun xabar boradi (tugmalarsiz).
  Zamdirektor bosqichi ham yo'q — kadr tasdiqlasa darhol "sababli".
  ("bolim_kutilmoqda" / "kadr_tasdiqladi" — faqat eski arizalarda uchraydi.)

Rad etish: kadr sabab yozadi. "Hujjat so'rash" tanlansa ariza yakunlanmaydi —
"hujjat_kutilmoqda" bo'ladi, xodimga (sayt + Telegram, "Hujjat yuklash" tugmasi)
xabar boradi; xodim asos hujjat/rasm yuklagach ariza yana "kutilmoqda" bo'lib
kadrga qaytadi (asos bilan birga) va kadr tasdiqlaydi yoki rad etadi.

Har bosqichda ko'rib chiquvchilarga Telegram'da inline tugmali (Tasdiqlash /
Rad etish) xabar yuboriladi. Bosqich saytda yoki botda yakunlansa — o'sha
bosqichning barcha xabarlari tahrirlanadi: tugmalar olib tashlanib, kim va
qanday qaror qilgani yoziladi, keyingi bosqich ko'rib chiquvchilariga yangi
xabar yuboriladi. Yakuniy natija ariza muallifiga ham yuboriladi.
"""
import logging
from datetime import datetime, timedelta, timezone
from html import escape as _escape
from sqlalchemy.orm import Session
from . import models
from .database import SessionLocal
from .telegram import telegram_api

log = logging.getLogger("note_flow")

R = models.RoleEnum
HEAD_ROLES = {R.bolim_boshligi, R.boshqarma_boshligi}
ADMIN_REVIEW_ROLES = {R.superadmin, R.direktor, R.zamdirektor}
PENDING = ("bolim_kutilmoqda", "kutilmoqda", "kadr_tasdiqladi")
DOC_WAIT = "hujjat_kutilmoqda"   # kadr asos hujjat so'radi — xodim yuklashi kutilmoqda

_TZ_UZ = timezone(timedelta(hours=5))

NOTE_TYPE = {
    "kechikish": ("⏰", "Kechikaman"),
    "kelmaslik": ("🚫", "Kelmayman"),
    "obyektda":  ("📍", "Obyektga chiqdim"),
    "ruxsat":    ("🚪", "Ruxsat so'rayman"),
}
STAGE_TITLE = {
    "bolim_kutilmoqda": "Bo'lim boshlig'i",
    "kutilmoqda":       "Kadrlar bo'limi",
    "kadr_tasdiqladi":  "Direktor o'rinbosari",
}


def escape(s: str) -> str:
    """Telegram HTML uchun: faqat & < > (apostrof "bo'lim" o'zgarmasin)."""
    return _escape(s, quote=False)


class ReviewError(Exception):
    pass


# ── Kim ko'rib chiqadi ────────────────────────────────────────────────────────

def dept_heads(db: Session, emp: models.Employee) -> list[models.Employee]:
    """Xodim bo'limining boshlig'i(lari). is_active BU YERDA TEKSHIRILMAYDI —
    u "ball/statistikada hisoblanadi" belgisi (ta'til, bolnichniyda false),
    hisob faolligi emas; boshliq tizimga kiradi va arizani tasdiqlay oladi."""
    if not emp.department_id:
        return []
    return (
        db.query(models.Employee)
        .filter(
            models.Employee.department_id == emp.department_id,
            models.role_filter(*HEAD_ROLES),
            models.Employee.id != emp.id,
        )
        .all()
    )


def initial_status(db: Session, author: models.Employee) -> str:
    """Barcha arizalar to'g'ridan-to'g'ri kadrga tushadi."""
    return "kutilmoqda"


def can_review(actor: models.Employee, note: models.AttendanceNote) -> bool:
    st = note.review_status
    if actor.id == note.employee_id:
        return False
    if st == "bolim_kutilmoqda":
        return actor.has_role(R.superadmin) or (
            actor.has_role(*HEAD_ROLES) and note.employee is not None
            and actor.department_id == note.employee.department_id
        )
    if st == "kutilmoqda":
        return actor.has_role(R.kadr)
    if st == "kadr_tasdiqladi":   # eski arizalar — kadr ham yakunlay oladi
        return actor.has_role(R.kadr, *ADMIN_REVIEW_ROLES)
    return False


def stage_reviewers(db: Session, note: models.AttendanceNote) -> list[models.Employee]:
    st = note.review_status
    if st == "bolim_kutilmoqda":
        return dept_heads(db, note.employee) if note.employee else []
    q = db.query(models.Employee).filter(models.Employee.id != note.employee_id)
    if st == "kutilmoqda":
        return q.filter(models.role_filter(R.kadr)).all()
    if st == "kadr_tasdiqladi":
        return q.filter(models.role_filter(R.zamdirektor)).all()
    return []


def reroute_to_kadr(db: Session) -> list[int]:
    """Eski oqim bilan bo'lim boshlig'ida qolib ketgan ("bolim_kutilmoqda")
    arizalarni kadrga o'tkazadi. O'tkazilgan arizalar id'larini beradi
    (Telegram fonda: after_reroute)."""
    notes = (
        db.query(models.AttendanceNote)
        .filter(models.AttendanceNote.review_status == "bolim_kutilmoqda")
        .all()
    )
    moved = []
    for n in notes:
        n.review_status = "kutilmoqda"
        moved.append(n.id)
    if moved:
        db.commit()
        log.info("Bo'lim boshlig'idan kadrga o'tkazilgan arizalar: %s", moved)
    return moved


# ── Qaror ─────────────────────────────────────────────────────────────────────

def needs_zamdirektor(note: models.AttendanceNote) -> bool:
    """Zamdirektor bosqichi olib tashlangan — barcha arizalar kadr tasdiqlasa yakunlanadi.
    (Eski "kadr_tasdiqladi" holatidagi arizalar hali ham yopilishi mumkin — can_review.)"""
    return False


def apply_review(db: Session, note: models.AttendanceNote, actor: models.Employee, approve: bool,
                 comment: str | None = None, request_doc: bool = False) -> str:
    """Joriy bosqich bo'yicha qaror; commit qiladi. Avvalgi bosqichni qaytaradi.
    Rad etishda (va hujjat so'rashda) sabab majburiy. request_doc=True — rad
    etmasdan xodimdan asos hujjat/rasm so'raladi ("hujjat_kutilmoqda")."""
    if note.review_status == DOC_WAIT:
        raise ReviewError("Xodimdan hujjat kutilmoqda — u yuklagach qaror qilasiz")
    if note.review_status not in PENDING:
        raise ReviewError("Bu ariza allaqachon ko'rib chiqilgan")
    if not can_review(actor, note):
        raise ReviewError("Bu bosqichda sizda ruxsat yo'q")
    comment = (comment or "").strip() or None
    if not approve and not comment:
        raise ReviewError("Hujjat so'rash sababini yozing" if request_doc else "Rad etish sababini yozing")
    prev = note.review_status
    now = datetime.utcnow()
    if request_doc and not approve:
        note.doc_request_comment = comment
        note.doc_requested_by, note.doc_requested_at = actor.id, now
        note.review_status = DOC_WAIT
        db.commit()
        db.refresh(note)
        return prev
    if not approve:
        note.review_comment = comment
    if prev == "bolim_kutilmoqda":
        note.bolim_by, note.bolim_at = actor.id, now
        note.review_status = "kutilmoqda" if approve else "sababsiz"
    elif prev == "kutilmoqda":
        note.reviewed_by, note.reviewed_at = actor.id, now
        if not approve:
            note.review_status = "sababsiz"
        else:
            note.review_status = "kadr_tasdiqladi" if needs_zamdirektor(note) else "sababli"
    else:
        note.zamdirektor_by, note.zamdirektor_at = actor.id, now
        note.review_status = "sababli" if approve else "sababsiz"
    db.commit()
    db.refresh(note)
    return prev


def submit_proof(db: Session, note: models.AttendanceNote, author: models.Employee,
                 name: str, ftype: str, b64: str, text: str | None) -> None:
    """Xodim so'ralgan asos hujjatni yukladi — ariza yana kadrga qaytadi."""
    if note.employee_id != author.id:
        raise ReviewError("Bu ariza sizniki emas")
    if note.review_status != DOC_WAIT:
        raise ReviewError("Bu arizaga hujjat so'ralmagan yoki allaqachon yuklangan")
    note.proof_file_name, note.proof_file_type, note.proof_file_b64 = name, ftype, b64
    note.proof_text = (text or "").strip() or None
    note.proof_at = datetime.utcnow()
    note.review_status = "kutilmoqda"
    db.commit()
    db.refresh(note)


# ── Telegram xabari ───────────────────────────────────────────────────────────

def _d(s: str) -> str:
    y, m, d = s.split("-")
    return f"{d}.{m}.{y}"


def _hm(dt: datetime | None) -> str:
    if not dt:
        return ""
    return dt.replace(tzinfo=timezone.utc).astimezone(_TZ_UZ).strftime("%d.%m %H:%M")


def _progress(note: models.AttendanceNote) -> list[str]:
    """Bosqichlar holati: ✅ tasdiqlagan, ❌ rad etgan, ⏳ hozir kutilmoqda, ▫️ navbatda."""
    has_bolim = note.bolim_by is not None or note.review_status == "bolim_kutilmoqda"
    steps = [("bolim_kutilmoqda", note.bolim_reviewer, note.bolim_at)] if has_bolim else []
    steps += [("kutilmoqda", note.reviewer, note.reviewed_at)]
    if needs_zamdirektor(note) or note.zamdirektor_by is not None or note.review_status == "kadr_tasdiqladi":
        steps.append(("kadr_tasdiqladi", note.zamdirektor_reviewer, note.zamdirektor_at))
    rejected = note.review_status == "sababsiz"
    lines, stopped = [], False
    for i, (stage, who, at) in enumerate(steps):
        title = STAGE_TITLE[stage]
        if stopped:
            lines.append(f"▫️ {title}")
        elif who is not None:
            last_decider = i == len(steps) - 1 or steps[i + 1][1] is None
            if rejected and last_decider:
                lines.append(f"❌ {title}: <b>{escape(who.full_name)}</b> rad etdi · {_hm(at)}")
                stopped = True
            else:
                lines.append(f"✅ {title}: <b>{escape(who.full_name)}</b> · {_hm(at)}")
        elif note.review_status == stage:
            lines.append(f"⏳ {title}: <i>kutilmoqda</i>")
            stopped = True
        elif note.review_status == DOC_WAIT and stage == "kutilmoqda":
            lines.append(f"📎 {title}: <i>xodimdan asos hujjat kutilmoqda</i>")
            stopped = True
        else:
            lines.append(f"▫️ {title}")
    return lines


def note_text(note: models.AttendanceNote, footer: str = "") -> str:
    emp = note.employee
    icon, label = NOTE_TYPE.get(note.note_type, ("📝", note.note_type))
    dept = emp.department.name if emp and emp.department else None
    lines = [
        "📝 <b>DAVOMAT ARIZASI</b>",
        "",
        f"👤 <b>{escape(emp.full_name if emp else '—')}</b>",
    ]
    sub = " · ".join(x for x in [dept, emp.position if emp else None] if x)
    if sub:
        lines.append(f"🏢 {escape(sub)}")
    lines += ["", f"{icon} <b>{label}</b>"]
    lines.append(f"📅 {_d(note.date_from)}" + (f" — {_d(note.date_to)}" if note.date_to != note.date_from else ""))
    if note.note_type == "kechikish" and note.expected_time:
        lines.append(f"🕘 Taxminan <b>{escape(note.expected_time)}</b> da keladi")
    if note.note_type in ("obyektda", "ruxsat") and (note.object_time_from or note.object_time_to):
        lines.append(f"🕘 {escape(note.object_time_from or '—')} — {escape(note.object_time_to or '—')}")
    if note.text:
        lines.append(f"💬 <i>{escape(note.text)}</i>")
    if note.note_type == "obyektda" and note.object_latitude is not None and note.object_longitude is not None:
        lines.append(f'🗺 <a href="https://www.google.com/maps?q={note.object_latitude},{note.object_longitude}">Xaritada ko\'rish</a>')
    if note.doc_requested_by is not None:
        who = note.doc_requester.full_name if note.doc_requester else "Kadrlar bo'limi"
        lines += ["", f"📎 <b>Hujjat so'raldi</b> — {escape(who)} · {_hm(note.doc_requested_at)}"]
        if note.doc_request_comment:
            lines.append(f"💬 <i>{escape(note.doc_request_comment)}</i>")
        if note.proof_at:
            lines.append(f"📄 <b>Asos yuklandi</b> · {_hm(note.proof_at)}"
                         + (f" — {escape(note.proof_file_name)}" if note.proof_file_name else ""))
            if note.proof_text:
                lines.append(f"💬 <i>{escape(note.proof_text)}</i>")
    if note.review_status == "sababsiz" and note.review_comment:
        lines += ["", f"❌ <b>Rad etish sababi:</b> <i>{escape(note.review_comment)}</i>"]
    lines += ["", "━━━━━━━━━━━━━━━", *_progress(note)]
    if footer:
        lines += ["", footer]
    return "\n".join(lines)


def _keyboard(note: models.AttendanceNote) -> dict:
    st = note.review_status
    return {"inline_keyboard": [[
        {"text": "✅ Tasdiqlash", "callback_data": f"an:{note.id}:{st}:a"},
        {"text": "❌ Rad etish",  "callback_data": f"an:{note.id}:{st}:r"},
    ]]}


def _notify_stage(db: Session, note: models.AttendanceNote) -> None:
    reviewers = stage_reviewers(db, note)
    if not reviewers:
        log.warning("Ariza #%s (%s): ko'rib chiquvchi topilmadi", note.id, note.review_status)
    file_id = proof_id = None   # fayllar birinchi ko'rib chiquvchiga yuklanadi, qolganlarga nusxasi
    for emp in reviewers:
        if not emp.telegram_id:
            log.warning("Ariza #%s (%s): %s Telegram'ga bog'lanmagan — xabar yuborilmadi",
                        note.id, note.review_status, emp.full_name)
            continue
        res = telegram_api("sendMessage", {
            "chat_id": emp.telegram_id,
            "text": note_text(note, "👇 <b>Qaroringizni tanlang:</b>"),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "reply_markup": _keyboard(note),
        })
        if not res or not res.get("message_id"):
            log.warning("Ariza #%s: %s ga Telegram xabari yuborilmadi", note.id, emp.full_name)
        else:
            log.info("Ariza #%s (%s): %s ga Telegram xabari yuborildi", note.id, note.review_status, emp.full_name)
            db.add(models.AttendanceNoteTgMessage(
                note_id=note.id, stage=note.review_status, employee_id=emp.id,
                chat_id=emp.telegram_id, message_id=res["message_id"],
            ))
            if note.file_b64:
                import base64
                from .telegram import telegram_send_file, file_id_of
                fres = telegram_send_file(emp.telegram_id, note.file_name or "fayl",
                                          b"" if file_id else base64.b64decode(note.file_b64),
                                          note.file_type or "application/octet-stream",
                                          caption=f"📎 Ariza fayli — {escape(note.employee.full_name if note.employee else '')}",
                                          reply_to=res["message_id"], file_id=file_id)
                file_id = file_id or file_id_of(fres)
                if not fres:
                    log.warning("Ariza #%s: %s ga fayl yuborilmadi", note.id, emp.full_name)
            if note.proof_file_b64:
                import base64
                from .telegram import telegram_send_file, file_id_of
                pres = telegram_send_file(emp.telegram_id, note.proof_file_name or "asos",
                                          b"" if proof_id else base64.b64decode(note.proof_file_b64),
                                          note.proof_file_type or "application/octet-stream",
                                          caption=f"📄 Asos hujjat — {escape(note.employee.full_name if note.employee else '')}",
                                          reply_to=res["message_id"], file_id=proof_id)
                proof_id = proof_id or file_id_of(pres)
                if not pres:
                    log.warning("Ariza #%s: %s ga asos fayli yuborilmadi", note.id, emp.full_name)
    db.commit()


def _close_stage(db: Session, note: models.AttendanceNote, stage: str, actor: models.Employee,
                 approved: bool, source: str, doc: bool = False) -> None:
    msgs = (
        db.query(models.AttendanceNoteTgMessage)
        .filter(models.AttendanceNoteTgMessage.note_id == note.id,
                models.AttendanceNoteTgMessage.stage == stage,
                models.AttendanceNoteTgMessage.closed.is_(False))
        .all()
    )
    via = "Telegram orqali" if source == "bot" else "saytda"
    for m in msgs:
        if doc:
            footer = ("📎 <b>Siz hujjat so'radingiz</b> — xodim yuklagach qayta yuboriladi" if m.employee_id == actor.id
                      else f"📎 <b>Hujjat so'raldi</b> — {escape(actor.full_name)} ({via})")
        elif m.employee_id == actor.id:
            footer = "✅ <b>Siz tasdiqladingiz</b>" if approved else "❌ <b>Siz rad etdingiz</b>"
        else:
            footer = (f"✅ <b>Tasdiqlandi</b> — {escape(actor.full_name)} ({via})" if approved
                      else f"❌ <b>Rad etildi</b> — {escape(actor.full_name)} ({via})")
        telegram_api("editMessageText", {
            "chat_id": m.chat_id, "message_id": m.message_id,
            "text": note_text(note, footer), "parse_mode": "HTML",
            "disable_web_page_preview": True,
        })
        m.closed = True
    db.commit()


def _notify_heads_info(db: Session, note: models.AttendanceNote, actor: models.Employee, approved: bool) -> None:
    """Kadr qaror qilgach — oddiy xodimning bo'lim boshlig'i(lari)ga faqat
    ma'lumot uchun xabar (tugmalarsiz). Bo'lim boshlig'ining o'z arizasida yuborilmaydi."""
    emp = note.employee
    if not emp or emp.has_role(*HEAD_ROLES):
        return
    footer = (f"ℹ️ <i>Ma'lumot uchun</i>\n" +
              (f"✅ <b>Kadrlar bo'limi ruxsat berdi</b> — {escape(actor.full_name)}" if approved
               else f"❌ <b>Kadrlar bo'limi rad etdi</b> — {escape(actor.full_name)}"))
    for head in dept_heads(db, emp):
        if not head.telegram_id:
            log.warning("Ariza #%s: bo'lim boshlig'i %s Telegram'ga bog'lanmagan — ma'lumot xabari yuborilmadi",
                        note.id, head.full_name)
            continue
        telegram_api("sendMessage", {
            "chat_id": head.telegram_id, "text": note_text(note, footer),
            "parse_mode": "HTML", "disable_web_page_preview": True,
        })


def _notify_author(note: models.AttendanceNote) -> None:
    emp = note.employee
    if not emp or not emp.telegram_id:
        return
    head = ("✅ <b>Arizangiz tasdiqlandi</b>" if note.review_status == "sababli"
            else "❌ <b>Arizangiz rad etildi</b>")
    telegram_api("sendMessage", {
        "chat_id": emp.telegram_id, "text": note_text(note, head),
        "parse_mode": "HTML", "disable_web_page_preview": True,
    })


def _notify_author_doc(note: models.AttendanceNote) -> None:
    """Kadr asos hujjat so'radi — xodimga "Hujjat yuklash" tugmali xabar."""
    emp = note.employee
    if not emp or not emp.telegram_id:
        log.warning("Ariza #%s: muallif Telegram'ga bog'lanmagan — hujjat so'rovi faqat saytda", note.id)
        return
    footer = ("📎 <b>Arizangiz bo'yicha asos hujjat so'raldi</b>\n"
              "Quyidagi tugmani bosing va hujjat yoki rasmni shu chatga yuboring "
              "(izohni rasm ostiga yozishingiz mumkin).\n"
              "Saytda: <i>Mening arizalarim → Hujjat yuklash</i>")
    telegram_api("sendMessage", {
        "chat_id": emp.telegram_id, "text": note_text(note, footer),
        "parse_mode": "HTML", "disable_web_page_preview": True,
        "reply_markup": {"inline_keyboard": [[{"text": "📎 Hujjat yuklash", "callback_data": f"nd:{note.id}"}]]},
    })


# ── Fon vazifalari (BackgroundTasks) — o'z sessiyasi bilan ────────────────────

def after_create(note_id: int) -> None:
    with SessionLocal() as db:
        note = db.get(models.AttendanceNote, note_id)
        if note and note.review_status in PENDING:
            _notify_stage(db, note)


def after_reroute(note_ids: list[int]) -> None:
    """Bo'lim boshliqlariga yuborilgan (endi eskirgan) tugmali xabarlarni yopib,
    arizani kadrlarga yuboradi."""
    with SessionLocal() as db:
        for nid in note_ids:
            note = db.get(models.AttendanceNote, nid)
            if not note or note.review_status != "kutilmoqda":
                continue
            for m in (db.query(models.AttendanceNoteTgMessage)
                      .filter(models.AttendanceNoteTgMessage.note_id == nid,
                              models.AttendanceNoteTgMessage.stage == "bolim_kutilmoqda",
                              models.AttendanceNoteTgMessage.closed.is_(False)).all()):
                telegram_api("editMessageText", {
                    "chat_id": m.chat_id, "message_id": m.message_id,
                    "text": note_text(note, "↪️ <b>Ariza kadrlar bo'limiga o'tkazildi</b> — endi ularning o'zi qaror qiladi"),
                    "parse_mode": "HTML", "disable_web_page_preview": True,
                })
                m.closed = True
            db.commit()
            _notify_stage(db, note)


def after_review(note_id: int, prev_stage: str, actor_id: int, approved: bool, source: str,
                 doc: bool = False) -> None:
    with SessionLocal() as db:
        note = db.get(models.AttendanceNote, note_id)
        actor = db.get(models.Employee, actor_id)
        if not note or not actor:
            return
        if doc:   # hujjat so'raldi — bosqich xabarlari yopiladi, xodimga so'rov
            _close_stage(db, note, prev_stage, actor, False, source, doc=True)
            if note.review_status == DOC_WAIT:
                _notify_author_doc(note)
            return
        _close_stage(db, note, prev_stage, actor, approved, source)
        if note.review_status in PENDING:
            _notify_stage(db, note)
        else:
            _notify_author(note)
            if prev_stage == "kutilmoqda":   # kadr qarori — bo'lim boshlig'iga ma'lumot
                _notify_heads_info(db, note, actor, approved)


def after_proof(note_id: int) -> None:
    """Xodim asos yukladi — ariza (asos bilan) yana kadrlarga tugmali xabar bo'lib boradi."""
    with SessionLocal() as db:
        note = db.get(models.AttendanceNote, note_id)
        if note and note.review_status in PENDING:
            _notify_stage(db, note)
