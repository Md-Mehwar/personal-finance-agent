from decimal import Decimal


def rupees_to_paise(amount: Decimal | str | int) -> int:
    value = Decimal(amount)
    if not value.is_finite() or value <= 0:
        raise ValueError("Amount must be greater than zero")
    if value.as_tuple().exponent < -2:
        raise ValueError("Amount cannot have more than two decimal places")
    return int(value * 100)


def format_rupees(paise: int) -> str:
    rupees, remainder = divmod(abs(paise), 100)
    digits = str(rupees)
    if len(digits) > 3:
        prefix, tail = digits[:-3], digits[-3:]
        leading_group = len(prefix) % 2 or 2
        groups = [prefix[:leading_group]]
        groups.extend(prefix[index:index + 2] for index in range(leading_group, len(prefix), 2))
        digits = ",".join([*groups, tail])
    sign = "-" if paise < 0 else ""
    return f"{sign}₹{digits}.{remainder:02d}"
