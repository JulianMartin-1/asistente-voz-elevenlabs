"""
Dictado por voz en español: escribe lo que dices en la ventana activa (Word, Bloc de notas, etc.).

Usa el micrófono y el reconocimiento de voz de ElevenLabs, pero no responde con voz.

Uso:
  python dictado.py

Comandos de voz:
  "punto", "coma", "punto y coma", "dos puntos"  -> signo de puntuación
  "punto y aparte", "nueva línea"                -> salto de línea
  "terminar dictado"                             -> sale del modo dictado
"""

import re
import sys
import time

from elevenlabs.client import ElevenLabs
from pynput.keyboard import Controller, Key

from asistente import ELEVEN_API_KEY, grabar_turno, transcribir

TECLADO = Controller()
CUENTA_ATRAS = 5  # segundos para que hagas clic en Word antes de empezar

# Orden importante: las expresiones más largas van antes que las cortas.
COMANDOS = [
    (r"\bpunto y aparte\b", ".\n"),
    (r"\bnueva l[ií]nea\b", "\n"),
    (r"\bpunto y coma\b", ";"),
    (r"\bdos puntos\b", ":"),
    (r"\bpunto\b", "."),
    (r"\bcoma\b", ","),
]
FIN_DICTADO = re.compile(r"terminar dictado|fin del dictado", re.IGNORECASE)


def formatear(texto: str) -> str:
    """Convierte los comandos de voz en signos y limpia los espacios sobrantes."""
    for patron, reemplazo in COMANDOS:
        texto = re.sub(patron, reemplazo, texto, flags=re.IGNORECASE)
    texto = re.sub(r"\s+([,.;:?!])", r"\1", texto)   # "hola ," -> "hola,"
    texto = re.sub(r"\s*\n\s*", "\n", texto)         # quita espacios alrededor de saltos
    return texto.strip()


def escribir(texto: str) -> None:
    """Escribe el texto en la ventana activa; los saltos de línea se envían como Enter."""
    for i, linea in enumerate(texto.split("\n")):
        if i > 0:
            TECLADO.press(Key.enter)
            TECLADO.release(Key.enter)
        if linea:
            TECLADO.type(linea)


def main() -> None:
    if not ELEVEN_API_KEY:
        sys.exit("Falta ELEVENLABS_API_KEY en el archivo .env")

    eleven = ElevenLabs(api_key=ELEVEN_API_KEY)

    print(f"Haz clic en Word. Empiezo en {CUENTA_ATRAS} segundos...")
    for segundo in range(CUENTA_ATRAS, 0, -1):
        print(segundo)
        time.sleep(1)
    print("Dictando. Di 'terminar dictado' para parar, o pulsa Ctrl+C.")

    try:
        while True:
            print("Escuchando...")
            wav = grabar_turno()
            if wav is None:
                continue

            texto = transcribir(eleven, wav)
            if not texto:
                continue
            if FIN_DICTADO.search(texto):
                break

            fragmento = formatear(texto)
            if fragmento:
                escribir(fragmento + " ")
                print(f"Escrito: {fragmento}")
    except (KeyboardInterrupt, EOFError):
        pass

    print("Dictado terminado.")


if __name__ == "__main__":
    main()
