"""Casamento de produtos entre lojas: GTIN/EAN primeiro, título depois."""
import re
import unicodedata

from rapidfuzz import fuzz

# palavras que indicam outro produto (acessório, usado...) e geram falso positivo
BLOCKLIST = {"capa", "capinha", "pelicula", "usado", "recondicionado", "seminovo",
             "suporte", "case", "cabo", "adaptador", "replica", "vitrine", "defeito"}


def normalize(title: str) -> str:
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _numbers(t: str) -> set[str]:
    # números relevantes: 128gb, 256, 15, etc. Diferença de número = produto diferente
    return set(re.findall(r"\d+", t))


def score(a: str, b: str) -> int:
    na, nb = normalize(a), normalize(b)
    extra = set(nb.split()) & BLOCKLIST - set(na.split())
    if extra:
        return 0
    if _numbers(na) and _numbers(nb) and _numbers(na) != _numbers(nb):
        # tolera números extras no anúncio, mas exige os do original
        if not _numbers(na) <= _numbers(nb):
            return 0
    return int(fuzz.token_set_ratio(na, nb))


def same_product(ref_title: str, ref_gtin: str | None, cand_title: str,
                 cand_gtin: str | None, threshold: int) -> bool:
    if ref_gtin and cand_gtin:
        return ref_gtin.lstrip("0") == cand_gtin.lstrip("0")
    return score(ref_title, cand_title) >= threshold


def clean_gtin(raw: str | None) -> str | None:
    """GTIN-8/12/13/14 com dígito verificador válido; senão None (não contamina o catálogo)."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) not in (8, 12, 13, 14):
        return None
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return digits if (10 - total % 10) % 10 == check else None
