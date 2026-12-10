"""Peças comuns do contrato MCP: erros com código, autor da escrita e formatos de texto.

- Erros esperados viram `ToolError` com JSON `{code, message, hint}`: o modelo lê e se corrige.
- `structuredContent` é sempre JSON; `format` (json | toon | csv) muda só o texto devolvido.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any, Literal, NoReturn

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

Format = Literal["json", "toon", "csv"]
ERROR_CODES = ("not_found", "duplicate", "invalid_argument", "forbidden",
               "confirm_required", "busy", "upstream_error")

MAX_LIMIT = 200


def fail(code: str, message: str, *, hint: str | None = None, **details: Any) -> NoReturn:
    assert code in ERROR_CODES, code
    body: dict[str, Any] = {"code": code, "message": message}
    if hint:
        body["hint"] = hint
    if details:
        body["details"] = details
    raise ToolError(json.dumps(body, ensure_ascii=False))


def actor() -> str:
    """Quem está escrevendo: `mcp:<client_id>` (HTTP/OAuth) ou `mcp:stdio`."""
    token = get_access_token()
    return f"mcp:{token.client_id}" if token else "mcp:stdio"


def clamp_limit(limit: int) -> int:
    if limit < 1:
        fail("invalid_argument", "limit deve ser >= 1")
    return min(int(limit), MAX_LIMIT)


def parse_cursor(cursor: str | None) -> int | None:
    if cursor in (None, ""):
        return None
    if not str(cursor).isdigit():
        fail("invalid_argument", "cursor inválido", hint="use o next_cursor da resposta anterior")
    return int(cursor)


# ---------- formatos de texto ----------

def _toon_scalar(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    plain = s and s.strip() == s and not any(c in s for c in ',:"\n[]{}') \
        and s not in ("true", "false", "null") and not _looks_numeric(s)
    return s if plain else json.dumps(s, ensure_ascii=False)


def _looks_numeric(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def to_toon(data: dict, table_key: str) -> str:
    """TOON mínimo: escalares como `k: v` e **uma** lista de objetos planos como tabela.

    ponytail: só arrays planos e uniformes (onde o TOON economiza tokens); objetos aninhados
    viram JSON compacto. Trocar pelo pacote oficial quando o toon-python sair do beta.
    """
    lines = []
    for k, v in data.items():
        if k == table_key:
            continue
        if isinstance(v, (dict, list)):
            lines.append(f"{k}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}")
        else:
            lines.append(f"{k}: {_toon_scalar(v)}")
    rows = data.get(table_key) or []
    cols = list(rows[0].keys()) if rows else []
    lines.append(f"{table_key}[{len(rows)}]{{{','.join(cols)}}}:")
    for r in rows:
        lines.append("  " + ",".join(
            json.dumps(r.get(c), ensure_ascii=False, separators=(",", ":"))
            if isinstance(r.get(c), (dict, list)) else _toon_scalar(r.get(c))
            for c in cols))
    return "\n".join(lines)


def to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                    for k, v in r.items()})
    return buf.getvalue()


def render(data: dict, *, table_key: str, fmt: Format) -> CallToolResult:
    """`structuredContent` = JSON sempre; o texto segue o `format` pedido."""
    if fmt == "toon":
        text = to_toon(data, table_key)
    elif fmt == "csv":
        text = to_csv(data.get(table_key) or [])
    elif fmt == "json":
        text = json.dumps(data, ensure_ascii=False)
    else:
        fail("invalid_argument", f"format desconhecido: {fmt}", hint="use json, toon ou csv")
    return CallToolResult(content=[TextContent(type="text", text=text)], structured_content=data)
