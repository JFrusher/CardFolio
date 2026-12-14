"""Cover/inside and card-number suggestion."""

SIDES = ("cover", "inside")


def suggest_next(previous: tuple[int, str] | None) -> tuple[int, str]:
    """Suggest (card number, side) following the previously saved (number, side)."""
    if previous is None:
        return 1, "cover"
    number, side = previous
    return (number, "inside") if side == "cover" else (number + 1, "cover")


def flip(side: str) -> str:
    return "inside" if side == "cover" else "cover"


def output_name(number: int, side: str) -> str:
    if side not in SIDES:
        raise ValueError(f"Unknown side {side!r}")
    return f"{number:03d}_{side}.png"
