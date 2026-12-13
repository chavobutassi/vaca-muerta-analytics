"""
Control cruzado de fuentes antes de publicar.

Compara el petróleo no convencional de Neuquén de cada uno de los últimos meses:

  principal   Capítulo IV pozo por pozo (lo que usa el tablero), Secretaría de Energía
  secretaria  tabla agregada por provincia (SESCO + Capítulo IV), Secretaría de Energía.
              No es independiente para shale/tight: verifica que la descarga y la suma
              estén completas.
  provincia   informe de la Subsecretaría de Hidrocarburos de Neuquén, cargado a mano en
              referencias/neuquen_provincia.csv. Es una compilación aparte.

Estados por mes (tolerancia +/-3 %):
  VALIDADO     todos los controles disponibles coinciden con la principal
  REVISAR      un control coincide y otro no: se descarta el que no coincide y se avisa
  RETENIDO     ningún control coincide: no se publica
  SIN CONTROL  no hubo con qué comparar

Sale con código 2 si el último mes publicado queda RETENIDO.

Uso:  python control_fuentes.py      (después de vaca_muerta_pipeline.py)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Optional

import pandas as pd

import vaca_muerta_pipeline as vm

TOLERANCIA = 0.03
MESES_CONTROLADOS = 3
URL_SECRETARIA = (
    "http://datos.energia.gob.ar/dataset/95579192-0d22-4915-b37c-ffc0b75c45d9/resource/"
    "9fe0cd04-a19e-4c7d-8509-db5e96deb0a8/download/"
    "produccion_petroleo_sesco_tight_y_shale_capitulo_iv_por_provincia_146.csv"
)
REFERENCIA_PROVINCIA = Path("referencias/neuquen_provincia.csv")


def _bbl_dia(m3_mes: pd.Series) -> pd.Series:
    """m3 por mes (índice 'AAAA-MM') a barriles por día."""
    dias = pd.PeriodIndex(m3_mes.index, freq="M").days_in_month
    return m3_mes * vm.FACTOR_BOE_PETROLEO / dias


def principal(rutas: list[Path]) -> pd.Series:
    """Suma pozo por pozo del petróleo no convencional de Neuquén, en bbl/d."""
    partes = []
    for ruta in rutas:
        df = vm.normalizar(vm.leer_csv(ruta))
        df = df[df["provincia"].str.contains("NEUQU", na=False)]
        if "tipo_de_recurso" in df.columns:
            es_nc = df["tipo_de_recurso"].astype(str).str.strip().str.upper() == "NO CONVENCIONAL"
            df = df[es_nc]
        partes.append(df[["pozo_id", "fecha", "petroleo_m3"]])
    todo = pd.concat(partes, ignore_index=True).drop_duplicates(["pozo_id", "fecha"])
    return _bbl_dia(todo.groupby(todo["fecha"].dt.strftime("%Y-%m"))["petroleo_m3"].sum())


def secretaria(ruta: Path) -> pd.Series:
    """Shale + tight de Neuquén según la tabla agregada, en bbl/d."""
    df = pd.read_csv(ruta, encoding="utf-8-sig")
    df = df[df["provincia"].str.upper().str.contains("NEUQU", na=False)
            & df["concepto"].str.lower().str.contains("shale|tight", na=False)]
    return _bbl_dia(df.groupby("indice_tiempo")["cantidad_m3"].sum())


def provincia(ruta: Path = REFERENCIA_PROVINCIA) -> pd.Series:
    if not ruta.exists():
        return pd.Series(dtype=float)
    df = pd.read_csv(ruta, encoding="utf-8-sig")
    return df.set_index("periodo")["no_convencional_bbl_d"].astype(float)


def evaluar(periodo: str, base: Optional[float], controles: dict[str, Optional[float]]) -> dict:
    fila = {"periodo": periodo, "principal_bbl_d": None if base is None else round(base)}
    coinciden, difieren = [], []
    for nombre, valor in controles.items():
        fila[f"{nombre}_bbl_d"] = None
        fila[f"{nombre}_dif_pct"] = None
        if valor is None or pd.isna(valor) or valor <= 0:
            continue
        dif = ((base or 0) - valor) / valor
        fila[f"{nombre}_bbl_d"] = round(valor)
        fila[f"{nombre}_dif_pct"] = round(dif * 100, 2)
        (coinciden if abs(dif) <= TOLERANCIA else difieren).append(nombre)

    if not coinciden and not difieren:
        fila["estado"] = "SIN CONTROL"
    elif not difieren:
        fila["estado"] = "VALIDADO"
    elif coinciden:
        fila["estado"] = "REVISAR"
    else:
        fila["estado"] = "RETENIDO"
    fila["fuentes_descartadas"] = " ".join(difieren) if coinciden else ""
    return fila


def comparar(meses: list[str], base: pd.Series, controles: dict[str, pd.Series]) -> list[dict]:
    return [evaluar(m, base.get(m), {n: s.get(m) for n, s in controles.items()}) for m in meses]


def main() -> int:
    meta = json.loads((vm.CARPETA_OUTPUT / "_metadata.json").read_text(encoding="utf-8"))
    ultimo = pd.Period(meta["periodo_hasta"], freq="M")
    meses = [str(ultimo - i) for i in range(MESES_CONTROLADOS - 1, -1, -1)]

    rutas = [vm.CARPETA_CACHE / f"{k}.csv" for k in vm.FUENTES]
    base = principal([r for r in rutas if r.exists()])

    try:
        ruta = vm.descargar(URL_SECRETARIA, "control_secretaria.csv")
        agregado = secretaria(ruta) if ruta else pd.Series(dtype=float)
    except (KeyError, ValueError, OSError) as exc:
        vm.log.warning("No se pudo leer la tabla de control de la Secretaría: %s", exc)
        agregado = pd.Series(dtype=float)

    filas = comparar(meses, base, {"secretaria": agregado, "provincia": provincia()})

    tabla = pd.DataFrame(filas)
    vm.guardar(tabla, "14_control_fuentes.csv")
    resumen = {"tolerancia_pct": TOLERANCIA * 100, "ultimo_mes": filas[-1]}
    (vm.CARPETA_OUTPUT / "14_control_fuentes.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(tabla.to_string(index=False))

    estado = filas[-1]["estado"]
    if estado == "RETENIDO":
        vm.log.error("El mes %s no coincide con ningún control: no se publica.", meses[-1])
        return 2
    if estado != "VALIDADO":
        print(f"::warning::Control de fuentes {meses[-1]}: {estado}")

    vm.CARPETA_DOCS.mkdir(parents=True, exist_ok=True)
    for nombre in ("14_control_fuentes.csv", "14_control_fuentes.json"):
        shutil.copy2(vm.CARPETA_OUTPUT / nombre, vm.CARPETA_DOCS / nombre)
    return 0


if __name__ == "__main__":
    sys.exit(main())
