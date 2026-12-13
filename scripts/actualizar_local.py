#!/usr/bin/env python3
"""Actualiza los datos de Vaca Muerta desde una PC local y sube docs/data/.

Motivo: datos.energia.gob.ar no responde desde los runners de GitHub
(ConnectTimeout), pero sí desde una IP argentina.

Uso:
    python scripts/actualizar_local.py           # corre solo si no hubo actualización en 4 días
    python scripts/actualizar_local.py --force   # corre siempre

Pensado para programarse todos los días: si ya hubo una actualización reciente
termina enseguida con código 0; si la fuente falla, sale con código 1 y vuelve
a intentar en la próxima corrida. Como el commit usa el mismo mensaje que el
workflow ("datos: actualización automática ..."), las ventanas de GitHub
detectan el commit reciente y se saltean (quedan en verde).

Requisitos: git con credenciales para hacer push, y `pip install -r requirements.txt`.
"""
import argparse
import datetime as dt
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARCA = "datos: actualización automática"
DIAS_FRESCO = 4
LOG = REPO / "output" / "actualizar_local.log"


def log(msg: str) -> None:
    linea = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(linea, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(linea + "\n")


def run(cmd, check=True, capture=False):
    return subprocess.run(
        cmd, cwd=REPO, check=check, text=True, encoding="utf-8",
        capture_output=capture,
    )


def hay_datos_frescos() -> bool:
    out = run(
        ["git", "log", f"--since={DIAS_FRESCO} days ago",
         f"--grep={MARCA}", "--oneline"],
        capture=True,
    ).stdout
    return bool(out.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true",
                    help="correr aunque ya haya una actualización reciente")
    args = ap.parse_args()

    try:
        run(["git", "pull", "--rebase"])
        if not args.force and hay_datos_frescos():
            log(f"Ya hay una actualización de los últimos {DIAS_FRESCO} días; no hago nada.")
            return 0

        # El pipeline reutiliza lo que haya en cache_csv/: sin borrarlo, una PC
        # que ya corrió una vez no volvería a bajar datos nuevos.
        shutil.rmtree(REPO / "cache_csv", ignore_errors=True)

        log("Corriendo pipeline…")
        if run([sys.executable, "vaca_muerta_pipeline.py"], check=False).returncode != 0:
            log("ERROR: el pipeline falló (¿la fuente no respondió?). Se reintenta en la próxima corrida.")
            return 1

        if run([sys.executable, "validacion_activos.py"], check=False).returncode != 0:
            log("AVISO: falló la validación del registro de activos (validacion_activos.py).")

        if run([sys.executable, "diseno_pozos.py"], check=False).returncode != 0:
            log("AVISO: falló la productividad por diseño (diseno_pozos.py).")

        if run([sys.executable, "control_fuentes.py"], check=False).returncode != 0:
            log("ERROR: el control de fuentes no dio curso; no se publica.")
            run(["git", "checkout", "--", "docs/data"])
            run(["git", "clean", "-fdq", "docs/data"])
            return 1

        run(["git", "add", "docs/data/"])
        if run(["git", "diff", "--staged", "--quiet"], check=False).returncode == 0:
            log("No hay cambios en docs/data/; nada que subir.")
            return 0

        run(["git", "commit", "-m", f"{MARCA} {dt.date.today():%Y-%m-%d} (local)"])
        run(["git", "pull", "--rebase"])
        run(["git", "push"])
        log("Datos actualizados y subidos.")
        return 0
    except subprocess.CalledProcessError as e:
        log(f"ERROR en: {' '.join(map(str, e.cmd))} (código {e.returncode})")
        return 1


if __name__ == "__main__":
    sys.exit(main())
