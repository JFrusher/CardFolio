"""Cover/inside and card-number suggestion, and output naming."""
import re

SIDES = ("cover", "inside")


def suggest_next(previous: tuple[int, str] | None) -> tuple[int, str]:
    """Suggest (card number, side) following the previously saved (number, side)."""
    if previous is None:
        return 1, "cover"
    number, side = previous
    return (number, "inside") if side == "cover" else (number + 1, "cover")


def flip(side: str) -> str:
    return "inside" if side == "cover" else "cover"


_BAD_SENDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]|^\s|[\s.]$')  # characters Windows forbids in filenames, plus edge spaces/dots


def output_name(number: int, side: str, sender: str = "") -> str:
    """`NNN_side.png`, or `NNN_side_sender.png` when a sender is given."""
    if side not in SIDES:
        raise ValueError(f"Unknown side {side!r}")
    if _BAD_SENDER.search(sender):
        raise ValueError(f"Sender {sender!r} cannot be used in a filename")
    return f"{number:03d}_{side}" + (f"_{sender}" if sender else "") + ".png"
