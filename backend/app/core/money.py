"""Money is always an exact decimal, never a floating point number."""
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def show_money(value, currency: str = "USD") -> str:
    amount = money(value)
    symbol = {"USD": "$", "INR": "₹"}.get(currency, currency + " ")
    size = abs(amount)
    if size >= 1_000_000:
        text = f"{(size / 1_000_000).quantize(Decimal('0.01')).normalize():f}M"
    else:
        text = f"{size:,.0f}"
    return f"{'-' if amount < 0 else ''}{symbol}{text}"


def exact_money(value, currency: str = "USD") -> str:
    """With cents, for places where people may check the sum by hand."""
    amount = money(value)
    symbol = {"USD": "$", "INR": "₹"}.get(currency, currency + " ")
    return f"{'-' if amount < 0 else ''}{symbol}{abs(amount):,.2f}"
