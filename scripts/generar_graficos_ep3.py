"""Genera las visualizaciones de la Evaluación Parcial N°3 (matplotlib).

Uso:
    python -m scripts.generar_graficos_ep3

Lee ``data/observabilidad/metricas.json`` y escribe PNGs en
``docs/figuras_ep3/``. También se invoca desde ``evaluar_observabilidad.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src import config  # noqa: E402

COLORES = ["#2563eb", "#f97316", "#16a34a", "#dc2626", "#7c3aed", "#0891b2"]


def _guardar(fig, ruta: Path) -> Path:
    fig.tight_layout()
    fig.savefig(ruta, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return ruta


def generar_todas(metricas: dict, directorio: Path | str | None = None) -> list[Path]:
    directorio = Path(directorio) if directorio else config.DOCS_DIR / "figuras_ep3"
    directorio.mkdir(parents=True, exist_ok=True)
    rutas: list[Path] = []
    por_categoria = metricas.get("por_categoria", {})
    categorias = list(por_categoria)

    # 1. Latencia p50 / p95 por categoría ---------------------------------
    if categorias:
        fig, eje = plt.subplots(figsize=(8, 4))
        posiciones = range(len(categorias))
        ancho = 0.38
        p50 = [por_categoria[c]["latencia_p50_ms"] for c in categorias]
        p95 = [por_categoria[c]["latencia_p95_ms"] for c in categorias]
        eje.bar([p - ancho / 2 for p in posiciones], p50, ancho, label="p50", color=COLORES[0])
        eje.bar([p + ancho / 2 for p in posiciones], p95, ancho, label="p95", color=COLORES[1])
        eje.set_xticks(list(posiciones), categorias, rotation=20, ha="right")
        eje.set_ylabel("Milisegundos")
        eje.set_title("Latencia por categoría de escenario")
        eje.legend()
        eje.grid(axis="y", alpha=0.3)
        rutas.append(_guardar(fig, directorio / "01_latencia_por_categoria.png"))

    # 2. Distribución de latencia -----------------------------------------
    latencias = metricas.get("distribucion", {}).get("latencias_ms", [])
    if latencias:
        fig, eje = plt.subplots(figsize=(8, 4))
        eje.hist(latencias, bins=10, color=COLORES[0], edgecolor="white")
        p95 = metricas["resumen"]["latencia_ms"]["p95"]
        eje.axvline(p95, color=COLORES[3], linestyle="--", label=f"p95 = {p95} ms")
        eje.set_xlabel("Latencia del turno (ms)")
        eje.set_ylabel("Frecuencia")
        eje.set_title("Distribución de latencia de extremo a extremo")
        eje.legend()
        rutas.append(_guardar(fig, directorio / "02_distribucion_latencia.png"))

    # 3. Tasa de error por categoría --------------------------------------
    if categorias:
        fig, eje = plt.subplots(figsize=(8, 4))
        tasas = [por_categoria[c]["tasa_error"] * 100 for c in categorias]
        barras = eje.barh(categorias, tasas, color=COLORES[3])
        eje.bar_label(barras, fmt="%.1f%%", padding=3)
        eje.set_xlabel("Turnos con error o corte (%)")
        eje.set_title("Frecuencia de errores por categoría")
        eje.grid(axis="x", alpha=0.3)
        rutas.append(_guardar(fig, directorio / "03_errores_por_categoria.png"))

    # 4. Precisión por categoría -------------------------------------------
    if categorias:
        fig, eje = plt.subplots(figsize=(8, 4))
        posiciones = range(len(categorias))
        ancho = 0.38
        decision = [por_categoria[c]["precision_decision"] * 100 for c in categorias]
        jaccard = [por_categoria[c]["jaccard_medio"] * 100 for c in categorias]
        eje.bar([p - ancho / 2 for p in posiciones], decision, ancho, label="decisión", color=COLORES[2])
        eje.bar([p + ancho / 2 for p in posiciones], jaccard, ancho, label="herramientas (Jaccard)", color=COLORES[5])
        eje.set_xticks(list(posiciones), categorias, rotation=20, ha="right")
        eje.set_ylim(0, 105)
        eje.set_ylabel("Precisión (%)")
        eje.set_title("Precisión según variabilidad de datos")
        eje.legend()
        eje.grid(axis="y", alpha=0.3)
        rutas.append(_guardar(fig, directorio / "04_precision_por_categoria.png"))

    # 5. Consistencia por escenario ---------------------------------------
    detalle = metricas.get("consistencia", {}).get("detalle", [])
    if detalle:
        fig, eje = plt.subplots(figsize=(8, 5))
        ids = [d["id_escenario"] for d in detalle]
        valores = [d["consistencia"] * 100 for d in detalle]
        barras = eje.barh(ids[::-1], valores[::-1], color=COLORES[4])
        eje.bar_label(barras, fmt="%.0f%%", padding=3)
        eje.set_xlim(0, 105)
        eje.set_xlabel("Repeticiones con la misma firma de ejecución (%)")
        eje.set_title("Consistencia de la trayectoria por escenario")
        eje.grid(axis="x", alpha=0.3)
        rutas.append(_guardar(fig, directorio / "05_consistencia_por_escenario.png"))

    # 6. Recursos por turno -------------------------------------------------
    memoria = metricas.get("distribucion", {}).get("memoria_pico_kb", [])
    if memoria:
        fig, eje = plt.subplots(figsize=(8, 4))
        eje.plot(range(1, len(memoria) + 1), memoria, color=COLORES[0], linewidth=1.4)
        eje.set_xlabel("Turno (orden cronológico)")
        eje.set_ylabel("Memoria pico acumulada (KB)")
        eje.set_title("Uso de recursos por turno (tracemalloc)")
        eje.grid(alpha=0.3)
        rutas.append(_guardar(fig, directorio / "06_recursos_por_turno.png"))

    return rutas


def main() -> None:
    ruta = config.DATA_DIR / "observabilidad" / "metricas.json"
    if not ruta.exists():
        raise SystemExit(f"No existe {ruta}. Ejecuta primero: python -m scripts.evaluar_observabilidad")
    with ruta.open(encoding="utf-8") as archivo:
        metricas = json.load(archivo)
    rutas = generar_todas(metricas)
    print(f"Generadas {len(rutas)} figuras en {config.DOCS_DIR / 'figuras_ep3'}")


if __name__ == "__main__":
    main()
