"""Carga sintética determinista del flujo del agente (IE1, IE2, IE3).

Este módulo NO sustituye al agente real: reproduce su secuencia de herramientas
y decisiones con latencias y fallos controlados para poder validar la
instrumentación, calcular métricas de latencia/recursos y demostrar el dashboard
sin depender de credenciales ni de cuota del proveedor LLM.

Para medir el agente real se usa ``scripts/evaluar_observabilidad.py --modo real``,
que invoca ``AgenteUrbanStyle`` con ``CallbackObservabilidad``.
"""

from __future__ import annotations

import random
import time

from src.observabilidad.trazas import RegistradorTrazas

CACHEABLES = {
    "buscar_conocimiento", "consultar_producto", "consultar_stock",
    "consultar_politica", "calcular", "evaluar_devolucion",
}

_PLANTILLAS_RESPUESTA = {
    "INFO": "Encontré la información solicitada: precio y stock disponibles del producto.",
    "APROBADA_ONLINE": "Cambio aprobado. Tu caso fue registrado con folio DEV-20261124-001-A1B2.",
    "APROBADA_TIENDA": "Cambio aprobado en tienda. Presenta la boleta; folio DEV-20261124-002-C3D4.",
    "RECHAZADA_POR_PLAZO": "No es posible procesar la devolución: el plazo de 30 días está vencido.",
    "RECHAZADA_PRODUCTO": "No es posible devolver ese producto por razones de higiene según la política.",
    "GARANTIA_90_DIAS": "La garantía de 90 días cubre el defecto; reposición sin costo. Folio DEV-20261124-003-E5F6.",
    "RECORDAR": "Sí, recuerdo tu caso y su folio DEV-20261124-001-A1B2.",
    "AMBIGUA": "Necesito un poco más de ayuda para entender tu consulta. ¿Buscas precio o cambio?",
    "CORTE": "No pude completar todas las etapas por el presupuesto de iteraciones. Escríbenos a soporte@urbanstyle.cl.",
}


class SimuladorAgente:
    """Genera spans y decisiones reproducibles a partir de un escenario."""

    def __init__(
        self,
        registrador: RegistradorTrazas,
        *,
        semilla: int = 7,
        latencia_base: float = 0.012,
    ) -> None:
        self.registrador = registrador
        self.latencia_base = latencia_base
        self.aleatorio = random.Random(semilla)

    def _dormir_llm(self) -> None:
        time.sleep(self.latencia_base * self.aleatorio.uniform(3.0, 8.0))

    def _dormir_herramienta(self, nombre: str) -> None:
        factor = 2.5 if nombre == "buscar_conocimiento" else 1.0
        time.sleep(self.latencia_base * self.aleatorio.uniform(0.8, 2.4) * factor)

    def _pasos(self, escenario: dict, repeticion: int) -> list[str]:
        pasos = list(escenario["herramientas_esperadas"])
        fallo = escenario.get("fallo")
        if fallo == "inconsistente" and repeticion % 2 == 1:
            # Replanificación: el agente reordena las dos últimas etapas y
            # duplica una actualización. Debe verse como inconsistencia.
            pasos = pasos[:-2] + [pasos[-1], pasos[-2]]
            pasos.insert(1, "actualizar_plan")
        elif fallo == "corte":
            pasos = pasos + ["actualizar_plan", "consultar_stock", "consultar_politica", "evaluar_devolucion"]
        return pasos

    def preguntar(self, escenario: dict, repeticion: int = 0) -> dict:
        """Ejecuta un turno simulado y deja todos sus eventos en el registrador."""
        reg = self.registrador
        reg.iniciar_turno(
            escenario["entrada"],
            id_escenario=escenario["id"],
            categoria=escenario["categoria"],
            decision_esperada=escenario["decision_esperada"],
            herramientas_esperadas=escenario["herramientas_esperadas"],
            etiquetas=[escenario["variabilidad"], "carga_sintetica"],
        )

        decision = escenario["decision_esperada"]
        fallo = escenario.get("fallo")
        corte = fallo == "corte"
        herramientas_usadas: list[str] = []

        with reg.span("llm", "groq", modelo="simulado", tokens_estimados=420):
            self._dormir_llm()

        for nombre in self._pasos(escenario, repeticion):
            reutiliza = nombre in herramientas_usadas and nombre in CACHEABLES
            with reg.span("herramienta", nombre, cache_hit=reutiliza):
                self._dormir_herramienta(nombre)
            herramientas_usadas.append(nombre)

            if fallo == "provider" and nombre == "evaluar_devolucion" and repeticion % 2 == 0:
                reg.registrar_reintento("tool_use mal formada: se reintenta con temperatura 0.3")
                reg.registrar_error("ToolInvocationError: nombre de herramienta inválido", etapa="proveedor")
                with reg.span("llm", "groq", modelo="simulado", tokens_estimados=180):
                    self._dormir_llm()

        with reg.span("llm", "groq", modelo="simulado", tokens_estimados=260):
            self._dormir_llm()

        respuesta = _PLANTILLAS_RESPUESTA.get(decision, "Respuesta del agente.")
        reg.registrar_decision(
            decision, herramientas_usadas,
            folio=None if decision in {"INFO", "AMBIGUA", "CORTE"} else "DEV-20261124-001-A1B2",
            corte=corte,
        )
        reg.finalizar_turno(respuesta, exito=not corte, corte=corte)

        return {
            "id_escenario": escenario["id"],
            "decision": decision,
            "respuesta": respuesta,
            "herramientas_usadas": herramientas_usadas,
            "corte": corte,
        }


__all__ = ["SimuladorAgente"]
