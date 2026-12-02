"""Pruebas del módulo de observabilidad (sin llamadas al LLM)."""

from __future__ import annotations

import json

from src import config
from src.observabilidad.dataset import cargar_dataset
from src.observabilidad.metricas import calcular_metricas, evaluar_evidencia_real
from src.observabilidad.redaccion import contiene_pii, redactar, resumen_seguro
from src.observabilidad.trazas import RegistradorTrazas


def test_redaccion_de_datos_personales():
    texto = ("Soy José, RUT 12.345.678-9, jose.pereira@correo.cl. "
             "Llame al +56 9 8123 4567. Folio DEV-20261124-001-A1B2.")
    limpio = redactar(texto)
    assert "[EMAIL]" in limpio
    assert "[RUT]" in limpio
    assert "[TELEFONO]" in limpio
    assert "[FOLIO]" in limpio
    assert "12.345.678-9" not in limpio
    assert "jose.pereira@correo.cl" not in limpio
    assert not contiene_pii(limpio)


def test_resumen_seguro_no_guarda_texto_plano():
    resumen = resumen_seguro("jose.pereira@correo.cl")
    assert resumen["longitud"] == len("jose.pereira@correo.cl")
    assert len(resumen["sha256_12"]) == 12
    assert "@" not in resumen["muestra"]


def _turno(reg, escenario, decision, herramientas, *, error=False):
    reg.iniciar_turno(
        escenario["entrada"], id_escenario=escenario["id"], categoria=escenario["categoria"],
        decision_esperada=escenario["decision_esperada"],
        herramientas_esperadas=escenario["herramientas_esperadas"],
    )
    for nombre in herramientas:
        with reg.span("herramienta", nombre):
            pass
    if error:
        reg.registrar_error("fallo simulado", etapa="proveedor")
    reg.registrar_decision(decision, herramientas, folio="DEV-20261124-001-A1B2")
    reg.finalizar_turno("respuesta de prueba", exito=not error)


def test_registrador_escribe_jsonl_correlacionado(tmp_path):
    ruta = tmp_path / "trazas.jsonl"
    reg = RegistradorTrazas(ruta, nivel="detallado", id_corrida="CORRIDA-1")
    _turno(reg, cargar_dataset()[0], "INFO", ["consultar_producto", "consultar_stock"])
    reg.cerrar()

    lineas = [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea]
    assert len(lineas) >= 4
    assert {e["tipo"] for e in lineas} >= {"turno_inicio", "herramienta", "decision", "turno_fin"}
    assert all(e["id_corrida"] == "CORRIDA-1" for e in lineas)
    assert len({e["id_turno"] for e in lineas}) == 1
    decision = next(e for e in lineas if e["tipo"] == "decision")
    assert decision["folio"] == "[FOLIO]"


def test_metricas_precision_y_consistencia(tmp_path):
    reg = RegistradorTrazas(tmp_path / "trazas.jsonl")
    escenarios = cargar_dataset()
    esc, inestable = escenarios[0], escenarios[17]

    for _ in range(2):
        _turno(reg, esc, "INFO", esc["herramientas_esperadas"])
    _turno(reg, inestable, "APROBADA_ONLINE", inestable["herramientas_esperadas"])
    _turno(reg, inestable, "APROBADA_ONLINE", list(reversed(inestable["herramientas_esperadas"])))
    reg.cerrar()

    metricas = calcular_metricas(reg.eventos)
    assert metricas["resumen"]["turnos"] == 4
    assert metricas["precision"]["decision"]["valor"] == 1.0
    assert metricas["precision"]["herramientas"]["valor"] > 0.9
    assert 0 < metricas["consistencia"]["valor"] < 1
    assert metricas["resumen"]["latencia_ms"]["p95"] >= metricas["resumen"]["latencia_ms"]["p50"]
    assert any(h["id"] == "H4" for h in metricas["hallazgos"])


def test_hallazgo_de_errores(tmp_path):
    reg = RegistradorTrazas(tmp_path / "trazas.jsonl")
    esc = cargar_dataset()[0]
    _turno(reg, esc, "INFO", esc["herramientas_esperadas"], error=True)
    reg.cerrar()
    metricas = calcular_metricas(reg.eventos)
    assert metricas["resumen"]["tasa_error"] == 1.0
    assert any(h["id"] == "H3" for h in metricas["hallazgos"])


def test_dataset_tiene_variabilidad_y_expectativas():
    dataset = cargar_dataset()
    assert len(dataset) >= 15
    assert len({e["id"] for e in dataset}) == len(dataset)
    for escenario in dataset:
        assert escenario["entrada"]
        assert escenario["herramientas_esperadas"]
        assert escenario["decision_esperada"]
        assert escenario["verificadores"]
        assert escenario["variabilidad"]
    assert {e["fallo"] for e in dataset if e.get("fallo")} == {"provider", "corte", "inconsistente"}


def test_evidencia_real_de_ep2():
    resultado = evaluar_evidencia_real(config.DOCS_DIR / "evidencia_demo.json")
    assert resultado["disponible"] is True
    assert resultado["turnos"] >= 5
    assert 0 <= resultado["precision_decision"] <= 1
    assert 0 <= resultado["jaccard_medio"] <= 1
