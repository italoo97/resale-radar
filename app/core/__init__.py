"""Regras de negócio puras (sem I/O)."""
from .matching import normalize, same_product, score
from .pricing import ChannelResult, evaluate_channel, assess_price, PriceAssessment, parse_brl, worth_it

__all__ = [
    "normalize", "same_product", "score",
    "ChannelResult", "evaluate_channel", "assess_price", "PriceAssessment", "parse_brl", "worth_it",
]
