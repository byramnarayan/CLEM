"""The shape of a "How is this calculated?" note. Every screen uses the same one."""


def note(title: str, formula: str, figures: list[tuple[str, str]], limit: str) -> dict:
    """The rule in words, the numbers used this time, and one thing the figure does not know."""
    return {"title": title, "formula": formula, "figures": [{"name": n, "value": v} for n, v in figures],
            "limit": limit}
