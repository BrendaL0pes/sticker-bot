def mask_phone(phone: str) -> str:
    return f"***{phone[-4:]}" if phone else "?"
