import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from ..database import get_db
from ..schemas import (
    EmployeeOut, EmployeeCreate, EmployeeUpdate, PhotoIn, SetRoleIn, SetStatusIn, SetWorkLocationIn,
    EmployeePasswordOut, TelegramLinkTokenOut,
    PasswordResetRequestOut, PasswordResetVerifyIn, PasswordResetConfirmIn,
    EmployeeFileIn, EmployeeFileOut,
)
from ..auth import get_password_hash, encrypt_password, decrypt_password, verify_password
from ..deps import get_current_employee, require_superadmin
from ..telegram import send_telegram_message_to
from .. import models, schemas
from ..status_periods import (
    on_status_change, STATUS_CODE, activate_due_periods, attach_planned, is_future, defer_premature_statuses,
)

router = APIRouter(prefix="/employees", tags=["Employees"])

TELEGRAM_LINK_TOKEN_TTL = timedelta(minutes=10)
PASSWORD_RESET_TTL = timedelta(minutes=3)

# Muddat (date_from/date_to) talab qiladigan statuslar — shu sana tugagach avtomatik "faol"ga qaytadi.
STATUS_WITH_RANGE = {
    models.EmployeeStatusEnum.otpuska,
    models.EmployeeStatusEnum.xizmat_safarida,
    models.EmployeeStatusEnum.oquv_tatilida,
    models.EmployeeStatusEnum.mehnatga_layoqatsiz,
    models.EmployeeStatusEnum.online,
    models.EmployeeStatusEnum.ish_haqisiz_tatil,
}


def revert_expired_statuses(db: Session) -> None:
    """Muddati (status_date_to) o'tib ketgan xodimlarni avtomatik "faol" holatga qaytaradi,
    boshlanish kuni kelgan rejalashtirilgan holatlarni esa joriy holatga aylantiradi."""
    defer_premature_statuses(db)
    activate_due_periods(db)
    today_str = date.today().isoformat()
    expired = (
        db.query(models.Employee)
        .filter(models.Employee.status != models.EmployeeStatusEnum.faol)
        .filter(models.Employee.status_date_to.isnot(None))
        .filter(models.Employee.status_date_to < today_str)
        .all()
    )
    if not expired:
        return
    for emp in expired:
        emp.status = models.EmployeeStatusEnum.faol
        emp.is_active = True
        emp.status_date_from = None
        emp.status_date_to = None
    db.commit()


def _hhmm_or_none(v):
    """"9:00" → "09:00"; bo'sh → None (09:00–18:00)."""
    if v in (None, ""):
        return None
    try:
        h, m = map(int, str(v).strip().split(":"))
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception:
        raise HTTPException(status_code=400, detail="Ish vaqti HH:MM ko'rinishida bo'lishi kerak")
    return f"{h:02d}:{m:02d}"


@router.get("/", response_model=List[EmployeeOut])
def list_employees(
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    revert_expired_statuses(db)

    # Superadmin / Direktor / Zamdirektor / Kadr / Ijro — barchani ko'radi
    if current.role in {models.RoleEnum.superadmin, models.RoleEnum.direktor, models.RoleEnum.zamdirektor,
                        models.RoleEnum.kadr, models.RoleEnum.ijro}:
        return attach_planned(db, db.query(models.Employee).order_by(models.Employee.id).all())

    # Bo'lim/boshqarma boshlig'i — faqat o'z bo'limini
    if current.role in {models.RoleEnum.bolim_boshligi, models.RoleEnum.boshqarma_boshligi}:
        if current.department_id is None:
            return []
        return attach_planned(db, (
            db.query(models.Employee)
            .filter(models.Employee.department_id == current.department_id)
            .order_by(models.Employee.id)
            .all()
        ))

    # Oddiy xodim — faqat o'zini
    return attach_planned(db, [current])


@router.get("/count")
def employee_count(
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Jami xodimlar soni — istalgan avtorizatsiyadan o'tgan xodim ko'ra oladi
    (mobil ilova bosh sahifasidagi statistika uchun, shaxsiy ma'lumot emas)."""
    total = db.query(models.Employee).count()
    return {"total": total}


@router.post("/", response_model=EmployeeOut, status_code=201)
def create_employee(
    data: EmployeeCreate,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    existing = (
        db.query(models.Employee).execution_options(include_archived=True)
        .filter(models.Employee.phone == data.phone).first()
    )
    if existing:
        if existing.is_archived:
            raise HTTPException(status_code=400, detail=f"Bu telefon raqam arxivdagi xodimga tegishli ({existing.full_name}) — uni \"Arxiv\" bo'limidan tiklang")
        raise HTTPException(status_code=400, detail="Bu telefon raqam allaqachon ro'yxatda bor")

    emp = models.Employee(
        full_name=data.full_name,
        position=data.position,
        department_id=data.department_id,
        work_rate=data.work_rate,
        work_start=_hhmm_or_none(data.work_start), work_end=_hhmm_or_none(data.work_end),
        phone=data.phone,
        hashed_password=get_password_hash(data.password),
        enc_password=encrypt_password(data.password),
        role=data.role,
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp


@router.get("/me", response_model=EmployeeOut)
def get_me(current: models.Employee = Depends(get_current_employee)):
    return current


@router.get("/me/photo")
def get_my_photo(current: models.Employee = Depends(get_current_employee)):
    """Xodimning profil rasmini qaytaradi (yuz tanish uchun)."""
    return {"photo_base64": current.photo_base64}


@router.patch("/me/photo")
def update_my_photo(
    data: PhotoIn,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Xodimning profil rasmini yangilaydi."""
    current.photo_base64 = data.photo_base64
    db.commit()
    return {"ok": True}


@router.post("/me/telegram-link-token", response_model=TelegramLinkTokenOut)
def create_telegram_link_token(
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """CRM profilidagi "Telegram" tugmasi bosilganda chaqiriladi — bir martalik,
    tez muddati tugaydigan token yaratadi. Bot shu token orqali xodimni aniqlaydi
    (telefon raqami deep-linkda ochiq yuborilmaydi)."""
    token = secrets.token_urlsafe(24)  # faqat [A-Za-z0-9_-] — Telegram start-param uchun xavfsiz
    db.add(models.TelegramLinkToken(
        token=token,
        employee_id=current.id,
        expires_at=datetime.utcnow() + TELEGRAM_LINK_TOKEN_TTL,
    ))
    db.commit()
    return TelegramLinkTokenOut(token=token, expires_in=int(TELEGRAM_LINK_TOKEN_TTL.total_seconds()))


@router.post("/me/password-reset/request", response_model=PasswordResetRequestOut)
def request_password_reset(
    db:      Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Profildan parolni o'zgartirish: Telegramga 5 xonali tasdiqlash kodi
    yuboriladi (3 daqiqa amal qiladi)."""
    if not current.telegram_id:
        raise HTTPException(status_code=400, detail="Avval Telegram orqali hisobingizni bog'lang")

    code = f"{secrets.randbelow(100000):05d}"
    db.add(models.PasswordResetCode(
        employee_id=current.id,
        code=code,
        expires_at=datetime.utcnow() + PASSWORD_RESET_TTL,
    ))
    db.commit()

    text = (
        f"\U0001F510 Parolni o'zgartirish kodi: {code}\n\n"
        f"Kod 3 daqiqa amal qiladi. Agar bu so'rovni siz yubormagan bo'lsangiz, "
        f"xabarni e'tiborsiz qoldiring."
    )
    ok = send_telegram_message_to(current.telegram_id, text)
    if not ok:
        raise HTTPException(status_code=502, detail="Telegramga xabar yuborib bo'lmadi")
    return PasswordResetRequestOut(sent=True, expires_in_seconds=int(PASSWORD_RESET_TTL.total_seconds()))


def _get_valid_reset_code(db: Session, employee_id: int, code: str) -> models.PasswordResetCode:
    reset = (
        db.query(models.PasswordResetCode)
        .filter(models.PasswordResetCode.employee_id == employee_id)
        .order_by(models.PasswordResetCode.created_at.desc())
        .first()
    )
    if not reset or reset.used_at is not None:
        raise HTTPException(status_code=400, detail="Kod topilmadi. Qaytadan so'rang.")
    if reset.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Kod muddati tugagan. Qaytadan so'rang.")
    if reset.code != code:
        raise HTTPException(status_code=400, detail="Kod noto'g'ri")
    return reset


@router.post("/me/password-reset/verify")
def verify_password_reset(
    data:    PasswordResetVerifyIn,
    db:      Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Kodni tekshiradi (hali sarflamaydi) — muvaffaqiyatli bo'lsa, forma
    yangi parol kiritish bosqichiga o'tadi."""
    _get_valid_reset_code(db, current.id, data.code)
    return {"ok": True}


@router.post("/me/password-reset/confirm")
def confirm_password_reset(
    data:    PasswordResetConfirmIn,
    db:      Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Kodni yana bir bor tekshirib, yangi parolni o'rnatadi va Telegram orqali
    tasdiqlash xabarini yuboradi."""
    if len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="Parol kamida 6 belgidan iborat bo'lishi kerak")
    reset = _get_valid_reset_code(db, current.id, data.code)

    current.hashed_password = get_password_hash(data.new_password)
    current.enc_password = encrypt_password(data.new_password)
    reset.used_at = datetime.utcnow()
    db.commit()

    text = (
        f"✅ Parolingiz muvaffaqiyatli yangilandi.\n\n"
        f"Login: {current.phone}\n"
        f"Yangi parol: {data.new_password}"
    )
    send_telegram_message_to(current.telegram_id, text)
    return {"ok": True}


# Boshlang'ich paroli mos kelmagan (o'zgartirilgan, lekin saqlanmagan) xodimlar — bcrypt sekin,
# shuning uchun har so'rovda qayta tekshirilmaydi: {(id, hashed_password)}
_no_initial_password: set[tuple[int, str]] = set()


def _initial_password(emp_id: int, phone: str, hashed: str) -> str | None:
    """seed.py bergan boshlang'ich parol (telefon, "+" belgisiz) hali o'zgarmagan bo'lsa — o'sha.
    Telefon keyin almashtirilgan bo'lishi mumkin: seed raqami +99890100NNNN (NNNN = id - 1)."""
    for guess in dict.fromkeys([re.sub(r"\D", "", phone or ""), f"99890100{emp_id - 1:04d}"]):
        if guess and verify_password(guess, hashed):
            return guess
    return None


@router.get("/passwords", response_model=List[EmployeePasswordOut])
def list_passwords(
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    """Xodimlarning joriy (qaytarib olingan) parollari — faqat superadmin uchun.
    Saqlanmagan bo'lsa, boshlang'ich parol tekshiriladi va topilsa shifrlab saqlab qo'yiladi
    (birinchi so'rov shu sabab sekinroq). Parol o'zgartirilgan, lekin saqlanmagan bo'lsa — None."""
    emps = db.query(models.Employee).all()
    found = {e.id: decrypt_password(e.enc_password) if e.enc_password else None for e in emps}
    todo = [(e.id, e.phone, e.hashed_password) for e in emps
            if found[e.id] is None and (e.id, e.hashed_password) not in _no_initial_password]
    if todo:
        with ThreadPoolExecutor(max_workers=4) as pool:
            guesses = list(pool.map(lambda x: _initial_password(*x), todo))
        for (emp_id, _phone, hashed), pwd in zip(todo, guesses):
            if pwd is None:
                _no_initial_password.add((emp_id, hashed))
                continue
            found[emp_id] = pwd
            # Shu orada parol almashtirilgan bo'lsa — ustiga yozilmaydi
            db.query(models.Employee).filter(
                models.Employee.id == emp_id, models.Employee.hashed_password == hashed,
            ).update({"enc_password": encrypt_password(pwd)}, synchronize_session=False)
        db.commit()
    return [EmployeePasswordOut(id=i, password=p) for i, p in found.items()]


@router.get("/{emp_id}", response_model=EmployeeOut)
def get_employee(
    emp_id: int,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")

    if current.role == models.RoleEnum.superadmin:
        return emp
    if current.role in {models.RoleEnum.bolim_boshligi, models.RoleEnum.boshqarma_boshligi}:
        if emp.department_id != current.department_id:
            raise HTTPException(status_code=403, detail="Ruxsat yo'q")
        return emp
    if current.id != emp_id:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")
    return emp


@router.put("/{emp_id}", response_model=EmployeeOut)
def update_employee(
    emp_id: int,
    data: EmployeeUpdate,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")

    # Faqat superadmin boshqani o'zgartira oladi
    if current.role != models.RoleEnum.superadmin and current.id != emp_id:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")

    update_data = data.model_dump(exclude_unset=True)
    # Ish vaqtini faqat superadmin o'zgartiradi (xodim o'z profilini tahrirlaganda emas)
    if current.role != models.RoleEnum.superadmin:
        update_data.pop("work_start", None); update_data.pop("work_end", None)
    for k in ("work_start", "work_end"):
        if k in update_data:
            update_data[k] = _hhmm_or_none(update_data[k])
    if update_data.get("phone") and update_data["phone"] != emp.phone:
        taken = (
            db.query(models.Employee).execution_options(include_archived=True)
            .filter(models.Employee.phone == update_data["phone"], models.Employee.id != emp_id).first()
        )
        if taken:
            where = "arxivdagi xodimga" if taken.is_archived else "boshqa xodimga"
            raise HTTPException(status_code=400, detail=f"Bu telefon raqam {where} tegishli ({taken.full_name})")
    if "password" in update_data:
        plain = update_data.pop("password")
        update_data["hashed_password"] = get_password_hash(plain)
        update_data["enc_password"] = encrypt_password(plain)

    # Lavozim o'zgarsa — ish staji jadvalidagi nusxasi ham yangilanadi (qolgan joylar emp.position'dan o'qiydi)
    if update_data.get("position") and update_data["position"] != emp.position:
        db.query(models.WorkExperience).filter(models.WorkExperience.employee_id == emp.id).update(
            {"position": update_data["position"]}, synchronize_session=False)

    for key, value in update_data.items():
        setattr(emp, key, value)

    db.commit()
    db.refresh(emp)
    return emp


@router.patch("/{emp_id}/set-role", response_model=EmployeeOut)
def set_employee_role(
    emp_id: int,
    data: SetRoleIn,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    """Xodimga rol belgilash (superadmin)."""
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    emp.role = data.role
    if data.extra_roles is not None:
        extras = [r.value for r in dict.fromkeys(data.extra_roles)
                  if r != data.role and r != models.RoleEnum.superadmin]
        emp.extra_roles = f",{','.join(extras)}," if extras else None
    elif emp.extra_roles:
        # asosiy rol qo'shimchalar ichida bo'lsa — takrorlanmasin
        extras = [r for r in emp.extra_role_list if r != data.role.value]
        emp.extra_roles = f",{','.join(extras)}," if extras else None
    db.commit()
    db.refresh(emp)
    return emp


def _require_status_editor(current: models.Employee = Depends(get_current_employee)) -> models.Employee:
    """Xodim holatini o'zgartira oladiganlar — superadmin va kadrlar bo'limi."""
    if current.role not in {models.RoleEnum.superadmin, models.RoleEnum.kadr}:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")
    return current


@router.patch("/{emp_id}/set-status", response_model=EmployeeOut)
def set_employee_status(
    emp_id: int,
    data: SetStatusIn,
    db: Session = Depends(get_db),
    editor: models.Employee = Depends(_require_status_editor),
):
    """Xodim holatini belgilash (superadmin yoki kadr). Ba'zi statuslar (mehnat ta'tili, xizmat
    safari, o'quv ta'tili, bolnichniy, online) muddatli bo'ladi — sanadan/sanagacha talab qilinadi
    va shu sana o'tgach xodim avtomatik "faol"ga qaytadi. "faol" va "online" dan boshqa
    statuslarda is_active=False bo'ladi — ball berishda chiqmaydi, lekin Bo'limlar sahifasida
    xodim sifatida (status bilan) ko'rinishda qoladi."""
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")

    if data.status in STATUS_WITH_RANGE:
        if not data.date_from or not data.date_to:
            raise HTTPException(status_code=400, detail="Sanadan va sanagacha kiritish shart")
        if data.date_to < data.date_from:
            raise HTTPException(status_code=400, detail="Sanagacha sanadan oldin bo'lishi mumkin emas")

    # Tarix (tabel o'tgan oylar uchun shundan o'qiydi) — joriy maydonlar o'zgarishidan oldin
    on_status_change(
        db, emp, data.status,
        data.date_from if data.status in STATUS_WITH_RANGE else None,
        data.date_to if data.status in STATUS_WITH_RANGE else None,
        editor.id,
    )

    # Boshlanish sanasi kelajakda — hozircha faqat rejalashtiriladi: xodim joriy
    # holatida (odatda "faol") qoladi, sanasi kelganda avtomatik o'tadi
    # (activate_due_periods). Hozirgi muddatli holat esa yangisidan bir kun oldin tugaydi.
    if data.status in STATUS_WITH_RANGE and is_future(data.date_from):
        if emp.status_date_to and emp.status_date_to >= data.date_from:
            emp.status_date_to = (datetime.strptime(data.date_from, "%Y-%m-%d").date() - timedelta(days=1)).isoformat()
        db.commit()
        db.refresh(emp)
        return attach_planned(db, [emp])[0]

    if data.status in STATUS_WITH_RANGE:
        emp.status_date_from = data.date_from
        emp.status_date_to = data.date_to
    else:
        emp.status_date_from = None
        emp.status_date_to = None

    emp.status = data.status
    # Superadmin hech qachon avtomatik bloklanmasin — tizimni boshqarish huquqi doim saqlanadi.
    # "online" — xodim hali ham ishlamoqda (faqat masofada), shuning uchun "faol" bilan bir xil
    # faol hisoblanadi va ball berish/davomat kabi barcha ro'yxatlarda ko'rinishda qoladi.
    if emp.role == models.RoleEnum.superadmin:
        emp.is_active = True
    else:
        emp.is_active = data.status in {models.EmployeeStatusEnum.faol, models.EmployeeStatusEnum.online}
    db.commit()
    db.refresh(emp)
    return attach_planned(db, [emp])[0]


# ── Holatlar tarixi (tabel o'tgan kunlar uchun shundan o'qiydi) ─────────────────

@router.get("/{emp_id}/status-periods", response_model=List[schemas.StatusPeriodOut])
def list_status_periods(
    emp_id: int,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(_require_status_editor),
):
    return (
        db.query(models.EmployeeStatusPeriod)
        .filter(models.EmployeeStatusPeriod.employee_id == emp_id)
        .order_by(models.EmployeeStatusPeriod.date_from.desc())
        .all()
    )


@router.post("/{emp_id}/status-periods", response_model=schemas.StatusPeriodOut)
def add_status_period(
    emp_id: int,
    data: schemas.StatusPeriodIn,
    db: Session = Depends(get_db),
    editor: models.Employee = Depends(_require_status_editor),
):
    """O'tgan (yoki kelgusi) davrni tarixga qo'lda qo'shish — masalan, o'chib
    ketgan mehnat ta'tilini tiklash. Joriy holat o'zgarmaydi."""
    if not db.query(models.Employee.id).filter(models.Employee.id == emp_id).first():
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    if data.status not in STATUS_CODE:
        raise HTTPException(status_code=400, detail="Bu holat tabelda muddat bilan belgilanmaydi")
    if data.date_to < data.date_from:
        raise HTTPException(status_code=400, detail="Sanagacha sanadan oldin bo'lishi mumkin emas")
    p = models.EmployeeStatusPeriod(
        employee_id=emp_id, status=data.status, date_from=data.date_from,
        date_to=data.date_to, source="kadr", created_by=editor.id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{emp_id}/status-periods/{period_id}")
def delete_status_period(
    emp_id: int,
    period_id: int,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(_require_status_editor),
):
    p = (
        db.query(models.EmployeeStatusPeriod)
        .filter(models.EmployeeStatusPeriod.id == period_id, models.EmployeeStatusPeriod.employee_id == emp_id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Topilmadi")
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    # Joriy holatning o'zi o'chirilsa — xodim "faol"ga qaytadi
    if emp and emp.status == p.status and emp.status_date_from == p.date_from and emp.status_date_to == p.date_to:
        emp.status = models.EmployeeStatusEnum.faol
        emp.status_date_from = None
        emp.status_date_to = None
        emp.is_active = True
    db.delete(p)
    db.commit()
    return {"ok": True}


def _require_hr_access(current: models.Employee) -> None:
    if current.role not in {models.RoleEnum.superadmin, models.RoleEnum.kadr}:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")


@router.get("/{emp_id}/files", response_model=List[EmployeeFileOut])
def list_employee_files(
    emp_id: int,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Xodimga biriktirilgan fayllar (buyruqlar) ro'yxati — superadmin/kadr."""
    _require_hr_access(current)
    if not db.query(models.Employee).filter(models.Employee.id == emp_id).first():
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    return (
        db.query(models.EmployeeFile)
        .filter(models.EmployeeFile.employee_id == emp_id)
        .order_by(models.EmployeeFile.created_at.desc())
        .all()
    )


@router.post("/{emp_id}/files", response_model=EmployeeFileOut, status_code=201)
def upload_employee_file(
    emp_id: int,
    data: EmployeeFileIn,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Xodimga fayl (buyruq) biriktirish — superadmin/kadr."""
    _require_hr_access(current)
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    f = models.EmployeeFile(
        employee_id=emp_id,
        file_name=data.file_name,
        file_b64=data.file_b64,
        note=data.note,
        uploaded_by_id=current.id,
        uploaded_by_nomi=current.full_name,
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return f


@router.delete("/{emp_id}/files/{file_id}", status_code=204)
def delete_employee_file(
    emp_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Biriktirilgan faylni o'chirish — superadmin/kadr."""
    _require_hr_access(current)
    f = (
        db.query(models.EmployeeFile)
        .filter(models.EmployeeFile.id == file_id, models.EmployeeFile.employee_id == emp_id)
        .first()
    )
    if not f:
        raise HTTPException(status_code=404, detail="Fayl topilmadi")
    db.delete(f)
    db.commit()


@router.get("/{emp_id}/photo")
def get_employee_photo(
    emp_id: int,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(get_current_employee),
):
    """Xodim rasmini alohida (list so'rovini og'irlashtirmaslik uchun) qaytaradi."""
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")

    if current.role not in {models.RoleEnum.superadmin, models.RoleEnum.direktor, models.RoleEnum.zamdirektor,
                             models.RoleEnum.kadr, models.RoleEnum.ijro}:
        if current.role in {models.RoleEnum.bolim_boshligi, models.RoleEnum.boshqarma_boshligi}:
            if emp.department_id != current.department_id:
                raise HTTPException(status_code=403, detail="Ruxsat yo'q")
        elif current.id != emp_id:
            raise HTTPException(status_code=403, detail="Ruxsat yo'q")

    return {"photo_base64": emp.photo_base64}


@router.patch("/{emp_id}/set-work-location", response_model=EmployeeOut)
def set_employee_work_location(
    emp_id: int,
    data: SetWorkLocationIn,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    """Xodimning ish joyini belgilash: vazirlik / labaratoriya (superadmin)."""
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    emp.work_location = data.work_location
    db.commit()
    db.refresh(emp)
    return emp


@router.delete("/{emp_id}", status_code=204)
def archive_employee(
    emp_id: int,
    db: Session = Depends(get_db),
    current: models.Employee = Depends(require_superadmin),
):
    """Ishdan bo'shagan xodimni arxivga o'tkazish (butunlay o'chirilmaydi): barcha
    ro'yxatlardan yo'qoladi va tizimga kira olmaydi, lekin davomati, KPI, tabel,
    ijro topshiriqlari va boshqa tarixi saqlanib qoladi. Arxivdan tiklash mumkin."""
    emp = db.query(models.Employee).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    if emp.id == current.id:
        raise HTTPException(status_code=400, detail="O'zingizni arxivga o'tkaza olmaysiz")
    emp.is_archived = True
    emp.archived_at = datetime.utcnow()
    emp.is_active = False
    # Telegram bog'lanishi uziladi — bot endi unga xabar yubormaydi
    emp.telegram_id = None
    emp.telegram_username = None
    db.query(models.TelegramLinkToken).filter(models.TelegramLinkToken.employee_id == emp_id).delete()
    db.query(models.PasswordResetCode).filter(models.PasswordResetCode.employee_id == emp_id).delete()
    db.commit()


def _archived_query(db: Session):
    return (
        db.query(models.Employee)
        .execution_options(include_archived=True)
        .filter(models.Employee.is_archived.is_(True))
    )


def _get_archived(db: Session, emp_id: int) -> models.Employee:
    emp = _archived_query(db).filter(models.Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Arxivda bunday xodim topilmadi")
    return emp


@router.get("/archive/list", response_model=List[schemas.ArchivedEmployeeOut])
def list_archived(
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    return _archived_query(db).order_by(models.Employee.archived_at.desc()).all()


@router.get("/archive/{emp_id}/history", response_model=List[schemas.ArchiveMonthOut])
def archived_history(
    emp_id: int,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    """Arxivdagi xodimning oyma-oy davomati (kelgan kunlar) va KPI ballari."""
    _get_archived(db, emp_id)
    months: dict[tuple[int, int], schemas.ArchiveMonthOut] = {}

    def month(y: int, m: int) -> schemas.ArchiveMonthOut:
        return months.setdefault((y, m), schemas.ArchiveMonthOut(year=y, month=m))

    for (d,) in db.query(models.Attendance.date).filter(models.Attendance.employee_id == emp_id).all():
        month(int(d[:4]), int(d[5:7])).attendance_days += 1
    for sc in db.query(models.Score).filter(models.Score.employee_id == emp_id).all():
        row = month(sc.year, sc.month)
        row.bolim_ball, row.kadr_ball = sc.bolim_ball, sc.kadr_ball
        row.ijro_edo_ball, row.ijro_ichki_ball = sc.ijro_edo_ball, sc.ijro_ichki_ball
        row.direktor_ball = sc.direktor_ball
        row.kpi_total = round((sc.bolim_ball or 0) + (sc.kadr_ball or 0)
                              + (sc.ijro_edo_ball or 0) + (sc.ijro_ichki_ball or 0), 2)
    return [months[k] for k in sorted(months, reverse=True)]


@router.post("/archive/{emp_id}/restore", response_model=EmployeeOut)
def restore_employee(
    emp_id: int,
    db: Session = Depends(get_db),
    _: models.Employee = Depends(require_superadmin),
):
    """Arxivdagi xodimni qayta faollashtirish (masalan, ishga qaytganda)."""
    emp = _get_archived(db, emp_id)
    emp.is_archived = False
    emp.archived_at = None
    emp.status = models.EmployeeStatusEnum.faol
    emp.status_date_from = None
    emp.status_date_to = None
    emp.is_active = True
    db.commit()
    db.refresh(emp)
    return emp
