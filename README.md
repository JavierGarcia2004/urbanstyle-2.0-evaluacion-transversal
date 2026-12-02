# UrbanStyle 2.0 — Evaluación Transversal

Agente conversacional de atención al cliente para **UrbanStyle Chile**, desarrollado como proyecto de la **Evaluación Transversal (EFT)**. El agente responde consultas sobre productos, stock, políticas de devolución y guía de tallas, gestiona solicitudes de devolución con folio y mantiene memoria de la conversación.

## Características

- **Arquitectura de agente con herramientas** (LangChain + Groq), organizadas en tres familias:
  - **Consulta:** catálogo, stock, políticas y búsqueda semántica sobre el corpus documental (RAG).
  - **Escritura:** registro de solicitudes de devolución, notas de caso y persistencia en memoria.
  - **Razonamiento / planificación:** cálculo, evaluación de políticas y planes replanificables.
- **Memoria de corto y largo plazo** con recuperación semántica y resumen de conversaciones largas.
- **Planificador** con seguimiento de progreso y replanificación ante condiciones cambiantes.
- **Observabilidad (EP3):** trazas JSONL, métricas de precisión, consistencia, latencia, errores y recursos, más un dashboard en Streamlit.
- **Dos interfaces:** chat web estilo WhatsApp (`app_chat.py`) y CLI (`src/chatbot.py`).
- **Suite de pruebas** con `pytest`.

## Estructura del proyecto

```
codigo_fuente/
├── app_chat.py                 # Interfaz web Streamlit (chat)
├── dashboard/app.py            # Dashboard de observabilidad
├── src/
│   ├── agente.py               # Orquestación del agente
│   ├── memoria.py              # Memoria corto/largo plazo + recuperación semántica
│   ├── planificador.py         # Planificación y replanificación
│   ├── prompts.py              # Prompts del sistema
│   ├── rag_pipeline.py         # Recuperación documental (RAG)
│   ├── chatbot.py              # Interfaz de línea de comandos
│   ├── config.py               # Configuración central
│   ├── tools/                  # Herramientas (consulta, escritura, razonamiento)
│   └── observabilidad/         # Trazas, métricas y simulador
├── data/                       # Catálogo, FAQ, políticas y evidencia de observabilidad
├── docs/                       # Evidencia de la demo
├── scripts/                    # Demo end-to-end, evaluación y gráficos
├── tests/                      # Pruebas automatizadas
├── requirements.txt
└── UrbanStyle_EFT_Colab.ipynb  # Notebook de la evaluación
```

## Requisitos

- Python 3.11
- Una API key de Groq (gratuita en <https://console.groq.com/keys>)

## Instalación

```bash
git clone https://github.com/<usuario>/urbanstyle-2.0-evaluacion-transversal.git
cd urbanstyle-2.0-evaluacion-transversal

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Crea un archivo `.env` a partir de `.env.example` y configura tu clave:

```bash
cp .env.example .env
# Edita .env y reemplaza GROQ_API_KEY por tu clave
```

## Uso

### Chat web (Streamlit)

```bash
streamlit run app_chat.py
```

### Chat por consola

```bash
python -m src.chatbot
```

Comandos disponibles en la CLI: `/ayuda`, `/plan`, `/memoria`, `/estado`, `/reset` y `salir`.

### Demo end-to-end

```bash
python -m scripts.demo_caso                 # todos los escenarios
python -m scripts.demo_caso -e 2            # un escenario específico
python -m scripts.demo_caso --limpio        # regenera datos desde cero
```

### Observabilidad

```bash
# Evaluación simulada (no requiere GROQ_API_KEY)
python -m scripts.evaluar_observabilidad --modo simulado --repeticiones 3

# Evaluación real (consume cuota de Groq)
python -m scripts.evaluar_observabilidad --modo real --escenarios 1,4,8

# Dashboard
streamlit run dashboard/app.py
```

### Pruebas

```bash
pytest
```

## Configuración

Las variables se leen desde `.env` (ver `.env.example`):

| Variable | Descripción | Valor por defecto |
| --- | --- | --- |
| `GROQ_API_KEY` | Clave de API de Groq | — |
| `URBAN_MODEL` | Modelo de lenguaje | `openai/gpt-oss-120b` |
| `URBAN_REASONING_EFFORT` | Esfuerzo de razonamiento | `low` |
| `URBAN_MAX_TOKENS` | Tokens máximos por respuesta | `1200` |
| `URBAN_TEMPERATURE` | Temperatura del modelo | `0` |
| `URBAN_MAX_RETRIES` | Reintentos ante errores del LLM | `5` |
| `URBAN_VENTANA` | Turnos en memoria de corto plazo | `8` |
| `URBAN_RESUMEN_EN` | Turno en que se genera el resumen | `12` |

## Evaluación

El proyecto corresponde a la **Evaluación Transversal** de la asignatura. La evidencia de la demo se encuentra en `docs/evidencia_demo.json` y los resultados de observabilidad en `data/observabilidad/`.

---

Proyecto académico — UrbanStyle 2.0 · Evaluación Transversal.
