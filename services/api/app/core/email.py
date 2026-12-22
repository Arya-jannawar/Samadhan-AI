from email_validator import EmailNotValidError, validate_email


def normalize_email(value: str) -> str:
    """ASCII local part, lowercase account identifier and IDNA ASCII domain."""
    try:
        email = validate_email(value.strip(), check_deliverability=False, allow_smtputf8=False)
    except EmailNotValidError:
        raise ValueError("Invalid email address") from None
    return email.ascii_email.lower()
