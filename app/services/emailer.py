"""Layanan email (SMTP) untuk OTP lupa kata sandi.

- EMAIL_PROVIDER = "mock" : kode hanya dicatat di log server (demo/offline).
- EMAIL_PROVIDER = "smtp" : kirim nyata via SMTP (isi EMAIL_SMTP_HOST, dst. di .env).

Prinsip privasi: pesan hanya memuat kode & petunjuk, TIDAK memuat data konseling.
"""
import logging
import smtplib
from email.message import EmailMessage

from ..config import settings

logger = logging.getLogger("app.emailer")


def _send_via_smtp(to_email: str, subject: str, body: str) -> bool:
    msg = EmailMessage()
    msg["From"] = settings.EMAIL_FROM or settings.EMAIL_SMTP_USER
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        if settings.EMAIL_SMTP_SSL:
            with smtplib.SMTP_SSL(settings.EMAIL_SMTP_HOST, settings.EMAIL_SMTP_PORT, timeout=15) as s:
                if settings.EMAIL_SMTP_USER:
                    s.login(settings.EMAIL_SMTP_USER, settings.EMAIL_SMTP_PASSWORD)
                s.send_message(msg)
        else:
            with smtplib.SMTP(settings.EMAIL_SMTP_HOST, settings.EMAIL_SMTP_PORT, timeout=15) as s:
                s.ehlo()
                if settings.EMAIL_SMTP_STARTTLS:
                    s.starttls()
                if settings.EMAIL_SMTP_USER:
                    s.login(settings.EMAIL_SMTP_USER, settings.EMAIL_SMTP_PASSWORD)
                s.send_message(msg)
        return True
    except Exception as e:  # noqa: BLE001 - semua kegagalan SMTP = gagal kirim
        logger.warning("EMAIL gagal terkirim ke %s: %s", to_email[:6] + "***", type(e).__name__)
        return False


def build_otp_email(code: str, ttl_minutes: int) -> tuple[str, str]:
    subject = "Kode Reset Kata Sandi - UPA BK UTM"
    body = (
        "Kode verifikasi reset kata sandi akun UPA BK UTM Anda:\n\n"
        f"    {code}\n\n"
        f"Kode berlaku {ttl_minutes} menit dan hanya dapat dipakai satu kali.\n"
        "Jika Anda tidak meminta kode ini, abaikan email ini.\n\n"
        "UPA BK UTM - Unit Pelayanan Psikologi dan Bimbingan Konseling"
    )
    return subject, body


def send_email(to_email: str, subject: str, body: str) -> bool:
    """Kirim email; mock = catat di log & kembalikan True (mode demo/offline)."""
    if settings.EMAIL_PROVIDER == "smtp" and settings.EMAIL_SMTP_HOST:
        return _send_via_smtp(to_email, subject, body)
    logger.info(
        "EMAIL (mock) ditujukan ke %s*** | subjek=%s", to_email[:4], subject
    )
    return True
