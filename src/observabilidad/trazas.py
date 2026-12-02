"""Registro de trazas y spans del agente (IE1, IE2, IE3, IE8).

Eventos JSONL (una línea por evento), con correlación por ``id_corrida`` e
``id_turno``. Tipos emitidos:

``turno_inicio``, ``llm``, ``herramienta``, ``reintento``, ``decision``,
``turno_fin``, ``error``.

La instrumentación es de bajo acoplamiento:

- :class:`RegistradorTrazas` se usa directamente desde scripts y simulador.
- :class:`CallbackObservabilidad` se pasa a ``executor.invoke(callbacks=[...])``
  para capturar llamadas reales a LLM/herramientas de LangChain.
"""

from __future__ import annotations

import json
import time
import tracemalloc
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from langchain_core.callbacks import BaseCallbackHandler

from src.observabilidad.redaccion import huella, redactar, resumen_seguro

try:  # psutil es opcional: se degrada a tracemalloc si no está instalado.
    import psutil
except ImportError:  # pragma: no cover - depende del entorno
    psutil = None


class MedidorRecursos:
    """Memoria (tracemalloc / RSS) y tiempo de CPU del proceso."""

    def __init__(self) -> None:
        self._iniciado_por_nosotros = not tracemalloc.is_tracing()
        if self._iniciado_por_nosotros:
            tracemalloc.start()
        self._proceso = psutil.Process() if psutil else None

    def reiniciar_pico(self) -> None:
        if tracemalloc.is_tracing():
            tracemalloc.reset_peak()

    def medir(self) -> dict[str, float | None]:
        actual, pico = tracemalloc.get_traced_memory() if tracemalloc.is_tracing() else (0, 0)
        rss = self._proceso.memory_info().rss if self._proceso else None
        cpu = (
            sum(self._proceso.cpu_times()[:2])
            if self._proceso
            else time.process_time()
        )
        return {
            "memoria_actual_kb": round(actual / 1024, 1),
            "memoria_pico_kb": round(pico / 1024, 1),
            "rss_kb": round(rss / 1024, 1) if rss is not None else None,
            "cpu_s": round(cpu, 4),
        }

    def cerrar(self) -> None:
        if self._iniciado_por_nosotros and tracemalloc.is_tracing():
            tracemalloc.stop()


class RegistradorTrazas:
    """Escribe eventos de observabilidad en memoria y, opcionalmente, en JSONL."""

    NIVELES = ("resumen", "detallado")

    def __init__(
        self,
        ruta: Path | str | None = None,
        *,
        nivel: str = "resumen",
        id_corrida: str | None = None,
        modo: str = "simulado",
        modelo: str = "n/d",
    ) -> None:
        self.ruta = Path(ruta) if ruta else None
        if self.ruta:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.nivel = nivel if nivel in self.NIVELES else "resumen"
        self.id_corrida = id_corrida or uuid.uuid4().hex[:8]
        self.modo = modo
        self.modelo = modelo
        self.eventos: list[dict[str, Any]] = []
        self._recursos = MedidorRecursos()
        self._id_turno: str | None = None
        self._t0 = 0.0
        self._cpu0 = 0.0

    # ------------------------------------------------------------------
    def _seguro(self, valor: object) -> dict | str:
        if self.nivel == "detallado":
            return redactar(valor)[:2000]
        return resumen_seguro(valor)

    def _emitir(self, tipo: str, **campos: Any) -> dict[str, Any]:
        evento = {
            "id_corrida": self.id_corrida,
            "id_turno": self._id_turno,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "tipo": tipo,
            **campos,
        }
        self.eventos.append(evento)
        if self.ruta:
            with self.ruta.open("a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(evento, ensure_ascii=False) + "\n")
        return evento

    # ------------------------------------------------------------------
    def iniciar_turno(
        self,
        entrada: str,
        *,
        id_escenario: str | None = None,
        categoria: str | None = None,
        decision_esperada: str | None = None,
        herramientas_esperadas: list[str] | None = None,
        etiquetas: list[str] | None = None,
    ) -> str:
        self._id_turno = uuid.uuid4().hex[:8]
        self._t0 = time.perf_counter()
        self._cpu0 = self._recursos.medir()["cpu_s"] or 0.0
        self._recursos.reiniciar_pico()
        self._emitir(
            "turno_inicio",
            id_escenario=id_escenario,
            categoria=categoria,
            decision_esperada=decision_esperada,
            herramientas_esperadas=herramientas_esperadas or [],
            etiquetas=etiquetas or [],
            entrada=self._seguro(entrada),
            nivel=self.nivel,
        )
        return self._id_turno

    def registrar_llm(
        self,
        *,
        modelo: str | None = None,
        duracion_s: float,
        tokens_estimados: int | None = None,
        estado: str = "ok",
        error: str | None = None,
    ) -> None:
        self._emitir(
            "llm",
            modelo=modelo or self.modelo,
            duracion_ms=round(duracion_s * 1000, 2),
            tokens_estimados=tokens_estimados,
            estado=estado,
            error=self._seguro(error) if error else None,
        )

    def registrar_herramienta(
        self,
        nombre: str,
        *,
        duracion_s: float,
        estado: str = "ok",
        cache_hit: bool = False,
        error: str | None = None,
        argumentos: object = None,
    ) -> None:
        self._emitir(
            "herramienta",
            nombre=nombre,
            duracion_ms=round(duracion_s * 1000, 2),
            estado=estado,
            cache_hit=cache_hit,
            error=self._seguro(error) if error else None,
            argumentos=self._seguro(argumentos) if argumentos is not None else None,
        )

    def registrar_reintento(self, motivo: str) -> None:
        self._emitir("reintento", motivo=self._seguro(motivo))

    def registrar_decision(
        self,
        decision: str,
        herramientas: list[str],
        *,
        folio: str | None = None,
        corte: bool = False,
    ) -> None:
        self._emitir(
            "decision",
            decision=decision,
            herramientas=herramientas,
            folio=("[FOLIO]" if folio else None),
            corte=corte,
            huella_respuesta=huella(decision),
        )

    def registrar_error(self, error: object, *, etapa: str = "turno") -> None:
        self._emitir("error", etapa=etapa, detalle=self._seguro(error))

    def finalizar_turno(
        self,
        respuesta: str,
        *,
        exito: bool = True,
        corte: bool = False,
        error: str | None = None,
    ) -> dict[str, Any]:
        latencia_s = time.perf_counter() - self._t0
        recursos = self._recursos.medir()
        cpu_turno = round((recursos["cpu_s"] or 0.0) - self._cpu0, 4)
        return self._emitir(
            "turno_fin",
            latencia_ms=round(latencia_s * 1000, 2),
            cpu_s=max(cpu_turno, 0.0),
            memoria_pico_kb=recursos["memoria_pico_kb"],
            rss_kb=recursos["rss_kb"],
            exito=bool(exito and not corte),
            corte=bool(corte),
            error=self._seguro(error) if error else None,
            respuesta=self._seguro(respuesta),
        )

    @contextmanager
    def span(self, tipo: str, nombre: str, **campos: Any) -> Iterator[None]:
        """Context manager genérico para medir duración y estados de error."""
        inicio = time.perf_counter()
        try:
            yield
        except Exception as exc:  # noqa: BLE001 - se registra y se propaga
            if tipo == "herramienta":
                self.registrar_herramienta(
                    nombre, duracion_s=time.perf_counter() - inicio,
                    estado="error", error=f"{type(exc).__name__}: {exc}", **campos,
                )
            elif tipo == "llm":
                self.registrar_llm(
                    duracion_s=time.perf_counter() - inicio, estado="error",
                    error=f"{type(exc).__name__}: {exc}", **campos,
                )
            else:
                self.registrar_error(exc, etapa=nombre)
            raise
        else:
            duracion = time.perf_counter() - inicio
            if tipo == "herramienta":
                self.registrar_herramienta(nombre, duracion_s=duracion, **campos)
            elif tipo == "llm":
                self.registrar_llm(duracion_s=duracion, **campos)

    def cerrar(self) -> None:
        self._recursos.cerrar()


class CallbackObservabilidad(BaseCallbackHandler):
    """Callback de LangChain que alimenta el :class:`RegistradorTrazas`.

    Uso::

        cb = CallbackObservabilidad(registrador)
        resultado = agente.preguntar(texto, callbacks=[cb])

    Las firmas usan ``*args, **kwargs`` para ser compatibles con las versiones
    0.2.x y 0.3.x de ``langchain-core``.
    """

    def __init__(self, registrador: RegistradorTrazas) -> None:
        super().__init__()
        self.registrador = registrador
        self._tiempos: dict[Any, float] = {}
        self._nombres: dict[Any, str] = {}
        self._prompts: dict[Any, str] = {}
        self._argumentos: dict[Any, str] = {}

    @staticmethod
    def _run_id(args: tuple, kwargs: dict) -> Any:
        return kwargs.get("run_id") or (args[0] if args else None)

    def on_llm_start(self, serialized, prompts, *args, **kwargs) -> None:
        run_id = self._run_id(args, kwargs)
        self._tiempos[run_id] = time.perf_counter()
        self._prompts[run_id] = " ".join(str(p) for p in (prompts or []))[:4000]

    def on_llm_end(self, response, *args, **kwargs) -> None:
        run_id = self._run_id(args, kwargs)
        inicio = self._tiempos.pop(run_id, None)
        if inicio is None:
            return
        prompt = self._prompts.pop(run_id, "")
        self.registrador.registrar_llm(
            duracion_s=time.perf_counter() - inicio,
            tokens_estimados=round(len(prompt) / 4),
        )

    def on_llm_error(self, error, *args, **kwargs) -> None:
        run_id = self._run_id(args, kwargs)
        inicio = self._tiempos.pop(run_id, None)
        self._prompts.pop(run_id, None)
        self.registrador.registrar_llm(
            duracion_s=time.perf_counter() - (inicio or time.perf_counter()),
            estado="error", error=str(error),
        )

    def on_tool_start(self, serialized, input_str, *args, **kwargs) -> None:
        run_id = self._run_id(args, kwargs)
        self._tiempos[run_id] = time.perf_counter()
        nombre = serialized.get("name", "herramienta") if isinstance(serialized, dict) else str(serialized)
        self._nombres[run_id] = nombre
        # El argumento se conserva en memoria y se escribe al cerrar el span,
        # sólo en modo detallado y siempre enmascarado.
        self._argumentos[run_id] = input_str

    def on_tool_end(self, output, *args, **kwargs) -> None:
        run_id = self._run_id(args, kwargs)
        inicio = self._tiempos.pop(run_id, None)
        if inicio is None:
            return
        argumentos = self._argumentos.pop(run_id, None)
        self.registrador.registrar_herramienta(
            self._nombres.pop(run_id, "herramienta"),
            duracion_s=time.perf_counter() - inicio,
            argumentos=argumentos,
        )

    def on_tool_error(self, error, *args, **kwargs) -> None:
        run_id = self._run_id(args, kwargs)
        inicio = self._tiempos.pop(run_id, None)
        self._argumentos.pop(run_id, None)
        self.registrador.registrar_herramienta(
            self._nombres.pop(run_id, "herramienta"),
            duracion_s=time.perf_counter() - (inicio or time.perf_counter()),
            estado="error", error=str(error),
        )


__all__ = ["RegistradorTrazas", "CallbackObservabilidad", "MedidorRecursos"]
