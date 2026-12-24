import os
import base64
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from cryptography.fernet import Fernet, InvalidToken

SECRET_KEY = os.getenv("SECRET_KEY", "tmsiti-crm-super-secret-key-2026-keltechnik")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24 * 365   # 1 yil — web va mobil ilova uchun bir xil

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# SECRET_KEY'dan olingan Fernet kaliti — joriy parolni qaytarib olish uchun
# (login tekshiruvi hamon faqat bcrypt hash orqali amalga oshadi, bu shifr
# faqat superadmin xodimga parolni ko'rsatib/chop etib berishi uchun ishlatiladi).
def _make_fernet(secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


_fernet = _make_fernet(SECRET_KEY)

# Server avval boshqa SECRET_KEY bilan ishlagan (docker-compose.prod.yml / docker-compose.yml) —
# o'sha paytda shifrlangan parollar faqat eski kalit bilan ochiladi. Bular faqat parolni ochish uchun,
# token tekshirishda ishlatilmaydi. Kalit yana almashsa — eskisi OLD_SECRET_KEYS ga (vergul bilan) yoziladi.
_old_fernets = [_make_fernet(k.strip()) for k in os.getenv(
    "OLD_SECRET_KEYS",
    "tmsiti-crm-super-secret-key-2026-production,tmsiti-crm-super-secret-key-2026-keltechnik",
).split(",") if k.strip() and k.strip() != SECRET_KEY]


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def encrypt_password(password: str) -> str:
    return _fernet.encrypt(password.encode()).decode()


def decrypt_password(token: str) -> Optional[str]:
    for f in (_fernet, *_old_fernets):
        try:
            return f.decrypt(token.encode()).decode()
        except (InvalidToken, ValueError):
            continue
    return None


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_payload(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


def decode_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None
