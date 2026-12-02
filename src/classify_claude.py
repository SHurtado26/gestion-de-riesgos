"""Fase 5 – Clasificación del riesgo crítico con la API de Claude.

Lee cada descripción de accidente y le pide a Claude la familia de riesgo,
un nombre corto del peligro, su confianza y si el evento tenía potencial grave.

Uso (desde la carpeta del proyecto):
    python src/classify_claude.py --limite 20        # piloto
    python src/classify_claude.py                     # los 425 reportes

La clave se lee de ANTHROPIC_API_KEY (archivo .env, que no se sube a git).
Los resultados se guardan en data/processed/clasificacion_claude.jsonl, uno por
reporte; los reportes ya clasificados no se vuelven a enviar.
"""
import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.clean import load_data  # noqa: E402

MODELO_POR_DEFECTO = "claude-haiku-5-5"
ESFUERZO = "low"                    # clasificación corta: no necesita razonamiento largo
VERSION_PROMPT = "clasificar_riesgo_v1"
PROMPT = (ROOT / "src" / "prompts" / f"{VERSION_PROMPT}.md").read_text(encoding="utf-8")
SALIDA = ROOT / "data" / "processed" / "clasificacion_claude.jsonl"
# USD por millón de tokens (entrada, salida)
PRECIOS = {"claude-haiku-5-5": (0.10, 0.50), "claude-opus-5-5": (4.00, 20.00)}
# Modelos con respaldo automático del lado del servidor si rechazan una solicitud
CON_RESPALDO = {"claude-opus-5-5"}

FAMILIAS = [
    "Atrapamiento y presión", "Herramientas manuales", "Cortes", "Sustancias químicas",
    "Animales e insectos", "Proyección de partículas", "Caídas", "Vehículos y equipos móviles",
    "Sistemas presurizados", "Energía eléctrica y bloqueo", "Cargas suspendidas",
    "Metal líquido y quemaduras", "Otros específicos",
]
ESQUEMA = {
    "type": "object",
    "properties": {
        "familia": {"type": "string", "enum": FAMILIAS},
        "riesgo_especifico": {"type": "string"},
        "confianza": {"type": "string", "enum": ["alta", "media", "baja"]},
        "potencial_grave": {"type": "boolean"},
        "justificacion": {"type": "string"},
    },
    "required": ["familia", "riesgo_especifico", "confianza", "potencial_grave", "justificacion"],
    "additionalProperties": False,
}

_lock = threading.Lock()


def clasificar(client: anthropic.Anthropic, descripcion: str, modelo: str) -> dict:
    parametros = dict(
        model=modelo,
        max_tokens=4000,
        system=PROMPT,
        messages=[{"role": "user", "content": f"Descripción del accidente:\n\n{descripcion}"}],
        output_config={"effort": ESFUERZO, "format": {"type": "json_schema", "schema": ESQUEMA}},
    )
    if modelo in CON_RESPALDO:
        # Si el modelo rechaza la solicitud por una política de seguridad, la API la repite
        # en un modelo alternativo dentro de la misma llamada.
        respuesta = client.beta.messages.create(**parametros, betas=["server-side-fallback-2026-07-01"],
                                                fallbacks="default")
    else:
        respuesta = client.messages.create(**parametros)
    precio_entrada, precio_salida = PRECIOS[modelo]
    if respuesta.stop_reason == "refusal":
        raise RuntimeError(f"Solicitud rechazada ({respuesta.stop_details})")
    if respuesta.stop_reason == "max_tokens":
        raise RuntimeError("Respuesta cortada por max_tokens")
    texto = next(b.text for b in respuesta.content if b.type == "text")
    datos = json.loads(texto)
    uso = respuesta.usage
    datos.update({
        "modelo_solicitado": modelo,
        "modelo": respuesta.model,
        "tokens_entrada": uso.input_tokens,
        "tokens_salida": uso.output_tokens,
        "costo_usd": (uso.input_tokens * precio_entrada + uso.output_tokens * precio_salida) / 1e6,
        "version_prompt": VERSION_PROMPT,
        "id_solicitud": respuesta._request_id,
    })
    return datos


def ya_clasificados(modelo: str) -> set:
    if not SALIDA.exists():
        return set()
    filas = [json.loads(l) for l in SALIDA.read_text(encoding="utf-8").splitlines() if l.strip()]
    # Las filas del piloto no guardaban el modelo solicitado: se usa el que respondió
    return {f["id_reporte"] for f in filas if f.get("modelo_solicitado", f["modelo"]) == modelo}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=None, help="clasificar solo los primeros N pendientes")
    ap.add_argument("--hilos", type=int, default=4)
    ap.add_argument("--modelo", default=MODELO_POR_DEFECTO, choices=sorted(PRECIOS))
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    client = anthropic.Anthropic(max_retries=5)

    df = load_data()
    # Orden fijo y mezclado (semilla) para que el piloto incluya reportes con y sin etiqueta
    pendientes = df[~df["id_reporte"].isin(ya_clasificados(args.modelo))].sample(frac=1, random_state=42)
    if args.limite:
        pendientes = pendientes.head(args.limite)
    print(f"Modelo: {args.modelo} · reportes por clasificar: {len(pendientes)}")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)

    inicio, costo, errores = time.time(), 0.0, []
    with ThreadPoolExecutor(max_workers=args.hilos) as pool:
        futuros = {pool.submit(clasificar, client, r.descripcion, args.modelo): r.id_reporte
                   for r in pendientes.itertuples()}
        for i, fut in enumerate(as_completed(futuros), 1):
            rid = int(futuros[fut])
            try:
                datos = fut.result()
            except anthropic.AuthenticationError:
                pool.shutdown(cancel_futures=True)
                sys.exit("La clave de la API no es válida: revisa ANTHROPIC_API_KEY en el archivo .env")
            except (anthropic.APIError, RuntimeError, json.JSONDecodeError) as e:
                errores.append((rid, str(e)[:200]))
                continue
            costo += datos["costo_usd"]
            with _lock, SALIDA.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"id_reporte": rid, **datos}, ensure_ascii=False) + "\n")
            if i % 25 == 0 or i == len(futuros):
                print(f"  {i}/{len(futuros)} · costo acumulado US$ {costo:.3f}")

    print(f"Listo en {time.time() - inicio:.0f} s · costo de esta corrida: US$ {costo:.3f}")
    if errores:
        print(f"{len(errores)} reportes con error (se reintentan en la próxima corrida):")
        for rid, msg in errores[:10]:
            print(f"  #{rid}: {msg}")


if __name__ == "__main__":
    main()
