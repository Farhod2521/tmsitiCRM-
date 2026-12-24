from pydantic import BaseModel
from typing import Optional, List, Literal, Dict
from datetime import datetime, date
from .models import RoleEnum, DeptTypeEnum, EmployeeStatusEnum, WorkLocationEnum, IjroDocManba, IjroDocHolati, IjroDocTur, IjroDocDavriyligi, IjroDocBolimHolati, InternalDocumentStatus


# ── Department ────────────────────────────────────────────────────────────────
class DepartmentCreate(BaseModel):
    name: str
    dept_type: DeptTypeEnum
    order_num: int = 0

class DepartmentOut(BaseModel):
    id: int
    name: str
    dept_type: DeptTypeEnum
    order_num: int = 0
    model_config = {"from_attributes": True}


# ── Employee ──────────────────────────────────────────────────────────────────
class EmployeeCreate(BaseModel):
    full_name: str
    position: str
    department_id: Optional[int] = None
    work_rate: float = 1.0
    work_start: Optional[str] = None   # "09:00" — bo'sh bo'lsa 09:00–18:00
    work_end: Optional[str] = None
    phone: str
    password: str
    role: RoleEnum = RoleEnum.xodim

class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = None
    position: Optional[str] = None
    department_id: Optional[int] = None
    work_rate: Optional[float] = None
    work_start: Optional[str] = None
    work_end: Optional[str] = None
    phone: Optional[str] = None
    password: Optional[str] = None
    role: Optional[RoleEnum] = None
    is_active: Optional[bool] = None

class EmployeeOut(BaseModel):
    id: int
    full_name: str
    position: str
    department_id: Optional[int] = None
    work_rate: float
    work_start: Optional[str] = None
    work_end: Optional[str] = None
    phone: str
    role: RoleEnum
    status: EmployeeStatusEnum
    status_date_from: Optional[str] = None
    status_date_to: Optional[str] = None
    # Kelajakdagi (hali boshlanmagan) holat — masalan, 05.10 dan mehnat ta'tili
    planned_status: Optional[EmployeeStatusEnum] = None
    planned_from: Optional[str] = None
    planned_to: Optional[str] = None
    is_active: bool
    department: Optional[DepartmentOut] = None
    telegram_id: Optional[int] = None
    telegram_username: Optional[str] = None
    work_location: WorkLocationEnum = WorkLocationEnum.vazirlik
    has_photo: bool = False
    roles: List[str] = []             # barcha rollari, birinchisi — asosiy rol
    model_config = {"from_attributes": True}


class ArchivedEmployeeOut(EmployeeOut):
    archived_at: Optional[datetime] = None


class ArchiveMonthOut(BaseModel):
    """Arxivdagi xodimning bir oylik tarixi — davomat kunlari va KPI ballari."""
    year: int
    month: int
    attendance_days: int = 0
    bolim_ball: Optional[float] = None
    kadr_ball: Optional[int] = None
    ijro_edo_ball: Optional[int] = None
    ijro_ichki_ball: Optional[int] = None
    direktor_ball: Optional[int] = None
    kpi_total: Optional[float] = None

class SetStatusIn(BaseModel):
    status: EmployeeStatusEnum
    date_from: Optional[str] = None
    date_to: Optional[str] = None

class SetWorkLocationIn(BaseModel):
    work_location: WorkLocationEnum

class EmployeePasswordOut(BaseModel):
    id: int
    password: Optional[str] = None


# ── Xodimga biriktirilgan fayllar (buyruqlar) ──────────────────────────────────
class EmployeeFileIn(BaseModel):
    file_name: str
    file_b64: str
    note: Optional[str] = None

class EmployeeFileOut(BaseModel):
    id: int
    employee_id: int
    file_name: str
    file_b64: str
    note: Optional[str] = None
    uploaded_by_nomi: Optional[str] = None
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ── Bildirishnomalar (header qo'ng'iroqchasi) ────────────────────────────────
class NotificationItem(BaseModel):
    key:     str
    section: str   # "izohlar" | "hujjatlar" | "ijro" | "davomat" | "arizalarim" — menyudagi son uchun
    title:   str
    count:   int
    href:    str   # frontend sahifasi

class NotificationsOut(BaseModel):
    total: int
    items: List[NotificationItem]


# ── Xodim holatlari tarixi ───────────────────────────────────────────────────
class StatusPeriodIn(BaseModel):
    status:    EmployeeStatusEnum
    date_from: str   # "2026-08-10"
    date_to:   str   # "2026-09-14"

class StatusPeriodOut(BaseModel):
    id:        int
    status:    EmployeeStatusEnum
    date_from: str
    date_to:   str
    source:    str   # "kadr" | "tabel" | "joriy"
    model_config = {"from_attributes": True}


# ── Bayram kunlari (kadr kalendari) ──────────────────────────────────────────
class HolidayIn(BaseModel):
    date_from: str                 # "2026-09-01"
    date_to:   Optional[str] = None  # bir necha kunlik bayram uchun (masalan, Navro'z)
    name:      str = ""            # ish kuni uchun ixtiyoriy
    kind:      Literal["holiday", "workday"] = "holiday"  # bayram | ish kuni (shanba/yakshanba)

class HolidayOut(BaseModel):
    id:   int
    date: str
    name: str
    kind: str = "holiday"
    model_config = {"from_attributes": True}


# ── Lokatsiya sozlamalari ────────────────────────────────────────────────────
class LocationSettingOut(BaseModel):
    location_type: WorkLocationEnum
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    radius_meters: int
    model_config = {"from_attributes": True}

class LocationSettingIn(BaseModel):
    latitude: float
    longitude: float
    radius_meters: int = 100


# ── Telegram bot (add_account_bot) ────────────────────────────────────────────
class TelegramLinkTokenOut(BaseModel):
    token: str
    expires_in: int   # sekundlarda

class BotLinkIn(BaseModel):
    token: str                       # /employees/me/telegram-link-token orqali olingan bir martalik token
    verified_phone: str              # Telegram kontaktidan olingan haqiqiy raqam
    new_password: str
    photo_base64: Optional[str] = None  # Telegramda yuborilgan selfi — profil rasmi sifatida saqlanadi
    telegram_id: int
    telegram_username: Optional[str] = None

class BotLinkOut(BaseModel):
    ok: bool
    full_name: Optional[str] = None
    phone: Optional[str] = None
    detail: Optional[str] = None

class BotResetIn(BaseModel):
    telegram_id: int
    new_password: str

class BotResetOut(BaseModel):
    ok: bool
    phone: Optional[str] = None
    detail: Optional[str] = None


class BotAbsentEmployeeOut(BaseModel):
    telegram_id: int
    full_name: str

class BotAttendanceReminderOut(BaseModel):
    date: str
    count: int
    group_text: str
    names: List[str] = []   # rasm-eslatma uchun: barcha yo'q xodimlarning F.I.Sh. (telegram_id bor-yo'qligidan qat'i nazar)
    personal: List[BotAbsentEmployeeOut]


# ── Auth ──────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    phone: str
    password: str

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    id: int
    full_name: str
    role: str                         # hozir faol (tanlangan) rol
    department_id: Optional[int] = None
    phone: str
    roles: List[str] = []             # barcha rollari — almashtirish menyusi uchun

class SwitchRoleIn(BaseModel):
    role: RoleEnum


# ── Tabel ─────────────────────────────────────────────────────────────────────
class TabelDayIn(BaseModel):
    employee_id: int
    year: int
    month: int
    day: int
    code: str  # "8","4","X","Б","К","У/Т","М/Т",""

class TabelDayOut(BaseModel):
    id: int
    employee_id: int
    year: int
    month: int
    day: int
    code: str
    updated_at: datetime
    model_config = {"from_attributes": True}

class TabelBatchIn(BaseModel):
    """Bir oy uchun ko'p kunni bir vaqtda saqlash."""
    records: List[TabelDayIn]

class TabelMonthRecord(BaseModel):
    """Bir xodimning bir oylik tabeli."""
    employee_id: int
    full_name: str
    position: str
    work_rate: float
    days: dict  # {day: code}  e.g. {"1":"8","2":"X",...}
    locked: list[int] = []   # avtomatik aniqlangan (dam olish, bayram, ta'til...) — o'zgartirib bo'lmaydi
    model_config = {"from_attributes": True}


class AutoTabelRow(BaseModel):
    """Attendance/Employee.status asosida avtomatik hisoblangan bitta xodim qatori."""
    employee_id: int
    full_name: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    cells: dict  # {day: code}  e.g. {"1":"8","2":"X","15":"MT",...}
    # Kelgan kunlar tafsiloti: {day: {"check_in": "12:00", "late_min": 180 (sababsiz),
    #   "excused": true (vaqt qo'shildi), "excused_min": 60, "reason": "... sababsiz kechikish qo'shildi" | None,
    #   "note": {"type": "kechikish", "text": "...", "status": "sababli"} | None}}
    day_info: dict = {}
    worked_min: int = 0    # ishlagan vaqt: har kun 8 soat - sababsiz kechikish, daqiqada
    late_min: int = 0      # shu oydagi arizasiz kechikish, daqiqada
    note_late_min: int = 0 # ariza (ruxsat/obyektda) oralig'idan keyin kelgan vaqt — "ruxsatdan ortiq kechikish"
    excused_min: int = 0   # tasdiqlangan ariza bilan qo'shib berilgan vaqt, daqiqada
    ball: Optional[int] = None  # davomat mezoni bali (25 dan) — ishda bo'lmagan vaqtga qarab
    auto_cells: dict = {}  # kadr tuzatishisiz avtomatik hisoblangan kodlar
    overridden: List[int] = []  # kadr qo'lda tuzatgan kunlar

class TabelOverrideIn(BaseModel):
    employee_id: int
    year: int
    month: int
    # {kun: kod} — kod None bo'lsa tuzatish olib tashlanadi (avtomatik hisobga qaytadi)
    changes: Dict[str, Optional[str]]

class AutoTabelOut(BaseModel):
    days_in_month: int
    working_days: int      # shu oyning ish kunlari soni (dush-juma, bayramlarsiz)
    rows: List[AutoTabelRow]
    holidays: dict = {}    # {kun: bayram nomi}, masalan {"1": "Mustaqillik kuni"}
    workdays: List[int] = []  # ish kuni deb belgilangan shanba/yakshanba kunlari, masalan [6]
    late_limit_min: int = 60        # "Arizasiz kechikish" chegarasi (0:04/1:00)
    note_late_limit_min: int = 480  # "Ruxsatdan ortiq kechikish" chegarasi (2:54/8:00)


# ── Turniket davomat (xlsx import) ─────────────────────────────────────────────
class TurniketPreviewRow(BaseModel):
    row_index: int
    xlsx_name: str
    days_with_data: int
    matched_employee_id: Optional[int] = None
    matched_employee_name: Optional[str] = None
    confidence: str   # "exact" | "surname_only" | "none"

class TurniketPreviewOut(BaseModel):
    batch_id: str
    days_in_month: int
    rows: List[TurniketPreviewRow]

class TurniketCommitIn(BaseModel):
    batch_id: str
    corrections: Dict[int, Optional[int]] = {}   # row_index -> employee_id (None = o'tkazib yuborish)

class TurniketCommitOut(BaseModel):
    imported_employees: int
    imported_days: int
    skipped_rows: int

class TurniketDayDetail(BaseModel):
    day: int
    weekday: int   # 0=Dushanba ... 6=Yakshanba
    status: str    # "kelgan" | "kelmagan" | "dam_olish" | "bayram" | "kelajak" | "status_MT"/"status_O'"/"status_K"/"status_B"
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    worked_minutes: Optional[int] = None

class TurniketEmployeeMonthOut(BaseModel):
    employee_id: int
    full_name: str
    position: str
    department_name: Optional[str] = None
    days: List[TurniketDayDetail]
    kelgan_kunlar: int
    kelmagan_kunlar: int
    jami_ish_soati_min: int


# ── Attendance / Davomat ──────────────────────────────────────────────────────
class CheckInIn(BaseModel):
    latitude: float
    longitude: float

class AttendanceOut(BaseModel):
    id: int
    employee_id: int
    date: str
    check_in: datetime
    latitude: float
    longitude: float
    distance_m: Optional[float] = None
    late_minutes: int = 0          # ish boshlanish vaqtidan kechikish (daqiqa)
    check_in_local: Optional[str] = None  # "HH:MM" — UTC+5 mahalliy vaqt
    late_excused: bool = False     # kechikish uchun ariza kadr tomonidan tasdiqlangan
    late_reason: Optional[str] = None  # ariza oralig'idan keyin kelgani uchun qo'shilgan sababsiz vaqt izohi
    model_config = {"from_attributes": True}


# ── Employee photo ────────────────────────────────────────────────────────────
class PhotoIn(BaseModel):
    photo_base64: str  # "data:image/jpeg;base64,..."


# ── Attendance Note (kechikish / kelmaslik izohi) ──────────────────────────────
class AttendanceNoteIn(BaseModel):
    note_type: Literal["kechikish", "kelmaslik", "obyektda", "ruxsat"]
    date_from: str
    date_to: str
    expected_time: Optional[str] = None       # "kechikish" uchun taxminiy kelish vaqti, masalan "10:30"
    object_time_from: Optional[str] = None    # "obyektda" uchun vaqt oralig'i, masalan "09:00"
    object_time_to: Optional[str] = None
    object_latitude: Optional[float] = None   # "obyektda" uchun joriy joylashuv (ixtiyoriy)
    object_longitude: Optional[float] = None
    text: Optional[str] = None
    file_name: Optional[str] = None           # biriktirilgan fayl (ixtiyoriy, ≤5 MB)
    file_data: Optional[str] = None           # data URL yoki base64

class AttendanceNoteOut(BaseModel):
    id: int
    employee_id: int
    employee_nomi: Optional[str] = None
    position: Optional[str] = None
    department_nomi: Optional[str] = None
    note_type: str
    text: Optional[str] = None
    date_from: str
    date_to: str
    expected_time: Optional[str] = None
    object_time_from: Optional[str] = None
    object_time_to: Optional[str] = None
    object_latitude: Optional[float] = None
    object_longitude: Optional[float] = None
    file_name: Optional[str] = None           # bor bo'lsa — /attendance/notes/{id}/file orqali yuklanadi
    created_at: datetime
    review_status: str = "kutilmoqda"
    bolim_by_nomi: Optional[str] = None
    bolim_at: Optional[datetime] = None
    reviewed_by_nomi: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    zamdirektor_by_nomi: Optional[str] = None
    zamdirektor_at: Optional[datetime] = None
    pending_stage: Optional[str] = None       # ariza hozir qaysi bosqichda: "Bo'lim boshlig'i" / "Kadrlar bo'limi" / "Zamdirektor"
    pending_with: Optional[str] = None        # shu bosqichda ko'rib chiquvchi(lar) F.I.Sh.
    review_comment: Optional[str] = None      # yakuniy rad etish sababi
    doc_request_comment: Optional[str] = None # hujjat so'rash sababi
    doc_requested_by_nomi: Optional[str] = None
    doc_requested_at: Optional[datetime] = None
    proof_file_name: Optional[str] = None     # xodim yuklagan asos — /attendance/notes/{id}/proof-file
    proof_text: Optional[str] = None
    proof_at: Optional[datetime] = None
    model_config = {"from_attributes": True}

class AttendanceNoteReviewIn(BaseModel):
    # "hujjat" — rad etmasdan, xodimdan asos hujjat/rasm so'rash
    status: Literal["sababli", "sababsiz", "hujjat"]
    comment: Optional[str] = None             # rad etish / hujjat so'rashda majburiy

class AttendanceNoteProofIn(BaseModel):
    file_name: str
    file_data: str                            # data URL yoki base64 (≤5 MB)
    text: Optional[str] = None

class BotNoteReviewIn(BaseModel):
    telegram_id: int
    note_id: int
    stage: str          # tugma yuborilgan paytdagi bosqich (eski tugma bosilsa rad etiladi)
    approve: bool
    comment: Optional[str] = None
    request_doc: bool = False

class BotNoteProofIn(BaseModel):
    telegram_id: int
    note_id: Optional[int] = None   # bo'lmasa — xodimning hujjat so'ralgan oxirgi arizasi
    file_name: str
    file_data: str
    text: Optional[str] = None

class BotNoteReviewOut(BaseModel):
    ok: bool
    message: str


# ── Parolni Telegram orqali tiklash ────────────────────────────────────────────
class PasswordResetRequestOut(BaseModel):
    sent: bool
    expires_in_seconds: int

class PasswordResetVerifyIn(BaseModel):
    code: str

class PasswordResetConfirmIn(BaseModel):
    code: str
    new_password: str


# ── Attendance Admin ─────────────────────────────────────────────────────────
class AdminDavomatRow(BaseModel):
    employee_id: int
    full_name: str
    position: str
    department: Optional[str] = None
    check_in_local: Optional[str] = None   # "HH:MM" — kelgan bo'lsa
    late_minutes: Optional[int] = None     # None = kelmagan
    distance_m: Optional[float] = None
    arrived: bool


# ── Score / Ball ──────────────────────────────────────────────────────────────
class ScoreIn(BaseModel):
    employee_id: int
    year: int
    month: int
    bolim_ball: Optional[float] = None  # 0-23 (haftalik hisobotlar yig'indisi, avtomatik)
    kadr_ball: Optional[int] = None     # 0-25
    direktor_ball: Optional[int] = None # 0-100
    ijro_edo_ball: Optional[int] = None   # 0-32 (edo.ijro.uz)
    ijro_ichki_ball: Optional[int] = None # 0-20 (ichki xatlar)
    comment: Optional[str] = None

class ScoreOut(BaseModel):
    id: int
    employee_id: int
    year: int
    month: int
    bolim_ball: Optional[float] = None
    kadr_ball: Optional[int] = None
    direktor_ball: Optional[int] = None
    ijro_edo_ball: Optional[int] = None
    ijro_ichki_ball: Optional[int] = None
    comment: Optional[str] = None
    report_file_name: Optional[str] = None   # fayl nomi (ko'rsatish uchun)
    updated_at: datetime
    model_config = {"from_attributes": True}


class ReportFileIn(BaseModel):
    employee_id: int
    year: int
    month: int
    file_name: str
    file_b64: str   # "data:application/pdf;base64,..."


# ── Kadr/Ijro/Direktor ball berish ───────────────────────────────────────────
class SetRoleIn(BaseModel):
    role: RoleEnum
    extra_roles: Optional[List[RoleEnum]] = None   # berilsa — qo'shimcha rollar shu ro'yxatga almashtiriladi

class EmpScoreRowOut(BaseModel):
    """Barcha xodimlar + oy bali — kadr/ijro/direktor sahifalari uchun."""
    employee_id:    int
    full_name:      str
    position:       str
    role:           str
    department_id:  Optional[int] = None
    department_name:Optional[str] = None
    bolim_ball:     Optional[float] = None
    kadr_ball:      Optional[int] = None
    direktor_ball:  Optional[int] = None
    ijro_edo_ball:  Optional[int] = None
    ijro_ichki_ball: Optional[int] = None
    report_file_name: Optional[str] = None

class BulkScoreItemIn(BaseModel):
    employee_id:    int
    bolim_ball:     Optional[float] = None
    kadr_ball:      Optional[int] = None
    direktor_ball:  Optional[int] = None
    ijro_edo_ball:  Optional[int] = None
    ijro_ichki_ball: Optional[int] = None

class BulkScoreIn(BaseModel):
    year:       int
    month:      int
    employees:  List[BulkScoreItemIn]


# ── Haftalik hisobot ─────────────────────────────────────────────────────────
class WeekInfo(BaseModel):
    week: int
    start: date
    end: date
    label: str
    max_ball: float
    is_current: bool = False

class WeeklyReportUploadIn(BaseModel):
    year: int
    month: int
    week: int
    description: Optional[str] = None   # bajarilgan ish tavsifi (CKEditor HTML)

class WeeklyReportScoreIn(BaseModel):
    ball: float

class WeeklyReportFileIn(BaseModel):
    file_name: str
    file_b64: str   # "data:application/pdf;base64,..."

class WeeklyReportFileOut(BaseModel):
    id: int
    file_name: str
    uploaded_at: Optional[datetime] = None
    model_config = {"from_attributes": True}

class SheetPreviewOut(BaseModel):
    """Excel varag'i — saytda ko'rsatish uchun."""
    name: str
    rows: List[List[str]]
    truncated: bool = False

class WeeklyReportOut(BaseModel):
    id: int
    employee_id: int
    employee_name: Optional[str] = None
    year: int
    month: int
    week: int
    week_label: Optional[str] = None
    max_ball: Optional[float] = None
    is_current: bool = False
    upload_open: bool = False    # is_current YOKI vaqtincha uzaytirilgan muddat ichida
    open_until: Optional[datetime] = None   # uzaytirilgan bo'lsa, muddat vaqti
    description: Optional[str] = None
    file_name: Optional[str] = None   # legacy — yangi tizimda `files_count`/`GET .../files` ishlatiladi
    files_count: int = 0
    uploaded_at: Optional[datetime] = None
    ball: Optional[float] = None
    confirmed_at: Optional[datetime] = None
    confirmed_by: Optional[int] = None
    model_config = {"from_attributes": True}

class WeeklyTeamRowOut(BaseModel):
    """Bitta xodim + shu oydagi barcha haftalik hisobotlari (tasdiqlovchi ko'rinishi)."""
    employee_id: int
    full_name: str
    position: str
    department_name: Optional[str] = None
    weeks: List[WeeklyReportOut]
    bolim_ball: Optional[float] = None

class PendingMessageOut(BaseModel):
    text: str
    count: int

class TelegramMessageIn(BaseModel):
    text: str


# ── Haftalik hisobot muddatini vaqtincha uzaytirish (superadmin/direktor) ────
class WeeklyWindowOverrideIn(BaseModel):
    year: int
    month: int
    week: int
    open_until: datetime   # mahalliy (UTC+5) vaqt, masalan "2026-08-13T11:00:00"

class WeeklyWindowOverrideOut(BaseModel):
    id: int
    year: int
    month: int
    week: int
    open_until: datetime
    created_by: Optional[int] = None
    model_config = {"from_attributes": True}

class MissingReportOut(BaseModel):
    week: int
    week_label: str
    count: int
    names: List[str]
    text: str


# ── Hisobot topshirish holati (Oylik hisobot sahifasi) ───────────────────────
class SubmissionPeriodOut(BaseModel):
    """Oydagi bitta hisobot davri (2026-oktabrdan — butun oy)."""
    week: int
    label: str
    submitted: bool = False
    report_id: Optional[int] = None
    uploaded_at: Optional[datetime] = None
    ball: Optional[float] = None
    excerpt: Optional[str] = None       # ish tavsifining boshi (oddiy matn)
    files: List[WeeklyReportFileOut] = []

class SubmissionEmployeeOut(BaseModel):
    employee_id: int
    full_name: str
    position: str
    status: Literal["topshirgan", "topshirmagan"]
    periods: List[SubmissionPeriodOut]
    bolim_ball: Optional[float] = None   # bo'lim boshlig'i bahosi (0-23)
    kadr_ball: Optional[float] = None    # kadrlar bo'limi bahosi (0-25)

class SubmissionDeptOut(BaseModel):
    id: int
    name: str
    employees: List[SubmissionEmployeeOut]

class SubmissionsOut(BaseModel):
    year: int
    month: int
    period_label: str
    is_future: bool
    total: int        # hisobot topshirishi kerak bo'lganlar
    submitted: int
    missing: int
    departments: List[SubmissionDeptOut]

class SubmissionsTelegramOut(BaseModel):
    count: int
    images: List[str]     # data-URI PNG


# ── Xodim oylik hisoboti (direktor sahifasi) ─────────────────────────────────
class MonthlyReportSummary(BaseModel):
    kelgan_kunlar: int
    kechikkan_kunlar: int
    kelmagan_kunlar: int
    ish_kunlari_jami: int          # oyning dushanba-juma kunlari soni
    jami_ish_soati_min: int        # daqiqada — frontend "HH:MM"ga formatlaydi

class MonthlyReportCalendarDay(BaseModel):
    day: int
    weekday: int    # 0=Dushanba .. 6=Yakshanba
    status: Literal["kelgan", "kechikkan", "kelmagan", "dam_olish", "bayram", "kelajak"]
    time: Optional[str] = None   # "kelgan"/"kechikkan" uchun kelish vaqti, "09:03"

class MonthlyReportWeekRow(BaseModel):
    week: int
    label: str
    description: Optional[str] = None   # bajarilgan ish tavsifi (CKEditor HTML)
    files_count: int = 0
    uploaded_at: Optional[datetime] = None
    ball: Optional[float] = None
    report_id: Optional[int] = None   # WeeklyReport.id — fayllar ro'yxatini olish uchun

class MonthlyReportTimeAnalysis(BaseModel):
    samarali_min: int
    kechikish_min: int
    total_min: int          # oyning talab qilinadigan jami soati (ish_kunlari_jami * 8 soat)
    samarali_pct: float
    kechikish_pct: float

class MonthlyReportScoreItem(BaseModel):
    label: str
    ball: Optional[float] = None
    max_ball: float

class MonthlyReportScores(BaseModel):
    ijro_edo: MonthlyReportScoreItem
    ijro_ichki: MonthlyReportScoreItem
    kadr: MonthlyReportScoreItem
    bolim: MonthlyReportScoreItem
    umumiy: MonthlyReportScoreItem
    comment: Optional[str] = None

class MonthlyReportOut(BaseModel):
    report_id: str
    report_date: str
    period_label: str
    employee_id: int
    full_name: str
    position: str
    department_name: Optional[str] = None
    phone: str
    has_photo: bool
    summary: MonthlyReportSummary
    calendar: List[MonthlyReportCalendarDay]
    notes: List["AttendanceNoteOut"] = []   # shu oyni qamrab oladigan izohlar/arizalar — kalendarda belgi+modal uchun
    weekly_reports: List[MonthlyReportWeekRow]
    time_analysis: MonthlyReportTimeAnalysis
    scores: MonthlyReportScores
    prepared_by_name: Optional[str] = None
    approved_by_name: Optional[str] = None


# ── Barcha xodimlar oylik davomat jadvali (XLSX ko'rish/yuklab olish) ────────
class MonthlyTableCell(BaseModel):
    day: int
    status: Literal["kelgan", "kechikkan", "kelmagan", "kelajak"]
    time: Optional[str] = None
    late_min: Optional[int] = None

class MonthlyTableDayLabel(BaseModel):
    day: int
    label: str   # "01.08"

class MonthlyTableRow(BaseModel):
    employee_id: int
    full_name: str
    department_name: Optional[str] = None
    cells: List[Optional[MonthlyTableCell]]
    kelgan: int
    kechikkan: int
    kelmagan: int

class MonthlyTableOut(BaseModel):
    period_label: str
    days: List[MonthlyTableDayLabel]
    rows: List[MonthlyTableRow]


# ── Ijro hujjatlari ───────────────────────────────────────────────────────────
class IjroDocIn(BaseModel):
    tur:                      IjroDocTur         = IjroDocTur.kiruvchi
    manba:                    IjroDocManba
    hujjat_raqami:            Optional[str]      = None
    hujjat_sanasi:            Optional[str]      = None
    sarlavha:                 Optional[str]      = None
    mazmun:                   Optional[str]      = None
    qoshimcha_malumot:        Optional[str]      = None
    masul_orinbosar_id:       Optional[int]      = None
    masul_bolimlar:           Optional[str]      = None   # JSON "[1,3]"
    masul_bolimlar_xodimlar:  Optional[str]      = None   # JSON {"1": 12, "3": 45} — bo'lim_id -> boshlang'ich ijrochi xodim_id
    ijrochi_turi:             Literal["asosiy", "qoshimcha"] = "asosiy"
    ijro_muddati:             Optional[datetime] = None
    davriyligi:               IjroDocDavriyligi  = IjroDocDavriyligi.bir_martalik
    kelishuvchi_tashkilotlar: Optional[str]      = None
    fayl_name:                Optional[str]      = None
    fayl_b64:                 Optional[str]      = None

class IjroDocOut(BaseModel):
    id:                       int
    tur:                      IjroDocTur
    manba:                    IjroDocManba
    hujjat_raqami:            Optional[str]      = None
    hujjat_sanasi:            Optional[str]      = None
    sarlavha:                 Optional[str]      = None
    mazmun:                   Optional[str]      = None
    qoshimcha_malumot:        Optional[str]      = None
    masul_orinbosar_id:       Optional[int]      = None
    masul_orinbosar_nomi:     Optional[str]      = None
    masul_bolimlar:           Optional[str]      = None
    masul_bolimlar_nomi:      Optional[str]      = None   # "Bo'lim A, Bo'lim B"
    masul_bolimlar_info:      Optional[str]      = None   # JSON: [{id,name,holati}]
    masul_bolim_boshliqlari_nomi: Optional[str]  = None   # rad etilmagan bo'lim(lar) boshlig'i F.I.Sh.
    ijrochi_turi:             str                = "asosiy"
    ijro_muddati:             Optional[datetime] = None
    davriyligi:               IjroDocDavriyligi
    kelishuvchi_tashkilotlar: Optional[str]      = None
    fayl_name:                Optional[str]      = None
    fayl_b64:                 Optional[str]      = None
    holati:                   IjroDocHolati
    qayta_sabab:              Optional[str]      = None
    created_by:               Optional[int]      = None
    created_by_nomi:          Optional[str]      = None   # topshiriqni kiritgan akkaunt (F.I.Sh.)
    created_at:               Optional[datetime] = None
    model_config = {"from_attributes": True}

class IjroDocListOut(BaseModel):
    """Ro'yxat (list) uchun yengil variant — fayl_b64 (og'ir base64 blob) chiqarilmaydi,
    faqat bitta hujjat ochilganda (/{doc_id} yoki /{doc_id}/tracking) to'liq keladi."""
    id:                       int
    tur:                      IjroDocTur
    manba:                    IjroDocManba
    hujjat_raqami:            Optional[str]      = None
    hujjat_sanasi:            Optional[str]      = None
    sarlavha:                 Optional[str]      = None
    mazmun:                   Optional[str]      = None
    qoshimcha_malumot:        Optional[str]      = None
    masul_orinbosar_id:       Optional[int]      = None
    masul_orinbosar_nomi:     Optional[str]      = None
    masul_bolimlar:           Optional[str]      = None
    masul_bolimlar_nomi:      Optional[str]      = None
    masul_bolimlar_info:      Optional[str]      = None
    masul_bolim_boshliqlari_nomi: Optional[str]  = None
    ijrochi_turi:             str                = "asosiy"
    ijro_muddati:             Optional[datetime] = None
    davriyligi:               IjroDocDavriyligi
    kelishuvchi_tashkilotlar: Optional[str]      = None
    fayl_name:                Optional[str]      = None
    holati:                   IjroDocHolati
    qayta_sabab:              Optional[str]      = None
    created_by:               Optional[int]      = None
    created_by_nomi:          Optional[str]      = None   # topshiriqni kiritgan akkaunt (F.I.Sh.)
    created_at:               Optional[datetime] = None
    model_config = {"from_attributes": True}

class IjroDocStatusIn(BaseModel):
    holati:      IjroDocHolati
    qayta_sabab: Optional[str] = None

class IjroDocBolimAssignLogOut(BaseModel):
    id:               int
    xodim_id:         int
    xodim_nomi:       Optional[str] = None
    assigned_by:      Optional[int] = None
    assigned_by_nomi: Optional[str] = None
    assigned_at:      Optional[datetime] = None
    model_config = {"from_attributes": True}

class IjroDocBolimReviewLogOut(BaseModel):
    id:               int
    qaror:            str
    izoh:             Optional[str] = None
    reviewed_by_nomi: Optional[str] = None
    reviewed_at:      Optional[datetime] = None
    model_config = {"from_attributes": True}

class IjroDocBolimOut(BaseModel):
    id:            int
    doc_id:        Optional[int]   = None
    bolim_id:      int
    bolim_nomi:    Optional[str]   = None
    holati:        IjroDocBolimHolati
    izoh:          Optional[str]   = None
    assigned_at:   Optional[datetime] = None
    qaror_at:      Optional[datetime] = None
    qaror_by_nomi: Optional[str]   = None
    xodim_id:         Optional[int] = None
    xodim_nomi:       Optional[str] = None
    xodim_assigned_at: Optional[datetime] = None
    assign_log:    List[IjroDocBolimAssignLogOut] = []
    review_log:    List[IjroDocBolimReviewLogOut] = []
    # Topshiriqni yakunlash (bajarildi deb belgilash) — izoh + fayllar
    yakunlash_izohi:    Optional[str] = None
    yakunlash_fayllar:  List["YakunlashFayl"] = []
    yakunlangan_at:     Optional[datetime] = None
    yakunlagan_by_nomi: Optional[str] = None
    # doc preview fields (for list display)
    doc_sarlavha:      Optional[str] = None
    doc_mazmun:        Optional[str] = None
    doc_qoshimcha_malumot: Optional[str] = None
    doc_manba:         Optional[str] = None
    doc_hujjat_raqami: Optional[str] = None
    doc_ijro_muddati:  Optional[datetime] = None
    model_config = {"from_attributes": True}

class IjroDocBolimQaror(BaseModel):
    holati: IjroDocBolimHolati
    izoh:   Optional[str] = None

class YakunlashFayl(BaseModel):
    name: str
    b64:  str

class IjroDocBolimYakunlashIn(BaseModel):
    izoh:    Optional[str] = None
    fayllar: List[YakunlashFayl] = []

class IjroReviewIn(BaseModel):
    qaror: Literal["yechish", "rad_etish"]
    izoh:  Optional[str] = None

class AssignXodimIn(BaseModel):
    xodim_id: int

class IjroDocTracking(BaseModel):
    """Direktor uchun hujjat to'liq holati."""
    doc:      "IjroDocOut"
    bolimlar: List[IjroDocBolimOut]

class BolimAddIn(BaseModel):
    bolim_id: int


# ── Ichki hujjatlar (Xodim -> Bo'lim boshlig'i -> Zamdirektor -> Ijro) ───────

class InternalDocumentLogOut(BaseModel):
    id:           int
    action:       str
    izoh:         Optional[str] = None
    actor_nomi:   Optional[str] = None
    created_at:   Optional[datetime] = None
    model_config = {"from_attributes": True}

class InternalDocumentListOut(BaseModel):
    """Ro'yxat ko'rinishi uchun yengil variant — log/fayl_b64siz."""
    id:               int
    hujjat_raqami:    str
    nomi:             str
    department_id:    int
    department_nomi:  Optional[str] = None
    zamdirektor_id:   Optional[int] = None
    zamdirektor_nomi: Optional[str] = None
    status:           InternalDocumentStatus
    rad_sababi:       Optional[str] = None
    parent_doc_id:    Optional[int] = None
    created_by:       int
    created_by_nomi:  Optional[str] = None
    created_at:       Optional[datetime] = None
    editable:         bool = False   # joriy foydalanuvchi (agar u yaratgan bo'lsa) tahrirlashi/o'chirishi mumkinmi
    model_config = {"from_attributes": True}

class InternalDocumentOut(InternalDocumentListOut):
    mazmun:    Optional[str] = None
    fayl_name: Optional[str] = None
    log:       List[InternalDocumentLogOut] = []

class InternalDocumentIn(BaseModel):
    nomi:           str
    mazmun:         Optional[str] = None
    fayl_name:      Optional[str] = None
    fayl_b64:       Optional[str] = None
    zamdirektor_id: Optional[int] = None   # bo'lim boshlig'i o'zi yaratganda majburiy
    parent_doc_id:  Optional[int] = None   # rad etilib qayta yuborilayotgan bo'lsa

class InternalDocApproveIn(BaseModel):
    zamdirektor_id: int

class InternalDocRejectIn(BaseModel):
    izoh: str

class InternalDocumentEditIn(BaseModel):
    nomi:      Optional[str] = None
    mazmun:    Optional[str] = None
    fayl_name: Optional[str] = None
    fayl_b64:  Optional[str] = None


class IjroDocUpdate(BaseModel):
    tur:                      Optional[IjroDocTur]         = None
    manba:                    Optional[IjroDocManba]        = None
    hujjat_raqami:            Optional[str]                = None
    hujjat_sanasi:            Optional[str]                = None
    sarlavha:                 Optional[str]                = None
    mazmun:                   Optional[str]                = None
    qoshimcha_malumot:        Optional[str]                = None
    masul_orinbosar_id:       Optional[int]                = None
    masul_bolimlar:           Optional[str]                = None
    ijrochi_turi:             Optional[Literal["asosiy", "qoshimcha"]] = None
    ijro_muddati:             Optional[datetime]           = None
    davriyligi:               Optional[IjroDocDavriyligi]  = None
    kelishuvchi_tashkilotlar: Optional[str]                = None
    fayl_name:                Optional[str]                = None
    fayl_b64:                 Optional[str]                = None
