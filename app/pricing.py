"""Regras puras de preço (sem rede, fáceis de testar)."""
import re
from dataclasses import dataclass
from statistics import mean, median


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


def is_below_normal(price: float, history: list[float], drop_pct: float,
                    min_points: int, target_price: float | None = None) -> tuple[bool, str]:
    """Motor 1: decide se o preço atual está abaixo do normal."""
    if target_price is not None and price <= target_price:
        return True, f"abaixo do preço-alvo R$ {target_price:.2f}"
    if len(history) < min_points:
        return False, "histórico insuficiente"
    ref = mean(history)
    if price <= ref * (1 - drop_pct):
        return True, f"{(1 - price / ref) * 100:.0f}% abaixo da média (R$ {ref:.2f})"
    return False, "preço normal"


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
