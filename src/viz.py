"""Estilo común de gráficos (Plotly) y tablas para los notebooks del proyecto."""
from pathlib import Path

import pandas as pd
import plotly.io as pio

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "reports" / "figures"

AZUL, ROJO, GRIS, TEXTO = "#3b82f6", "#ef4444", "#6b7280", "#1f2937"
VERDE, AMARILLO = "#16a34a", "#eab308"
SEMAFORO = {"Verde": VERDE, "Amarillo": AMARILLO, "Rojo": ROJO}

pio.renderers.default = "notebook_connected"


def estilo(fig, titulo, alto=420):
    """Tarjeta blanca con texto oscuro: se lee igual en modo claro y oscuro."""
    fig.update_layout(title=dict(text=titulo, font=dict(size=17, color=TEXTO)), height=alto,
                      template="plotly_white", paper_bgcolor="white", plot_bgcolor="white",
                      font=dict(color=TEXTO, size=13), margin=dict(l=20, r=20, t=70, b=20),
                      hoverlabel=dict(font_size=13))
    fig.update_xaxes(gridcolor="rgba(128,128,128,0.2)", zerolinecolor="rgba(128,128,128,0.3)")
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.2)", zerolinecolor="rgba(128,128,128,0.3)")
    return fig


def guardar(fig, nombre):
    """Guarda el gráfico como HTML interactivo en reports/figures y lo muestra."""
    FIG.mkdir(parents=True, exist_ok=True)
    fig.write_html(FIG / f"{nombre}.html", include_plotlyjs="cdn")
    fig.show()


ESTILO_TABLA = [
    {"selector": "", "props": "border-collapse: collapse; background: white; color: #1f2937; "
                              "font-size: 0.92em; margin: 0.5em 0;"},
    {"selector": "thead th", "props": "background: #1e3a5f; color: white; padding: 8px 14px; "
                                      "text-align: center; font-weight: 600;"},
    {"selector": "tbody th", "props": "background: #f3f4f6; color: #1f2937; padding: 6px 14px; "
                                      "text-align: left; font-weight: 600; border-bottom: 1px solid #e5e7eb;"},
    {"selector": "td", "props": "padding: 6px 14px; text-align: right; border-bottom: 1px solid #e5e7eb;"},
    {"selector": "tbody tr:hover td", "props": "background: #eff6ff;"},
]


def tabla(df: pd.DataFrame, pct=(), decimales=1, formatos=None):
    """Tabla HTML con formato; las columnas en `pct` llevan % y barra de color."""
    fmt = {c: f"{{:.{decimales}f}} %" for c in pct}
    fmt.update(formatos or {})
    st = df.style.format(fmt, na_rep="–").set_table_styles(ESTILO_TABLA)
    for c in pct:
        st = st.bar(subset=[c], color="#ef444466", vmin=0, vmax=100)
    return st


ZONA_COLOR = {"Verde": "#dcfce7", "Amarillo": "#fef9c3", "Rojo": "#fee2e2"}


def dibujar_matriz(m, titulo, nombre, alto=720):
    """Matriz 5 × 5 frecuencia × severidad con cada elemento de `m` en su celda.
    `m` es la salida de src.riesgo.matriz_riesgos."""
    import textwrap
    import numpy as np
    import plotly.graph_objects as go
    from src.riesgo import rejilla_puntajes, semaforo

    puntajes = rejilla_puntajes()                    # filas = severidad, columnas = frecuencia
    zonas = np.vectorize(semaforo)(puntajes)
    z = np.vectorize({"Verde": 0, "Amarillo": 1, "Rojo": 2}.get)(zonas)
    texto = [["" for _ in range(5)] for _ in range(5)]
    hover = [[f"Puntaje {puntajes[s][f]} · {zonas[s][f]}" for f in range(5)] for s in range(5)]
    for item, r in m.iterrows():
        s, f = r["severidad"] - 1, r["frecuencia"] - 1
        marca = "*" if r["pocos_casos"] else ""
        etiqueta = textwrap.fill(str(item), 13).replace("\n", "<br>")
        texto[s][f] += ("<br><br>" if texto[s][f] else "") + f"<b>{etiqueta}</b>{marca}"
        hover[s][f] += (f"<br><b>{item}</b>: {r['n']} accidentes ({r['por_mes']:.2f}/mes), "
                        f"{r['pct_alto']:.0f} % potencial alto")
    fig = go.Figure(go.Heatmap(
        z=z, x=list(range(1, 6)), y=list(range(1, 6)), zmin=0, zmax=2, showscale=False,
        colorscale=[[0, ZONA_COLOR["Verde"]], [0.5, ZONA_COLOR["Amarillo"]], [1, ZONA_COLOR["Rojo"]]],
        text=texto, texttemplate="%{text}", textfont=dict(size=10, color=TEXTO),
        hovertext=hover, hoverinfo="text", xgap=3, ygap=3))
    fig.update_xaxes(title="Frecuencia →", tickvals=list(range(1, 6)),
                     ticktext=["1<br>< 0,25/mes", "2<br>0,25–0,5", "3<br>0,5–1", "4<br>1–2", "5<br>> 2/mes"],
                     showgrid=False)
    fig.update_yaxes(title="Severidad potencial →", tickvals=list(range(1, 6)),
                     ticktext=["1 · < 20 %", "2 · 20–40 %", "3 · 40–60 %", "4 · 60–80 %", "5 · ≥ 80 %"],
                     showgrid=False)
    estilo(fig, titulo, alto=alto)
    guardar(fig, nombre)


def color_semaforo(valor):
    """Estilo CSS de celda para una etiqueta Verde / Amarillo / Rojo."""
    c = SEMAFORO.get(valor)
    return f"background-color: {c}; color: white; font-weight: 600; text-align: center;" if c else ""
