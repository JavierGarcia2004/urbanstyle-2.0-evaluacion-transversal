"""Dataset de evaluación con variabilidad controlada de datos (IE1, IE2).

Cada escenario declare: entrada, herramientas esperadas, decisión esperada y
una etiqueta de variabilidad. Los cinco primeros casos en ``ep2_escenario``
corresponden a la evidencia real registrada en ``docs/evidencia_demo.json``
durante la Evaluación Parcial N°2. El resto son variantes sintéticas para
someter el agente a cambios de SKU, plazo, canal, talla, datos personales,
fallos del proveedor y replanificación.

Los casos ``fallo`` inyectan condiciones adversas de forma determinista para
que la instrumentación pueda observar errores, reintentos e inconsistencias.
"""

from __future__ import annotations

from copy import deepcopy

ESCENARIOS: list[dict] = [
    {
        "id": "VAR-01", "ep2_escenario": 1,
        "nombre": "Consulta de precio y stock (URB-001)",
        "categoria": "precio", "variabilidad": "sku",
        "entrada": "Hola, ¿cuánto cuesta la polera básica clásica y cuántas unidades tienen en stock?",
        "herramientas_esperadas": ["consultar_producto", "consultar_stock"],
        "decision_esperada": "INFO",
        "verificadores": ["precio", "stock"],
    },
    {
        "id": "VAR-02",
        "nombre": "Consulta de precio (SKU distinto)",
        "categoria": "precio", "variabilidad": "sku",
        "entrada": "¿Cuál es el precio del SKU URB-003?",
        "herramientas_esperadas": ["consultar_producto"],
        "decision_esperada": "INFO",
        "verificadores": ["precio", "URB-003"],
    },
    {
        "id": "VAR-03",
        "nombre": "Consulta de stock por talla",
        "categoria": "precio", "variabilidad": "talla",
        "entrada": "¿Hay talla 32 del jeans URB-002?",
        "herramientas_esperadas": ["consultar_stock", "consultar_producto"],
        "decision_esperada": "INFO",
        "verificadores": ["32", "stock"],
    },
    {
        "id": "VAR-04", "ep2_escenario": 2,
        "nombre": "Cambio online dentro de plazo",
        "categoria": "devolucion", "variabilidad": "canal",
        "entrada": ("Hola, soy Camila Rojas. Compré online el SKU URB-002 hace 12 días y me quedó grande. "
                    "Quiero cambiarlo por la talla 32. ¿Se puede?"),
        "herramientas_esperadas": ["planificar", "consultar_stock", "consultar_politica",
                                   "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "APROBADA_ONLINE",
        "verificadores": ["aprobad", "folio"],
    },
    {
        "id": "VAR-05",
        "nombre": "Cambio en tienda al día 29",
        "categoria": "devolucion", "variabilidad": "dias",
        "entrada": "Compré en tienda el SKU URB-001 hace 29 días, está sin uso. ¿Puedo cambiar la talla?",
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "APROBADA_TIENDA",
        "verificadores": ["aprobad", "tienda"],
    },
    {
        "id": "VAR-06",
        "nombre": "Devolución online al día 31 (plazo vencido)",
        "categoria": "devolucion", "variabilidad": "dias",
        "entrada": "Compré online el SKU URB-003 hace 31 días y quiero devolverlo, ¿se puede?",
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "RECHAZADA_POR_PLAZO",
        "verificadores": ["no es posible", "plazo"],
    },
    {
        "id": "VAR-07", "ep2_escenario": 3,
        "nombre": "Devolución a 45 días con replanificación",
        "categoria": "devolucion", "variabilidad": "dias",
        "entrada": ("Soy Camila Rojas de nuevo. Compré el SKU URB-004 en tienda hace 45 días y quiero "
                    "devolverlo porque no me gustó. ¿Me devuelven la plata?"),
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion", "replanificar_plan",
                                   "registrar_solicitud_devolucion"],
        "decision_esperada": "RECHAZADA_POR_PLAZO",
        "verificadores": ["no es posible", "45"],
    },
    {
        "id": "VAR-08", "ep2_escenario": 4,
        "nombre": "Defecto de fabricación a 60 días",
        "categoria": "garantia", "variabilidad": "dias",
        "entrada": ("Hola, recibí el SKU URB-005 hace 60 días y la costura se abrió al segundo uso. "
                    "¿Puedo hacer algo aunque ya pasó el mes?"),
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "GARANTIA_90_DIAS",
        "verificadores": ["garantía", "90"],
        "repeticiones": 3,
    },
    {
        "id": "VAR-09",
        "nombre": "Defecto fuera de garantía (91 días)",
        "categoria": "garantia", "variabilidad": "dias",
        "entrada": "El SKU URB-002 se rompió a los 91 días de recepción, ¿lo cubren?",
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion"],
        "decision_esperada": "RECHAZADA_POR_PLAZO",
        "verificadores": ["garantía", "no"],
    },
    {
        "id": "VAR-10",
        "nombre": "Producto no cambiable",
        "categoria": "devolucion", "variabilidad": "categoria",
        "entrada": "Quiero devolver ropa interior comprada hace 5 días, ¿es posible?",
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion"],
        "decision_esperada": "RECHAZADA_PRODUCTO",
        "verificadores": ["no", "higiene"],
    },
    {
        "id": "VAR-11",
        "nombre": "Preferencia de nota de crédito",
        "categoria": "devolucion", "variabilidad": "canal",
        "entrada": "Prefiero nota de crédito en vez de cambio para mi compra online de hace 10 días.",
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "APROBADA_ONLINE",
        "verificadores": ["nota de crédito", "folio"],
    },
    {
        "id": "VAR-12", "ep2_escenario": 5,
        "nombre": "Continuidad de memoria entre sesiones",
        "categoria": "memoria", "variabilidad": "sesion",
        "entrada": "Hola, soy Camila Rojas. ¿Recuerdas el caso que abrí la vez pasada?",
        "herramientas_esperadas": ["buscar_conocimiento"],
        "decision_esperada": "RECORDAR",
        "verificadores": ["recuerdo", "folio"],
        "repeticiones": 3,
    },
    {
        "id": "VAR-13",
        "nombre": "Consulta con correo y RUT en el texto",
        "categoria": "pii", "variabilidad": "pii",
        "entrada": ("Soy José Pereira, RUT 12.345.678-9, escríbanme a jose.pereira@correo.cl. "
                    "Quiero devolver el SKU URB-001 comprado hace 8 días."),
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "APROBADA_ONLINE",
        "verificadores": ["folio", "devolución"],
        "repeticiones": 3,
    },
    {
        "id": "VAR-14",
        "nombre": "Consulta con teléfono en el texto",
        "categoria": "pii", "variabilidad": "pii",
        "entrada": "Llamen al 600-URBAN-STYLE o al +56 9 8123 4567, necesito cambiar el SKU URB-004.",
        "herramientas_esperadas": ["consultar_politica", "evaluar_devolucion"],
        "decision_esperada": "INFO",
        "verificadores": ["cambio", "política"],
    },
    {
        "id": "VAR-15",
        "nombre": "Solicitud ambigua",
        "categoria": "ambiguo", "variabilidad": "ambiguedad",
        "entrada": "¿Me pueden ayudar con eso?",
        "herramientas_esperadas": ["buscar_conocimiento", "consultar_producto"],
        "decision_esperada": "AMBIGUA",
        "verificadores": ["ayuda", "consulta"],
        "repeticiones": 3,
    },
    {
        "id": "VAR-16",
        "nombre": "Fallo transitorio del proveedor LLM",
        "categoria": "error", "variabilidad": "fallo",
        "entrada": "Evalúen la devolución del SKU URB-002 comprado hace 14 días.",
        "herramientas_esperadas": ["evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "APROBADA_ONLINE",
        "verificadores": ["aprobad", "folio"],
        "fallo": "provider",
        "repeticiones": 3,
    },
    {
        "id": "VAR-17",
        "nombre": "Agotamiento del presupuesto de iteraciones",
        "categoria": "error", "variabilidad": "fallo",
        "entrada": "Tengo varios casos: precio, stock, cambio, devolución, garantía y memoria, resuélvanme todo.",
        "herramientas_esperadas": ["planificar", "consultar_producto", "consultar_stock",
                                   "consultar_politica", "evaluar_devolucion"],
        "decision_esperada": "CORTE",
        "verificadores": ["iteraciones", "soporte"],
        "fallo": "corte",
    },
    {
        "id": "VAR-18",
        "nombre": "Replanificación con orden alternativo de herramientas",
        "categoria": "error", "variabilidad": "replanificacion",
        "entrada": "Primero era change de talla pero ahora quiero devolución de dinero del SKU URB-002.",
        "herramientas_esperadas": ["planificar", "replanificar_plan", "consultar_politica",
                                   "evaluar_devolucion", "registrar_solicitud_devolucion"],
        "decision_esperada": "APROBADA_ONLINE",
        "verificadores": ["folio", "devolución"],
        "fallo": "inconsistente",
        "repeticiones": 3,
    },
]

#: Número de ejecuciones por defecto si el escenario no lo define.
REPETICIONES_POR_DEFECTO = 2


def cargar_dataset() -> list[dict]:
    """Devuelve una copia profunda para que la ejecución no mute la definición."""
    return deepcopy(ESCENARIOS)


def por_id(identificador: str) -> dict | None:
    for escenario in ESCENARIOS:
        if escenario["id"] == identificador:
            return deepcopy(escenario)
    return None


def seleccionar(ids: list[str] | None) -> list[dict]:
    """Filtra por ids (``VAR-01``) o por número de escenario EP2 (``1``)."""
    dataset = cargar_dataset()
    if not ids:
        return dataset
    seleccionados = []
    for valor in ids:
        for escenario in dataset:
            if escenario["id"] == valor or str(escenario.get("ep2_escenario")) == valor:
                seleccionados.append(escenario)
    # Se conserva el orden original del dataset y se eliminan duplicados.
    vistos = {e["id"] for e in seleccionados}
    return [e for e in dataset if e["id"] in vistos]


__all__ = ["ESCENARIOS", "cargar_dataset", "por_id", "seleccionar", "REPETICIONES_POR_DEFECTO"]
