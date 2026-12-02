"""Dashboard de monitoreo Streamlit — Evaluación Parcial N°3.

Uso:
    streamlit run dashboard/app.py

Lee ``data/observabilidad/metricas.json`` y ``trazas.jsonl``. Si aún no
existen, ejecuta primero ``python -m scripts.evaluar_observabilidad``.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from src import config  # noqa: E402

RUTA_METRICAS = config.DATA_DIR / "observabilidad" / "metricas.json"
RUTA_TRAZAS = config.DATA_DIR / "observabilidad" / "trazas.jsonl"


@st.cache_data(show_spinner=False)
def cargar_metricas() -> dict:
    with RUTA_METRICAS.open(encoding="utf-8") as archivo:
        return json.load(archivo)


@st.cache_data(show_spinner=False)
def cargar_eventos() -> list[dict]:
    if not RUTA_TRAZAS.exists():
        return []
    eventos = []
    with RUTA_TRAZAS.open(encoding="utf-8") as archivo:
        for linea in archivo:
            if linea.strip():
                eventos.append(json.loads(linea))
    return eventos


def _porcentaje(valor: float) -> str:
    return f"{valor * 100:.1f}%"


def principal() -> None:
    st.set_page_config(page_title="UrbanStyle · Observabilidad EP3", layout="wide")
    st.title("UrbanStyle 2.0 — Panel de observabilidad")
    st.caption("Métricas de precisión, consistencia, latencia, errores y recursos del agente")

    if not RUTA_METRICAS.exists():
        st.info(
            "Aún no hay métricas. Ejecuta: `python -m scripts.evaluar_observabilidad --modo simulado`"
        )
        st.stop()

    datos = cargar_metricas()
    eventos = cargar_eventos()
    metadata = datos.get("metadata", {})
    resumen = datos["resumen"]
    precision = datos["precision"]
    consistencia = datos["consistencia"]
    turnos = datos["por_turno"]

    with st.sidebar:
        st.header("Filtros")
        st.write(f"**Modo:** `{datos['modo']}` · **Corrida:** `{metadata.get('id_corrida', 'n/d')}`")
        st.write(f"**Modelo:** `{metadata.get('modelo', 'n/d')}`")
        categorias = sorted({t["categoria"] for t in turnos})
        seleccionadas = st.multiselect("Categoría", categorias, default=categorias)
        escenarios = sorted({t["id_escenario"] for t in turnos if t["id_escenario"]})
        seleccion_esc = st.multiselect("Escenario", escenarios, default=escenarios)
        ver_detalle = st.checkbox("Mostrar detalle de trazas", value=False)
        if ver_detalle:
            st.warning("El detalle puede contener muestras enmascaradas de la conversación.")
        st.divider()
        st.markdown(
            "Nivel de log: **`" + str(metadata.get("nivel_log", "resumen")) + "`**. "
            "Los datos personales se enmascaran antes de persistirse."
        )

    turnos_filtrados = [
        t for t in turnos
        if t["categoria"] in seleccionadas and (not t["id_escenario"] or t["id_escenario"] in seleccion_esc)
    ]

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Precisión", _porcentaje(precision["valor"]))
    col2.metric("Consistencia", _porcentaje(consistencia["valor"]))
    col3.metric("Latencia p95", f"{resumen['latencia_ms']['p95']:.0f} ms")
    col4.metric("Tasa de error", _porcentaje(resumen["tasa_error"]))
    col5.metric("Turnos", resumen["turnos"])

    pestañas = st.tabs(["Resumen", "Latencia", "Errores y trazas", "Consistencia", "Privacidad"])

    with pestañas[0]:
        st.subheader("Comportamiento por categoría")
        if turnos_filtrados:
            categorias_f = sorted({t["categoria"] for t in turnos_filtrados})
            st.bar_chart(
                {c: round(sum(1 for t in turnos_filtrados if t["categoria"] == c) / len(turnos_filtrados), 3)
                 for c in categorias_f}
            )
        st.subheader("Hallazgos automáticos")
        for h in datos["hallazgos"]:
            with st.expander(f"{h['id']} · {h['titulo']} [{h['severidad']}]"):
                st.write(f"**Evidencia:** {h['evidencia']}")
                st.write(f"**Sugerencia:** {h['recomendacion']}")
        st.subheader("Evidencia real de la EP2")
        real = datos.get("evidencia_real", {})
        if real.get("disponible"):
            c1, c2, c3 = st.columns(3)
            c1.metric("Precisión decisión", _porcentaje(real["precision_decision"]))
            c2.metric("Jaccard herramientas", _porcentaje(real["jaccard_medio"]))
            c3.metric("Turnos reales", real["turnos"])
            st.write(f"Cobertura de herramientas esperadas: **{_porcentaje(real['cobertura_esperadas'])}**")
            st.caption(real["limitacion"])

    with pestañas[1]:
        st.subheader("Distribución de latencia del turno")
        latencias = [t["latencia_ms"] if isinstance(t["latencia_ms"], (int, float)) else 0
                     for t in turnos_filtrados]
        if latencias:
            minimo, maximo = min(latencias), max(latencias)
            pasos = 8
            ancho = (maximo - minimo) / pasos or 1
            conteo = Counter(min(pasos - 1, int((v - minimo) / ancho)) for v in latencias)
            st.bar_chart({f"{minimo + i * ancho:.0f}-{minimo + (i + 1) * ancho:.0f} ms": conteo.get(i, 0)
                          for i in range(pasos)})
        c1, c2, c3 = st.columns(3)
        c1.metric("p50 (ms)", f"{resumen['latencia_ms']['p50']:.0f}")
        c2.metric("p95 (ms)", f"{resumen['latencia_ms']['p95']:.0f}")
        c3.metric("Máximo (ms)", f"{resumen['latencia_ms']['max']:.0f}")
        st.write(f"Latencia LLM media: **{resumen['promedio_latencia_llm_ms']} ms** · "
                 f"herramientas: **{resumen['promedio_latencia_herramientas_ms']} ms**")
        st.subheader("Detalle por turno")
        columnas = ["id_turno", "id_escenario", "categoria", "decision",
                    "latencia_ms", "latencia_llm_ms", "latencia_herramientas_ms", "llm_llamadas"]
        st.dataframe(
            [{c: t.get(c) for c in columnas} for t in turnos_filtrados],
            width="stretch", height=280,
        )

    with pestañas[2]:
        st.subheader("Turnos con errores, reintentos o cortes")
        anomalias = [
            t for t in turnos_filtrados
            if t["errores"] or t["reintentos"] or t["corte"] or not t["exito"]
        ]
        columnas = ["id_turno", "id_escenario", "categoria", "decision", "errores",
                    "reintentos", "corte", "latencia_ms"]
        st.dataframe([{c: t.get(c) for c in columnas} for t in anomalias], width="stretch")
        st.write(f"Tasa de fallo de turno: **{_porcentaje(resumen['tasa_fallo'])}** · "
                 f"reintentos totales: **{resumen['total_reintentos']}**")
        st.subheader("Eventos correlacionados (JSONL)")
        permitidos = {"llm", "herramienta", "error", "reintento", "decision"}
        filas = [
            {
                "id_turno": e.get("id_turno"),
                "timestamp": e.get("timestamp"),
                "tipo": e.get("tipo"),
                "nombre": e.get("nombre"),
                "duracion_ms": e.get("duracion_ms"),
                "estado": e.get("estado"),
                "cache_hit": e.get("cache_hit"),
            }
            for e in eventos if e.get("tipo") in permitidos
        ]
        st.dataframe(filas[:400], width="stretch", height=320)
        if ver_detalle:
            with st.expander("Argumentos enmascarados por evento"):
                for e in eventos:
                    if e.get("argumentos") is not None:
                        st.json({"id_turno": e.get("id_turno"), "argumentos": e["argumentos"]})

    with pestañas[3]:
        st.subheader("Consistencia de la firma de ejecución")
        detalle = [
            d for d in consistencia["detalle"]
            if not seleccion_esc or d["id_escenario"] in seleccion_esc
        ]
        st.bar_chart({d["id_escenario"]: d["consistencia"] for d in detalle})
        st.dataframe(detalle, width="stretch")
        st.caption(f"Criterio: {consistencia['criterio']}")

    with pestañas[4]:
        st.subheader("Controles de privacidad aplicados")
        st.markdown(
            """
            - Nivel por defecto: **resumen** (longitud + hash SHA-256 truncado + muestra enmascarada).
            - En nivel **detallado**, correo, RUT, teléfono y folio se reemplazan por marcadores.
            - El folio de la solicitud se escribe como `[FOLIO]` en el evento de decisión.
            - La clave del proveedor se lee desde `.env` y está excluida por `.gitignore`.
            - Minimización de datos conforme a la Ley 19.628 y principios del NIST AI RMF.
            """
        )
        texto = "\n".join(json.dumps(e, ensure_ascii=False) for e in eventos)
        marcadores = {m: texto.count(m) for m in ["[EMAIL]", "[RUT]", "[TELEFONO]", "[FOLIO]"]}
        st.write("Marcadores presentes en el log:")
        st.json(marcadores)
        st.caption("Si todos los contadores son 0, ningún escenario del dataset contenía esos datos.")


if __name__ == "__main__":
    principal()
