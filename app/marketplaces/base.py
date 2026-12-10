from dataclasses import dataclass


@dataclass
class Listing:
    channel: str
    title: str
    price: float
    url: str
    gtin: str | None = None
    sold: int | None = None
    condition: str | None = None


class Marketplace:
    name = "base"
    fee_pct = 0.0
    fixed_fee = 0.0

    def enabled(self) -> bool:
        return False

    def search(self, query: str, limit: int = 30) -> list[Listing]:
        raise NotImplementedError
