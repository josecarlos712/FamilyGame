# FamilyGame — handoff

Trivial familiar en red local para hasta seis jugadores. Arrancar con `iniciar.bat` (tele en `/tv`,
móviles en `/`, puerto 8765). Editor local con `editor.bat` (127.0.0.1:8766). Pruebas con
`.venv\Scripts\python -m pytest`. Bots: `tools/bots.py` (se conectan a `/ws/phone` y responden).

- Motor y puntuación en `src/familygame/game/engine.py`, pantallas en `web/`. Ver `docs/arquitectura.md`.
- Cada tipo vive en `question_types/<tipo>/` (Python, tele, móvil, formato de editor). Ver
  `docs/tipos-de-pregunta.md`. Reiniciar tras añadir un tipo; «Recargar» en el lobby relee categorías
  y frases de la presentadora.
- Categorías en `preguntas/`. Para añadir contenido, `docs/editor.md` y `EditorService.review()`.

## Revisión de preguntas

F3 en `review.py`, `editor/reviews.py` y `data/revision.sqlite3`. Rechazar antes de puntuar repite
turno, tras puntuar conserva el marcador. Para volver a incorporar correcciones, Recargar en el lobby.
El editor hace copia de las categorías y guarda las correcciones de variantes fuera de los TOML.

## Accesibilidad

F1 en `Settings.access`, pruebas en `tests/test_access.py`. La tele avisa al servidor al empezar y
terminar de leer. El anfitrión puede saltar o repetir la lectura y cerrar las respuestas sin límite.

## Director y recuerdos

- `game/director.py` elige formato dentro de la categoría, con interruptor del anfitrión en «Ritmo, categorías y mecánicas». Guarda tres formatos recientes, frecuencias, dificultad y ritmo. No dirige especialistas ni desempates. `host/director.py` sigue dedicado al comentario de Alicia.
- `host/memory.py` recuerda acontecimientos públicos de la partida. Hay 25 frases dinámicas en `recuerdo.*`, con un mínimo de dos preguntas intermedias. Se guarda todo en el snapshot. Pruebas en `test_director.py` y `test_recuerdos.py`. La gran final queda aplazada.

## Ceremonia y estadísticas

F7 en `game/ceremony.py`, `web/js/ceremony.js` y `web/css/ceremony.css`. El anfitrión abre
«Premios y resumen» desde el podio y pasa páginas. `ceremonyPage = -1` devuelve al podio.
La gráfica usa los puntos acumulados tras cada pregunta. Los puestos se conservan para los premios.
Ver `docs/ceremonia.md` y `tests/test_ceremony.py`. Se excluyen anulaciones y desempates.
Las partidas antiguas recogen datos a partir de la reanudación. F8 (gran final jugable) aplazada.

## Partida y contenidos

- F0 resuelta. Los ganadores del desempate encabezan el podio y las especialidades se filtran
  según las mecánicas habilitadas. Ya no hay tablero. El marcador `interlude` presenta puntos,
  cambios de puesto y premios de ronda. El flujo y los mensajes están en `docs/arquitectura.md`.
- Elección personal `picking` para estrella, peor y especialidad. En la ronda especialista
  `_qs(cur, pid)` identifica la pregunta de cada jugador. Solo entran tipos autónomos.
  F5 añade tres especialidades y hay 46 preguntas en cuatro temas. Ver `docs/especialistas.md`.
- F4 con 7.654 originales contando mapas. Las 12 mecánicas suman 40 originales más 1.730 variantes
  en 11 categorías normales. Solo `load_library` genera variantes. `source_keys` reserva los hechos
  de origen y `reading_key` reutiliza las lecturas. Ver `docs/adaptaciones.md` y `tests/test_adaptations.py`.
- F2 y F6 ya estaban integradas. Alicia usa `presentadora/frases.toml`, `host/presenter.py`,
  `web/js/voice.js` y `web/js/bubble.js`. Leer `docs/presentadora.md` antes de cambiar el tono.
  Evitar concordancias de género.
- `tools/voz.py --sincronizar` actualiza las lecturas de preguntas. `tools/voz.py --csv` exporta
  pendientes para IndexTTS. Se desbloquea el audio con un clic en la tele.
- **Grabaciones (dic 2026):** las 232 frases fijas de `frases.toml` tienen audio con la voz
  `familygame_narradora` (IndexTTS, post anti-static y recorte de extremos; unos 5 s de media). La
  receta completa y cómo regenerarlas está en `presentadora/voz/README.md`. La referencia `.wav`
  está ahí, pero excluida de git: es una locutora real, solo para uso en casa. Probado en
  partida: la tele reproduce los clips.
- **Sin voz del navegador (decisión del usuario):** `web/js/voice.js` solo reproduce grabaciones de
  Alicia; lo que no tiene audio no se lee (solo bocadillo/pantalla). Sin lectura grabada la tele no
  manda `readingStart` y el servidor usa el tiempo estimado.
- **Frases con huecos a trozos** (`host/splice.py`, `tools/voz_cortar.py`, `host/namevoice.py`,
  ver `presentadora/voz/README.md`): cada frase se grabó con rellenos («Marta», «Historia»…),
  Whisper `small` los localiza y se cortan trozos fijos; los valores (categorías, números 1–20,
  premios, nombres) se graban en portadoras por variante de posición. El servidor une todo en un
  WAV (`data/voz_cache/`). Todo o nada. Estado (17/12, 14:30): las 423 frases tienen
  grabación (232 enteras, 191 a trozos) y no falta ningún valor del manifiesto. Las piezas que
  fallan se regraban solas, una toma por frase, y solo se repiten las que vuelven a fallar, con otra
  `--seed` (con una sola línea `tts.bat` nombra el MP3 con fecha: renombrarlo a `es_001.mp3`).
  `voz_cortar.py` acepta cifras de Whisper («7» = «siete»). Los valores `ini_fin` («Geografía. Eso
  es.») se cortan en la pausa del punto (primer tramo ≥ 0,3 s bajo −33 dB), porque Whisper alarga
  el final de la palabra; antes se colaba el «Eso es». Trampa: `data/voz_cache/` se indexa por el id
  de la frase, no por el contenido de las piezas; si recortas piezas, vacíala.
  Valores `ini`: la portadora es «{v} toca ahora.» (antes «va primero»: sin hueco tras la palabra,
  el corte caía en una consonante interna, «Cienci|a»). `first_gap` corta en el silencio de la «t»;
  si no lo hay, vuelve al punto más silencioso. Los 41 `ini` se regrabaron así el 17/12. Una
  palabra suelta al principio del audio pierde el ataque suave («Geografía» → «Teografía»): por eso
  `ini_fin/geografia` sale de «Categoría estrella: Geografía. Así de claro.». Whisper desvaría con
  palabras sueltas: compruébalas en la toma entera, no en el recorte. Fallos típicos de IndexTTS: se come la
  palabra en portadoras cortas o dice «Por qué mon» por «Pokémon». El usuario oyó la muestra: trozos sueltos sonaban mal; recortados de frase
  entera, bien.
- **Nombres en vivo:** `[voz]` en `config.local.toml` (fuera de git). Al unirse, renombrar o empezar,
  los nombres sin voz se generan en segundo plano si la GPU usa ≤ 3000 MiB. `tools/bots.py
  --nombres Ana,Luis,Marta` para probar con nombres reales (ya grabados).
- **Lecturas de preguntas:** `tools/voz_noche.py --hasta HH:MM --pausa HH:MM-HH:MM` las graba por
  tandas, en turnos entre categorías, solo las limpias (6.322; 1.286 tienen cifras, siglas o
  símbolos y esperan a un normalizador). La noche del 17/12 corrió hasta las 9:00 (log en
  `data/voz_noche/`). Las lecturas sin grabar se quedan sin leer.
- **Los MP3 son solo locales** (decisión del usuario: no se suben). En git siguen los punteros
  vacíos. En el checkout principal están marcados con `git update-index --skip-worktree` y los dos
  nuevos de `final/ceremonia/` en `.git/info/exclude`, así que `git status` no los muestra. En un
  worktree nuevo no hay audios: copiarlos desde el checkout principal para probarlos. Si un `pull`
  toca esos punteros, git se quejará: hay que quitar la marca, guardar los audios y volver a ponerlos.
- Trampa: no marcar el guion con `|`/`||` para IndexTTS. Trocea cada frase y salen clips el doble
  de largos y llenos de silencio.

## Verificación y trampas

- 297 pruebas pasan con `.venv\Scripts\python -m pytest -q -p no:cacheprovider`.
  `pytest.ini` restringe el descubrimiento a `tests/` para evitar carpetas de datos de Edge.
  Marcar pruebas de elección personal con `@pytest.mark.picks`. El resto salta esa fase.
- Si el 8765 está ocupado por la partida real, la vista previa `familygame-prueba` arranca en el
  8791 (`tools/bots.py --puerto 8791`).
- `/espejo` muestra la tele y varios móviles. `tools/capturas.py` arranca un servidor de prueba
  en 8790. En Edge se probaron seis jugadores, la revisión, texto extragrande y la ceremonia.
  La prueba de sincronización simuló el fin de las locuciones. Pendiente escuchar la tele real.
- Tras cambiar plugins hay que reiniciar. «Recargar» relee el banco y las frases en el lobby.
  Evitar que los bots de prueba modifiquen el historial real usando una carpeta de datos temporal.
- La lógica de cada mecánica va en su plugin. Mantener `h()` para datos de jugadores y archivos.
