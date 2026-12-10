from .base import Listing, Marketplace
from .mercadolivre import MercadoLivre
from .shopee import Shopee


class TikTokShop(Marketplace):
    """Placeholder: TikTok Shop não tem API pública de busca simples.
    Fica desativado no MVP; implementar depois (afiliados ou consulta manual)."""
    name = "TikTok Shop"


def all_marketplaces(conn) -> list[Marketplace]:
    return [m for m in (MercadoLivre(conn), Shopee(), TikTokShop()) if m.enabled()]


__all__ = ["Listing", "Marketplace", "MercadoLivre", "Shopee", "TikTokShop", "all_marketplaces"]
