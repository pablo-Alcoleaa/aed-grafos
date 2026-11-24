#!/usr/bin/env python3
"""Descarga los datos del dataset wiki-topcats de SNAP.

https://snap.stanford.edu/data/wiki-topcats.html
"""

import fcntl
import gzip
import os
import time
import urllib.request
from pathlib import Path

URL_BASE = "https://snap.stanford.edu/data/"
FICHEROS = [
    "wiki-topcats.txt.gz",               # aristas del grafo de hiperenlaces
    "wiki-topcats-categories.txt.gz",    # categorias de cada articulo
    "wiki-topcats-page-names.txt.gz",    # nombres de los articulos
]
DESTINO = Path(__file__).resolve().parent / "datos"
BLOQUE = 256 * 1024


def copiar_con_progreso(entrada, salida, ya_copiado=0, total=0):
    """Copia entrada -> salida mostrando el avance cada medio segundo."""
    ultimo = time.monotonic()
    while datos := entrada.read(BLOQUE):
        salida.write(datos)
        ya_copiado += len(datos)
        if time.monotonic() - ultimo >= 0.5:
            ultimo = time.monotonic()
            if total:
                avance = f"{ya_copiado / 1e6:6.1f} / {total / 1e6:.1f} MB"
            else:
                avance = f"{ya_copiado / 1e6:6.1f} MB"
            print(f"\r  {avance}", end="", flush=True)
    print()


def descargar(nombre):
    """Descarga un fichero si no esta ya en DESTINO y devuelve su ruta."""
    ruta = DESTINO / nombre
    if ruta.exists():
        print(f"Ya existe {ruta.name}, se omite la descarga")
        return ruta

    # Se escribe en un .part y solo se renombra al terminar: asi una descarga
    # cortada nunca se confunde con un fichero completo.
    parcial = ruta.with_name(ruta.name + ".part")
    ya_descargado = parcial.stat().st_size if parcial.exists() else 0

    peticion = urllib.request.Request(URL_BASE + nombre)
    if ya_descargado:
        peticion.add_header("Range", f"bytes={ya_descargado}-")
        print(f"Reanudando {nombre} desde {ya_descargado / 1e6:.1f} MB ...")
    else:
        print(f"Descargando {URL_BASE + nombre} ...")

    with urllib.request.urlopen(peticion) as respuesta:
        if ya_descargado and respuesta.status != 206:
            # El servidor ignoro el Range: hay que empezar de cero.
            ya_descargado = 0
        total = int(respuesta.headers.get("Content-Length") or 0) + ya_descargado
        modo = "ab" if ya_descargado else "wb"
        with open(parcial, modo) as salida:
            copiar_con_progreso(respuesta, salida, ya_descargado, total)

    # Si la conexion se corta, read() devuelve b"" y el bucle termina sin error:
    # hay que comprobar el tamano para no dar por buena una descarga truncada.
    obtenido = parcial.stat().st_size
    if total and obtenido != total:
        raise RuntimeError(
            f"Descarga incompleta de {nombre}: {obtenido} de {total} bytes. "
            f"Vuelve a ejecutar el script para reanudarla."
        )

    os.replace(parcial, ruta)
    return ruta


def descomprimir(ruta):
    """Descomprime un .gz junto a el y devuelve la ruta del .txt."""
    destino = ruta.with_suffix("")
    if destino.exists():
        print(f"Ya existe {destino.name}, se omite la descompresion")
        return destino

    # Igual que en la descarga: el .txt solo aparece con su nombre definitivo
    # si gzip llega al final (si esta truncado lanza EOFError o error de CRC).
    parcial = destino.with_name(destino.name + ".part")
    print(f"Descomprimiendo {ruta.name} ...")
    with gzip.open(ruta, "rb") as entrada:
        with open(parcial, "wb") as salida:
            copiar_con_progreso(entrada, salida)

    os.replace(parcial, destino)
    return destino


def main():
    DESTINO.mkdir(parents=True, exist_ok=True)
    # Cerrojo: dos ejecuciones a la vez se pisarian el .part y se robarian el
    # renombrado final (una de ellas falla con FileNotFoundError).
    with open(DESTINO / ".lock", "w") as cerrojo:
        try:
            fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Ya hay otra ejecucion descargando datos; espera a que acabe")

        for nombre in FICHEROS:
            ruta = descargar(nombre)
            descomprimir(ruta)
    print(f"Datos listos en {DESTINO}")


if __name__ == "__main__":
    main()
