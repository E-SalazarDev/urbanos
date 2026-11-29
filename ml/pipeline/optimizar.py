"""Acción de optimización guiada por el monitoreo: reentrenar con datos recientes.

Toma la mitad del lote nuevo (temporada de lluvias, ya etiquetado por
inspectores) y la suma a los datos de referencia. La otra mitad se guarda
como prueba ciega para comparar el modelo actual contra el reentrenado.
"""

import argparse
import json

import joblib
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import f1_score, recall_score
from sklearn.model_selection import train_test_split

from ml.pipeline import config


def metricas(modelo, df: pd.DataFrame) -> dict:
    pred = modelo.predict(df[config.COLUMNAS_FEATURES])
    y = df[config.COLUMNA_OBJETIVO]
    return {
        "f1_macro": round(float(f1_score(y, pred, average="macro")), 4),
        "recall_rojo": round(float(recall_score(y, pred, labels=["rojo"], average="macro")), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version-actual", default="1.0.0")
    parser.add_argument("--version-nueva", default="1.1.0")
    args = parser.parse_args()

    ref = pd.read_csv(config.DIR_DATOS / "tramos_referencia.csv")
    nuevo = pd.read_csv(config.DIR_DATOS / "tramos_lote_nuevo.csv")
    nuevo_train, nuevo_prueba = train_test_split(
        nuevo, test_size=0.5, stratify=nuevo[config.COLUMNA_OBJETIVO], random_state=config.SEMILLA
    )

    actual = joblib.load(config.DIR_MODELOS / f"deterioro_tramos_v{args.version_actual}.joblib")
    combinado = pd.concat([ref, nuevo_train], ignore_index=True)
    reentrenado = clone(actual).fit(combinado[config.COLUMNAS_FEATURES], combinado[config.COLUMNA_OBJETIVO])

    m_actual = metricas(actual, nuevo_prueba)
    m_nuevo = metricas(reentrenado, nuevo_prueba)
    m_nuevo_ref = metricas(reentrenado, ref)
    promover = (m_nuevo["f1_macro"] > m_actual["f1_macro"]
                and m_nuevo["f1_macro"] >= config.F1_MACRO_MINIMO
                and m_nuevo["recall_rojo"] >= config.RECALL_ROJO_MINIMO)

    if promover:
        joblib.dump(reentrenado, config.DIR_MODELOS / f"deterioro_tramos_v{args.version_nueva}.joblib")

    reporte = {
        "filas_entrenamiento": {"referencia": len(ref), "lote_nuevo": len(nuevo_train)},
        "filas_prueba_ciega": len(nuevo_prueba),
        f"v{args.version_actual}_en_prueba_ciega": m_actual,
        f"v{args.version_nueva}_en_prueba_ciega": m_nuevo,
        f"v{args.version_nueva}_en_datos_referencia": m_nuevo_ref,
        "decision": f"promover v{args.version_nueva}" if promover else f"mantener v{args.version_actual}",
    }
    texto = json.dumps(reporte, indent=2, ensure_ascii=False)
    (config.DIR_REPORTES / "optimizacion.json").write_text(texto, encoding="utf-8")
    print(json.dumps(reporte, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
