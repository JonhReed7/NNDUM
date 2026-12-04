from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


LEGACY_TIMEZONE_ALIASES = {
    "UTC+0": "UTC",
    "UTC+3": "Europe/Moscow",
    "UTC+5": "Asia/Yekaterinburg",
    "GMT": "UTC",
}


def normalize_timezone_name(value: str) -> str:
    """Normalize legacy UTC offsets and validate an IANA timezone name."""
    timezone_name = value.strip()
    timezone_name = LEGACY_TIMEZONE_ALIASES.get(timezone_name.upper(), timezone_name)
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(
            "Укажите часовой пояс в формате IANA, например Europe/Moscow или UTC"
        ) from exc
    return timezone_name
