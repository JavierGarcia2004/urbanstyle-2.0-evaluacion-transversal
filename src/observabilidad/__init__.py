"""Observabilidad de la Evaluación Parcial N°3 para UrbanStyle 2.0.

Paquetes:

- :mod:`redaccion`: enmascaramiento de datos personales antes de escribir logs.
- :mod:`trazas`: registrador de eventos/spans en JSONL y callback de LangChain.
- :mod:`dataset`: escenarios con variabilidad de datos para la evaluación.
- :mod:`simulador`: carga sintética del flujo (sin credenciales del LLM).
- :mod:`metricas`: cálculo de precisión, consistencia, latencia, errores y recursos.

Todo el registro se hace con el nivel ``resumen`` por defecto: no se persiste el
texto literal de entradas/argumentos salvo que se active explícitamente
``URBAN_LOG_NIVEL=detallado`` (y aun así se enmascaran correo, RUT y teléfono).
"""

from src.observabilidad.metricas import calcular_metricas, evaluar_evidencia_real
from src.observabilidad.redaccion import redactar, resumen_seguro
from src.observabilidad.trazas import CallbackObservabilidad, RegistradorTrazas

__all__ = [
    "calcular_metricas",
    "evaluar_evidencia_real",
    "redactar",
    "resumen_seguro",
    "CallbackObservabilidad",
    "RegistradorTrazas",
]
