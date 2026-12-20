import html
import os
import smtplib
from email.message import EmailMessage
from urllib.parse import quote


def send_email(recipient: str, subject: str, html_body: str, text_body: str | None = None) -> bool:
    host = os.getenv("SMTP_HOST")
    sender = os.getenv("EMAIL_FROM")
    if not host or not sender:
        return False

    try:
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(text_body or "This message requires an HTML-capable email client.")
        message.add_alternative(html_body, subtype="html")
        port = int(os.getenv("SMTP_PORT", "587"))
        username = os.getenv("SMTP_USERNAME")
        password = os.getenv("SMTP_PASSWORD")
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=10) as smtp:
                if username:
                    smtp.login(username, password or "")
                smtp.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=10) as smtp:
                smtp.starttls()
                if username:
                    smtp.login(username, password or "")
                smtp.send_message(message)
        return True
    except (OSError, smtplib.SMTPException, ValueError):
        return False


def notify_password_reset(recipient: str, token: str, invitation: bool = False) -> bool:
    public_base_url = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not public_base_url:
        return False
    if os.getenv("ENVIRONMENT", "development").lower() == "production" and not public_base_url.startswith("https://"):
        return False
    reset_url = f"{public_base_url}/admin/#reset_token={quote(token, safe='')}"
    safe_url = html.escape(reset_url, quote=True)
    if invitation:
        introduction = "A CCRC EBS administrator created an account for you. Set your password to activate access."
        subject = "Your CCRC EBS account invitation"
        link_label = "Set your password"
        footer = "If you were not expecting this invitation, you can ignore this message."
    else:
        introduction = "A password reset was requested for your CCRC EBS administrator account."
        subject = "CCRC EBS administrator password reset"
        link_label = "Set a new password"
        footer = "If you did not request this, you can ignore this message."
    return send_email(
        recipient,
        subject,
        f"<p>{introduction}</p>"
        f'<p><a href="{safe_url}">{link_label}</a></p>'
        f"<p>This link expires in 30 minutes and can only be used once. {footer}</p>",
    )


def send_registration_otp(recipient: str, otp: str) -> bool:
    return send_email(
        recipient,
        "Your CCRC EBS verification code",
        f"<p>Your email verification code is <strong>{html.escape(otp)}</strong>.</p><p>It expires in five minutes. If you did not request it, you can ignore this message.</p>",
        f"Your CCRC EBS email verification code is {otp}. It expires in five minutes.",
    )


def notify_new_application(applicant_email: str, full_name: str, application_id: str) -> list[tuple[str, bool]]:
    safe_name = _escape(full_name)
    results = [(applicant_email, send_email(
        applicant_email,
        "CCRC EBS membership application received",
        f"<p>Hello {safe_name},</p><p>Your application was stored. Reference: <strong>{application_id}</strong>.</p>",
    ))]
    administrator = os.getenv("ADMIN_EMAIL")
    if administrator:
        results.append((administrator, send_email(
            administrator,
            "New CCRC EBS membership application",
            f"<p>A new membership application from {safe_name} was submitted.</p><p>Reference: <strong>{application_id}</strong>.</p>",
        )))
    return results


def notify_contact_message(full_name: str, reference_id: str, subject: str) -> list[tuple[str, bool]]:
    administrator = os.getenv("ADMIN_EMAIL")
    if administrator:
        return [(administrator, send_email(
            administrator,
            "New CCRC EBS contact message",
            f"<p>A contact message was received from {_escape(full_name)}.</p><p>Reference: <strong>{reference_id}</strong></p><p>Subject: {_escape(subject)}</p>",
        ))]
    return []


def notify_contact_reply(recipient: str, reference_id: str, subject: str, reply_body: str) -> list[tuple[str, bool]]:
    safe_reply = html.escape(reply_body).replace("\n", "<br>")
    safe_reference = html.escape(reference_id)
    safe_subject = " ".join(subject.splitlines())[:160]
    return [(recipient, send_email(
        recipient,
        f"Re: {safe_subject}",
        f"<p>CCRC EBS has replied to your message ({safe_reference}):</p><p>{safe_reply}</p>",
        f"CCRC EBS has replied to your message ({reference_id}):\n\n{reply_body}",
    ))]


def notify_event_registration(recipient: str, full_name: str, event_title: str, reference_id: str) -> list[tuple[str, bool]]:
    return [(recipient, send_email(
        recipient,
        "CCRC EBS event registration received",
        f"<p>Hello {_escape(full_name)},</p><p>Your registration for <strong>{_escape(event_title)}</strong> is confirmed.</p><p>Reference: <strong>{_escape(reference_id)}</strong></p>",
    ))]


def notify_application_status(applicant_email: str, full_name: str, application_id: str, application_status: str) -> list[tuple[str, bool]]:
    status_text = _escape(application_status.replace("_", " "))
    return [(applicant_email, send_email(
        applicant_email,
        "CCRC EBS membership application update",
        f"<p>Hello {_escape(full_name)},</p><p>Your application <strong>{application_id}</strong> status is now: <strong>{status_text}</strong>.</p>",
    ))]


def _escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#x27;")
