"""Ejecuta la evaluación de observabilidad y deja evidencia reproducible (EP3).

Modos:

* ``simulado`` (por defecto): carga sintética determinista del flujo. No
  requiere ``GROQ_API_KEY``. Permite medir latencia, recursos, errores,
  consistencia y precisión con variabilidad controlada.
* ``real``: invoca ``AgenteUrbanStyle`` con ``CallbackObservabilidad``.
  Requiere ``GROQ_API_KEY`` y consume cuota del proveedor.

Uso::

    python -m scripts.evaluar_observabilidad --modo simulado --repeticiones 3
    python -m scripts.evaluar_observabilidad --modo real --escenarios 1,4,8
    python -m scripts.evaluar_observabilidad --modo simulado --sin-graficos

Salidas: ``data/observabilidad/trazas.jsonl``, ``data/observabilidad/metricas.json``,
``docs/analisis_trazas_ep3.md`` y ``docs/figuras_ep3/*.png``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from src import config
from src.observabilidad.dataset import REPETICIONES_POR_DEFECTO, seleccionar
from src.observabilidad.metricas import calcular_metricas, evaluar_evidencia_real
from src.observabilidad.simulador import SimuladorAgente
from src.observabilidad.trazas import CallbackObservabilidad, RegistradorTrazas


def _configurar_salida() -> None:
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluación de observabilidad EP3 - UrbanStyle")
    parser.add_argument("--modo", choices=["simulado", "real"], default="simulado")
    parser.add_argument("--repeticiones", type=int, default=None,
                        help="repeticiones por escenario (por defecto, las del dataset)")
    parser.add_argument("--escenarios", default=None,
                        help="ids VAR-xx o números de la EP2, separados por coma")
    parser.add_argument("--semilla", type=int, default=7)
    parser.add_argument("--salida", default=None, help="directorio de salida de trazas/métricas")
    parser.add_argument("--sin-graficos", action="store_true")
    return parser


def _ids(entrada: str | None) -> list[str] | None:
    if not entrada:
        return None
    return [p.strip() for p in entrada.split(",") if p.strip()]


def _decision_desde_respuesta(respuesta: str, esperada: str, verificadores: list[str]) -> str:
    texto = respuesta.lower()
    return esperada if all(v.lower() in texto for v in verificadores) else "NO_VERIFICADA"


def _ejecutar_real(registrador: RegistradorTrazas, escenarios: list[dict], repeticiones: int | None) -> None:
    if not os.getenv("GROQ_API_KEY"):
        raise SystemExit("El modo real requiere GROQ_API_KEY en el entorno o en .env")
    from src.agente import construir_agente

    agente = construir_agente()
    callback = CallbackObservabilidad(registrador)
    for escenario in escenarios:
        veces = repeticiones or escenario.get("repeticiones", REPETICIONES_POR_DEFECTO)
        for repeticion in range(veces):
            registrador.iniciar_turno(
                escenario["entrada"],
                id_escenario=escenario["id"],
                categoria=escenario["categoria"],
                decision_esperada=escenario["decision_esperada"],
                herramientas_esperadas=escenario["herramientas_esperadas"],
                etiquetas=[escenario["variabilidad"], "agente_real"],
            )
            try:
                resultado = agente.preguntar(escenario["entrada"], callbacks=[callback])
                decision = _decision_desde_respuesta(
                    str(resultado.get("respuesta", "")),
                    escenario["decision_esperada"],
                    escenario.get("verificadores", []),
                )
                registrador.registrar_decision(
                    decision, list(resultado.get("herramientas_usadas", [])),
                    corte="iteraciones" in str(resultado.get("respuesta", "")).lower(),
                )
                registrador.finalizar_turno(str(resultado.get("respuesta", "")))
            except Exception as exc:  # noqa: BLE001 - un fallo no detiene la corrida
                registrador.registrar_error(exc, etapa="turno")
                registrador.registrar_decision("ERROR", [])
                registrador.finalizar_turno("", exito=False, error=f"{type(exc).__name__}: {exc}")
            if escenario.get("nueva_sesion"):
                agente.reiniciar_sesion()
        print(f"[eval] {escenario['id']}: {veces} turno(s) real(es)")


def _ejecutar_simulado(
    registrador: RegistradorTrazas, escenarios: list[dict], repeticiones: int | None, semilla: int
) -> None:
    simulador = SimuladorAgente(registrador, semilla=semilla)
    for escenario in escenarios:
        veces = repeticiones or escenario.get("repeticiones", REPETICIONES_POR_DEFECTO)
        for repeticion in range(veces):
            simulador.preguntar(escenario, repeticion)
        print(f"[eval] {escenario['id']}: {veces} turno(s) simulado(s)")


def _escribir_analisis(metricas: dict, ruta: Path) -> None:
    resumen = metricas["resumen"]
    precision = metricas["precision"]
    consistencia = metricas["consistencia"]
    real = metricas.get("evidencia_real", {})
    lineas = [
        "# Análisis de registros de ejecución — Evaluación Parcial N°3",
        "",
        f"Generado: {metricas['metadata']['fecha']} · modo: **{metricas['modo']}** · "
        f"corrida: `{metricas['metadata']['id_corrida']}`",
        "",
        "## 1. Resumen cuantitativo",
        "",
        "| Métrica | Valor |",
        "|---|---:|",
        f"| Turnos analizados | {resumen['turnos']} |",
        f"| Precisión global (decisión + herramientas) | {precision['valor']:.1%} |",
        f"| Precisión de decisión | {precision['decision']['valor']:.1%} |",
        f"| Precisión de herramientas (Jaccard) | {precision['herramientas']['valor']:.1%} |",
        f"| Consistencia de trayectoria | {consistencia['valor']:.1%} |",
        f"| Latencia p50 / p95 (ms) | {resumen['latencia_ms']['p50']} / {resumen['latencia_ms']['p95']} |",
        f"| Tasa de error | {resumen['tasa_error']:.1%} |",
        f"| Tasa de fallo de turno | {resumen['tasa_fallo']:.1%} |",
        f"| Reintentos | {resumen['total_reintentos']} |",
        f"| Cache hits | {resumen['total_cache_hits']} |",
        f"| CPU media por turno (s) | {resumen['cpu_s_medio']} |",
        f"| Memoria pico (KB) | {resumen['memoria_pico_kb_max']} |",
        "",
        "## 2. Hallazgos trazados a eventos concretos",
        "",
    ]
    for h in metricas["hallazgos"]:
        lineas += [
            f"### {h['id']} · {h['titulo']} [{h['severidad']}]",
            "",
            f"- **Evidencia:** {h['evidencia']}",
            f"- **Acción sugerida:** {h['recomendacion']}",
            "",
        ]

    anomalias = [
        t for t in metricas["por_turno"]
        if t["errores"] or t["corte"] or (t["firma"] and t["decision"] == "CORTE")
    ]
    lineas += ["## 3. Turnos anómalos (traza correlacionada)", ""]
    if anomalias:
        lineas += [
            "| id_turno | escenario | categoría | decisión | herramientas | errores | reintentos | latencia ms |",
            "|---|---|---|---|---|---:|---:|---:|",
        ]
        for t in anomalias[:25]:
            herramientas = ", ".join(t["herramientas"][:4]) + ("…" if len(t["herramientas"]) > 4 else "")
            lineas.append(
                f"| `{t['id_turno']}` | {t['id_escenario']} | {t['categoria']} | {t['decision']} | "
                f"{herramientas} | {t['errores']} | {t['reintentos']} | {t['latencia_ms']} |"
            )
    else:
        lineas.append("No se registraron turnos con errores en esta corrida.")
    lineas += [
        "",
        "Las entradas y argumentos se persisten con el nivel "
        f"`{metricas['metadata']['nivel_log']}`; correo, RUT, teléfono y folios se enmascaran "
        "antes de escribir el JSONL.",
        "",
        "## 4. Contraste con evidencia real de la EP2",
        "",
    ]
    if real.get("disponible"):
        lineas += [
            f"- Archivo: `{real['archivo']}`",
            f"- Turnos reales: {real['turnos']}",
            f"- Precisión de decisión: {real['precision_decision']:.1%}",
            f"- Jaccard de herramientas: {real['jaccard_medio']:.1%}",
            f"- Cobertura de herramientas esperadas: {real['cobertura_esperadas']:.1%}",
            f"- Coincidencia exacta de herramientas: {real['coincidencia_exacta']:.1%}",
            f"- Limitación: {real['limitacion']}",
        ]
    else:
        lineas.append(f"- {real.get('nota', 'Sin evidencia real disponible.')}")
    lineas += [
        "",
        "## 5. Interpretación",
        "",
        "Los valores anteriores son el insumo de las recomendaciones del informe. "
        "Las reflexiones personales y las justificaciones técnicas finales deben ser "
        "redactadas por cada integrante sin apoyo de IA, según la instrucción de la evaluación.",
        "",
    ]
    ruta.write_text("\n".join(lineas), encoding="utf-8")


def main() -> None:
    _configurar_salida()
    args = _parser().parse_args()
    config.asegurar_directorios()
    directorio = Path(args.salida) if args.salida else config.DATA_DIR / "observabilidad"
    directorio.mkdir(parents=True, exist_ok=True)
    ruta_trazas = directorio / "trazas.jsonl"
    ruta_trazas.write_text("", encoding="utf-8")

    escenarios = seleccionar(_ids(args.escenarios))
    if not escenarios:
        raise SystemExit("No se seleccionaron escenarios válidos.")

    nivel = os.getenv("URBAN_LOG_NIVEL", "resumen")
    registrador = RegistradorTrazas(
        ruta_trazas,
        nivel=nivel,
        modo=args.modo,
        modelo="simulado" if args.modo == "simulado" else config.MODEL,
    )
    print(f"[eval] corrida={registrador.id_corrida} modo={args.modo} nivel={nivel} "
          f"escenarios={len(escenarios)}")

    if args.modo == "real":
        _ejecutar_real(registrador, escenarios, args.repeticiones)
    else:
        _ejecutar_simulado(registrador, escenarios, args.repeticiones, args.semilla)
    registrador.cerrar()

    metricas = calcular_metricas(registrador.eventos, modo=args.modo)
    metricas["metadata"] = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "id_corrida": registrador.id_corrida,
        "modelo": "simulado" if args.modo == "simulado" else config.MODEL,
        "nivel_log": nivel,
        "repeticiones": args.repeticiones,
        "semilla": args.semilla,
        "escenarios": [e["id"] for e in escenarios],
        "dataset": "src/observabilidad/dataset.py",
    }
    metricas["evidencia_real"] = evaluar_evidencia_real(config.DOCS_DIR / "evidencia_demo.json")

    ruta_metricas = directorio / "metricas.json"
    with ruta_metricas.open("w", encoding="utf-8") as archivo:
        json.dump(metricas, archivo, ensure_ascii=False, indent=2)

    ruta_analisis = config.DOCS_DIR / "analisis_trazas_ep3.md"
    _escribir_analisis(metricas, ruta_analisis)

    if not args.sin_graficos:
        from scripts.generar_graficos_ep3 import generar_todas

        rutas = generar_todas(metricas, config.DOCS_DIR / "figuras_ep3")
        print(f"[eval] {len(rutas)} figuras generadas en docs/figuras_ep3")

    print(f"[eval] trazas:   {ruta_trazas}")
    print(f"[eval] métricas: {ruta_metricas}")
    print(f"[eval] análisis: {ruta_analisis}")
    print(
        f"[eval] precisión={metricas['precision']['valor']:.1%} "
        f"consistencia={metricas['consistencia']['valor']:.1%} "
        f"p95={metricas['resumen']['latencia_ms']['p95']} ms "
        f"tasa_error={metricas['resumen']['tasa_error']:.1%}"
    )


if __name__ == "__main__":
    main()
