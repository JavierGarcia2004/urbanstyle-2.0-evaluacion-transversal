"""Interfaz web tipo WhatsApp para el agente UrbanStyle 2.0.

Ejecutar con:
    streamlit run app_chat.py

Reutiliza el mismo agente, memoria, planificador y herramientas que la CLI
(`python -m src.chatbot`). No modifica la logica del agente: solo cambia la
capa de presentacion para la demo de la defensa.
"""

from __future__ import annotations

import streamlit as st

from src import config
from src.agente import construir_agente

st.set_page_config(
    page_title="UrbanStyle · Atención al cliente",
    page_icon="💬",
    layout="centered",
    initial_sidebar_state="expanded",
)

ESTILO = """
<style>
  /* Tema claro fijo: evita texto blanco sobre fondo crema cuando el
     navegador o Streamlit estan en modo oscuro. */
  .stApp, [data-testid="stAppViewContainer"] {
    background: #efeae2; color: #111b21;
  }
  .stApp .stMarkdown, .stApp .stMarkdown p,
  .stApp [data-testid="stMarkdownContainer"] {
    color: #111b21;
  }

  .wa-header {
    background: #075e54; color: #fff; padding: 14px 18px;
    border-radius: 12px 12px 0 0; display: flex; align-items: center; gap: 12px;
    margin-bottom: 10px;
  }
  .wa-header, .wa-header * { color: #fff !important; }
  .wa-avatar {
    width: 42px; height: 42px; border-radius: 50%; background: #25d366;
    display: flex; align-items: center; justify-content: center;
    font-size: 22px; font-weight: 700; color: #075e54 !important;
    flex: 0 0 42px;
  }
  .wa-nombre { font-weight: 700; font-size: 16px; line-height: 1.1; }
  .wa-estado { font-size: 12px; opacity: .85; }

  /* Globos de chat */
  [data-testid="stChatMessage"] {
    background: #ffffff; color: #111b21; border-radius: 10px;
    padding: 8px 12px; margin-bottom: 8px;
    box-shadow: 0 1px 1px rgba(0,0,0,.08); border: 1px solid #e6e1d8;
  }
  /* Todo el texto del globo en oscuro (menos bloques de codigo) */
  [data-testid="stChatMessage"] :is(
    p, span, li, strong, em, small, td, th,
    h1, h2, h3, h4, h5, h6
  ) { color: #111b21; }
  [data-testid="stChatMessage"] a { color: #027eb5; }
  [data-testid="stChatMessage"] code { color: #7a3e00; background: #f2efe9; }
  [data-testid="stChatMessage"] pre code { color: #f8f8f2; background: transparent; }

  /* Burbuja del cliente (verde) vs. UrbanBot (blanca) */
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background: #d9fdd3; border-color: #c3e7ba;
    margin-left: 10%;
  }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarCustom"]) {
    background: #ffffff;
    margin-right: 10%;
  }

  /* Caja de escritura */
  [data-testid="stChatInput"], [data-testid="stBottom"] > div {
    background: #efeae2;
  }
  [data-testid="stChatInput"] {
    background: #ffffff; border-radius: 24px;
    border: 1px solid #e6e1d8;
  }
  [data-testid="stChatInput"] textarea {
    background: #ffffff !important; color: #111b21 !important;
    caret-color: #111b21;
  }
  [data-testid="stChatInput"] textarea::placeholder { color: #667781 !important; }
  [data-testid="stChatInput"] button { color: #075e54 !important; }
  [data-testid="stChatInput"] svg { fill: #075e54; }

  /* Barra lateral */
  section[data-testid="stSidebar"] { background: #f7f5f1; color: #111b21; }
  section[data-testid="stSidebar"] :is(
    p, span, label, li, h1, h2, h3, h4, h5, h6,
    [data-testid="stMetricValue"], [data-testid="stMetricLabel"]
  ) { color: #111b21; }

  /* Botones y ejemplos */
  .stButton > button, .stButton > button :is(p, span, div) {
    color: #111b21;
  }
</style>
"""
st.markdown(ESTILO, unsafe_allow_html=True)

st.markdown(
    """
    <div class="wa-header">
      <div class="wa-avatar">U</div>
      <div>
        <div class="wa-nombre">UrbanBot · UrbanStyle Chile</div>
        <div class="wa-estado">en línea · atención al cliente 2.0</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)


def _obtener_agente():
    """Un agente por sesión de navegador: la memoria no se comparte entre usuarios."""
    if "agente" not in st.session_state:
        st.session_state.agente = construir_agente()
    return st.session_state.agente


def _pedir(texto: str) -> None:
    """Agrega el mensaje del usuario a la conversación."""
    st.session_state.historial.append({"rol": "user", "texto": texto})


if "historial" not in st.session_state:
    st.session_state.historial = []
if "ultimo" not in st.session_state:
    st.session_state.ultimo = None

# --- Barra lateral ---------------------------------------------------------
with st.sidebar:
    st.subheader("Sesión")
    if st.button("Reiniciar conversación", use_container_width=True):
        try:
            agente = _obtener_agente()
            agente.reiniciar_sesion()
            st.session_state.historial = []
            st.session_state.ultimo = None
            st.rerun()
        except Exception as exc:
            st.error(f"No pude reiniciar la sesión: {type(exc).__name__}: {exc}")

    if st.session_state.ultimo:
        r = st.session_state.ultimo
        plan = r.get("plan") or {}
        memoria = r.get("memoria") or {}
        st.metric("Herramientas usadas", len(r.get("herramientas_usadas", [])))
        st.metric("Turnos en memoria", memoria.get("turnos_corto_plazo", 0))
        st.caption(
            f"Plan v{plan.get('version', '-')} · {plan.get('progreso', 0)}% · "
            f"{'activo' if plan.get('activo') else 'sin plan'}"
        )
        with st.expander("Ver traza del último turno"):
            for i, paso in enumerate(r.get("traza", []), 1):
                st.markdown(f"**{i}. `{paso['accion']}`**")
                st.caption(paso.get("entrada"))
                st.code(str(paso.get("observacion", ""))[:700], language=None)

    st.divider()
    st.caption(f"Modelo: `{config.MODEL}`")
    st.caption("13 herramientas · memoria corto/largo plazo · planificador")
    st.caption("Modo real: consume cuota de Groq. La corrida simulada del informe no requiere clave.")

# --- Conversación ----------------------------------------------------------
for mensaje in st.session_state.historial:
    es_usuario = mensaje["rol"] == "user"
    with st.chat_message(mensaje["rol"], avatar=None if es_usuario else "🛍️"):
        st.markdown(mensaje["texto"])
        if mensaje.get("herramientas"):
            st.caption(" · ".join(f"`{h}`" for h in mensaje["herramientas"]))

# Procesa el mensaje pendiente (input o botón de ejemplo).
entrada = st.chat_input("Escribe tu consulta…")
if entrada:
    _pedir(entrada)
    st.rerun()

if st.session_state.historial and st.session_state.historial[-1]["rol"] == "user":
    texto = st.session_state.historial[-1]["texto"]
    with st.chat_message("assistant", avatar="🛍️"):
        with st.spinner("UrbanBot está escribiendo…"):
            try:
                agente = _obtener_agente()
                resultado = agente.preguntar(texto)
                respuesta = resultado["respuesta"]
                herramientas = resultado.get("herramientas_usadas", [])
            except Exception as exc:
                respuesta = (
                    "No pude completar la consulta por un problema técnico. "
                    "Revisa que `GROQ_API_KEY` esté configurada en `.env` e inténtalo de nuevo.\n\n"
                    f"Detalle: `{type(exc).__name__}: {exc}`"
                )
                herramientas = []
                resultado = {}
        st.markdown(respuesta)
        if herramientas:
            st.caption(" · ".join(f"`{h}`" for h in herramientas))
    st.session_state.historial.append(
        {"rol": "assistant", "texto": respuesta, "herramientas": herramientas}
    )
    st.session_state.ultimo = resultado
    st.rerun()

# --- Sugerencias -----------------------------------------------------------
if len(st.session_state.historial) == 0:
    st.caption("Prueba un caso:")
    ejemplos = [
        "¿Cuánto cuesta la polera básica clásica?",
        "Compré online la polera URB-002 hace 12 días y quiero otra talla",
        "Compré el SKU URB-004 hace 45 días, ¿puedo devolverlo?",
    ]
    columnas = st.columns(len(ejemplos))
    for columna, ejemplo in zip(columnas, ejemplos):
        with columna:
            if st.button(ejemplo, use_container_width=True):
                _pedir(ejemplo)
                st.rerun()
