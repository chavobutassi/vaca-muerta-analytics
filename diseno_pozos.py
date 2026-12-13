"""
Productividad por diseño de pozo.

Cruza la producción mensual (salida del pipeline) con los datos de fractura
(Adjunto IV, Secretaría de Energía) y compara pozos de petróleo por cada
1.000 m de rama horizontal, con la misma ventana para todos: los primeros
12 meses desde el primer mes con petróleo.

Salidas:
    13_diseno_pozos.csv        un renglón por pozo comparable
    13_diseno_operadoras.csv   medianas por operadora y año de inicio
    13_diseno_zonas.csv        cambio de productividad dentro de cada yacimiento
    13_diseno_meta.json        cobertura y criterios de la corrida

Uso: correr vaca_muerta_pipeline.py y después python diseno_pozos.py
"""
import json
import shutil
import sys

import pandas as pd

import vaca_muerta_pipeline as vm

FUENTE_FRACTURA = (
    "http://datos.energia.gob.ar/dataset/77b0fc80-5850-4b00-bf5b-2fc2bf32c950/resource/"
    "499aab37-216e-45b6-9a10-37f765f6bda1/download/"
    "datos_de_fractura_de_pozos_de_hidrocarburos_adjunto_iv_actualizacion_diaria_208.csv"
)

M3_A_BBL = vm.FACTOR_BOE_PETROLEO
MESES = 12
RAMA_MIN_M, RAMA_MAX_M = 500, 6000   # fuera de este rango se trata como error de carga
ETAPAS_MIN = 5
POZOS_MIN_GRUPO = 5                  # con menos pozos la mediana no dice nada
# Valores físicamente implausibles: se descartan como errores de carga. No se
# filtra la productividad baja, porque un mal pozo es un resultado real.
ARENA_TN_M = (0.5, 8)                # toneladas de arena por metro de rama
ESPACIADO_ETAPAS_M = (30, 250)       # metros de rama por etapa
BBL_1000M_MAX = 300_000
PERIODO_BASE, PERIODO_RECIENTE = (2019, 2021), (2024, 2025)
POZOS_MIN_ZONA = 8                   # en cada período


def preparar_fractura(frac: pd.DataFrame) -> pd.DataFrame:
    """Un renglón por pozo con un diseño creíble."""
    f = frac.copy()
    f.columns = [c.strip().lower() for c in f.columns]
    num = ["longitud_rama_horizontal_m", "cantidad_fracturas",
           "arena_bombeada_nacional_tn", "arena_bombeada_importada_tn"]
    for c in num:
        f[c] = pd.to_numeric(f[c], errors="coerce").fillna(0)
    f["pozo_id"] = pd.to_numeric(f["idpozo"], errors="coerce")
    f["arena_tn"] = f["arena_bombeada_nacional_tn"] + f["arena_bombeada_importada_tn"]
    f = f[f["pozo_id"].notna()
          & f["longitud_rama_horizontal_m"].between(RAMA_MIN_M, RAMA_MAX_M)
          & (f["cantidad_fracturas"] >= ETAPAS_MIN)
          & (f["arena_tn"] > 0)]
    f = f[(f["arena_tn"] / f["longitud_rama_horizontal_m"]).between(*ARENA_TN_M)
          & (f["longitud_rama_horizontal_m"] / f["cantidad_fracturas"]).between(*ESPACIADO_ETAPAS_M)]
    # Si un pozo tiene varias declaraciones se toma la de más etapas: sumarlas
    # podría contar dos veces una misma fractura.
    f = (f.sort_values(["pozo_id", "cantidad_fracturas", "arena_tn"])
           .drop_duplicates("pozo_id", keep="last"))
    f["pozo_id"] = f["pozo_id"].astype("int64")
    return f.rename(columns={"longitud_rama_horizontal_m": "rama_m",
                             "cantidad_fracturas": "etapas"})[
        ["pozo_id", "rama_m", "etapas", "arena_tn"]]


def primeros_meses(prod: pd.DataFrame, meses: int = MESES) -> pd.DataFrame:
    """Acumulado de cada pozo en sus primeros `meses` meses calendario."""
    p = prod.copy()
    p["pozo_id"] = pd.to_numeric(p["pozo_id"], errors="coerce")
    p = p[p["pozo_id"].notna()]
    p["pozo_id"] = p["pozo_id"].astype("int64")
    fecha = pd.to_datetime(p["fecha"])
    p["n"] = fecha.dt.year * 12 + fecha.dt.month - 1
    primer_dato, ultimo_dato = p["n"].min(), p["n"].max()

    inicio = p[p["petroleo_m3"] > 0].groupby("pozo_id")["n"].min().rename("inicio")
    # Solo pozos con la ventana completa y cuyo comienzo se ve en los datos.
    inicio = inicio[(inicio > primer_dato) & (inicio + meses - 1 <= ultimo_dato)]
    p = p.join(inicio, on="pozo_id", how="inner")
    p = p[(p["n"] >= p["inicio"]) & (p["n"] < p["inicio"] + meses)]

    ultimos = (p.sort_values("n").drop_duplicates("pozo_id", keep="last")
                .set_index("pozo_id"))
    acum = p.groupby("pozo_id").agg(petroleo_m3=("petroleo_m3", "sum"),
                                    gas_mm3=("gas_mm3", "sum"),
                                    inicio=("inicio", "first"))
    acum["empresa_grupo"] = ultimos["empresa_grupo"]
    acum["yacimiento"] = ultimos["yacimiento"]
    acum["anio_inicio"] = (acum.pop("inicio") // 12).astype(int)
    return acum.reset_index()


def comparar_zonas(pozos: pd.DataFrame) -> pd.DataFrame:
    """Mediana por yacimiento en dos períodos, para separar el efecto de la zona."""
    partes = []
    for nombre, (desde, hasta) in (("base", PERIODO_BASE), ("reciente", PERIODO_RECIENTE)):
        sel = pozos[pozos["anio_inicio"].between(desde, hasta)]
        partes.append(sel.groupby("yacimiento")["bbl_por_1000m"]
                         .agg(["median", "size"])
                         .rename(columns={"median": f"bbl_1000m_{nombre}", "size": f"pozos_{nombre}"}))
    z = partes[0].join(partes[1], how="inner")
    z = z[(z["pozos_base"] >= POZOS_MIN_ZONA) & (z["pozos_reciente"] >= POZOS_MIN_ZONA)]
    z["variacion_pct"] = ((z["bbl_1000m_reciente"] / z["bbl_1000m_base"] - 1) * 100).round(1)
    return z.sort_values("pozos_reciente", ascending=False).reset_index()


def construir(prod: pd.DataFrame, frac: pd.DataFrame):
    """Devuelve (pozos, operadoras, cobertura)."""
    acum = primeros_meses(prod)
    # gas_mm3 está en miles de m3. Los pozos gasíferos no se comparan en petróleo.
    petroleros = acum[acum["gas_mm3"] * 1000 <= vm.GOR_GASIFERO * acum["petroleo_m3"]]
    pozos = petroleros.merge(preparar_fractura(frac), on="pozo_id", how="inner")

    pozos["petroleo_bbl_12m"] = (pozos["petroleo_m3"] * M3_A_BBL).round(0)
    pozos["bbl_por_1000m"] = (pozos["petroleo_bbl_12m"] / pozos["rama_m"] * 1000).round(0)
    pozos["arena_tn_por_m"] = (pozos["arena_tn"] / pozos["rama_m"]).round(2)
    pozos = pozos[pozos["bbl_por_1000m"] <= BBL_1000M_MAX]

    grupos = (pozos.groupby(["anio_inicio", "empresa_grupo"])
                   .agg(pozos=("pozo_id", "size"),
                        rama_m=("rama_m", "median"),
                        etapas=("etapas", "median"),
                        arena_tn_por_m=("arena_tn_por_m", "median"),
                        petroleo_bbl_12m=("petroleo_bbl_12m", "median"),
                        bbl_por_1000m=("bbl_por_1000m", "median"))
                   .reset_index())
    grupos = (grupos[grupos["pozos"] >= POZOS_MIN_GRUPO]
              .round({"rama_m": 0, "etapas": 0, "arena_tn_por_m": 2,
                      "petroleo_bbl_12m": 0, "bbl_por_1000m": 0})
              .sort_values(["anio_inicio", "bbl_por_1000m"], ascending=[True, False]))

    cobertura = {
        "pozos_petroleo_con_12_meses": int(len(petroleros)),
        "pozos_comparables": int(len(pozos)),
        "cobertura_pct": round(100 * len(pozos) / len(petroleros), 1) if len(petroleros) else 0.0,
        "ventana_meses": MESES,
        "rama_valida_m": [RAMA_MIN_M, RAMA_MAX_M],
        "etapas_minimas": ETAPAS_MIN,
        "pozos_minimos_por_grupo": POZOS_MIN_GRUPO,
    }
    columnas = ["pozo_id", "empresa_grupo", "yacimiento", "anio_inicio", "rama_m", "etapas", "arena_tn",
                "arena_tn_por_m", "petroleo_bbl_12m", "bbl_por_1000m"]
    return pozos[columnas].sort_values("pozo_id"), grupos, cobertura


def main() -> None:
    crudo = vm.CARPETA_OUTPUT / "07_vm_raw_filtrado.csv"
    if not crudo.exists():
        sys.exit("Falta output/07_vm_raw_filtrado.csv. Correr primero vaca_muerta_pipeline.py")
    ruta = vm.descargar(FUENTE_FRACTURA, "fractura_adjiv.csv")
    if ruta is None:
        sys.exit("No se pudo descargar los datos de fractura; se conserva lo publicado.")

    prod = pd.read_csv(crudo, encoding="utf-8-sig", low_memory=False)
    pozos, grupos, cobertura = construir(prod, vm.leer_csv(ruta))
    if pozos.empty:
        sys.exit("El cruce no dejó pozos comparables; revisar las columnas de las fuentes.")

    vm.guardar(pozos, "13_diseno_pozos.csv")
    vm.guardar(grupos, "13_diseno_operadoras.csv")
    vm.guardar(comparar_zonas(pozos), "13_diseno_zonas.csv")
    meta = vm.CARPETA_OUTPUT / "13_diseno_meta.json"
    meta.write_text(json.dumps(cobertura, ensure_ascii=False, indent=2), encoding="utf-8")
    vm.CARPETA_DOCS.mkdir(parents=True, exist_ok=True)
    for nombre in ("13_diseno_pozos.csv", "13_diseno_operadoras.csv",
                   "13_diseno_zonas.csv", "13_diseno_meta.json"):
        shutil.copy2(vm.CARPETA_OUTPUT / nombre, vm.CARPETA_DOCS / nombre)
    vm.log.info("Cobertura: %s de %s pozos (%s%%)", cobertura["pozos_comparables"],
                cobertura["pozos_petroleo_con_12_meses"], cobertura["cobertura_pct"])


if __name__ == "__main__":
    main()
