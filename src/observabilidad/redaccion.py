"""Enmascaramiento de datos sensibles (IE8 / protocolo de privacidad).

Los registros de observabilidad NUNCA deben contener datos personales en
texto plano. Este módulo provee dos mecanismos complementarios:

1. ``redactar``: reemplaza correos, RUT, teléfonos y folios por marcadores.
2. ``resumen_seguro``: modo por defecto; guarda sólo longitud + hash + una
   muestra enmascarada, sin el texto original.
"""

from __future__ import annotations

import hashlib
import re

#: Patrones de datos personales. El orden importa: el folio se enmascara antes
#: que los números de teléfono para que sus dígitos no sean reinterpretados.
PATRONES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b", re.IGNORECASE), "[EMAIL]"),
    (re.compile(r"\b\d{1,2}[.-]\d{3}[.-]\d{3}[- ]?[\dkK]\b"), "[RUT]"),
    (re.compile(r"\bDEV-\d{8}-\d{3}-[A-Z0-9]{4}\b", re.IGNORECASE), "[FOLIO]"),
    (
        re.compile(
            r"(?:\+?56[\s-]*)?9[\s-]?\d{4}[\s-]?\d{4}\b"
            r"|\b600[\s-]?[A-Z0-9]{3}[\s-]?[A-Z0-9]+\b",
            re.IGNORECASE,
        ),
        "[TELEFONO]",
    ),
]


def redactar(texto: object, *, enmascarar_folios: bool = True) -> str:
    """Devuelve el texto con los identificadores personales reemplazados."""
    resultado = str(texto)
    for patron, marcador in PATRONES:
        if marcador == "[FOLIO]" and not enmascarar_folios:
            continue
        resultado = patron.sub(marcador, resultado)
    return resultado


def huella(texto: object) -> str:
    """Hash corto SHA-256: permite correlacionar eventos sin exponer el dato."""
    return hashlib.sha256(str(texto).encode("utf-8", errors="replace")).hexdigest()[:12]


def resumen_seguro(texto: object, *, max_muestra: int = 160) -> dict:
    """Resumen no reversible de un texto para persistir en el log."""
    limpio = redactar(texto)
    return {
        "longitud": len(str(texto)),
        "sha256_12": huella(texto),
        "muestra": limpio[:max_muestra],
    }


def contiene_pii(texto: object) -> bool:
    """True si el texto todavía contiene un patrón personal sin enmascarar."""
    return any(patron.search(str(texto)) for patron, _ in PATRONES)


__all__ = ["redactar", "resumen_seguro", "huella", "contiene_pii", "PATRONES"]
