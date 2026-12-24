"""Oylik hisobot sahifasi: kim "qilgan ish hisoboti"ni topshirgan / topshirmagan
va topshirmaganlar ro'yxatini (bo'limlar bo'yicha rasm) Telegram guruhiga yuborish."""
import base64
import html
import os
import re
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_current_employee
from ..missing_reports_image import build_missing_reports_images
from ..telegram import telegram_send_photos
from ..utils_weeks import get_month_weeks, today_uz
from .reports import _MONTH_NAMES_UZ, _REPORT_VIEW_ROLES, _active_override

router = APIRouter(prefix="/reports/submissions", tags=["Hisobot topshirish holati"])

_R = models.RoleEnum
_S = models.EmployeeStatusEnum

# Hisobot talab qilinmaydiganlar — /reports/weekly/missing bilan bir xil qoida
_EXEMPT_STATUSES = {_S.otpuska, _S.dekret, _S.shafyor_farrosh}
_STATUS_LABELS = {
    _S.otpuska: "Mehnat ta'tilida",
    _S.dekret: "Dekretda",
    _S.shafyor_farrosh: "Texnik xodim",
    _S.xizmat_safarida: "Xizmat safarida",
    _S.oquv_tatilida: "O'quv ta'tilida",
    _S.mehnatga_layoqatsiz: "Bolnichniyda",
    _S.online: "Onlayn ishlaydi",
    _S.ish_haqisiz_tatil: "Ish haqisiz ta'tilda",
}


def _require_viewer(current: models.Employee = Depends(get_current_employee)) -> models.Employee:
    if current.role not in _REPORT_VIEW_ROLES:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")
    return current


def _check_period(year: int, month: int) -> None:
    if not (1 <= month <= 12 and 2000 <= year <= 2100):
        raise HTTPException(status_code=422, detail="Noto'g'ri oy")


def _plain(desc: Optional[str]) -> str:
    """CKEditor HTML → oddiy matn ("<p>&nbsp;</p>" bo'sh hisoblanadi)."""
    text = html.unescape(re.sub(r"<[^>]*>", " ", desc or ""))
    return re.sub(r"\s+", " ", text).strip()


def _has_description(desc: Optional[str]) -> bool:
    return bool(_plain(desc)) or "<img" in (desc or "")


def _exempt_reason(e: models.Employee) -> Optional[str]:
    if e.status in _EXEMPT_STATUSES or not e.is_active:
        return _STATUS_LABELS.get(e.status, "Faol emas")
    return None


def _periods(db: Session, emp_ids: List[int], year: int, month: int,
             full: bool = False) -> Dict[int, List[schemas.SubmissionPeriodOut]]:
    """Har bir xodim uchun oy davrlari (2026-oktabrdan — bitta: butun oy).
    Fayl tarkibi (base64) bazadan o'qilmaydi — faqat nomlari."""
    W, F = models.WeeklyReport, models.WeeklyReportFile
    reports = (
        db.query(W.id, W.employee_id, W.week, W.description, W.file_name, W.uploaded_at, W.ball)
        .filter(W.employee_id.in_(emp_ids), W.year == year, W.month == month)
        .all()
    )
    files: Dict[int, List[schemas.WeeklyReportFileOut]] = {}
    if reports:
        for f in (db.query(F.id, F.weekly_report_id, F.file_name, F.uploaded_at)
                  .filter(F.weekly_report_id.in_([r.id for r in reports]))
                  .order_by(F.uploaded_at, F.id)):
            files.setdefault(f.weekly_report_id, []).append(
                schemas.WeeklyReportFileOut(id=f.id, file_name=f.file_name, uploaded_at=f.uploaded_at))

    by_key = {(r.employee_id, r.week): r for r in reports}
    weeks = get_month_weeks(year, month)
    result: Dict[int, List[schemas.SubmissionPeriodOut]] = {}
    for emp_id in emp_ids:
        rows = []
        for w in weeks:
            out = schemas.SubmissionPeriodOut(week=w["week"], label=w["label"])
            r = by_key.get((emp_id, w["week"]))
            if r:
                out.files = files.get(r.id, [])
                if not out.files and r.file_name:   # eski (yagona fayl) yozuvlar
                    out.files = [schemas.WeeklyReportFileOut(id=0, file_name=r.file_name, uploaded_at=r.uploaded_at)]
                out.submitted = bool(out.files) or _has_description(r.description)
                if out.submitted:
                    out.report_id, out.uploaded_at, out.ball = r.id, r.uploaded_at, r.ball
                    out.excerpt = _plain(r.description)[:160] or None
                    out.description = r.description if full else None
            rows.append(out)
        result[emp_id] = rows
    return result


def _period_label(year: int, month: int) -> str:
    weeks = get_month_weeks(year, month)
    return f"{weeks[0]['start'].day}-{weeks[-1]['end'].day} {_MONTH_NAMES_UZ[month - 1].lower()}"


def _is_future(year: int, month: int) -> bool:
    t = today_uz()
    return (year, month) > (t.year, t.month)


def _overview(db: Session, year: int, month: int) -> schemas.SubmissionsOut:
    depts = {d.id: d for d in db.query(models.Department).all()}
    # Rahbariyat hisobot topshirmaydi — sahifada ham, Telegram ro'yxatida ham ko'rinmaydi
    emps = [
        e for e in db.query(models.Employee)
        .filter(models.Employee.role.notin_([_R.superadmin, _R.direktor, _R.zamdirektor]))
        .order_by(models.Employee.id)
        if not (e.department_id in depts and depts[e.department_id].dept_type == models.DeptTypeEnum.rahbariyat)
    ]
    periods = _periods(db, [e.id for e in emps], year, month)

    groups: Dict[int, schemas.SubmissionDeptOut] = {}
    total = submitted = missing = 0
    for e in emps:
        rows = periods[e.id]
        done = any(p.submitted for p in rows)
        reason = None if done else _exempt_reason(e)
        status = "topshirgan" if done else "talab_etilmaydi" if reason else "topshirmagan"
        if status != "talab_etilmaydi":
            total += 1
            submitted += done
            missing += not done
        d = depts.get(e.department_id)
        key = d.id if d else 0
        if key not in groups:
            groups[key] = schemas.SubmissionDeptOut(id=key, name=d.name if d else "Bo'limsiz", employees=[])
        groups[key].employees.append(schemas.SubmissionEmployeeOut(
            employee_id=e.id, full_name=e.full_name, position=e.position,
            status=status, exempt_reason=reason, periods=rows,
        ))

    def order(g: schemas.SubmissionDeptOut):
        d = depts.get(g.id)
        return (d is None, (d.order_num or 0) if d else 0, g.name)

    return schemas.SubmissionsOut(
        year=year, month=month, period_label=_period_label(year, month),
        is_future=_is_future(year, month),
        total=total, submitted=submitted, missing=missing,
        departments=sorted(groups.values(), key=order),
    )


def _deadline_text(db: Session, year: int, month: int) -> str:
    """Hisobotni hozir qachongacha yuklash mumkinligi (yuklash qoidasi bilan bir xil)."""
    t = today_uz()
    weeks = get_month_weeks(year, month)
    month_name = _MONTH_NAMES_UZ[month - 1].lower()
    if (year, month) == (t.year, t.month):
        return f"Topshirish muddati: {weeks[-1]['end'].day}-{month_name}, 23:59 gacha"
    open_until = [o.open_until for o in (_active_override(db, year, month, w["week"]) for w in weeks) if o]
    if open_until:
        u = max(open_until)
        return f"Topshirish muddati: {u.day}-{_MONTH_NAMES_UZ[u.month - 1].lower()}, {u:%H:%M} gacha"
    return "Topshirish muddati tugagan"


def _telegram_message(db: Session, year: int, month: int) -> tuple[schemas.SubmissionsOut, str, List[bytes]]:
    """(holat, rasm osti matni — Telegram HTML, rasmlar). Ko'rish va yuborish uchun bitta manba."""
    _check_period(year, month)
    if _is_future(year, month):
        raise HTTPException(status_code=400, detail="Bu oy hali boshlanmagan")
    data = _overview(db, year, month)
    if not data.missing:
        return data, "", []
    groups = []
    for d in data.departments:
        people = [(e.full_name, e.position) for e in d.employees if e.status == "topshirmagan"]
        if people:
            groups.append((d.name, people))
    deadline = _deadline_text(db, year, month)
    period = f"{data.period_label} {year}"
    caption = "\n".join([
        "\U0001F4CC <b>Hisobot topshirmaganlar</b>",
        f"\U0001F5D3 {period}",
        "",
        f"✅ Topshirgan: <b>{data.submitted}</b>",
        f"❌ Topshirmagan: <b>{data.missing}</b>",
        "",
        f"⏳ {deadline}",
    ])
    images = build_missing_reports_images(
        groups, period=period, submitted=data.submitted, total=data.total, deadline=deadline)
    return data, caption, images


@router.get("", response_model=schemas.SubmissionsOut)
def submissions(year: int, month: int, db: Session = Depends(get_db),
                _: models.Employee = Depends(_require_viewer)):
    """Bo'limlar bo'yicha xodimlarning (rahbariyatdan tashqari) shu oydagi hisobot holati va fayllari."""
    _check_period(year, month)
    return _overview(db, year, month)


@router.get("/telegram", response_model=schemas.SubmissionsTelegramOut)
def telegram_preview(year: int, month: int, db: Session = Depends(get_db),
                     _: models.Employee = Depends(_require_viewer)):
    """Guruhga boradigan xabarning aynan o'zi — yuborishdan oldin ko'rish uchun."""
    data, caption, images = _telegram_message(db, year, month)
    return schemas.SubmissionsTelegramOut(
        count=data.missing, caption=caption,
        images=["data:image/png;base64," + base64.b64encode(i).decode() for i in images],
    )


@router.post("/telegram")
def telegram_send(year: int, month: int, db: Session = Depends(get_db),
                  _: models.Employee = Depends(_require_viewer)):
    """Topshirmaganlar ro'yxatini Telegram guruhiga yuboradi."""
    data, caption, images = _telegram_message(db, year, month)
    if not images:
        raise HTTPException(status_code=400, detail="Hamma hisobot topshirgan — yuboriladigan ro'yxat yo'q")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not chat_id or not os.getenv("TELEGRAM_BOT_TOKEN"):
        raise HTTPException(status_code=500, detail="TELEGRAM_BOT_TOKEN yoki TELEGRAM_CHAT_ID sozlanmagan")
    if not telegram_send_photos(chat_id, images, caption):
        raise HTTPException(status_code=502, detail="Telegram xabarini yuborib bo'lmadi")
    return {"ok": True, "count": data.missing}


@router.get("/{employee_id}", response_model=List[schemas.SubmissionPeriodOut])
def submission_detail(employee_id: int, year: int, month: int, db: Session = Depends(get_db),
                      _: models.Employee = Depends(_require_viewer)):
    """Bitta xodimning shu oydagi hisoboti — to'liq ish tavsifi va fayllar ro'yxati."""
    _check_period(year, month)
    return _periods(db, [employee_id], year, month, full=True)[employee_id]
