"""RUB price quotes for the future YooKassa checkout; does not enable payments."""
from decimal import Decimal

KOPEKS_PER_VOTE = 400

def quote(item, black_friday=False):
    """Quote a trusted server-side donation SKU, not a client-provided price.

    Convert the normal price first, then apply the exact 50% RUB sale.
    Do not mutate the VK price, existing receipts, or in-game rewards.
    """
    votes = item.get("price")
    if type(votes) is not int or votes <= 0:
        raise ValueError("Invalid paid SKU price")
    base = votes * KOPEKS_PER_VOTE
    total = base // 2 if black_friday else base
    return {
        "sku": item["id"],
        "currency": "RUB",
        "original_price_kopeks": base,
        "price_kopeks": total,
        "discount": 50 if black_friday else 0,
        "amount": {"currency": "RUB", "value": format(Decimal(total) / Decimal(100), ".2f")},
    }

def catalog(items, black_friday=False):
    return [dict(quote(item, black_friday), name=item["name"]) for item in items]

if __name__ == "__main__":
    from server import DONATE_CATALOG
    for item in DONATE_CATALOG:
        print(f'{item["name"]}: {item["price"]} votes -> {quote(item)["amount"]["value"]} RUB; sale {quote(item, True)["amount"]["value"]} RUB')
