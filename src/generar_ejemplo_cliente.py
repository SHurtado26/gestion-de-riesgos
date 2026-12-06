"""Genera un Excel FICTICIO de reportes de accidentes para probar la carga de datos de un cliente.

No son datos reales: imita cómo llegan los reportes de una empresa colombiana (columnas con
otros nombres, descripciones en español, gravedad en palabras y muchos reportes sin tipo de riesgo).

Uso (desde la carpeta del proyecto):
    python src/generar_ejemplo_cliente.py
"""
from datetime import date, timedelta
from pathlib import Path
import random

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SALIDA = ROOT / "data" / "ejemplos" / "reportes_cliente_ficticio.xlsx"

SEDES = {"Planta Norte": 0.35, "Planta Sur": 0.25, "Centro Logístico": 0.22, "Obra Puerto": 0.18}
AREAS = ["Producción", "Mantenimiento", "Bodega", "Despacho", "Obra civil", "Taller"]
NIVELES = ["Leve", "Moderado", "Serio", "Grave", "Muy grave"]

# familia real, etiqueta con la que la empresa la registraría, plantillas de descripción, prob. de potencial alto
CASOS = [
    ("Caídas", "Caída a distinto nivel", [
        "El operario subía por la escalera de la estantería {n} sin tres puntos de apoyo, resbaló y cayó desde 1,5 m.",
        "Al bajar del andamio en {a} el trabajador pisó una tabla suelta y cayó de espaldas.",
        "El auxiliar resbaló en el piso mojado de {a} y cayó golpeándose la rodilla."], 0.55),
    ("Atrapamiento y presión", "Atrapamiento", [
        "Al ajustar la banda transportadora {n} en marcha, la mano del mecánico quedó atrapada entre el rodillo y la banda.",
        "Durante el cambio del molde, la prensa cerró y presionó los dedos del operario.",
        "El ayudante se prensó la mano entre dos estibas al acomodarlas en {a}."], 0.45),
    ("Vehículos y equipos móviles", "Tránsito / vehículos", [
        "El montacargas {n} retrocedió sin alarma y golpeó el pie de un auxiliar en {a}.",
        "Una volqueta maniobraba en la obra y rozó a un trabajador que cruzaba sin chaleco.",
        "El conductor del tractocamión frenó de golpe en la rampa y el ayudante se golpeó contra la cabina."], 0.75),
    ("Energía eléctrica y bloqueo", "Contacto eléctrico", [
        "El electricista revisaba el tablero {n} sin bloquear la energía y recibió una descarga en la mano.",
        "Al reconectar la máquina, otro trabajador la encendió mientras el técnico la limpiaba por dentro."], 0.8),
    ("Cargas suspendidas", "Izaje de cargas", [
        "Durante el izaje con el puente grúa, la eslinga se soltó y la viga cayó cerca de dos operarios.",
        "La carga suspendida osciló al girar la grúa y golpeó el hombro del aparejador."], 0.85),
    ("Proyección de partículas", "Proyección de partículas", [
        "Al pulir con la esmeriladora {n}, una partícula metálica saltó al ojo del soldador, que no tenía careta.",
        "Una astilla salió proyectada de la sierra y golpeó la cara del carpintero."], 0.6),
    ("Herramientas manuales", "Herramientas", [
        "El mecánico usaba una llave inadecuada, la herramienta resbaló y se golpeó los nudillos.",
        "Al clavar una puntilla, el martillo rebotó y golpeó el dedo del ayudante."], 0.15),
    ("Cortes", "Corte", [
        "Al abrir cajas con bisturí en {a}, el auxiliar se cortó la palma de la mano.",
        "El operario manipuló una lámina sin guantes y se cortó con el borde."], 0.15),
    ("Sustancias químicas", "Químico", [
        "Al trasvasar el desengrasante sin gafas, una salpicadura alcanzó el ojo del operario.",
        "El auxiliar de limpieza mezcló dos productos y sintió irritación respiratoria."], 0.35),
    ("Metal líquido y quemaduras", "Quemadura", [
        "El soldador apoyó el antebrazo sobre una pieza recién soldada y sufrió una quemadura.",
        "Una fuga de vapor en la caldera quemó la mano del técnico de mantenimiento."], 0.6),
    ("Otros específicos", "Golpeado por/contra", [
        "Una caja mal apilada cayó desde la estantería y golpeó la cabeza del auxiliar de {a}.",
        "El trabajador levantó un bulto de 50 kg sin ayuda y sintió un tirón en la espalda."], 0.4),
]
PESOS = [0.2, 0.15, 0.1, 0.06, 0.05, 0.1, 0.1, 0.08, 0.06, 0.05, 0.05]


def main(n=160, semilla=26):
    rnd = random.Random(semilla)
    filas = []
    inicio = date(2025, 1, 1)
    for i in range(n):
        familia, etiqueta, plantillas, p_alto = rnd.choices(CASOS, weights=PESOS)[0]
        sede = rnd.choices(list(SEDES), weights=list(SEDES.values()))[0]
        area = rnd.choice(AREAS)
        real = rnd.choices([0, 1, 2, 3], weights=[0.72, 0.16, 0.08, 0.04])[0]
        alto = rnd.random() < p_alto + (0.1 if sede == "Obra Puerto" else 0)
        pot = max(real, rnd.choice([3, 3, 4]) if alto else rnd.choice([0, 1, 1, 2]))
        sin_tipo = rnd.random() < 0.35
        filas.append({
            "N° reporte": f"R-{2025}-{i + 1:03d}",
            "Fecha del evento": inicio + timedelta(days=rnd.randrange(365)),
            "Sede": sede,
            "Área": area,
            "Tipo de vinculación": rnd.choices(["Directo", "Contratista"], weights=[0.55, 0.45])[0],
            "Descripción del incidente": rnd.choice(plantillas).format(n=rnd.randint(1, 9), a=area.lower()),
            "Tipo de riesgo": rnd.choice(["", "Otro"]) if sin_tipo else etiqueta,
            "Gravedad real": NIVELES[real],
            "Gravedad potencial": NIVELES[pot],
        })
    df = pd.DataFrame(filas).sort_values("Fecha del evento").reset_index(drop=True)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(SALIDA) as xl:
        df.to_excel(xl, sheet_name="Reportes", index=False)
        pd.DataFrame({"Nota": [
            "DATOS FICTICIOS generados por src/generar_ejemplo_cliente.py para probar el servidor MCP.",
            "No corresponden a ninguna empresa real.",
        ]}).to_excel(xl, sheet_name="LEEME", index=False)
    print(f"{len(df)} reportes ficticios -> {SALIDA.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
