# Voz de Alicia: referencia y postproducción

Cómo se generan las grabaciones de `presentadora/audio/`. La herramienta vive fuera del proyecto,
en `D:\JoseCarlos\Programacion\Python\Claude\TTS` (`tts.bat`, `tts.py`, `dsp.py`, `voices.json`,
`refs\catalog.json`). Este documento recoge la receta para poder rehacer los audios igual.

## Voz de referencia

- `familygame_narradora.wav` (13 s, id `familygame_narradora` en el catálogo de TTS). Es una
  locutora real de un banco de voces, sacada de un anuncio con música y limpiada con Demucs (puede
  arrastrar restos). **Solo uso en casa: no se publica.** Por eso `.gitignore` excluye
  `presentadora/voz/*.wav` y el archivo solo existe en local.
- La referencia no se sube de volumen: solo se atenúa a −9 dBFS si su pico pasa de ahí.

## Síntesis (IndexTTS-2.5)

- Tono elegido: «alegre al 60 %». Sin QwenEmotion (`use_qwen_emo = false`) y con un vector de
  emoción fijo `0.3,0,0,0,0,0,0.09,0` y `emo_alpha = 1.0`. Las etiquetas de emoción del guion
  (`<tease>`…) no tienen efecto con esta voz.
- `temperature` 0,5, `top_p` 0,85, `top_k` 30, `duration_factor` 1,1, sin cambio de tono.
- `seed` 42, que sube de uno en uno por segmento. `interval_silence` 350 ms, bf16, el modelo se
  queda cargado durante todo el lote y `low_vram` forzado a `False` (con 8 GB IndexTTS lo activaría
  y cada clip tardaría minutos).

## Guion

Cada frase fija de `frases.toml` es una línea del guion, **tal cual y sin marcas de ritmo**: la
puntuación ya marca las pausas y cada frase sale de una sola tirada. Se probó con marcas (`|`, `||`,
`<slow>`): cada frase se partía en 4–6 tramos con 350 ms entre ellos y salían clips de 9–11 s con
3–4 s de silencio, demasiado lentos para un concurso. Sin marcas quedan en unos 5–6 s.
Las cifras se escriben con letras (no hay normalizador de números en español).

## Postproducción (en este orden)

1. **Limpieza:** filtro de paso alto a 70 Hz y puerta espectral suave (`prop` 0,5, `floor` 0,1).
2. **EQ de presencia:** medios −2,5 dB entre 500 y 2.500 Hz y graves +2 dB en 180 Hz, sin realce de
   agudos.
3. **Estante de agudos:** −2,5 dB por encima de 6.500 Hz.
4. **Remuestreo** a 44,1 kHz.
5. **Normalización de pico** lineal a −6 dBFS.
6. **MP3** a 256 kbps con `libmp3lame`.
7. **Recorte de extremos** (al colocar cada audio en su ruta): se quita el silencio del principio y
   del final, dejando 0,12 s, con `silenceremove` de ffmpeg (umbral −45 dB) y se vuelve a exportar a
   MP3 256k 44,1 kHz. IndexTTS deja unos 0,5 s a cada lado y la tele ya encadena las frases.

Nunca se usan reverb, compresor ni limitador, cambio de formantes, chorus ni saturación: colorean la
voz y meten ruido. En el juego el MP3 se reproduce en seco, sin EQ ni cambio de tono.

## Regenerar

```powershell
.venv\Scripts\python tools\voz.py --csv voz.csv
```

Del CSV (`id;texto;ruta`) se saca el guion: una línea por frase, en el mismo orden, con las marcas.
Luego, con la GPU libre (unos 6,5 GB):

```powershell
& "D:\JoseCarlos\Programacion\Python\Claude\TTS\tts.bat" --voice familygame_narradora -f guion.txt --lines -o salida
```

Sale `salida\es_001.mp3`, `es_002.mp3`… en el orden del guion (unos 9 s por frase; 232 frases,
unos 35 min). Cada uno se recorta (paso 7) y se guarda en la `ruta` de su fila; luego se pulsa
«Recargar» en el lobby. Las frases con huecos (`{nombre}`…) no se graban: siguen
con la voz del navegador.
