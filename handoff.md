# FamilyGame — handoff

Trivial familiar en red local con cinco nombres fijos. Arrancar con `iniciar.bat` (tele en `/tv`,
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
  Hay 14 especialidades con 1.906 preguntas, sin variantes. Ver `docs/especialistas.md`.
  Cine, Madrid-Barça y Pokémon están en `preguntas/_olvidados/`. No crear categorías vacías.
  En obras, solo preguntas sobre el contenido. Pendientes de revisión los siete enunciados
  compartidos con categorías normales, el deslizador de Induráin, la pista de Ultrón, las dos
  preguntas del Miura y 12 test de La que se avecina sin barajar con la primera opción correcta.
- 8.925 originales contando mapas y especialidades. Las 12 mecánicas suman 120 originales más
  1.465 variantes en 11 categorías normales. Solo `load_library` genera variantes. `source_keys` reserva los hechos
  de origen y `reading_key` reutiliza las lecturas. Ver `docs/adaptaciones.md` y `tests/test_adaptations.py`.
- Ampliación de 80 preguntas importada con el editor. Los textos de `docs/paquetes/` ya están
  en el banco. Con director activo se alternan mecánicas de elección si hay alternativas y se
  evitan las dos últimas categorías en elección propia cuando caben otras tres.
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
  manda `readingStart` y el servidor usa el tiempo estimado. La muletilla («Vamos a ver…») solo
  suena si la pregunta tiene lectura grabada (sola anunciaba una pregunta que nadie leía).
- **Personalidades (17/12):** `presentadora/personalidades/<id>/` (`frases.toml`, `personalidad.toml`,
  `audio/` local con frases y `trozos/`). Lecturas (`audio/preguntas`) y valores (`audio/valores`)
  siguen comunes en `presentadora/`. El anfitrión elige en el lobby (🎭, `settings.personality`,
  solo antes de empezar); el servidor recarga la presentadora (`Server._load_presenter`). Por
  defecto `tia-navidad`. `travieso`: 258 frases rescatadas (misma clave `aN`, mismo texto, audio y
  trozos copiados) y 162 nuevas `tN` **sin grabar** (en esa personalidad se ven en el bocadillo
  pero no suenan). Regla con test: misma clave en dos personalidades = mismo texto.
  Herramientas: `tools/voz.py --personalidad travieso`, `voz_cortar.py
  --personalidad travieso`. Pendiente: grabar las 162 `tN` (fijas enteras, con huecos a trozos).
  IndexTTS no alarga vocales a demanda («ruletaaaa», `<slow>`, sílabas, «aaa» aparte: 6 tomas, ninguna
  convenció; muestras en `data/muestras_voz/ruleta/`). Descartado meter la cancioncilla.
  Bots para escuchar a Alicia: `tools/bots.py --esperar-voz --personalidad travieso` (no actúan ni
  pulsan Continuar hasta que su frase acaba, estimada a 10 caracteres/s; el autoguardado de bots
  en `data/` impide entrar a bots nuevos con los mismos nombres: apartarlo a `data/olvidados/`).
  `/static` va con `no-cache` (antes el móvil guardaba un `phone.js` viejo y no salía el selector).
- **Frases con huecos a trozos** (`host/splice.py`, `tools/voz_cortar.py`, `host/namevoice.py`,
  ver `presentadora/voz/README.md`): cada frase se grabó con rellenos («Marta», «Historia»…),
  Whisper `small` los localiza y se cortan trozos fijos; los valores (categorías, números 1–20,
  premios, nombres) se graban en portadoras por variante de posición. El servidor une todo en un
  WAV (`data/voz_cache/`). Todo o nada. Estado (17/12, 14:30): las 423 frases tienen
  grabación (232 enteras, 191 a trozos) y no falta ningún valor del manifiesto. Las piezas que
  fallan se regraban solas, una toma por frase, y solo se repiten las que vuelven a fallar, con otra
  `--seed` (con una sola línea `tts.bat` nombra el MP3 con fecha: renombrarlo a `es_001.mp3`).
  `voz_cortar.py` acepta cifras de Whisper («7» = «siete», también decenas).
  **Reglas de los valores (petición del usuario: «más aire, que no atropelle»):**
  - Cada pieza acaba con ≥ 200 ms de silencio tras la palabra (`with_tail` rellena; si el corte acaba
    con voz, es un fallo y se regraba). Al montar se pone 80 ms de silencio delante de cada valor
    (`VALUE_AIR`).
  - Las portadoras (`VALUE_CARRIERS`) dejan pausa antes del valor («Vale.», coma, «…») y pausa o una
    «t» después («toca»). Sin pausa delante, la voz arranca en el milisegundo 0 y se pierde el ataque
    («Teografía»); sin hueco detrás, el corte caía dentro de la palabra («Cienci|a»).
  - El corte busca silencios reales (10 ms bajo −45 dB): `first_gap`/`last_gap` alrededor del tiempo
    de Whisper, y en final de frase o listas exige ≥ 120 ms (una «t» interna, como en «cuatro», dura
    ~50 ms y engañaba). `lead_start`/`tail_end` usan tramos de 10 ms (un pico de ruido los engañaba).
  - El 17/12 se revisaron las 197 piezas: 140 rellenadas, ~140 regrabadas con portadoras nuevas, «Ana»
    (`ini_coma`) y «Luis y» (`lista_y`) cortadas a mano por sus silencios. Las anteriores están en
    `data/olvidados/valores_antes_20261217/` (fuera de git). Muestras antes/después:
    `data/muestras_voz/`.
  - Comprobar: que acaben en silencio con ≥ 200 ms de cola y que la duración cuadre con las sílabas
    (≈ 0,22 s por sílaba; los monosílabos dan 0,4–0,5 s y es normal). Whisper desvaría con palabras
    sueltas («Cogotafía»): no sirve para juzgar un recorte, solo la toma entera.
  Trampa: `data/voz_cache/` se indexa por el id de la frase, no por el contenido de las piezas; si
  recortas piezas, vacíala. Fallos típicos de IndexTTS: se salta el «Vale.» del principio, se come la
  palabra en portadoras cortas o dice «Por qué mon» por «Pokémon».
- **Nombres:** `FAMILY_NAMES` en `game/players.py`. El servidor valida y publica `availableNames`
  sin plazas ocupadas ni reservadas. Se conservan perfiles antiguos y el límite interno de seis.
  Probar con `tools/bots.py --nombres Mamá,Papá`. Hay ocho variantes locales por nombre en
  `presentadora/audio/valores/nombre/`, muestra en `data/muestras_voz/nombres-familia.wav`.
  La voz en vivo sigue siendo opcional en `[voz]` de `config.local.toml`.
- **Travieso grabado (17/12, noche):** las 420 frases suenan (164 nuevas: 73 enteras + 91 a trozos,
  una toma por frase y reintentos solo de las fallidas). Comprobado montando cada frase con nombres
  reales. Trampas: (1) si la frase empieza por un relleno («Historia. ¿Quién…»), la voz arranca en el
  ms 0 y Whisper no lo oye: se cortó tomando la voz anterior a la primera palabra oída como relleno;
  (2) en `turno.rival.t6` la voz se comía «Lucía» en todas las tomas: se grabó «Vale. Lucía, …» y se
  quitó el trozo de «Vale.» del `meta.json`. Revisar al oído `pregunta.tipo.mapa.t3` (Whisper oye
  «ampliado» en vez de «Ampliad»). Muestras en `data/muestras_voz/travieso/`.
- **Travieso:** `presentadora/personalidades/travieso/frases.toml` ya usa el guion alternativo
  con 162 textos nuevos y 258 con audio intactos. Original local en `olvidados/frases-anteriores.toml`
  junto al guion. `elegir.inicio.a1` y `elegir.fin.a3` cambiaron de texto respecto a tía Navidad:
  en el travieso pasan a `elegir.inicio.t4` y `elegir.fin.t5` (se graban aparte).
- **Espera de especialistas (18/12):** `especialista.espera` (vacía: las frases las escribe el
  usuario; mientras no haya, calla): una al azar 6 s después de abrirse los móviles si quedan ≥ 8 s
  (`Game._fill_specialist_wait`). Tía Navidad no tiene esa señal y calla.
- **Lecturas de preguntas (grabadas el 18/12):** las 5.074 que se leen en partida tienen audio
  (0 pendientes). `tools/voz_noche.py --pausa HH:MM-HH:MM [--hasta HH:MM]` graba por tandas de 150,
  en turnos entre categorías; sin `--hasta` sigue hasta acabar o Ctrl+C. Espera si la GPU pasa de
  3000 MiB, relee las lecturas antes de cada tanda y `--dry-run` cuenta lo pendiente. Solo graba
  categorías que se leen en voz alta: las `especialista = true` y las retiradas se saltan (189).
  Cifras, siglas y símbolos: `host/speech.py` (`speakable`) los pasa a palabras («119 km» → «ciento
  diecinueve kilómetros», «Felipe II» → «Felipe segundo», «OTAN» → «Otan», «WWF» se deletrea) y
  `tools/voz_normalizar.py [--aplicar]` reescribe el `texto` de `lecturas.toml` de las que no tienen
  audio (el enunciado en pantalla no cambia; `voz.py --sincronizar` conserva el texto editado). Con
  preguntas nuevas: `voz.py --sincronizar`, `voz_normalizar.py --aplicar`, `voz_noche.py`. Todo
  desde el checkout principal (los MP3 no están en los worktrees). Si una lectura suena mal, se
  corrige su `texto` en `lecturas.toml`, se borra su MP3 y se vuelve a grabar. Logs en
  `data/voz_noche/`.
- **Los MP3 son solo locales** (decisión del usuario: no se suben). En git siguen los punteros
  vacíos. En el checkout principal están marcados con `git update-index --skip-worktree` y los dos
  nuevos de `final/ceremonia/` en `.git/info/exclude`, así que `git status` no los muestra. En un
  worktree nuevo no hay audios: copiarlos desde el checkout principal para probarlos. Si un `pull`
  toca esos punteros, git se quejará: hay que quitar la marca, guardar los audios y volver a ponerlos.
- Trampa: no marcar el guion con `|`/`||` para IndexTTS. Trocea cada frase y salen clips el doble
  de largos y llenos de silencio.

## Verificación y trampas

- 314 pruebas pasan con `.venv\Scripts\python -m pytest -q -p no:cacheprovider`.
  Reconexión con WebSocket simulado en `node --test tests/test_net.mjs` (2 pruebas).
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

## Jugabilidad y reconexión

- Sin preguntas compatibles, `noQuestions` pausa la elección. El anfitrión puede cambiar filtros
  o esperar a que vuelva alguien antes de reanudar. Probado en Edge, tele y móvil simulado.
- `tasteEligible` filtra estrella y peor en la elección personal. Las colectivas y las preguntas
  sobre quien elige conservan su propia puntuación. Ver `tests/test_picks.py`.
- `net.js` evita reconexiones duplicadas. `answer` y `unavailable` requieren `readingId` y `stage`
  de la pregunta actual. Recargar los móviles tras reiniciar. Partida completada con cuatro bots.
- Sexta plaza sin cambios por petición del usuario. Hay cinco nombres fijos.
