"""
Asistente de voz en español.

Flujo de cada turno:
  1. Escucha el micrófono hasta que termines de hablar (detección de silencio).
  2. ElevenLabs (Speech-to-Text, modelo Scribe) convierte el audio en texto.
  3. Claude (Anthropic) genera la respuesta, manteniendo el historial de la charla.
  4. ElevenLabs (Text-to-Speech) convierte la respuesta en audio y se reproduce.

Uso:
  python asistente.py            # modo voz (micrófono y altavoces)
  python asistente.py --texto    # modo texto: escribes, pero la respuesta se oye
"""

import io
import os
import sys
import time
import wave

import numpy as np
import sounddevice as sd
from anthropic import Anthropic
from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs

load_dotenv()

# ---------------------------------------------------------------------------
# Configuración (puedes sobrescribirla en el archivo .env)
# ---------------------------------------------------------------------------
ELEVEN_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")  # voz por defecto de ElevenLabs
TTS_MODEL = os.getenv("ELEVENLABS_TTS_MODEL", "eleven_multilingual_v2")
STT_MODEL = os.getenv("ELEVENLABS_STT_MODEL", "scribe_v1")
LLM_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")

SAMPLE_RATE = 16000        # Hz para grabar; suficiente para voz y reconocimiento
TTS_SAMPLE_RATE = 22050    # Hz del formato pcm_22050 que devuelve ElevenLabs
BLOCK_SIZE = 1024          # muestras por bloque de lectura del micrófono
VOLUME_THRESHOLD = float(os.getenv("UMBRAL_VOZ", "0.015"))  # volumen RMS que se considera voz
SILENCE_END = 1.2          # segundos de silencio tras la voz para terminar el turno
MAX_TURN_SECONDS = 20.0    # duración máxima de una frase
WAIT_FOR_SPEECH = 8.0      # segundos que esperamos a que empiece a hablar
MAX_HISTORY = 20           # mensajes de historial que se envían a Claude

SYSTEM_PROMPT = (
    "Eres un asistente de voz amable y útil que habla español. "
    "Tus respuestas se leerán en voz alta, así que sé breve y natural: "
    "normalmente de una a tres frases, sin listas, sin markdown, sin emojis "
    "y sin símbolos que no se puedan pronunciar."
)

PALABRAS_SALIDA = ("adiós", "adios", "hasta luego", "salir", "apagar asistente")


# ---------------------------------------------------------------------------
# Audio: grabación con detección de voz y reproducción
# ---------------------------------------------------------------------------
def grabar_turno() -> bytes | None:
    """Graba hasta que el usuario deja de hablar. Devuelve un WAV en bytes, o None si nadie habló."""
    bloques = []
    hablando = False
    silencio = 0.0
    inicio = time.time()
    duracion_bloque = BLOCK_SIZE / SAMPLE_RATE

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=BLOCK_SIZE) as mic:
        while True:
            datos, _ = mic.read(BLOCK_SIZE)
            bloques.append(datos.copy())
            volumen = float(np.sqrt(np.mean(datos ** 2)))

            if volumen > VOLUME_THRESHOLD:
                hablando = True
                silencio = 0.0
            elif hablando:
                silencio += duracion_bloque

            transcurrido = time.time() - inicio
            if hablando and silencio >= SILENCE_END:
                break
            if not hablando and transcurrido > WAIT_FOR_SPEECH:
                return None
            if transcurrido > MAX_TURN_SECONDS:
                break

    audio = np.concatenate(bloques)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())
    return buffer.getvalue()


def reproducir(audio_pcm: bytes) -> None:
    """Reproduce PCM 16 bits mono y espera a que termine."""
    muestras = np.frombuffer(audio_pcm, dtype=np.int16)
    sd.play(muestras, TTS_SAMPLE_RATE)
    sd.wait()


# ---------------------------------------------------------------------------
# ElevenLabs: reconocimiento de voz (STT) y síntesis (TTS)
# ---------------------------------------------------------------------------
def transcribir(eleven: ElevenLabs, wav_bytes: bytes) -> str:
    archivo = io.BytesIO(wav_bytes)
    archivo.name = "turno.wav"
    resultado = eleven.speech_to_text.convert(
        file=archivo,
        model_id=STT_MODEL,
        language_code="spa",  # fuerza español; quita esta línea para detección automática
    )
    return (resultado.text or "").strip()


def hablar(eleven: ElevenLabs, texto: str) -> None:
    flujo = eleven.text_to_speech.convert(
        voice_id=VOICE_ID,
        text=texto,
        model_id=TTS_MODEL,
        output_format="pcm_22050",
    )
    pcm = flujo if isinstance(flujo, (bytes, bytearray)) else b"".join(flujo)
    reproducir(bytes(pcm))


# ---------------------------------------------------------------------------
# Claude: generación de respuestas con historial
# ---------------------------------------------------------------------------
def responder(claude: Anthropic, historial: list[dict], texto_usuario: str) -> str:
    historial.append({"role": "user", "content": texto_usuario})
    if len(historial) > MAX_HISTORY:
        del historial[:2]  # se quitan de a pares para mantener user/assistant alternados

    mensaje = claude.messages.create(
        model=LLM_MODEL,
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=historial,
    )
    respuesta = "".join(bloque.text for bloque in mensaje.content if bloque.type == "text").strip()
    historial.append({"role": "assistant", "content": respuesta})
    return respuesta


# ---------------------------------------------------------------------------
# Bucle principal
# ---------------------------------------------------------------------------
def comprobar_claves() -> None:
    faltan = [nombre for nombre, valor in (
        ("ELEVENLABS_API_KEY", ELEVEN_API_KEY),
        ("ANTHROPIC_API_KEY", ANTHROPIC_API_KEY),
    ) if not valor]
    if faltan:
        sys.exit(f"Faltan variables en el archivo .env: {', '.join(faltan)}")


def main() -> None:
    comprobar_claves()
    modo_texto = "--texto" in sys.argv

    eleven = ElevenLabs(api_key=ELEVEN_API_KEY)
    claude = Anthropic(api_key=ANTHROPIC_API_KEY)
    historial: list[dict] = []

    print("Asistente de voz listo. Di 'adiós' para salir. Ctrl+C también funciona.")
    hablar(eleven, "Hola, ¿en qué te puedo ayudar?")

    try:
        while True:
            try:
                if modo_texto:
                    entrada = input("Tú: ").strip()
                    if not entrada:
                        continue
                    texto = entrada
                else:
                    print("Escuchando...")
                    wav = grabar_turno()
                    if wav is None:
                        continue
                    print("Transcribiendo...")
                    texto = transcribir(eleven, wav)
                    if not texto:
                        continue
                    print(f"Tú: {texto}")

                if any(p in texto.lower() for p in PALABRAS_SALIDA):
                    hablar(eleven, "Hasta luego.")
                    break

                respuesta = responder(claude, historial, texto)
                print(f"Asistente: {respuesta}")
                hablar(eleven, respuesta)

            except (KeyboardInterrupt, EOFError):
                raise
            except Exception as error:  # un fallo de red o de API no debe tumbar la sesión
                print(f"[error] {error}")
                time.sleep(1)
    except (KeyboardInterrupt, EOFError):
        print("\nSesión terminada.")


if __name__ == "__main__":
    main()
