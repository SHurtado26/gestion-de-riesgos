"""Fase 6 – Informe mensual de seguimiento redactado con la API de Claude.

Python calcula todas las cifras; Claude solo redacta. Después, un chequeo
automático compara cada número del texto con las cifras calculadas.

Uso (desde la carpeta del proyecto):
    python src/report.py --mes 2017-06

Salidas en reports/:
    informe_riesgos_<mes>.md            el informe
    informe_riesgos_<mes>_datos.json    indicadores enviados a Claude y resultado del chequeo
"""
import argparse
import json
import re
import sys
from pathlib import Path

import anthropic
import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.clean import load_data  # noqa: E402
from src.riesgo import matriz_riesgos  # noqa: E402

MODELO = "claude-opus-5-5"          # redacción para un cliente: se usa el modelo más capaz
ESFUERZO = "medium"
VERSION_PROMPT = "informe_mensual_v1"
PROMPT = (ROOT / "src" / "prompts" / f"{VERSION_PROMPT}.md").read_text(encoding="utf-8")
CLASIFICACION = ROOT / "data" / "processed" / "clasificacion_claude.jsonl"
SALIDA = ROOT / "reports"
PRECIO_ENTRADA, PRECIO_SALIDA = 4.00, 20.00   # USD por millón de tokens (Claude Opus 5.5)
MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
            "septiembre", "octubre", "noviembre", "diciembre"]
# Números que pueden aparecer en el texto sin venir de los indicadores
NUMEROS_PERMITIDOS = {45, 45001, 6, 12}       # GTC 45, ISO 45001, "6 meses", "12 meses"


def datos_completos() -> pd.DataFrame:
    """Accidentes con la familia de riesgo completa: la etiqueta original y, para los
    reportes "Sin clasificar", la familia asignada por Claude Haiku 5.5 (capítulo 4)."""
    df = load_data()
    filas = [json.loads(l) for l in CLASIFICACION.read_text(encoding="utf-8").splitlines() if l.strip()]
    cl = pd.DataFrame(filas)
    cl = cl[cl.get("modelo_solicitado", cl["modelo"]).fillna(cl["modelo"]) == "claude-haiku-5-5"]
    cl = cl.set_index("id_reporte")[["familia", "riesgo_especifico"]]
    df = df.join(cl, on="id_reporte")
    df["clasificado_por_claude"] = df["familia_riesgo"] == "Sin clasificar"
    df["familia_final"] = df["familia_riesgo"].where(~df["clasificado_por_claude"], df["familia"])
    return df


def indicadores(df: pd.DataFrame, mes: str) -> dict:
    """Cifras del mes `mes` (AAAA-MM) que se entregan a Claude."""
    periodo = pd.Period(mes, freq="M")
    m = df[df["anio_mes"] == mes]
    if m.empty:
        raise ValueError(f"No hay accidentes en {mes}")
    previos = [str(periodo - k) for k in range(1, 7)]
    seis = df[df["anio_mes"].isin(previos)].groupby("anio_mes").size().reindex(previos, fill_value=0)
    historico = df[df["anio_mes"] < mes]
    ventana = df[(df["anio_mes"] > str(periodo - 12)) & (df["anio_mes"] <= mes)]

    matriz = matriz_riesgos(ventana, "familia_final", meses=12)
    rojas = matriz[matriz["semaforo"] == "Rojo"]
    fam_mes = (m.groupby("familia_final")["potencial_alto"].agg(accidentes="size", potencial_alto="sum")
               .sort_values(["potencial_alto", "accidentes"], ascending=False))
    pl_mes = (m.groupby("planta")["potencial_alto"].agg(accidentes="size", potencial_alto="sum")
              .sort_values(["potencial_alto", "accidentes"], ascending=False))
    graves = m[m["potencial_alto"]].sort_values("fecha")

    n = len(m)
    return {
        "periodo": f"{MESES_ES[periodo.month - 1]} de {periodo.year}",
        "accidentes_mes": n,
        "promedio_6_meses_anteriores": round(float(seis.mean()), 1),
        "variacion_vs_promedio_pct": round(100 * (n - seis.mean()) / seis.mean(), 1),
        "accidentes_potencial_alto_mes": int(m["potencial_alto"].sum()),
        "pct_potencial_alto_mes": round(100 * m["potencial_alto"].mean(), 1),
        "pct_potencial_alto_historico": round(100 * historico["potencial_alto"].mean(), 1),
        "casi_graves_mes": int(m["casi_grave"].sum()),
        "accidentes_por_sector_mes": {s: int(v) for s, v in m["sector"].value_counts().items()},
        "familias_mes": [{"familia": f, "accidentes": int(r.accidentes), "potencial_alto": int(r.potencial_alto)}
                         for f, r in fam_mes.iterrows()],
        "familias_en_rojo_ultimos_12_meses": [
            {"familia": f, "puntaje": int(r.puntaje), "accidentes_12_meses": int(r.n),
             "pct_potencial_alto": round(float(r.pct_alto), 1)} for f, r in rojas.iterrows()],
        "plantas_mes": [{"planta": p, "accidentes": int(r.accidentes), "potencial_alto": int(r.potencial_alto)}
                        for p, r in pl_mes.iterrows()],
        "casos_potencial_alto": [
            {"fecha": f"{r.fecha:%Y-%m-%d}", "planta": r.planta, "sector": r.sector,
             "nivel_real": r.nivel_real, "nivel_potencial": r.nivel_potencial,
             "casi_grave": bool(r.casi_grave), "familia": r.familia_final,
             "peligro": r.riesgo_especifico} for r in graves.itertuples()],
        "reportes_sin_riesgo_asignado_mes": int(m["clasificado_por_claude"].sum()),
    }


def _numeros(texto: str) -> list[float]:
    """Todos los números de un texto, con coma o punto decimal."""
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", texto)]


def verificar(informe: str, datos: dict) -> list[float]:
    """Números del informe que no aparecen en los indicadores (debería quedar vacío)."""
    permitidos = set(_numeros(json.dumps(datos, ensure_ascii=False))) | NUMEROS_PERMITIDOS
    return sorted({x for x in _numeros(informe) if x not in permitidos})


def redactar(client: anthropic.Anthropic, datos: dict, correccion: str | None = None):
    mensajes = [{"role": "user", "content": "Indicadores del mes:\n\n" + json.dumps(datos, ensure_ascii=False, indent=2)}]
    if correccion:
        mensajes[0]["content"] += "\n\n" + correccion
    respuesta = client.beta.messages.create(
        model=MODELO,
        max_tokens=8000,
        system=PROMPT,
        messages=mensajes,
        output_config={"effort": ESFUERZO},
        # Si el modelo rechaza la solicitud por una política de seguridad, la API la repite
        # en un modelo alternativo dentro de la misma llamada.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if respuesta.stop_reason == "refusal":
        raise RuntimeError(f"Solicitud rechazada ({respuesta.stop_details})")
    if respuesta.stop_reason == "max_tokens":
        raise RuntimeError("Informe cortado por max_tokens")
    texto = "".join(b.text for b in respuesta.content if b.type == "text").strip()
    uso = respuesta.usage
    costo = (uso.input_tokens * PRECIO_ENTRADA + uso.output_tokens * PRECIO_SALIDA) / 1e6
    return texto, {"modelo": respuesta.model, "tokens_entrada": uso.input_tokens,
                   "tokens_salida": uso.output_tokens, "costo_usd": round(costo, 4)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mes", required=True, help="AAAA-MM, por ejemplo 2017-06")
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    client = anthropic.Anthropic(max_retries=5)
    datos = indicadores(datos_completos(), args.mes)

    texto, uso = redactar(client, datos)
    intentos = [{"numeros_no_verificados": verificar(texto, datos), **uso}]
    if intentos[-1]["numeros_no_verificados"]:
        # Un segundo intento con la lista de cifras que no coinciden
        malos = ", ".join(f"{x:g}" for x in intentos[-1]["numeros_no_verificados"])
        texto, uso = redactar(client, datos, f"En un borrador anterior aparecieron cifras que no están en los "
                                             f"indicadores: {malos}. Usa solo las cifras del JSON.")
        intentos.append({"numeros_no_verificados": verificar(texto, datos), **uso})

    ok = not intentos[-1]["numeros_no_verificados"]
    pie = ("\n\n---\n*Informe redactado con Claude a partir de indicadores calculados en Python. "
           + ("Chequeo automático: todas las cifras del texto coinciden con los indicadores.*" if ok else
              f"Chequeo automático: cifras sin verificar: {intentos[-1]['numeros_no_verificados']}. Revisar antes de enviar.*"))
    SALIDA.mkdir(exist_ok=True)
    (SALIDA / f"informe_riesgos_{args.mes}.md").write_text(texto + pie + "\n", encoding="utf-8")
    (SALIDA / f"informe_riesgos_{args.mes}_datos.json").write_text(json.dumps(
        {"indicadores": datos, "intentos": intentos, "chequeo_ok": ok, "version_prompt": VERSION_PROMPT},
        ensure_ascii=False, indent=2), encoding="utf-8")
    costo = sum(i["costo_usd"] for i in intentos)
    print(f"Informe {args.mes}: {len(intentos)} intento(s), chequeo {'OK' if ok else 'CON ALERTAS'}, US$ {costo:.4f}")


if __name__ == "__main__":
    main()
