#!/usr/bin/env python3
"""
=============================================================
VALIDACIÓN BIM — MODELO REAL EXTERNO (NO ES VACA MUERTA)
=============================================================
Este script NO analiza datos de Vaca Muerta ni de ninguna
empresa del sector. Corre el mismo motor de validación de
`bim_validacion.py` sobre un modelo IFC real, público y
abierto (SampleBuilding.ifc, de viktor-platform/ifc-sample-models
en GitHub — un edificio de estructura metálica/hormigón, licencia
abierta), usado únicamente para demostrar que la lógica de
validación funciona sobre un archivo IFC real exportado por un
software comercial (Revit/Tekla/etc.), con todas sus
irregularidades, y no solo sobre el modelo sintético de demo.

Por qué las reglas son distintas de bim_validacion.py:
    El validador original usa `Pset_Activo_VM`, un property set
    inventado para el proyecto Vaca Muerta Analytics (tag de
    activo, pozo asociado, presión de diseño...). Un modelo real
    de otra industria no tiene ese pset: usa los property sets
    ESTÁNDAR de IFC (Pset_BeamCommon, Qto_SlabBaseQuantities,
    etc.). Así que acá se adaptan las 7 reglas originales a
    atributos y Psets estándar de IFC, aplicables a cualquier
    modelo real, no solo a Vaca Muerta.

REGLAS (adaptadas del mismo espíritu que R01–R07 del proyecto VM):
    R01  Tag obligatorio       todo elemento tiene IFC Tag
    R02  GlobalId único        ningún GlobalId se repite (integridad IFC)
    R03  Tag único por tipo    el Tag no se repite dentro de su clase IFC
    R04  Propiedad clave       el Pset "Common" de su tipo existe y
                                su campo clave no es nulo (ej. LoadBearing)
    R05  Cantidad > 0          la cantidad base (Length/Area/Volumen
                                según tipo) es mayor a cero
    R06  Ubicación espacial    el elemento está asignado a un
                                IfcBuildingStorey (contenedor espacial)

USO:
    python validar_modelo_real.py

OUTPUTS (./output/, NO se copian a docs/data — no es Vaca Muerta):
    11_modelo_real_inventario.csv
    11_modelo_real_hallazgos.csv
    11_modelo_real_resumen.csv
=============================================================
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import ifcopenshell
import ifcopenshell.util.element as util_el

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

CARPETA_MODELO = Path(__file__).parent / "modelo"
CARPETA_OUTPUT = Path(__file__).parent / "output"
MODELO = CARPETA_MODELO / "SampleBuilding.ifc"

# Clase IFC -> (Pset "Common" esperado, campo clave obligatorio, Qto esperado, campo de cantidad)
TIPOS: dict[str, dict] = {
    "IfcBeam":                 {"pset": "Pset_BeamCommon",                 "campo_clave": "LoadBearing",
                                 "qto": "Qto_BeamBaseQuantities",          "campo_cantidad": "Length"},
    "IfcColumn":               {"pset": "Pset_ColumnCommon",               "campo_clave": "LoadBearing",
                                 "qto": "Qto_ColumnBaseQuantities",        "campo_cantidad": "Length"},
    "IfcSlab":                 {"pset": "Pset_SlabCommon",                 "campo_clave": "LoadBearing",
                                 "qto": "Qto_SlabBaseQuantities",          "campo_cantidad": "GrossArea"},
    "IfcWall":                 {"pset": "Pset_WallCommon",                 "campo_clave": "LoadBearing",
                                 "qto": "Qto_WallBaseQuantities",          "campo_cantidad": "GrossFootprintArea"},
    "IfcFooting":              {"pset": "Pset_FootingCommon",              "campo_clave": "LoadBearing",
                                 "qto": "Qto_FootingBaseQuantities",       "campo_cantidad": "GrossVolume"},
    "IfcBuildingElementProxy": {"pset": "Pset_BuildingElementProxyCommon", "campo_clave": "IsExternal",
                                 "qto": "Qto_BuildingElementProxyQuantities", "campo_cantidad": "NetVolume"},
}


def extraer_inventario(modelo) -> pd.DataFrame:
    filas = []
    for clase, cfg in TIPOS.items():
        for el in modelo.by_type(clase):
            psets = util_el.get_psets(el)
            contenedor = util_el.get_container(el)
            qto = psets.get(cfg["qto"], {})
            filas.append({
                "global_id": el.GlobalId,
                "clase_ifc": clase,
                "tag": el.Tag,
                "nombre": el.Name,
                "pset_common": cfg["pset"] in psets,
                "campo_clave_valor": psets.get(cfg["pset"], {}).get(cfg["campo_clave"]),
                "cantidad": qto.get(cfg["campo_cantidad"]),
                "piso": contenedor.Name if contenedor and contenedor.is_a("IfcBuildingStorey") else None,
            })
    return pd.DataFrame(filas)


def validar(inv: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    hallazgos, resumen = [], []

    def registrar(rid, nombre, severidad, df_fallas, evaluados):
        for _, f in df_fallas.iterrows():
            hallazgos.append({
                "regla_id": rid, "regla": nombre, "severidad": severidad,
                "global_id": f["global_id"], "clase_ifc": f["clase_ifc"], "tag": f["tag"],
            })
        n = len(df_fallas)
        cumplimiento = round((evaluados - n) / evaluados * 100, 1) if evaluados else None
        resumen.append({"regla_id": rid, "regla": nombre, "severidad": severidad,
                         "evaluados": evaluados, "fallas": n, "cumplimiento_pct": cumplimiento})
        log.info("  %s %-22s %3d/%-4d fallas", rid, nombre, n, evaluados)

    registrar("R01", "Tag obligatorio", "alta", inv[inv["tag"].isna() | (inv["tag"] == "")], len(inv))

    dup_gid = inv[inv.duplicated("global_id", keep=False)]
    registrar("R02", "GlobalId único", "alta", dup_gid, len(inv))

    dup_tag = inv[inv.duplicated(["clase_ifc", "tag"], keep=False) & inv["tag"].notna()]
    registrar("R03", "Tag único por tipo", "alta", dup_tag, len(inv))

    sin_pset = inv[~inv["pset_common"] | inv["campo_clave_valor"].isna()]
    registrar("R04", "Propiedad clave presente", "media", sin_pset, len(inv))

    sin_cantidad = inv[inv["cantidad"].isna() | (inv["cantidad"] <= 0)]
    registrar("R05", "Cantidad > 0", "media", sin_cantidad, len(inv))

    sin_piso = inv[inv["piso"].isna()]
    registrar("R06", "Ubicación espacial (piso)", "baja", sin_piso, len(inv))

    return pd.DataFrame(hallazgos), pd.DataFrame(resumen)


def guardar(df: pd.DataFrame, nombre: str) -> None:
    CARPETA_OUTPUT.mkdir(exist_ok=True)
    df.to_csv(CARPETA_OUTPUT / nombre, index=False, encoding="utf-8-sig")
    log.info("✓ %s (%s filas)", nombre, len(df))


def main() -> None:
    log.info("=" * 60)
    log.info("  VALIDACIÓN BIM — MODELO REAL EXTERNO (no es Vaca Muerta)")
    log.info("=" * 60)
    log.info("Modelo: %s", MODELO.name)

    modelo = ifcopenshell.open(str(MODELO))
    log.info("Schema IFC: %s", modelo.schema)

    inventario = extraer_inventario(modelo)
    log.info("%s elementos relevados (%s clases IFC)", len(inventario), inventario["clase_ifc"].nunique())

    hallazgos, resumen = validar(inventario)
    total_ok = inventario.shape[0] - hallazgos["global_id"].nunique() if len(hallazgos) else inventario.shape[0]
    log.info("Elementos sin observaciones: %s de %s", total_ok, len(inventario))

    guardar(inventario, "11_modelo_real_inventario.csv")
    guardar(hallazgos, "11_modelo_real_hallazgos.csv")
    guardar(resumen, "11_modelo_real_resumen.csv")
    log.info("=" * 60)


if __name__ == "__main__":
    main()
