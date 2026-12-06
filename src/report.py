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
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.indicadores import datos_completos, indicadores, verificar  # noqa: E402

MODELO = "claude-opus-5-5"          # redacción para un cliente: se usa el modelo más capaz
ESFUERZO = "medium"
VERSION_PROMPT = "informe_mensual_v1"
PROMPT = (ROOT / "src" / "prompts" / f"{VERSION_PROMPT}.md").read_text(encoding="utf-8")
SALIDA = ROOT / "reports"
PRECIO_ENTRADA, PRECIO_SALIDA = 4.00, 20.00   # USD por millón de tokens (Claude Opus 5.5)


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
