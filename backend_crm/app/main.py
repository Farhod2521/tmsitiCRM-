import os
import logging
from dotenv import load_dotenv

# Ilova loglari (note_flow, telegram) — `docker logs crm_backend` da ko'rinadi
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .database import Base, engine
from .routers import auth, employees, departments, tabel, ball, attendance, reports, ijro_docs, telegram_bot, locations, internal_docs, turniket, holidays, notifications, work_experience, daily, energy_audit, broadcast, submissions

Base.metadata.create_all(bind=engine)

# Mavjud jadvallarga qo'shilgan ustunlar (create_all ularni qo'shmaydi) — PostgreSQL'da
# idempotent: IF NOT EXISTS. Qo'lda ishga tushirish uchun: attendance_note_bolim_stage_migration.sql
if engine.dialect.name == "postgresql":
    from sqlalchemy import text as _sql
    with engine.begin() as _conn:
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS bolim_by INTEGER REFERENCES employees(id)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS bolim_at TIMESTAMP"))
        _conn.execute(_sql("ALTER TABLE attendances ADD COLUMN IF NOT EXISTS source VARCHAR(20)"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS late_before INTEGER"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS late_after INTEGER"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS note_text TEXT"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS status VARCHAR(20) DEFAULT 'tasdiqlandi'"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS reviewed_by INTEGER REFERENCES employees(id)"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMP"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS tg_msgs TEXT"))
        _conn.execute(_sql("ALTER TABLE attendance_corrections ADD COLUMN IF NOT EXISTS corrector_role VARCHAR(20)"))
        _conn.execute(_sql("ALTER TABLE employees ADD COLUMN IF NOT EXISTS extra_roles VARCHAR(200)"))
        _conn.execute(_sql("ALTER TABLE employees ADD COLUMN IF NOT EXISTS work_start VARCHAR(5)"))
        _conn.execute(_sql("ALTER TABLE employees ADD COLUMN IF NOT EXISTS work_end VARCHAR(5)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS file_name VARCHAR(255)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS file_type VARCHAR(100)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS file_b64 TEXT"))
        # Rad etish sababi + hujjat so'rash + xodim yuklagan asos (attendance_note_proof_migration.sql)
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS review_comment TEXT"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS doc_request_comment TEXT"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS doc_requested_by INTEGER REFERENCES employees(id)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS doc_requested_at TIMESTAMP"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_file_name VARCHAR(255)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_file_type VARCHAR(100)"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_file_b64 TEXT"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_text TEXT"))
        _conn.execute(_sql("ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_at TIMESTAMP"))
        _conn.execute(_sql("ALTER TYPE employee_status_enum ADD VALUE IF NOT EXISTS 'ish_haqisiz_tatil'"))
        _conn.execute(_sql("ALTER TABLE employees ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT FALSE"))
        _conn.execute(_sql("ALTER TABLE employees ADD COLUMN IF NOT EXISTS archived_at TIMESTAMP"))
        # Kalendar: bayram (holiday) yoki ish kuni deb belgilangan shanba/yakshanba (workday)
        _conn.execute(_sql("ALTER TABLE holidays ADD COLUMN IF NOT EXISTS kind VARCHAR(10) NOT NULL DEFAULT 'holiday'"))

# Holatlar tarixi jadvali bo'sh bo'lsa (birinchi ishga tushirish) — joriy
# holatlar va eski qo'lda to'ldirilgan tabeldan tiklanadi.
from .database import SessionLocal
from .status_periods import backfill_status_periods
with SessionLocal() as _db:
    backfill_status_periods(_db)
    # Zamdirektor bosqichi olib tashlangan — uni kutib qolgan tuzatish/arizalar yakunlanadi
    daily.finalize_pending(_db)

app = FastAPI(
    title="TMSITI CRM API",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(employees.router)
app.include_router(departments.router)
app.include_router(tabel.router)
app.include_router(ball.router)
app.include_router(attendance.router)
app.include_router(reports.router)
app.include_router(ijro_docs.router)
app.include_router(telegram_bot.router)
app.include_router(locations.router)
app.include_router(internal_docs.router)
app.include_router(turniket.router)
app.include_router(holidays.router)
app.include_router(notifications.router)
app.include_router(work_experience.router)
app.include_router(daily.router)
app.include_router(energy_audit.router)
app.include_router(broadcast.router)
app.include_router(submissions.router)


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "message": "TMSITI CRM API v2"}

@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy"}
