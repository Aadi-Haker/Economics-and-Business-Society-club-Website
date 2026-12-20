import re
from getpass import getpass

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select

from .authorization import get_role
from .database import SessionLocal
from .main import password_hasher
from .models import User
from .schemas import _validate_password_strength


def main():
    name = input("Super Administrator name: ").strip()
    login_id = input("Super Administrator User ID (letters and numbers): ").strip().lower()
    email = input("Recovery email (optional): ").strip() or None
    if len(name) < 2 or len(name) > 120:
        raise SystemExit("Enter a name between 2 and 120 characters.")
    if not re.fullmatch(r"[a-z0-9]{1,40}", login_id):
        raise SystemExit("User ID must contain 1–40 letters or numbers.")
    if email:
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError as exc:
            raise SystemExit("Enter a valid recovery email or leave it blank.") from exc
    password = getpass("Permanent password (12+ characters, upper/lowercase, number, and symbol): ")
    confirmation = getpass("Confirm password: ")
    if len(password) < 12 or len(password) > 256:
        raise SystemExit("Password must be between 12 and 256 characters.")
    try:
        _validate_password_strength(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if password != confirmation:
        raise SystemExit("Passwords must match.")

    db = SessionLocal()
    try:
        if db.scalar(select(User).where(func.lower(User.login_id) == login_id)):
            raise SystemExit("An account already exists for that User ID.")
        if email and db.scalar(select(User).where(func.lower(User.email) == email)):
            raise SystemExit("An account already exists for that recovery email.")
        role = get_role(db, "super_administrator")
        db.add(User(
            display_name=name,
            email=email,
            login_id=login_id,
            password_hash=password_hasher.hash(password),
            role=role.name,
            role_id=role.id,
            role_record=role,
        ))
        db.commit()
        print("Super Administrator created. No password was written to the database or output.")
    finally:
        db.close()


if __name__ == "__main__":
    main()