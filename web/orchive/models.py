"""Small ports of legacy model methods."""
import datetime as dt


def year_tape_side(name: str) -> str:
    return name.replace("_", "/")


def pretty_name(year, tape, side) -> str:
    if year is None or tape is None or side is None:
        return "---"
    return f"{year} {str(tape).rjust(3, '0')}{side}"


def parse_time(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value)


def short_time(value: str | None) -> str:
    """Ruby strftime("%b%d%y %H:%M"), or "" for nil."""
    t = parse_time(value)
    return "" if t is None else t.strftime("%b%d%y %H:%M")
