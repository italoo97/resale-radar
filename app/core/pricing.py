"""Regras puras de preço (sem rede, fáceis de testar)."""
import re
from dataclasses import dataclass
from statistics import median


def to_cents(value: float | None) -> int | None:
    """Reais → centavos (arredonda meio para cima, sem erro de float)."""
    return None if value is None else int(round(value * 100))


def to_brl(cents: int | None) -> float | None:
    return None if cents is None else round(cents / 100, 2)


def parse_brl(text: str | float | int | None) -> float | None:
    """'R$ 1.299,90' -> 1299.9 ; '1299.90' -> 1299.9 ; '89' -> 89.0"""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = re.sub(r"[^\d,\.]", "", str(text))
    if not s:
        return None
    if "," in s:  # formato BR: ponto = milhar, vírgula = decimal
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
        s = s.replace(".", "")  # '1.299' = mil duzentos e noventa e nove
    try:
        return round(float(s), 2)
    except ValueError:
        return None


@dataclass
class PriceAssessment:
    """Leitura do preço atual contra o histórico da variação e o mercado (outras lojas)."""
    hit: bool
    reason_code: str | None       # target_price | historic_low | below_normal | below_market
    reason: str
    normal_price: float | None    # mediana da janela: o preço "de sempre"
    min_price: float | None       # menor preço da janela (antes de hoje)
    market_price: float | None    # mediana do último preço em outras lojas
    fake_promo: bool              # caiu forte vs o último preço, mas não está abaixo do normal


def assess_price(price: float, history: list[float], *, drop_pct: float, min_points: int,
                 target_price: float | None = None,
                 market_prices: list[float] | tuple[float, ...] = ()) -> PriceAssessment:
    """Motor 1: o preço está baixo de verdade ou é só "promoção"?

    `history` = preços da janela (antigo → novo), sem a coleta atual.
    Usa a **mediana** (não a média): um pico artificial antes da "promoção" não puxa a referência.
    """
    enough = len(history) >= min_points
    normal = median(history) if enough else None
    low = min(history) if enough else None
    market = median(market_prices) if market_prices else None
    last = history[-1] if history else None
    fake = bool(normal and last and price <= last * (1 - drop_pct) and price > normal * (1 - drop_pct))

    def out(code: str | None, reason: str) -> PriceAssessment:
        return PriceAssessment(code is not None, code, reason, normal, low, market, fake)

    if target_price is not None and price <= target_price:
        return out("target_price", f"abaixo do preço-alvo R$ {target_price:.2f}")
    if normal and price <= normal * (1 - drop_pct):
        pct = (1 - price / normal) * 100
        if low is not None and price < low:
            return out("historic_low", f"mínima histórica: {pct:.0f}% abaixo do normal (R$ {normal:.2f})")
        return out("below_normal", f"{pct:.0f}% abaixo do normal (R$ {normal:.2f})")
    if market and price <= market * (1 - drop_pct):
        pct = (1 - price / market) * 100
        return out("below_market", f"{pct:.0f}% abaixo do mercado (R$ {market:.2f} em outras lojas)")
    if fake:
        return out(None, f"promoção falsa: caiu vs último preço (R$ {last:.2f}), mas está no normal (R$ {normal:.2f})")
    return out(None, "histórico insuficiente" if not enough else "preço normal")


@dataclass
class ChannelResult:
    channel: str
    market_price: float   # mediana dos anúncios equivalentes
    net: float            # quanto você recebe após taxas
    profit: float
    margin: float         # lucro / custo
    samples: int


def evaluate_channel(channel: str, buy_price: float, market_prices: list[float],
                     fee_pct: float, fixed_fee: float, shipping: float) -> ChannelResult | None:
    if not market_prices:
        return None
    mkt = median(market_prices)
    net = mkt * (1 - fee_pct) - fixed_fee
    cost = buy_price + shipping
    profit = net - cost
    return ChannelResult(channel, round(mkt, 2), round(net, 2), round(profit, 2),
                         round(profit / cost, 4) if cost else 0.0, len(market_prices))


def worth_it(r: ChannelResult | None, min_margin: float, min_profit: float) -> bool:
    return bool(r and r.margin >= min_margin and r.profit >= min_profit)
