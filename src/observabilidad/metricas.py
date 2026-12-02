"""Cálculo de métricas de observabilidad (IE1, IE2, IE3, IL3.1, IL3.2).

Métricas implementadas:

===================  =========================================================
Métrica              Definición operacional
===================  =========================================================
Precisión decisión   ``aciertos / turnos`` (decisión observada == esperada)
Precisión herram.    Jaccard medio entre conjunto esperado y observado
Consistencia         Frecuencia modal de la firma (herramientas + decisión)
                     entre repeticiones del mismo escenario
Latencia             p50 / p95 / máximo del turno y desglose LLM vs tools
Errores              tasa de turnos con error/reintento/corte y tasa de fallo
Recursos             CPU por turno y pico de memoria (tracemalloc / RSS)
===================  =========================================================
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


def percentil(valores: Iterable[float], fraccion: float) -> float:
    """Percentil con interpolación lineal (equivalente a ``numpy.percentile``)."""
    datos = sorted(float(v) for v in valores)
    if not datos:
        return 0.0
    if len(datos) == 1:
        return datos[0]
    posicion = (len(datos) - 1) * fraccion
    inferior = math.floor(posicion)
    superior = math.ceil(posicion)
    if inferior == superior:
        return datos[inferior]
    return datos[inferior] + (datos[superior] - datos[inferior]) * (posicion - inferior)


def _redondear(valor: float, decimales: int = 3) -> float:
    return round(valor, decimales)


def turnos_desde_eventos(eventos: list[dict]) -> list[dict]:
    """Reconstruye un resumen por turno a partir del log de eventos."""
    agrupados: dict[str, list[dict]] = defaultdict(list)
    for evento in eventos:
        if evento.get("id_turno"):
            agrupados[evento["id_turno"]].append(evento)

    turnos: list[dict] = []
    for id_turno, eventos_turno in agrupados.items():
        inicio = next((e for e in eventos_turno if e["tipo"] == "turno_inicio"), {})
        fin = next((e for e in eventos_turno if e["tipo"] == "turno_fin"), {})
        decision_ev = next((e for e in eventos_turno if e["tipo"] == "decision"), {})
        herramientas_evs = [e for e in eventos_turno if e["tipo"] == "herramienta"]
        llm_evs = [e for e in eventos_turno if e["tipo"] == "llm"]

        nombre_tools = [
            e["nombre"] for e in herramientas_evs
            if e.get("estado", "ok") in {"ok", "error"}
        ]
        decision = decision_ev.get("decision") or inicio.get("decision_esperada") or "n/d"
        esperadas = inicio.get("herramientas_esperadas") or []
        errores = sum(
            1 for e in eventos_turno
            if e["tipo"] == "error"
            or (e.get("estado") == "error")
        )
        reintentos = sum(1 for e in eventos_turno if e["tipo"] == "reintento")
        latencia_llm = sum(float(e.get("duracion_ms", 0)) for e in llm_evs)
        latencia_tools = sum(float(e.get("duracion_ms", 0)) for e in herramientas_evs)

        turnos.append(
            {
                "id_turno": id_turno,
                "id_escenario": inicio.get("id_escenario"),
                "categoria": inicio.get("categoria", "sin_categoria"),
                "variabilidad": (inicio.get("etiquetas") or [None, None])[0],
                "decision": decision,
                "decision_esperada": inicio.get("decision_esperada"),
                "herramientas": nombre_tools,
                "herramientas_esperadas": esperadas,
                "firma": "->".join(nombre_tools) + "|" + decision,
                "latencia_ms": float(fin.get("latencia_ms", 0)),
                "latencia_llm_ms": round(latencia_llm, 2),
                "latencia_herramientas_ms": round(latencia_tools, 2),
                "llm_llamadas": len(llm_evs),
                "herramientas_llamadas": len(nombre_tools),
                "cache_hits": sum(1 for e in herramientas_evs if e.get("cache_hit")),
                "tokens_estimados": sum(int(e.get("tokens_estimados") or 0) for e in llm_evs),
                "errores": errores,
                "reintentos": reintentos,
                "cpu_s": float(fin.get("cpu_s", 0)),
                "memoria_pico_kb": float(fin.get("memoria_pico_kb") or 0),
                "exito": bool(fin.get("exito", True)),
                "corte": bool(fin.get("corte", False)),
                "timestamp": fin.get("timestamp") or inicio.get("timestamp"),
            }
        )
    turnos.sort(key=lambda t: t["timestamp"] or "")
    return turnos


def _jaccard(observadas: Iterable[str], esperadas: Iterable[str]) -> float:
    a, b = set(observadas), set(esperadas)
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def _precision(turnos: list[dict]) -> dict:
    total = len(turnos) or 1
    aciertos_decision = sum(
        1 for t in turnos
        if t["decision_esperada"] and t["decision"] == t["decision_esperada"]
    )
    con_esperanza = [t for t in turnos if t["herramientas_esperadas"]]
    jaccards = [_jaccard(t["herramientas"], t["herramientas_esperadas"]) for t in con_esperanza]
    exactos = sum(
        1 for t in con_esperanza
        if set(t["herramientas"]) == set(t["herramientas_esperadas"])
    )
    precision_decision = aciertos_decision / total
    precision_tools = sum(jaccards) / len(jaccards) if jaccards else 0.0
    return {
        "decision": {"aciertos": aciertos_decision, "total": len(turnos),
                     "valor": _redondear(precision_decision)},
        "herramientas": {
            "jaccard_medio": _redondear(precision_tools),
            "coincidencia_exacta": _redondear(exactos / len(con_esperanza) if con_esperanza else 0),
            "valor": _redondear(precision_tools),
        },
        "valor": _redondear((precision_decision + precision_tools) / 2),
    }


def _consistencia(turnos: list[dict]) -> dict:
    por_escenario: dict[str, list[dict]] = defaultdict(list)
    for turno in turnos:
        if turno["id_escenario"]:
            por_escenario[turno["id_escenario"]].append(turno)

    detalles = []
    valores = []
    for escenario, grupo in sorted(por_escenario.items()):
        if len(grupo) < 2:
            continue
        firmas = Counter(t["firma"] for t in grupo)
        modal, cantidad = firmas.most_common(1)[0]
        valor = cantidad / len(grupo)
        valores.append(valor)
        detalles.append(
            {
                "id_escenario": escenario,
                "ejecuciones": len(grupo),
                "firmas_distintas": len(firmas),
                "firma_modal": modal,
                "consistencia": _redondear(valor),
            }
        )
    return {
        "valor": _redondear(sum(valores) / len(valores) if valores else 1.0),
        "escenarios_evaluados": len(valores),
        "criterio": "misma secuencia de herramientas y misma decisión entre repeticiones",
        "detalle": detalles,
    }


def _hallazgos(turnos: list[dict], resumen: dict, precision: dict, consistencia: dict) -> list[dict]:
    hallazgos: list[dict] = []

    def agregar(id_: str, severidad: str, titulo: str, evidencia: str, recomendacion: str) -> None:
        hallazgos.append({
            "id": id_, "severidad": severidad, "titulo": titulo,
            "evidencia": evidencia, "recomendacion": recomendacion,
        })

    p50 = resumen["latencia_ms"]["p50"]
    p95 = resumen["latencia_ms"]["p95"]
    if p95 > p50 * 1.25:
        agregar(
            "H1", "alta", "Cola de latencia en el percentil 95",
            f"p50={p50} ms, p95={p95} ms (razón {_redondear(p95 / p50 if p50 else 0, 2)}x).",
            "Limitar reintentos del LLM y aplicar timeouts por herramienta.",
        )
    fraccion_llm = (
        resumen["promedio_latencia_llm_ms"] / resumen["promedio_latencia_turno_ms"]
        if resumen["promedio_latencia_turno_ms"] else 0
    )
    if fraccion_llm > 0.35:
        agregar(
            "H2", "media", "El LLM concentra la latencia del turno",
            f"{_redondear(fraccion_llm * 100, 1)}% de la latencia media proviene de llamadas al modelo.",
            "Reducir llamadas innecesarias reutilizando evidencia de la caché del turno.",
        )
    if resumen["tasa_error"] > 0:
        agregar(
            "H3", "media", "Errores recuperables y cortes de ejecución",
            f"tasa de error={resumen['tasa_error']}, reintentos={resumen['total_reintentos']}, "
            f"cortes={resumen['total_cortes']}.",
            "Clasificar errores transient vs. deterministas y exponerlos como métrica separada.",
        )
    if consistencia["valor"] < 1:
        irregulares = [d for d in consistencia["detalle"] if d["consistencia"] < 1]
        peor = min(irregulares, key=lambda d: d["consistencia"]) if irregulares else {}
        agregar(
            "H4", "alta", "Trayectorias inconsistentes ante escenarios repetidos",
            f"consistencia global={consistencia['valor']}; peor caso {peor.get('id_escenario')} "
            f"con {peor.get('consistencia')}.",
            "Fijar temperatura baja y validar el plan antes de ejecutar acciones de escritura.",
        )
    if precision["herramientas"]["jaccard_medio"] < 0.95:
        agregar(
            "H5", "media", "Desviación en la selección de herramientas",
            f"Jaccard medio={precision['herramientas']['jaccard_medio']}, "
            f"coincidencia exacta={precision['herramientas']['coincidencia_exacta']}.",
            "Reforzar el prompt con la regla de consultar stock antes de registrar la solicitud.",
        )
    if resumen["tasa_cache_hit"] > 0:
        agregar(
            "H6", "baja", "La caché de evidencias evita recomputación",
            f"{resumen['total_cache_hits']} reutilizaciones de evidencia dentro del turno.",
            "Extender la caché a consultas de política entre turnos de la misma sesión.",
        )
    if resumen["memoria_pico_kb_max"] > 0:
        agregar(
            "H7", "informativa", "Uso de recursos medido por turno",
            f"pico de memoria={resumen['memoria_pico_kb_max']} KB, "
            f"CPU media={resumen['cpu_s_medio']} s.",
            "Monitorizar el crecimiento de memoria en sesiones largas con alertas por umbral.",
        )
    return hallazgos


def calcular_metricas(eventos: list[dict], *, modo: str = "simulado") -> dict:
    """Convierte eventos de traza en un objeto de métricas listo para JSON/dashboard."""
    turnos = turnos_desde_eventos(eventos)
    latencias = [t["latencia_ms"] for t in turnos]
    total = len(turnos) or 1
    errores = sum(1 for t in turnos if t["errores"] > 0 or t["corte"])
    fallidos = sum(1 for t in turnos if not t["exito"])

    resumen = {
        "turnos": len(turnos),
        "exitosos": sum(1 for t in turnos if t["exito"]),
        "fallidos": fallidos,
        "tasa_fallo": _redondear(fallidos / total),
        "tasa_error": _redondear(errores / total),
        "total_reintentos": sum(t["reintentos"] for t in turnos),
        "tasa_reintentos": _redondear(sum(t["reintentos"] for t in turnos) / total),
        "total_cortes": sum(1 for t in turnos if t["corte"]),
        "total_cache_hits": sum(t["cache_hits"] for t in turnos),
        "tasa_cache_hit": _redondear(
            sum(t["cache_hits"] for t in turnos) / sum(max(t["herramientas_llamadas"], 1) for t in turnos)
        ),
        "latencia_ms": {
            "min": _redondear(min(latencias) if latencias else 0, 2),
            "p50": _redondear(percentil(latencias, 0.50), 2),
            "p95": _redondear(percentil(latencias, 0.95), 2),
            "max": _redondear(max(latencias) if latencias else 0, 2),
            "media": _redondear(sum(latencias) / total, 2),
        },
        "promedio_latencia_turno_ms": _redondear(sum(latencias) / total, 2),
        "promedio_latencia_llm_ms": _redondear(sum(t["latencia_llm_ms"] for t in turnos) / total, 2),
        "promedio_latencia_herramientas_ms": _redondear(
            sum(t["latencia_herramientas_ms"] for t in turnos) / total, 2
        ),
        "cpu_s_medio": _redondear(sum(t["cpu_s"] for t in turnos) / total, 4),
        "memoria_pico_kb_max": _redondear(max((t["memoria_pico_kb"] for t in turnos), default=0), 1),
        "tokens_estimados": sum(t["tokens_estimados"] for t in turnos),
    }

    precision = _precision(turnos)
    consistencia = _consistencia(turnos)

    por_categoria: dict[str, dict] = {}
    categorias = sorted({t["categoria"] for t in turnos})
    for categoria in categorias:
        grupo = [t for t in turnos if t["categoria"] == categoria]
        n = len(grupo) or 1
        por_categoria[categoria] = {
            "turnos": len(grupo),
            "latencia_p50_ms": _redondear(percentil([t["latencia_ms"] for t in grupo], 0.5), 2),
            "latencia_p95_ms": _redondear(percentil([t["latencia_ms"] for t in grupo], 0.95), 2),
            "tasa_error": _redondear(sum(1 for t in grupo if t["errores"] or t["corte"]) / n),
            "precision_decision": _redondear(
                sum(1 for t in grupo if t["decision"] == t["decision_esperada"]) / n
            ),
            "jaccard_medio": _redondear(
                sum(_jaccard(t["herramientas"], t["herramientas_esperadas"]) for t in grupo) / n
            ),
        }

    por_escenario: dict[str, dict] = {}
    for id_escenario in sorted({t["id_escenario"] for t in turnos if t["id_escenario"]}):
        grupo = [t for t in turnos if t["id_escenario"] == id_escenario]
        por_escenario[id_escenario] = {
            "turnos": len(grupo),
            "categoria": grupo[0]["categoria"],
            "latencia_p95_ms": _redondear(percentil([t["latencia_ms"] for t in grupo], 0.95), 2),
            "precision_decision": _redondear(
                sum(1 for t in grupo if t["decision"] == t["decision_esperada"]) / len(grupo)
            ),
            "firmas_distintas": len({t["firma"] for t in grupo}),
        }

    return {
        "modo": modo,
        "resumen": resumen,
        "precision": precision,
        "consistencia": consistencia,
        "por_categoria": por_categoria,
        "por_escenario": por_escenario,
        "por_turno": turnos,
        "distribucion": {
            "latencias_ms": [_redondear(v, 2) for v in latencias],
            "memoria_pico_kb": [t["memoria_pico_kb"] for t in turnos],
            "cpu_s": [t["cpu_s"] for t in turnos],
        },
        "hallazgos": _hallazgos(turnos, resumen, precision, consistencia),
    }


def evaluar_evidencia_real(ruta: Path | str, dataset: list[dict] | None = None) -> dict:
    """Calcula precisión sobre la evidencia real de la EP2 (sin latencias)."""
    ruta = Path(ruta)
    if not ruta.exists():
        return {"disponible": False, "turnos": 0, "nota": f"No se encontró {ruta}"}

    with ruta.open(encoding="utf-8") as archivo:
        evidencias = json.load(archivo)
    from src.observabilidad.dataset import cargar_dataset

    catalogo = {str(e.get("ep2_escenario")): e for e in (dataset or cargar_dataset())}
    detalles = []
    for evidencia in evidencias:
        if evidencia.get("error"):
            continue
        numero = str(evidencia.get("escenario"))
        escenario = catalogo.get(numero)
        if not escenario:
            continue
        respuesta = str(evidencia.get("respuesta", "")).lower()
        esperada = escenario["decision_esperada"]
        # La decisión real se infiere de verificadores textuales de la respuesta.
        acierto_decision = all(v.lower() in respuesta for v in escenario["verificadores"])
        herramientas = evidencia.get("herramientas", [])
        jaccard = _jaccard(herramientas, escenario["herramientas_esperadas"])
        esperadas = escenario["herramientas_esperadas"]
        cobertura = (
            len(set(herramientas) & set(esperadas)) / len(esperadas) if esperadas else 1.0
        )
        detalles.append(
            {
                "escenario": numero,
                "id_escenario": escenario["id"],
                "decision_esperada": esperada,
                "decision_correcta": bool(acierto_decision),
                "herramientas_observadas": herramientas,
                "herramientas_esperadas": esperadas,
                "jaccard": _redondear(jaccard),
                "cobertura_esperadas": _redondear(cobertura),
            }
        )

    total = len(detalles) or 1
    return {
        "disponible": True,
        "archivo": str(ruta),
        "turnos": len(detalles),
        "precision_decision": _redondear(sum(d["decision_correcta"] for d in detalles) / total),
        "jaccard_medio": _redondear(sum(d["jaccard"] for d in detalles) / total),
        "cobertura_esperadas": _redondear(sum(d["cobertura_esperadas"] for d in detalles) / total),
        "coincidencia_exacta": _redondear(
            sum(1 for d in detalles if set(d["herramientas_observadas"]) == set(d["herramientas_esperadas"])) / total
        ),
        "detalle": detalles,
        "limitacion": (
            "La evidencia EP2 no registra timestamps por herramienta (sin latencia) y su traza "
            "incluye llamadas de actualización de plan ausentes en el dataset EP3; por eso se "
            "reporta también la cobertura de herramientas esperadas."
        ),
    }


__all__ = ["calcular_metricas", "evaluar_evidencia_real", "turnos_desde_eventos", "percentil"]
