"""Validación de datos (pruebas automatizadas de datos) antes de entrenar."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

from ml.pipeline import config


def validar(df: pd.DataFrame) -> list[str]:
    """Devuelve una lista de errores; vacía si el dataset pasa todas las reglas."""
    errores: list[str] = []
    esperadas = ["tramo_id", "latitud", "longitud", *config.COLUMNAS_FEATURES, config.COLUMNA_OBJETIVO]
    faltantes = [c for c in esperadas if c not in df.columns]
    if faltantes:
        return [f"Faltan columnas: {faltantes}"]

    if df.isna().mean().max() > config.MAX_NULOS:
        errores.append("Hay valores nulos en el dataset")
    if df["tramo_id"].duplicated().any():
        errores.append("Hay tramos duplicados")
    if not df["latitud"].between(config.LAT_MIN, config.LAT_MAX).all():
        errores.append("Latitudes fuera del municipio")
    if not df["longitud"].between(config.LON_MIN, config.LON_MAX).all():
        errores.append("Longitudes fuera del municipio")
    if not df["confianza_media"].between(0, 1).all():
        errores.append("Confianza fuera del rango 0-1")
    conteos = [c for c in config.COLUMNAS_FEATURES if c.startswith("n_")]
    if (df[conteos] < 0).any().any():
        errores.append("Conteos de daños negativos")
    if (df["area_danada_m2"] < 0).any():
        errores.append("Área dañada negativa")
    clases_raras = set(df[config.COLUMNA_OBJETIVO]) - set(config.CLASES)
    if clases_raras:
        errores.append(f"Etiquetas desconocidas: {clases_raras}")
    proporciones = df[config.COLUMNA_OBJETIVO].value_counts(normalize=True)
    for clase in config.CLASES:
        if proporciones.get(clase, 0) < config.PROPORCION_MIN_POR_CLASE:
            errores.append(f"Clase '{clase}' por debajo del {config.PROPORCION_MIN_POR_CLASE:.0%} (desbalance)")
    return errores


def huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:12]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datos", default=str(config.DIR_DATOS / "tramos_referencia.csv"))
    args = parser.parse_args()
    ruta = Path(args.datos)
    df = pd.read_csv(ruta)
    errores = validar(df)
    reporte = {
        "archivo": ruta.name,
        "filas": len(df),
        "huella_sha256": huella(ruta),
        "balance_clases": df[config.COLUMNA_OBJETIVO].value_counts(normalize=True).round(3).to_dict(),
        "errores": errores,
        "aprobado": not errores,
    }
    config.DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    (config.DIR_REPORTES / "validacion_datos.json").write_text(json.dumps(reporte, indent=2, ensure_ascii=False))
    print(json.dumps(reporte, indent=2, ensure_ascii=False))
    if errores:
        sys.exit(1)


if __name__ == "__main__":
    main()
