from calendar import monthrange
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from .. import models, schemas
from ..database import get_db
from ..deps import get_current_employee

router = APIRouter(prefix="/holidays", tags=["Bayram kunlari"])

_EDIT_ROLES = {models.RoleEnum.kadr, models.RoleEnum.superadmin}


HOLIDAY = "holiday"
WORKDAY = "workday"


def holiday_map(db: Session, date_from: str, date_to: str) -> dict[str, str]:
    """{"YYYY-MM-DD": bayram nomi} — berilgan oraliqdagi bayram kunlari.
    Tabel, davomat hisobi va telegram eslatmasi shu funksiyadan foydalanadi."""
    rows = (
        db.query(models.Holiday)
        .filter(models.Holiday.date >= date_from, models.Holiday.date <= date_to,
                models.Holiday.kind != WORKDAY)
        .all()
    )
    return {h.date: h.name for h in rows}


def workday_set(db: Session, date_from: str, date_to: str) -> set[str]:
    """{"YYYY-MM-DD"} — kadr ish kuni deb belgilagan shanba/yakshanba kunlari."""
    rows = (
        db.query(models.Holiday.date)
        .filter(models.Holiday.date >= date_from, models.Holiday.date <= date_to,
                models.Holiday.kind == WORKDAY)
        .all()
    )
    return {r.date for r in rows}


def _month_range(year: int, month: int) -> tuple[str, str]:
    prefix = f"{year:04d}-{month:02d}-"
    return f"{prefix}01", f"{prefix}{monthrange(year, month)[1]:02d}"


def month_holidays(db: Session, year: int, month: int) -> dict[int, str]:
    """{kun: bayram nomi} — bir oy uchun."""
    return {int(k[-2:]): v for k, v in holiday_map(db, *_month_range(year, month)).items()}


def month_workdays(db: Session, year: int, month: int) -> set[int]:
    """{kun} — bir oy uchun ish kuni deb belgilangan shanba/yakshanba kunlari."""
    return {int(k[-2:]) for k in workday_set(db, *_month_range(year, month))}


def is_weekend(d: date, workdays) -> bool:
    """Dam olish kunimi (shanba/yakshanba), lekin kadr ish kuni deb belgilamagan.
    `workdays` — oy kunlari (int) yoki ISO sanalar (str) to'plami."""
    return d.weekday() >= 5 and d.day not in workdays and d.isoformat() not in workdays


def is_holiday(db: Session, day: str) -> bool:
    return db.query(models.Holiday.id).filter(models.Holiday.date == day,
                                              models.Holiday.kind != WORKDAY).first() is not None


def is_working_day(db: Session, day: str) -> bool:
    """Shu sana ish kunimi: bayram emas va (dush-juma yoki ish kuni deb belgilangan)."""
    h = db.query(models.Holiday).filter(models.Holiday.date == day).first()
    if h is not None:
        return h.kind == WORKDAY
    return datetime.strptime(day, "%Y-%m-%d").weekday() < 5


def _parse(s: str) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Sana formati noto'g'ri (YYYY-MM-DD)")


@router.get("", response_model=List[schemas.HolidayOut])
def list_holidays(
    year:  int,
    month: Optional[int] = None,
    include_workdays: bool = False,
    db:    Session = Depends(get_db),
    _:     models.Employee = Depends(get_current_employee),
):
    """Bayram va ish kuni deb belgilangan kunlar (kind: holiday | workday) — butun yil
    yoki bitta oy uchun. Barcha xodimlar ko'ra oladi (veb/mobil kalendar va davomat tahlili uchun).
    Default — faqat bayramlar (eski mobil ilova versiyalari uchun); include_workdays=true —
    ish kuni deb belgilangan shanba/yakshanbalar ham."""
    if month:
        prefix = f"{year:04d}-{month:02d}-"
        start, end = f"{prefix}01", f"{prefix}{monthrange(year, month)[1]:02d}"
    else:
        start, end = f"{year:04d}-01-01", f"{year:04d}-12-31"
    q = db.query(models.Holiday).filter(models.Holiday.date >= start, models.Holiday.date <= end)
    if not include_workdays:
        q = q.filter(models.Holiday.kind != WORKDAY)
    return q.order_by(models.Holiday.date).all()


@router.post("", response_model=List[schemas.HolidayOut])
def create_holidays(
    data:    schemas.HolidayIn,
    db:      Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Bir kun yoki sanalar oralig'ini bayram (kind=holiday) yoki ish kuni
    (kind=workday — shanba/yakshanba ish kuni bo'ladi) deb belgilash (faqat kadr/superadmin).
    Allaqachon belgilangan kun bo'lsa — nomi va turi yangilanadi."""
    if current.role not in _EDIT_ROLES:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")
    kind = data.kind
    name = data.name.strip()
    if kind == HOLIDAY and not name:
        raise HTTPException(status_code=400, detail="Bayram nomini kiriting")
    if kind == WORKDAY and not name:
        name = "Ish kuni"
    start = _parse(data.date_from)
    end = _parse(data.date_to) if data.date_to else start
    if end < start:
        raise HTTPException(status_code=400, detail="Tugash sanasi boshlanish sanasidan oldin bo'lishi mumkin emas")
    if (end - start).days > 31:
        raise HTTPException(status_code=400, detail="Bir martada ko'pi bilan 31 kun belgilash mumkin")

    days = []
    d = start
    while d <= end:
        # Ish kuni belgisi faqat shanba/yakshanbaga ma'noli — dush-juma o'zi ish kuni
        if kind == HOLIDAY or d.weekday() >= 5:
            days.append(d)
        d += timedelta(days=1)
    if not days:
        raise HTTPException(status_code=400, detail="Faqat shanba yoki yakshanba kunini ish kuni deb belgilash mumkin")

    existing = {
        h.date: h
        for h in db.query(models.Holiday)
        .filter(models.Holiday.date >= start.isoformat(), models.Holiday.date <= end.isoformat())
        .all()
    }
    result = []
    for d in days:
        key = d.isoformat()
        h = existing.get(key)
        if h:
            h.name = name
            h.kind = kind
        else:
            h = models.Holiday(date=key, name=name, kind=kind, created_by=current.id)
            db.add(h)
        result.append(h)
    db.commit()
    for h in result:
        db.refresh(h)
    return result


@router.delete("/{holiday_id}")
def delete_holiday(
    holiday_id: int,
    db:         Session = Depends(get_db),
    current:    models.Employee = Depends(get_current_employee),
):
    if current.role not in _EDIT_ROLES:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")
    h = db.query(models.Holiday).filter(models.Holiday.id == holiday_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Topilmadi")
    db.delete(h)
    db.commit()
    return {"ok": True}
