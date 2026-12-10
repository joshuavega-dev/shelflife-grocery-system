import re
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

User = get_user_model()

COMMON_PASSWORDS = {
    "12345678",
    "123456789",
    "1234567890",
    "password",
    "password1",
    "password123",
    "admin123",
    "admin1234",
    "qwerty123",
    "qwertyuiop",
    "abc12345",
    "letmein",
    "welcome1",
    "shelflife",
    "shelflife123",
    "admin",
    "root",
    "passw0rd",
    "p@ssw0rd",
    "iloveyou",
    "monkey123",
    "dragon123",
}

ASC_NUM_SEQ = "0123456789"
DESC_NUM_SEQ = "9876543210"


def flatten_field_errors(field_errors: dict[str, list[str]]) -> list[str]:
    messages: list[str] = []
    for msgs in field_errors.values():
        for msg in msgs:
            if msg not in messages:
                messages.append(msg)
    return messages


def _has_number_sequence(value: str, length: int = 4) -> bool:
    digits_runs = re.findall(r"\d+", value or "")
    for run in digits_runs:
        if len(run) < length:
            continue
        for i in range(len(run) - length + 1):
            chunk = run[i : i + length]
            if chunk in ASC_NUM_SEQ or chunk in DESC_NUM_SEQ:
                return True
    return False


def _has_repeated_chars(value: str, run_length: int = 3) -> bool:
    if not value:
        return False
    if len(set(value)) == 1:
        return True
    return bool(re.search(rf"(.)\1{{{run_length - 1},}}", value))


def validate_strong_password_details(
    password: str,
    confirm_password: str | None = None,
    username: str | None = None,
    email: str | None = None,
) -> list[str]:
    errors: list[str] = []
    pwd = password or ""

    if not pwd:
        errors.append("Password is required.")
        if confirm_password is not None and not confirm_password:
            errors.append("Confirm password is required.")
        return errors

    if len(pwd) < 8:
        errors.append("Password must be at least 8 characters long.")

    if pwd.isdigit():
        errors.append("Numbers only are not allowed.")

    if pwd.isalpha():
        errors.append("Letters only are not allowed.")

    if not re.search(r"[A-Z]", pwd):
        errors.append("Password must contain at least one uppercase letter.")

    if not re.search(r"[a-z]", pwd):
        errors.append("Password must contain at least one lowercase letter.")

    if not re.search(r"[0-9]", pwd):
        errors.append("Password must contain at least one number.")

    if not re.search(r"[^A-Za-z0-9]", pwd):
        errors.append("Password must contain at least one special character.")

    lowered = pwd.lower()
    if lowered in COMMON_PASSWORDS:
        errors.append("This password is too common. Please choose a stronger password.")

    if _has_repeated_chars(pwd, run_length=3):
        errors.append("Repeated characters are not allowed.")

    if _has_number_sequence(pwd, length=4):
        errors.append("Simple number sequences are not allowed.")

    if username and username.strip() and username.strip().lower() in lowered:
        errors.append("Password cannot contain the username.")

    if email and "@" in email:
        local_part = email.split("@", 1)[0].strip().lower()
        if len(local_part) >= 3 and local_part in lowered:
            errors.append("Password cannot contain your email prefix.")

    if confirm_password is not None:
        if not confirm_password:
            errors.append("Confirm password is required.")
        elif pwd != confirm_password:
            errors.append("Passwords do not match.")

    try:
        validate_password(pwd)
    except ValidationError as exc:
        for msg in exc.messages:
            if msg not in errors:
                errors.append(msg)

    return errors


def validate_admin_account_payload(
    *,
    username: str,
    email: str,
    password: str,
    confirm_password: str,
    exclude_user_id: int | None = None,
) -> dict[str, list[str]]:
    field_errors: dict[str, list[str]] = {}
    clean_username = (username or "").strip()
    clean_email = (email or "").strip().lower()

    if not clean_username:
        field_errors.setdefault("username", []).append("Username is required.")
    elif len(clean_username) < 4:
        field_errors.setdefault("username", []).append("Username must be at least 4 characters long.")

    if not clean_email:
        field_errors.setdefault("email", []).append("Email address is required.")
    elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        field_errors.setdefault("email", []).append("Enter a valid email address.")

    if clean_username:
        qs = User.objects.filter(username__iexact=clean_username)
        if exclude_user_id is not None:
            qs = qs.exclude(pk=exclude_user_id)
        if qs.exists():
            field_errors.setdefault("username", []).append("An account with this username already exists.")

    if clean_email:
        qs = User.objects.filter(email__iexact=clean_email)
        if exclude_user_id is not None:
            qs = qs.exclude(pk=exclude_user_id)
        if qs.exists():
            field_errors.setdefault("email", []).append("An account with this email address already exists.")

    pwd_errors = validate_strong_password_details(
        password=password,
        confirm_password=confirm_password,
        username=clean_username,
        email=clean_email,
    )
    if pwd_errors:
        field_errors["password"] = pwd_errors

    return field_errors