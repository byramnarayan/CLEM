"""How CLEM compares names. Capital letters, spaces and signs do not matter. Every word does."""
import re
import unicodedata

SIGNS = re.compile(r"[\W_]+")


def clean_name(text: str | None) -> str:
    """"KESTREL-BK." and "Kestrel bk" are the same. "Kestrel" and "Kestrel Bank" are not: only an alias can say so."""
    return SIGNS.sub(" ", unicodedata.normalize("NFKC", text or "").casefold()).strip()
