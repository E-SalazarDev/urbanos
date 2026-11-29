"""Genera datos simulados y reproducibles de tramos de 100 m.

Cada fila resume las detecciones del modelo de visión (clases RDD2022:
D00, D10, D20, D40) en un tramo de calle, más variables de contexto.
El nivel de deterioro (verde, amarillo, rojo) es la etiqueta que asigna
un inspector municipal.
"""

import argparse

import numpy as np
import pandas as pd

from ml.pipeline import config


def generar_tramos(n: int, semilla: int, temporada_lluvias: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(semilla)
    factor = 1.6 if temporada_lluvias else 1.0

    antiguedad = rng.integers(1, 25, n)
    trafico = rng.integers(800, 30000, n)
    desgaste = (antiguedad / 25) * 0.6 + (trafico / 30000) * 0.4

    d00 = rng.poisson(1 + 4 * desgaste)
    d10 = rng.poisson(0.5 + 3 * desgaste)
    d20 = rng.poisson(0.2 + 2.5 * desgaste * factor)
    d40 = rng.poisson(0.1 + 3 * desgaste * factor)
    area = np.round(0.3 * d00 + 0.2 * d10 + 1.2 * d20 + 0.9 * d40 + rng.gamma(1.2, 0.4, n), 2)
    confianza = np.round(np.clip(rng.normal(0.74, 0.08, n), 0.40, 0.98), 3)

    indice = 0.6 * d40 + 0.5 * d20 + 0.15 * d10 + 0.1 * d00 + 0.25 * area
    indice = indice + rng.normal(0, 0.5, n)
    corte_amarillo, corte_rojo = np.quantile(indice, [0.40, 0.75]) if not temporada_lluvias else (2.25, 4.35)
    nivel = np.where(indice >= corte_rojo, "rojo", np.where(indice >= corte_amarillo, "amarillo", "verde"))

    return pd.DataFrame(
        {
            "tramo_id": [f"TLX-{semilla}-{i:05d}" for i in range(n)],
            "latitud": np.round(rng.uniform(19.28, 19.34, n), 6),
            "longitud": np.round(rng.uniform(-98.26, -98.20, n), 6),
            "n_d00_longitudinal": d00,
            "n_d10_transversal": d10,
            "n_d20_piel_cocodrilo": d20,
            "n_d40_bache": d40,
            "area_danada_m2": area,
            "confianza_media": confianza,
            "trafico_diario": trafico,
            "antiguedad_pavimento_anios": antiguedad,
            "nivel_deterioro": nivel,
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera datasets simulados de tramos")
    parser.add_argument("--salida", default=str(config.DIR_DATOS))
    args = parser.parse_args()

    from pathlib import Path

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    ref = generar_tramos(config.N_TRAMOS_REFERENCIA, config.SEMILLA)
    nuevo = generar_tramos(config.N_TRAMOS_LOTE_NUEVO, config.SEMILLA + 1, temporada_lluvias=True)
    ref.to_csv(salida / "tramos_referencia.csv", index=False)
    nuevo.to_csv(salida / "tramos_lote_nuevo.csv", index=False)
    print(f"Referencia: {len(ref)} tramos | Lote nuevo: {len(nuevo)} tramos -> {salida}")
    print(ref["nivel_deterioro"].value_counts(normalize=True).round(3).to_string())


if __name__ == "__main__":
    main()
