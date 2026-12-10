import enum
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, Enum as SAEnum, DateTime, UniqueConstraint, Text, BigInteger, JSON, event, false
from sqlalchemy.orm import relationship, Session, with_loader_criteria
from .database import Base


class RoleEnum(str, enum.Enum):
    superadmin          = "superadmin"
    direktor            = "direktor"
    zamdirektor         = "zamdirektor"
    bolim_boshligi      = "bolim_boshligi"
    boshqarma_boshligi  = "boshqarma_boshligi"
    xodim               = "xodim"
    kadr                = "kadr"    # kadrlar bo'limi vakili — kadr_ball beradi
    ijro                = "ijro"    # ijro nazorati vakili  — ijro_edo_ball va ijro_ichki_ball beradi

    # superadmin-like roles (can see everything)
    @classmethod
    def admin_roles(cls):
        return {cls.superadmin, cls.direktor, cls.zamdirektor}


class EmployeeStatusEnum(str, enum.Enum):
    faol                = "faol"                 # oddiy, faol ishlamoqda
    otpuska             = "otpuska"              # mehnat ta'tilida — muddatli (date_from/date_to)
    dekret              = "dekret"               # dekretda — muddatsiz
    shafyor_farrosh     = "shafyor_farrosh"      # texnik xodimlar — davomat/telegram eslatmalariga kiritilmaydi
    xizmat_safarida     = "xizmat_safarida"      # xizmat safarida — muddatli
    oquv_tatilida       = "oquv_tatilida"        # o'quv ta'tilida — muddatli
    mehnatga_layoqatsiz = "mehnatga_layoqatsiz"  # bolnichniy — muddatli
    online              = "online"               # masofada (onlayn) ishlaydi — muddatli
    ish_haqisiz_tatil   = "ish_haqisiz_tatil"    # BS — ish haqi saqlanmaydigan ta'til — muddatli


class DeptTypeEnum(str, enum.Enum):
    rahbariyat  = "rahbariyat"
    bolim       = "bolim"
    boshqarma   = "boshqarma"
    xizmat      = "xizmat"


class WorkLocationEnum(str, enum.Enum):
    vazirlik     = "vazirlik"
    labaratoriya = "labaratoriya"


class Department(Base):
    __tablename__ = "departments"

    id        = Column(Integer, primary_key=True, index=True)
    name      = Column(String(400), nullable=False)
    dept_type = Column(SAEnum(DeptTypeEnum, name="dept_type_enum"), nullable=False)
    order_num = Column(Integer, default=0)

    employees = relationship("Employee", back_populates="department")


class Employee(Base):
    __tablename__ = "employees"

    id              = Column(Integer, primary_key=True, index=True)
    full_name       = Column(String(200), nullable=False)
    position        = Column(String(300), nullable=False)
    department_id   = Column(Integer, ForeignKey("departments.id"), nullable=True)
    work_rate       = Column(Float, default=1.0, nullable=False)
    # Shaxsiy ish vaqti (0,5 stavka: "09:00"–"13:00" yoki "14:00"–"18:00"). Bo'sh — 09:00–18:00
    work_start      = Column(String(5), nullable=True)
    work_end        = Column(String(5), nullable=True)
    phone           = Column(String(20), unique=True, nullable=False, index=True)
    hashed_password = Column(String(200), nullable=False)
    enc_password    = Column(Text, nullable=True)   # joriy parol, qaytarib olinadigan shifrda (superadmin uchun)
    role            = Column(SAEnum(RoleEnum, name="role_enum"), default=RoleEnum.xodim, nullable=False)
    # Qo'shimcha rollar (masalan, bo'lim boshlig'i + ijro vakili): ",ijro,kadr,".
    # Xodim yuqoridagi menyudan rolni almashtiradi — tanlangan rol JWT'dagi "ar"
    # orqali shu so'rov uchun `role` o'rniga qo'yiladi (deps.get_current_employee).
    extra_roles     = Column(String(200), nullable=True)
    status          = Column(SAEnum(EmployeeStatusEnum, name="employee_status_enum"), default=EmployeeStatusEnum.faol, nullable=False)
    status_date_from = Column(String(10), nullable=True)   # "YYYY-MM-DD" — muddatli statuslar uchun (otpuska, safar, o'quv, bolnichniy)
    status_date_to   = Column(String(10), nullable=True)   # shu sana o'tgach avtomatik "faol"ga qaytariladi
    is_active       = Column(Boolean, default=True, nullable=False)
    photo_base64    = Column(Text, nullable=True)   # "data:image/jpeg;base64,..." — yuz tanish uchun
    telegram_id       = Column(BigInteger, unique=True, nullable=True)
    telegram_username = Column(String(100), nullable=True)
    work_location   = Column(SAEnum(WorkLocationEnum, name="work_location_enum"), default=WorkLocationEnum.vazirlik, nullable=False)
    # Ishdan bo'shagan xodim o'chirilmaydi — arxivga o'tkaziladi: ro'yxatlarda ko'rinmaydi,
    # tizimga kira olmaydi, lekin davomati, KPI va boshqa tarixi saqlanib qoladi.
    is_archived     = Column(Boolean, default=False, server_default=false(), nullable=False)
    archived_at     = Column(DateTime, nullable=True)

    department      = relationship("Department", back_populates="employees")

    @property
    def extra_role_list(self) -> list[str]:
        return [r for r in (self.extra_roles or "").split(",") if r]

    @property
    def primary_role(self) -> "RoleEnum":
        """Bazadagi asosiy rol (rol almashtirilgan bo'lsa ham)."""
        return self.__dict__.get("_primary_role") or self.role

    @property
    def roles(self) -> list[str]:
        """Barcha rollari — birinchisi asosiy rol."""
        p = self.primary_role.value
        return [p] + [r for r in self.extra_role_list if r != p]

    @property
    def all_roles(self) -> set:
        return {RoleEnum(r) for r in self.roles}

    def has_role(self, *roles) -> bool:
        return bool(self.all_roles & set(roles))
    tabel_records   = relationship("TabelRecord", foreign_keys="TabelRecord.employee_id", back_populates="employee")
    scores          = relationship("Score", foreign_keys="Score.employee_id", back_populates="employee")

    @property
    def has_photo(self) -> bool:
        return bool(self.photo_base64)


class TabelRecord(Base):
    """Oylik davomat jadvali — har bir xodim, har bir kun."""
    __tablename__ = "tabel_records"
    __table_args__ = (
        UniqueConstraint("employee_id", "year", "month", "day", name="uq_tabel_day"),
    )

    id          = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    year        = Column(Integer, nullable=False)
    month       = Column(Integer, nullable=False)   # 1-12
    day         = Column(Integer, nullable=False)   # 1-31
    code        = Column(String(10), default="8")   # "8","4","X","Б","К","У/Т","М/Т",""
    updated_at  = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)

    employee    = relationship("Employee", foreign_keys=[employee_id], back_populates="tabel_records")
    author      = relationship("Employee", foreign_keys=[created_by])


class Attendance(Base):
    """Xodim ishga kelganini GPS bilan belgilash — har kuni bir marta."""
    __tablename__ = "attendances"
    __table_args__ = (
        UniqueConstraint("employee_id", "date", name="uq_attendance_day"),
    )

    id          = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    date        = Column(String(10), nullable=False)   # "2026-06-09" (YYYY-MM-DD)
    check_in    = Column(DateTime, default=datetime.utcnow)  # aniq vaqt (UTC)
    latitude    = Column(Float, nullable=False)
    longitude   = Column(Float, nullable=False)
    distance_m  = Column(Float, nullable=True)         # binogacha masofa (metr)
    source      = Column(String(20), nullable=True)    # None — ilova/sayt, "telegram" — bot jonli lokatsiyasi

    employee    = relationship("Employee", foreign_keys=[employee_id])


class AttendanceNote(Base):
    """Xodimning kechikish/kelmaslik haqidagi arizasi — bitta kun yoki sanalar
    oralig'i (date_from—date_to) uchun yoziladi. Oddiy xodim yozsa — bo'lim
    boshlig'i va kadr roliga; bo'lim boshlig'i yozsa — faqat kadr roliga
    ko'rinadi. Har yuborilishda yangi ariza sifatida saqlanadi (tarix)."""
    __tablename__ = "attendance_notes"

    id            = Column(Integer, primary_key=True, index=True)
    employee_id   = Column(Integer, ForeignKey("employees.id"), nullable=False)
    note_type     = Column(String(20), nullable=False)   # "kechikish" | "kelmaslik" | "obyektda" | "ruxsat"
    text          = Column(Text, nullable=True)
    date_from     = Column(String(10), nullable=False)   # "2026-06-09"
    date_to       = Column(String(10), nullable=False)   # "2026-06-09"
    expected_time = Column(String(5), nullable=True)     # "kechikish" uchun taxminiy kelish vaqti, "10:30"
    object_time_from = Column(String(5), nullable=True)  # "obyektda" uchun vaqt oralig'i, "09:00"
    object_time_to   = Column(String(5), nullable=True)  # "obyektda" uchun vaqt oralig'i, "14:00"
    object_latitude  = Column(Float, nullable=True)       # "obyektda" uchun joriy joylashuv (ixtiyoriy)
    object_longitude = Column(Float, nullable=True)
    file_name     = Column(String(255), nullable=True)   # biriktirilgan fayl (≤5 MB)
    file_type     = Column(String(100), nullable=True)
    file_b64      = Column(Text, nullable=True)
    created_at    = Column(DateTime, default=datetime.utcnow)

    # Tasdiqlash bosqichlari (note_flow.py):
    #   barcha arizalar: "kutilmoqda" -> (kadr) -> "sababli" | "sababsiz"
    #                    "kutilmoqda" -> (kadr: hujjat so'radi) -> "hujjat_kutilmoqda" -> (xodim asos yukladi) -> "kutilmoqda"
    #   kadr qaroridan keyin oddiy xodimning bo'lim boshlig'iga Telegram'da ma'lumot xabari boradi.
    #   ("bolim_kutilmoqda", "kadr_tasdiqladi" — faqat eski arizalarda.)
    # Rad etish istalgan bosqichda darhol "sababsiz" (yakuniy) deb belgilaydi.
    review_status = Column(String(20), nullable=False, default="kutilmoqda")
    bolim_by      = Column(Integer, ForeignKey("employees.id"), nullable=True)   # bo'lim boshlig'i bosqichi
    bolim_at      = Column(DateTime, nullable=True)
    reviewed_by   = Column(Integer, ForeignKey("employees.id"), nullable=True)   # kadr bosqichi
    reviewed_at   = Column(DateTime, nullable=True)
    zamdirektor_by = Column(Integer, ForeignKey("employees.id"), nullable=True)  # zamdirektor bosqichi
    zamdirektor_at = Column(DateTime, nullable=True)

    # Rad etish / hujjat so'rash (note_flow.py):
    #   kadr "Rad etish" bosganda sabab yozadi. "Hujjat so'rash" tanlansa —
    #   "hujjat_kutilmoqda": xodim (sayt yoki bot orqali) asos hujjat/rasm yuklaydi,
    #   ariza yana "kutilmoqda" bo'lib kadrga qaytadi va kadr tasdiqlaydi/rad etadi.
    review_comment   = Column(Text, nullable=True)          # yakuniy rad etish sababi
    doc_request_comment = Column(Text, nullable=True)       # hujjat so'rash sababi ("shifokor ma'lumotnomasini yuklang")
    doc_requested_by = Column(Integer, ForeignKey("employees.id"), nullable=True)
    doc_requested_at = Column(DateTime, nullable=True)
    proof_file_name  = Column(String(255), nullable=True)   # xodim yuklagan asos (≤5 MB)
    proof_file_type  = Column(String(100), nullable=True)
    proof_file_b64   = Column(Text, nullable=True)
    proof_text       = Column(Text, nullable=True)
    proof_at         = Column(DateTime, nullable=True)

    employee    = relationship("Employee", foreign_keys=[employee_id])
    doc_requester = relationship("Employee", foreign_keys=[doc_requested_by])
    bolim_reviewer = relationship("Employee", foreign_keys=[bolim_by])
    reviewer    = relationship("Employee", foreign_keys=[reviewed_by])
    zamdirektor_reviewer = relationship("Employee", foreign_keys=[zamdirektor_by])


class AttendanceNoteTgMessage(Base):
    """Arizani ko'rib chiquvchilarga Telegram'da yuborilgan xabar (inline
    tugmalar bilan). Bosqich yakunlanganda (saytda yoki botda) shu xabarlar
    tahrirlanadi — tugmalar olib tashlanib, natija yoziladi."""
    __tablename__ = "attendance_note_tg_messages"

    id          = Column(Integer, primary_key=True, index=True)
    note_id     = Column(Integer, ForeignKey("attendance_notes.id", ondelete="CASCADE"), nullable=False, index=True)
    stage       = Column(String(20), nullable=False)    # yuborilgan paytdagi review_status
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)  # qabul qiluvchi
    chat_id     = Column(BigInteger, nullable=False)
    message_id  = Column(BigInteger, nullable=False)
    closed      = Column(Boolean, default=False, nullable=False)
    created_at  = Column(DateTime, default=datetime.utcnow)


class TurniketAttendance(Base):
    """Turniket (badge-reader) eksport xlsx faylidan import qilingan kunlik
    kirish/chiqish vaqtlari. Attendance (GPS/yuz orqali o'z-o'zini belgilash)
    jadvalidan mustaqil — ikkalasini solishtirish uchun alohida saqlanadi."""
    __tablename__ = "turniket_attendances"
    __table_args__ = (
        UniqueConstraint("employee_id", "date", name="uq_turniket_day"),
    )

    id             = Column(Integer, primary_key=True, index=True)
    employee_id    = Column(Integer, ForeignKey("employees.id"), nullable=False)
    date           = Column(String(10), nullable=False)   # "2026-06-09" (YYYY-MM-DD)
    check_in       = Column(String(5), nullable=True)     # "HH:MM"
    check_out      = Column(String(5), nullable=True)     # "HH:MM"
    worked_minutes = Column(Integer, nullable=True)       # "Ish vaqti" ustunidan

    created_at = Column(DateTime, default=datetime.utcnow)

    employee = relationship("Employee", foreign_keys=[employee_id])


class TurniketNameAlias(Base):
    """Kadr xlsx dagi bir ismni qo'lda biror xodimga bog'lasa (algoritm topa
    olmagan yoki noto'g'ri taxmin qilgan holatda), shu moslik shu yerda eslab
    qolinadi — keyingi oylarda xuddi shu ism yana chiqsa, qayta qo'lda
    tanlashning hojati bo'lmaydi."""
    __tablename__ = "turniket_name_aliases"

    id              = Column(Integer, primary_key=True, index=True)
    normalized_name = Column(String(200), unique=True, nullable=False)
    employee_id     = Column(Integer, ForeignKey("employees.id"), nullable=False)
    created_at      = Column(DateTime, default=datetime.utcnow)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    employee = relationship("Employee", foreign_keys=[employee_id])


class TurniketImportBatch(Base):
    """Xlsx yuklab /turniket/preview chaqirilganda tahlil natijasi shu yerda
    vaqtincha saqlanadi (kun-kun ma'lumoti bilan) — kadr tuzatishlarni tanlab
    /turniket/commit chaqirganda qayta o'qiladi va o'chiriladi."""
    __tablename__ = "turniket_import_batches"

    id           = Column(String(36), primary_key=True)
    year         = Column(Integer, nullable=False)
    month        = Column(Integer, nullable=False)
    payload_json = Column(Text, nullable=False)
    uploaded_by  = Column(Integer, ForeignKey("employees.id"), nullable=False)
    created_at   = Column(DateTime, default=datetime.utcnow)


class PasswordResetCode(Base):
    """Profil sahifasidan parolni o'zgartirish uchun Telegram orqali
    yuboriladigan 5 xonali tasdiqlash kodi (3 daqiqa amal qiladi)."""
    __tablename__ = "password_reset_codes"

    id          = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    code        = Column(String(5), nullable=False)
    expires_at  = Column(DateTime, nullable=False)
    used_at     = Column(DateTime, nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)

    employee    = relationship("Employee", foreign_keys=[employee_id])


class Score(Base):
    """Oylik ball baholash jadvali."""
    __tablename__ = "scores"
    __table_args__ = (
        UniqueConstraint("employee_id", "year", "month", name="uq_score_month"),
    )

    id              = Column(Integer, primary_key=True, index=True)
    employee_id     = Column(Integer, ForeignKey("employees.id"), nullable=False)
    year            = Column(Integer, nullable=False)
    month           = Column(Integer, nullable=False)  # 1-12
    bolim_ball      = Column(Float, nullable=True)      # 0-23,  haftalik tasdiqlangan hisobotlar yig'indisi (avtomatik)
    kadr_ball       = Column(Integer, nullable=True)   # 0-25,  kadrlar bo'limi beradi
    direktor_ball   = Column(Integer, nullable=True)   # 0-100, direktor beradi
    ijro_edo_ball   = Column(Integer, nullable=True)   # 0-32,  ijro nazorati — edo.ijro.uz
    ijro_ichki_ball = Column(Integer, nullable=True)   # 0-20,  ijro nazorati — ichki xatlar
    comment         = Column(String(500), nullable=True)
    report_file_name = Column(String(255), nullable=True)  # yuklangan fayl nomi
    report_file_b64  = Column(Text, nullable=True)          # fayl base64 (PDF/doc)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by      = Column(Integer, ForeignKey("employees.id"), nullable=True)

    employee        = relationship("Employee", foreign_keys=[employee_id], back_populates="scores")
    author          = relationship("Employee", foreign_keys=[created_by])


class IjroDocManba(str, enum.Enum):
    pq_pf    = "pq_pf"
    vm       = "vm"
    qv       = "qv"
    direktor = "direktor"

class IjroDocHolati(str, enum.Enum):
    jarayonda            = "jarayonda"
    bajarildi            = "bajarildi"
    muddati_yaqin        = "muddati_yaqin"
    kechikmoqda          = "kechikmoqda"
    bolimga_yonaltirildi = "bolimga_yonaltirildi"

class IjroDocTur(str, enum.Enum):
    kiruvchi  = "kiruvchi"
    chiquvchi = "chiquvchi"
    ichki     = "ichki"

class IjroDocDavriyligi(str, enum.Enum):
    bir_martalik = "bir_martalik"
    har_chorakda = "har_chorakda"
    har_yili     = "har_yili"


class IjroDocBolimHolati(str, enum.Enum):
    yuborildi        = "yuborildi"
    qabul_qilindi    = "qabul_qilindi"
    rad_etildi       = "rad_etildi"
    bajarilmoqda     = "bajarilmoqda"
    tasdiq_kutilmoqda = "tasdiq_kutilmoqda"  # bo'lim yakunladi, IJRO tasdig'ini kutmoqda
    bajarildi        = "bajarildi"           # IJRO tasdiqlagandan keyingina shu holatga o'tadi


class IjroDocument(Base):
    """Ijro nazorati uchun hujjat va topshiriqlar."""
    __tablename__ = "ijro_documents"

    id                       = Column(Integer, primary_key=True, index=True)
    tur                      = Column(SAEnum(IjroDocTur,       name="ijro_doc_tur_enum"),       default=IjroDocTur.kiruvchi,            nullable=False)
    manba                    = Column(SAEnum(IjroDocManba,     name="ijro_doc_manba_enum"),      nullable=False)
    hujjat_raqami            = Column(String(100),  nullable=True)
    hujjat_sanasi            = Column(String(20),   nullable=True)
    sarlavha                 = Column(String(500),  nullable=True)
    mazmun                   = Column(Text,         nullable=True)
    qoshimcha_malumot        = Column(Text,         nullable=True)
    masul_orinbosar_id       = Column(Integer, ForeignKey("employees.id"), nullable=True)
    masul_bolimlar           = Column(String(500),  nullable=True)   # JSON: "[1,3,5]"
    # "asosiy" | "qoshimcha" — hujjat manbasi tanlangandan keyin belgilanadigan
    # umumiy ijrochi turi. Oddiy String (DB enum emas).
    ijrochi_turi             = Column(String(20), default="asosiy", nullable=False)
    ijro_muddati             = Column(DateTime,     nullable=True)
    davriyligi               = Column(SAEnum(IjroDocDavriyligi, name="ijro_doc_davriyligi_enum"), default=IjroDocDavriyligi.bir_martalik, nullable=False)
    kelishuvchi_tashkilotlar = Column(String(500),  nullable=True)
    fayl_name                = Column(String(255),  nullable=True)
    fayl_b64                 = Column(Text,         nullable=True)
    holati                   = Column(SAEnum(IjroDocHolati, name="ijro_doc_holati_enum"), default=IjroDocHolati.jarayonda, nullable=False)
    qayta_sabab              = Column(Text,         nullable=True)
    created_by               = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at               = Column(DateTime, default=datetime.utcnow)

    creator         = relationship("Employee", foreign_keys=[created_by])
    masul_orinbosar = relationship("Employee", foreign_keys=[masul_orinbosar_id])
    bolim_assignments = relationship("IjroDocBolim", back_populates="document", cascade="all, delete-orphan")


class IjroDocBolim(Base):
    """Hujjat qaysi bo'limlarga yuborilgani va ularning holati."""
    __tablename__ = "ijro_doc_bolimlar"
    __table_args__ = (UniqueConstraint("doc_id", "bolim_id", name="uq_doc_bolim"),)

    id         = Column(Integer, primary_key=True, index=True)
    doc_id     = Column(Integer, ForeignKey("ijro_documents.id", ondelete="CASCADE"), nullable=False)
    bolim_id   = Column(Integer, ForeignKey("departments.id"),   nullable=False)
    holati     = Column(SAEnum(IjroDocBolimHolati, name="ijro_doc_bolim_holati_enum"),
                        default=IjroDocBolimHolati.yuborildi, nullable=False)
    izoh       = Column(Text, nullable=True)
    assigned_at= Column(DateTime, default=datetime.utcnow)
    qaror_at   = Column(DateTime, nullable=True)
    qaror_by   = Column(Integer, ForeignKey("employees.id"), nullable=True)

    # Bo'lim ichida topshiriqni bajarayotgan aniq xodim. Bo'lim qabul qilganda
    # avtomatik bo'lim boshlig'ining o'ziga o'rnatiladi; keyin boshqa xodimga
    # qayta biriktirilishi mumkin (IjroDocBolimAssignLog orqali tarix saqlanadi).
    xodim_id         = Column(Integer, ForeignKey("employees.id"), nullable=True)
    xodim_assigned_at= Column(DateTime, nullable=True)

    # Topshiriqni yakunlash (bajarildi deb belgilash): izoh + bir nechta fayl.
    yakunlash_izohi   = Column(Text, nullable=True)
    # Pydantic schemasidagi "yakunlash_fayllar" (List[...]) bilan avtomatik
    # from_attributes to'qnashuvining oldini olish uchun atribut nomi boshqacha,
    # DB ustun nomi esa saqlanib qolgan.
    yakunlash_fayllar_raw = Column("yakunlash_fayllar", Text, nullable=True)   # JSON: [{"name":..,"b64":..}, ...]
    yakunlangan_at    = Column(DateTime, nullable=True)
    yakunlagan_by     = Column(Integer, ForeignKey("employees.id"), nullable=True)

    document        = relationship("IjroDocument", back_populates="bolim_assignments")
    bolim           = relationship("Department")
    qaror_beruvchi  = relationship("Employee", foreign_keys=[qaror_by])
    xodim           = relationship("Employee", foreign_keys=[xodim_id])
    yakunlovchi     = relationship("Employee", foreign_keys=[yakunlagan_by])


class IjroDocBolimAssignLog(Base):
    """Bo'lim ichida topshiriq kimga (qayta) biriktirilgani haqidagi tarix —
    direktor/ijro rollarga to'liq shaffoflik uchun."""
    __tablename__ = "ijro_doc_bolim_assign_log"

    id           = Column(Integer, primary_key=True, index=True)
    doc_bolim_id = Column(Integer, ForeignKey("ijro_doc_bolimlar.id", ondelete="CASCADE"), nullable=False)
    xodim_id     = Column(Integer, ForeignKey("employees.id"), nullable=False)
    assigned_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    assigned_at  = Column(DateTime, default=datetime.utcnow)

    doc_bolim       = relationship("IjroDocBolim")
    xodim           = relationship("Employee", foreign_keys=[xodim_id])
    assigned_by_emp = relationship("Employee", foreign_keys=[assigned_by])


class IjroDocBolimReviewLog(Base):
    """IJRO nazorati bo'lim yakunlab yuborgan hisobotga bergan har bir qarori
    (tasdiqlash/rad etish) tarixi — bir necha marta rad etilsa ham barcha
    izohlar saqlanib boradi, bo'lim boshlig'iga va nazorat rollariga to'liq
    shaffoflik uchun."""
    __tablename__ = "ijro_doc_bolim_review_log"

    id           = Column(Integer, primary_key=True, index=True)
    doc_bolim_id = Column(Integer, ForeignKey("ijro_doc_bolimlar.id", ondelete="CASCADE"), nullable=False)
    qaror        = Column(String(20), nullable=False)   # "yechish" | "rad_etish"
    izoh         = Column(Text, nullable=True)
    reviewed_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    reviewed_at  = Column(DateTime, default=datetime.utcnow)

    doc_bolim = relationship("IjroDocBolim")
    reviewer  = relationship("Employee", foreign_keys=[reviewed_by])


class InternalDocumentStatus(str, enum.Enum):
    """Pastdan-yuqoriga ichki hujjat oqimi: Xodim -> Bo'lim boshlig'i -> Zamdirektor -> Ijrochi (faqat ko'radi).
    Har bir bosqichda "ko'rdi/o'qidi" holati alohida — jarayon to'liq shaffof ko'rinishi uchun."""
    yuborildi              = "yuborildi"                # xodim yubordi, bo'lim boshlig'i tekshirishi kutilmoqda
    bolim_oqidi            = "bolim_oqidi"              # bo'lim boshlig'i ochib ko'rdi, hali qaror yo'q
    bolim_tasdiqladi       = "bolim_tasdiqladi"         # bo'lim boshlig'i tasdiqladi, zamdirektorga yuborildi
    zamdirektor_oqidi      = "zamdirektor_oqidi"        # zamdirektor ochib ko'rdi, hali qaror yo'q
    zamdirektor_tasdiqladi = "zamdirektor_tasdiqladi"   # zamdirektor tasdiqladi — ijrochiga (IJRO roliga) yuborildi
    ijrochi_oqidi          = "ijrochi_oqidi"            # IJRO roli ochib ko'rdi — jarayon yakunlandi
    rad_etildi             = "rad_etildi"               # bo'lim boshlig'i yoki zamdirektor rad etdi


class InternalDocument(Base):
    """Xodim (yoki bo'lim boshlig'ining o'zi) kiritgan, bo'lim boshlig'i va zamdirektor
    ko'rib chiqadigan ichki hujjat — tasdiqlangandan keyin IJRO roliga ko'rinadi."""
    __tablename__ = "internal_documents"

    id              = Column(Integer, primary_key=True, index=True)
    hujjat_raqami   = Column(String(50), unique=True, nullable=False)   # avtomatik: "IH-2026-000123"
    nomi            = Column(String(300), nullable=False)
    mazmun          = Column(Text, nullable=True)
    fayl_name       = Column(String(255), nullable=True)
    fayl_b64        = Column(Text, nullable=True)
    department_id   = Column(Integer, ForeignKey("departments.id"), nullable=False)
    zamdirektor_id  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    status          = Column(SAEnum(InternalDocumentStatus, name="internal_doc_status_enum"),
                              default=InternalDocumentStatus.yuborildi, nullable=False)
    rad_sababi      = Column(Text, nullable=True)
    # Rad etilgandan keyin qayta yuborilgan bo'lsa, avvalgi hujjatga havola — to'liq tarix ko'rinishi uchun.
    parent_doc_id   = Column(Integer, ForeignKey("internal_documents.id"), nullable=True)
    created_by      = Column(Integer, ForeignKey("employees.id"), nullable=False)
    created_at      = Column(DateTime, default=datetime.utcnow)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    department  = relationship("Department")
    zamdirektor = relationship("Employee", foreign_keys=[zamdirektor_id])
    creator     = relationship("Employee", foreign_keys=[created_by])
    parent_doc  = relationship("InternalDocument", remote_side=[id])


class InternalDocumentLog(Base):
    """Ichki hujjat bo'yicha har bir bosqich (yaratildi/o'qildi/tasdiqlandi/rad etildi)
    tarixi — kim, qachon, nima qildi — to'liq shaffoflik uchun."""
    __tablename__ = "internal_document_log"

    id         = Column(Integer, primary_key=True, index=True)
    doc_id     = Column(Integer, ForeignKey("internal_documents.id", ondelete="CASCADE"), nullable=False)
    # "yaratildi" | "oqildi" | "bolim_tasdiqladi" | "bolim_rad_etdi" | "zamdirektor_tasdiqladi" | "zamdirektor_rad_etdi"
    action     = Column(String(30), nullable=False)
    izoh       = Column(Text, nullable=True)
    actor_id   = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    doc   = relationship("InternalDocument")
    actor = relationship("Employee")


class WeeklyReport(Base):
    """Haftalik hisobot — xodim/bo'lim boshlig'i o'zi yuklaydi, rahbari tasdiqlab ball qo'yadi."""
    __tablename__ = "weekly_reports"
    __table_args__ = (
        UniqueConstraint("employee_id", "year", "month", "week", name="uq_weekly_report"),
    )

    id            = Column(Integer, primary_key=True, index=True)
    employee_id   = Column(Integer, ForeignKey("employees.id"), nullable=False)
    year          = Column(Integer, nullable=False)
    month         = Column(Integer, nullable=False)   # 1-12
    week          = Column(Integer, nullable=False)   # 1-5 (shu oydagi taqvim haftasi tartib raqami)
    description   = Column(Text, nullable=True)        # bajarilgan ish tavsifi (CKEditor HTML)
    file_name     = Column(String(255), nullable=True)
    file_b64      = Column(Text, nullable=True)
    uploaded_at   = Column(DateTime, nullable=True)
    ball          = Column(Float, nullable=True)      # tasdiqlangach qo'yiladigan ball
    confirmed_at  = Column(DateTime, nullable=True)
    confirmed_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)

    employee      = relationship("Employee", foreign_keys=[employee_id])
    reviewer      = relationship("Employee", foreign_keys=[confirmed_by])
    files         = relationship("WeeklyReportFile", back_populates="weekly_report", cascade="all, delete-orphan")


class WeeklyReportFile(Base):
    """Haftalik hisobotga biriktirilgan fayllar — bitta hisobotga bir nechta fayl
    (jami ko'pi bilan 10 ta, har biri 10MB dan oshmasligi kerak)."""
    __tablename__ = "weekly_report_files"

    id                = Column(Integer, primary_key=True, index=True)
    weekly_report_id  = Column(Integer, ForeignKey("weekly_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name         = Column(String(300), nullable=False)
    file_b64          = Column(Text, nullable=False)
    uploaded_at       = Column(DateTime, default=datetime.utcnow)

    weekly_report     = relationship("WeeklyReport", back_populates="files")


class WeeklyReportWindowOverride(Base):
    """Superadmin/direktor tomonidan o'tgan (yopilgan) haftaga vaqtincha ochiq
    muddat berish — belgilangan open_until vaqtigacha o'sha hafta uchun hisobot
    yuklash/tahrirlash yana ruxsat etiladi."""
    __tablename__ = "weekly_report_window_overrides"
    __table_args__ = (
        UniqueConstraint("year", "month", "week", name="uq_weekly_window_override"),
    )

    id          = Column(Integer, primary_key=True, index=True)
    year        = Column(Integer, nullable=False)
    month       = Column(Integer, nullable=False)
    week        = Column(Integer, nullable=False)
    open_until  = Column(DateTime, nullable=False)   # mahalliy (UTC+5) vaqt, naive
    created_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)

    author      = relationship("Employee", foreign_keys=[created_by])


class TelegramLinkToken(Base):
    """Xodim CRM profilida "Telegram" tugmasini bosganda yaratiladigan, bir martalik,
    muddati tez tugaydigan token — add_account_bot shu orqali xodimni aniqlaydi
    (telefon raqamini ochiq deep-linkda yubormaslik uchun)."""
    __tablename__ = "telegram_link_tokens"

    id          = Column(Integer, primary_key=True, index=True)
    token       = Column(String(64), unique=True, nullable=False, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    expires_at  = Column(DateTime, nullable=False)
    used_at     = Column(DateTime, nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)

    employee    = relationship("Employee")


class EmployeeFile(Base):
    """Xodimga tegishli biriktirilgan fayllar (buyruqlar va h.k.) — Kadrlar bo'limi
    va superadmin tomonidan yuklanadi (masalan mehnat ta'tili/safar/bolnichniy buyrug'i)."""
    __tablename__ = "employee_files"

    id               = Column(Integer, primary_key=True, index=True)
    employee_id      = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    file_name        = Column(String(300), nullable=False)
    file_b64         = Column(Text, nullable=False)
    note             = Column(String(500), nullable=True)
    uploaded_by_id   = Column(Integer, ForeignKey("employees.id"), nullable=True)
    uploaded_by_nomi = Column(String(200), nullable=True)
    created_at       = Column(DateTime, default=datetime.utcnow)

    employee = relationship("Employee", foreign_keys=[employee_id])


class EmployeeStatusPeriod(Base):
    """Xodimning muddatli holatlari tarixi (mehnat ta'tili, bolnichniy, safar...).
    Employee.status faqat JORIY holatni saqlaydi va muddat tugagach "faol"ga
    qaytariladi — tabel o'tgan oylar uchun shu jadvaldan o'qiydi."""
    __tablename__ = "employee_status_periods"

    id          = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    status      = Column(SAEnum(EmployeeStatusEnum, name="employee_status_enum"), nullable=False)
    date_from   = Column(String(10), nullable=False)   # "2026-08-10"
    date_to     = Column(String(10), nullable=False)   # "2026-09-14"
    source      = Column(String(20), default="kadr", nullable=False)  # "kadr" | "tabel" (eski tabeldan tiklangan) | "joriy"
    created_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)


class TabelOverride(Base):
    """Kadr "Xodimlar davomati" jadvalida qo'lda tuzatgan kun (adashib
    belgilangan 8/MT/B va h.k.). Avtomatik hisob ustidan qo'llanadi;
    o'chirilsa — kun yana avtomatik hisoblanadi."""
    __tablename__ = "tabel_overrides"
    __table_args__ = (UniqueConstraint("employee_id", "date", name="uq_tabel_override_day"),)

    id          = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    date        = Column(String(10), nullable=False)   # "2026-09-07"
    code        = Column(String(5), nullable=False)    # "8","MT","BS","B","K","O'","Д","X","BY",""
    updated_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    updated_at  = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class WorkExperience(Base):
    """Xodimning ish staji — kadr yuklagan xlsx'dagi "asos oy" (masalan, avgust 2026)
    holatida. Keyingi oylar uchun har oyga +1 oy qo'shib hisoblanadi (work_experience.py)."""
    __tablename__ = "work_experience"

    id          = Column(Integer, primary_key=True, index=True)
    order_num   = Column(Integer, nullable=True)                 # xlsx'dagi "Tr"
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)  # CRM'dan topilmasa — None
    full_name   = Column(String(200), nullable=False)            # xlsx'dagi "FISh"
    position    = Column(String(300), nullable=True)             # xlsx'dagi "Lavozimi"
    base_year   = Column(Integer, nullable=False)                # asos oy (staj shu oy holatida)
    base_month  = Column(Integer, nullable=False)
    base_total_months = Column(Integer, nullable=False, default=0)  # yil*12 + oy
    updated_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    updated_at  = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    employee    = relationship("Employee", foreign_keys=[employee_id])


class EnergyAudit(Base):
    """Energoaudit hisoboti ("Energoaudit va energosamaradorlik ekspertizasi bo'limi"):
    forma ma'lumotlari (data) va suratlar (photos) — shulardan docx to'ldiriladi."""
    __tablename__ = "energy_audits"

    id         = Column(Integer, primary_key=True, index=True)
    template   = Column(String(30), nullable=False, default="uyjoy")
    title      = Column(String(300), nullable=False)
    data       = Column(JSON, nullable=False, default=dict)
    photos     = Column(JSON, nullable=False, default=dict)   # {slot: "data:image/jpeg;base64,..."}
    created_by = Column(Integer, ForeignKey("employees.id"), nullable=True)
    updated_by = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator    = relationship("Employee", foreign_keys=[created_by])
    updater    = relationship("Employee", foreign_keys=[updated_by])


class TelegramBroadcast(Base):
    """Superadmin Telegram bot orqali barcha xodimlarga yuborgan xabar va natijasi."""
    __tablename__ = "telegram_broadcasts"

    id          = Column(Integer, primary_key=True, index=True)
    text_html   = Column(Text, nullable=True)       # CKEditor matni (asl)
    tg_text     = Column(Text, nullable=True)       # Telegram HTML ga o'girilgan
    file_name   = Column(String(300), nullable=True)
    file_kind   = Column(String(20), nullable=True) # video | photo | animation | document
    status      = Column(String(20), nullable=False, default="sending")   # sending | done
    total       = Column(Integer, default=0)
    sent        = Column(Integer, default=0)
    failed      = Column(Integer, default=0)
    failed_list = Column(JSON, default=list)        # [{"name": ..., "reason": ...}]
    error       = Column(Text, nullable=True)
    created_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)

    creator     = relationship("Employee", foreign_keys=[created_by])


class AttendanceCorrection(Base):
    """Superadmin kelish vaqtini tuzatgani (masalan, xodim ishga kelgan, turniket
    qayd etgan, lekin tizimda "Ishga keldim"ni bosishni unutgan). Har bir o'zgarish
    alohida yoziladi — kim, qachon, eski va yangi vaqt, sabab."""
    __tablename__ = "attendance_corrections"

    id           = Column(Integer, primary_key=True, index=True)
    employee_id  = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    date         = Column(String(10), nullable=False)          # "2026-09-15"
    old_check_in = Column(String(5), nullable=True)            # "09:58" yoki None (belgilanmagan edi)
    new_check_in = Column(String(5), nullable=False)           # "08:47"
    source       = Column(String(20), nullable=False, default="qolda")   # "turniket" | "qolda"
    reason       = Column(Text, nullable=True)
    corrected_by = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at   = Column(DateTime, default=datetime.utcnow)
    # Zamdirektorga ko'rsatish uchun: tuzatishdan oldin/keyingi kechikish (daqiqa)
    # va xodimning shu kungi izohi (ariza) — o'sha paytdagi holati
    late_before  = Column(Integer, nullable=True)
    late_after   = Column(Integer, nullable=True)
    note_text    = Column(Text, nullable=True)
    # Kadr tuzatishi zamdirektor tasdiqlagandan keyingina kuchga kiradi:
    # "kutilmoqda" | "tasdiqlandi" | "rad_etildi" (eski yozuvlar — NULL = tasdiqlangan)
    status       = Column(String(20), nullable=True, default="tasdiqlandi")
    reviewed_by  = Column(Integer, ForeignKey("employees.id"), nullable=True)
    reviewed_at  = Column(DateTime, nullable=True)
    tg_msgs      = Column(Text, nullable=True)   # JSON [[chat_id, message_id], ...] — tugmali xabarlar
    corrector_role = Column(String(20), nullable=True)   # tuzatgan paytdagi faol rol: kadr | zamdirektor | superadmin

    corrector    = relationship("Employee", foreign_keys=[corrected_by])
    employee     = relationship("Employee", foreign_keys=[employee_id])
    reviewer     = relationship("Employee", foreign_keys=[reviewed_by])


class CorrectionSeen(Base):
    """Rahbar (zamdirektor/direktor) "Davomat tuzatishlari"ni oxirgi marta qachon
    ko'rgani — undan keyingilari yangi (bildirishnoma) hisoblanadi."""
    __tablename__ = "attendance_correction_seen"

    employee_id = Column(Integer, ForeignKey("employees.id"), primary_key=True)
    seen_at     = Column(DateTime, nullable=False, default=datetime.utcnow)


class Holiday(Base):
    """Kadr belgilagan maxsus kun:
    - kind="holiday" — bayram (dam olish) kuni: tabel, davomat hisobi va
      09:01 telegram eslatmasida ish kuni hisoblanmaydi;
    - kind="workday" — ish kuni deb belgilangan shanba/yakshanba: oddiy ish kuni
      kabi hisoblanadi (davomat, tabel, telegram eslatmasi)."""
    __tablename__ = "holidays"

    id         = Column(Integer, primary_key=True, index=True)
    date       = Column(String(10), unique=True, nullable=False, index=True)  # "2026-09-01"
    name       = Column(String(200), nullable=False)                          # "Mustaqillik kuni"
    kind       = Column(String(10), nullable=False, default="holiday", server_default="holiday")  # holiday | workday
    created_by = Column(Integer, ForeignKey("employees.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class LocationSetting(Base):
    """Ish joyi turi (vazirlik / labaratoriya) uchun geolokatsiya markazi va radiusi."""
    __tablename__ = "location_settings"

    id             = Column(Integer, primary_key=True, index=True)
    location_type  = Column(SAEnum(WorkLocationEnum, name="location_type_enum"), unique=True, nullable=False)
    latitude       = Column(Float, nullable=True)
    longitude      = Column(Float, nullable=True)
    radius_meters  = Column(Integer, default=100, nullable=False)
    updated_at     = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ── Ko'p rollilik yordamchilari ────────────────────────────────────────────────
from sqlalchemy import event as _event, or_ as _or, func as _func
from sqlalchemy.orm.attributes import set_committed_value as _set_committed


def role_filter(*roles):
    """Asosiy YOKI qo'shimcha roli shulardan biri bo'lgan xodimlar (so'rov filtri)."""
    vals = [RoleEnum(r) for r in roles]
    return _or(Employee.role.in_(vals), *[_func.coalesce(Employee.extra_roles, "").like(f"%,{r.value},%") for r in vals])


def apply_active_role(emp: "Employee", role: RoleEnum) -> None:
    """Shu so'rov uchun emp.role'ni tanlangan rolga almashtiradi — bazaga YOZILMAYDI
    (set_committed_value o'zgarish sifatida belgilamaydi)."""
    emp.__dict__["_primary_role"] = emp.role
    emp.__dict__["_active_role"] = role
    _set_committed(emp, "role", role)


@_event.listens_for(Employee, "refresh")
def _keep_active_role(target, context, attrs):
    # commit/refresh'dan keyin bazadan qayta o'qilganda ham tanlangan rol saqlansin
    ar = target.__dict__.get("_active_role")
    if ar is not None and (attrs is None or "role" in attrs):
        target.__dict__["_primary_role"] = target.role
        _set_committed(target, "role", ar)


@event.listens_for(Session, "do_orm_execute")
def _hide_archived_employees(state):
    """Arxivdagi xodimlar barcha to'g'ridan-to'g'ri so'rovlardan (ro'yxatlar, login,
    token, botlar, hisobotlar) avtomatik chiqarib tashlanadi. Bog'langan obyektlar
    (masalan, topshiriq muallifi) orqali yuklash bunga kirmaydi — ism ko'rinaveradi.
    Arxivni ko'rish kerak bo'lsa: .execution_options(include_archived=True)."""
    if (state.is_select and not state.is_relationship_load and not state.is_column_load
            and not state.execution_options.get("include_archived", False)):
        state.statement = state.statement.options(
            with_loader_criteria(Employee, Employee.is_archived.is_(False), include_aliases=True)
        )
