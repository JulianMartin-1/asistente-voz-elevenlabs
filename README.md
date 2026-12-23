# Asistente de voz en español (Python + ElevenLabs)

Conversación por voz: escucha tu micrófono, convierte tu voz en texto, genera una respuesta y la lee en voz alta.

| Paso | Quién lo hace |
|---|---|
| Reconocimiento de voz (speech-to-text, `scribe_v1`, `language_code="spa"`) | ElevenLabs |
| Generación de la respuesta | Claude (Anthropic), con historial de la charla |
| Creación de audio (text-to-speech, `eleven_multilingual_v2`) | ElevenLabs |

ElevenLabs no ofrece un modelo de chat general, así que la respuesta la genera Claude.

## Puesta en marcha

1. Instala Python 3.10 o superior.
2. Instala las dependencias:
   ```
   pip install -r requirements.txt
   ```
3. Copia `.env.example` a `.env` y pega tus claves:
   - `ELEVENLABS_API_KEY`: en elevenlabs.io, Profile > API Keys.
   - `ANTHROPIC_API_KEY`: en console.anthropic.com.
4. Ejecuta el asistente:
   ```
   python asistente.py
   ```

Usa auriculares para que el asistente no se escuche a sí mismo por el micrófono.

## Modos

- **Voz (por defecto):** `python asistente.py`. Habla, haz una pausa de un segundo y el asistente responde. Di "adiós" para salir.
- **Texto:** `python asistente.py --texto`. Escribes tú y la respuesta se oye igualmente. Útil para probar sin micrófono.

## Ajustes

- Si el asistente no te oye, baja `UMBRAL_VOZ` en `.env` (por ejemplo a `0.008`).
- Si detecta ruido como si fueras tú, súbelo (por ejemplo a `0.03`).
- Para cambiar la voz, pon otro `ELEVENLABS_VOICE_ID` de tu biblioteca de voces de ElevenLabs.
- Para detección automática de idioma, borra la línea `language_code="spa"` en `transcribir()`.

## Archivos

- `asistente.py`: programa principal (grabación, STT, LLM, TTS y bucle de conversación).
- `requirements.txt`: dependencias.
- `.env.example`: plantilla de configuración.
