"""Monitoreo del modelo en operación: drift de datos (PSI), desempeño en el lote nuevo y alertas."""

import argparse
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, recall_score

from ml.pipeline import config


def psi(referencia: pd.Series, actual: pd.Series, cubetas: int = 10) -> float:
    cortes = np.unique(np.quantile(referencia, np.linspace(0, 1, cubetas + 1)))
    if len(cortes) < 3:
        cortes = np.linspace(referencia.min(), referencia.max() + 1e-9, cubetas + 1)
    cortes[0], cortes[-1] = -np.inf, np.inf
    p_ref = np.histogram(referencia, cortes)[0] / len(referencia)
    p_act = np.histogram(actual, cortes)[0] / len(actual)
    p_ref, p_act = np.clip(p_ref, 1e-4, None), np.clip(p_act, 1e-4, None)
    return float(np.sum((p_act - p_ref) * np.log(p_act / p_ref)))


def estado(valor: float) -> str:
    if valor >= config.PSI_CRITICO:
        return "critico"
    if valor >= config.PSI_ALERTA:
        return "alerta"
    return "estable"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--referencia", default=str(config.DIR_DATOS / "tramos_referencia.csv"))
    parser.add_argument("--nuevo", default=str(config.DIR_DATOS / "tramos_lote_nuevo.csv"))
    parser.add_argument("--version", default="1.0.0")
    args = parser.parse_args()

    ref, nuevo = pd.read_csv(args.referencia), pd.read_csv(args.nuevo)
    modelo = joblib.load(config.DIR_MODELOS / f"deterioro_tramos_v{args.version}.joblib")

    drift = {c: round(psi(ref[c], nuevo[c]), 4) for c in config.COLUMNAS_FEATURES}
    pred = modelo.predict(nuevo[config.COLUMNAS_FEATURES])
    y = nuevo[config.COLUMNA_OBJETIVO]
    f1_nuevo = round(float(f1_score(y, pred, average="macro")), 4)
    recall_rojo = round(float(recall_score(y, pred, labels=["rojo"], average="macro")), 4)

    alertas = [f"Drift {estado(v)} en {c} (PSI={v})" for c, v in drift.items() if estado(v) != "estable"]
    if f1_nuevo < config.F1_MACRO_MINIMO:
        alertas.append(f"F1 macro en lote nuevo {f1_nuevo} por debajo de {config.F1_MACRO_MINIMO}")
    if recall_rojo < config.RECALL_ROJO_MINIMO:
        alertas.append(f"Recall rojo en lote nuevo {recall_rojo} por debajo de {config.RECALL_ROJO_MINIMO}")
    criticos = sum(estado(v) == "critico" for v in drift.values())
    accion = "reentrenar_con_datos_recientes" if criticos or f1_nuevo < config.F1_MACRO_MINIMO else "sin_accion"

    reporte = {
        "version_modelo": args.version,
        "psi_por_variable": dict(sorted(drift.items(), key=lambda kv: -kv[1])),
        "estado_por_variable": {c: estado(v) for c, v in drift.items()},
        "distribucion_predicciones_lote_nuevo": pd.Series(pred).value_counts(normalize=True).round(3).to_dict(),
        "distribucion_real_lote_nuevo": y.value_counts(normalize=True).round(3).to_dict(),
        "f1_macro_lote_nuevo": f1_nuevo,
        "recall_rojo_lote_nuevo": recall_rojo,
        "alertas": alertas,
        "accion_recomendada": accion,
    }
    config.DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(reporte, indent=2, ensure_ascii=False)
    (config.DIR_REPORTES / "monitoreo.json").write_text(texto, encoding="utf-8")
    print(json.dumps(reporte, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
