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

## Base de la partida

Peticiones del usuario en `proximos pasos.txt`:
1. Ver cómo se ve el móvil del jugador → capturas en `docs/img/movil-*` y vista `/espejo`.
2. **Quitar el tablero** (fichas, casillas, estrellas, duelos, eventos, salida, puntos dobles) →
   HECHO en el motor. La fase `board` es ahora `interlude` (marcador entre preguntas): misma espera a
   «Continuar» (anfitrión o quien elige después), `interlude` en la vista con `changes` (puesto
   antes/después y puntos ganados) y `awards` al acabar la ronda (puntos, aciertos, rapido, gafe).
   `Player.streak` (+aciertos/−fallos seguidos). Cerrar categoría solo por `hits_to_close`.
   Archivos retirados en `olvidados/` (regla del usuario: no borrar, mover): `game/olvidados/board.py`,
   `web/js/olvidados/board.js`, `docs/img/olvidados/tv-board.png`. Config: `[tiempos] intermedio`
   (lee `tablero` como alias antiguo). Autoguardados viejos con `board`/`pendingDuels`/`position` se
   reanudan ignorando esas claves.
3. **Presentadora** Alicia (tía cotilla de Navidad, picante familiar):
   - Personalidad, señales, formato y plan de audio: `docs/presentadora.md` (léelo antes de tocar frases).
   - Frases: `presentadora/frases.toml` (sección = señal, clave = id estable para audios futuros).
   - Selección: `src/familygame/host/presenter.py` (sin repetir, rng propio para no cambiar los
     sorteos de la partida) y `host/director.py` (qué comentar según el resultado y el marcador).
   - Motor: `_host()` publica `host = {seq, lines:[{id,cue,text,audio}]}` en la vista; ganchos en
     inicio, turno (mecánica), entradilla de pregunta (suma su duración al tiempo de lectura salvo en
     ritmo familiar), revelación, intermedio, anulación, desempate y final.
   - Ajustes `presenter` y `presenterVoice` (anfitrión, en cualquier fase).
   - Servidor: carga `presentadora/` al arrancar y en «Recargar»; ruta `/voz/{id}` sirve
     la grabación de esa frase si existe. Cada frase de `frases.toml` es
     `clave = { texto = "...", audio = "audio/<señal>/<clave>.mp3" }`: `audio` es un puntero; solo cuenta
     si el archivo es audio real (`is_real_audio`: firma MP3/OGG/WAV/FLAC y ≥ 512 bytes). Frases con
     huecos siempre con voz del navegador. `tools/voz.py` lista pendientes / exporta CSV para IndexTTS.
     El archivo está agrupado por situaciones con comentarios; se regeneró con un script de un solo uso
     (no hay generador en el repo: edítalo a mano). Audios en `presentadora/audio/<situación>/...`
     (`default_audio` + `SITUATION_FOLDERS` en presenter.py; ahora hay archivos vacíos de marcador).
   - Lecturas literales de preguntas: `presentadora/audio/preguntas/<categoria>/lecturas.toml` +
     `<clave>.mp3` (clave = hash de `question_key`). `host/readings.py` (`load_readings`,
     `sync_readings`); `Presenter.reading(key)`; el motor pone `question.reading` en la vista de la tele
     (briefing/reading) y `tv.js` hace `voice.queue(q.reading || q.prompt)`. Id de audio
     `pregunta:<cat>:<clave>` en `/voz/`. Sincronizar tras añadir preguntas: `tools/voz.py --sincronizar`.
   - Muletillas (`pregunta.muletilla`, 14 fijas): el motor elige una por pregunta (`AskedQuestion.lead`,
     con `gap` en ms: 700 si acaba en «…»), va en `question.lead` de la vista de la tele y `tv.js` encola
     muletilla → `{pause: gap}` → lectura. `voice.js` acepta elementos `{pause: ms}` y parte las frases
     solo donde empieza otra (mayúscula, ¿, ¡) y no tras abreviaturas («No. 5», «J. R. R.»).
   - Las entradillas por categoría usan el id de la categoría con guiones (`pregunta.categoria.cine-y-tv`);
     un test comprueba que coinciden con categorías reales.
   - Ojo rendimiento: la carga lista cada carpeta una vez (7.608 lecturas en ~0,4 s); no hacer
     `resolve()`/`stat` por entrada.
   - Tele: voz del navegador (`web/js/voice.js`), bocadillo, lee el enunciado literal tras la
     entradilla. Decisiones del usuario: voz del navegador silenciable; entradilla + enunciado literal
     (la reescritura por IA en vivo queda para el futuro); sin cuerpo ni animación por ahora.

   - Tele: `web/js/voice.js` (cola de voz, voz es-ES, frase a frase, audio grabado si `audio`),
     `web/js/bubble.js` (bocadillo con máquina de escribir; `body[data-bubble]` = big/compact/brief
     para dejarle hueco), `presenterCues` en `tv.js` (mismo patrón que `soundCues`: no habla en el
     primer estado tras conectar; lee `question.prompt` al empezar `reading`). La tecla M también la calla.
   - Móvil: botón 🗣/💬/🤐 del anfitrión en la cabecera (voz → solo texto → apagada), en cualquier fase;
     casillas en la tarjeta de sonido del lobby.
4. **Espejo** para ver los móviles desde el PC: `http://localhost:8765/espejo` (tele + 1-6 móviles en
   marcos; cada marco es `/?movil=N` y guarda su jugador en `localStorage` con prefijo `fg.N.`).

Estado: hecho, fusionado en `main` y probado con bots en el navegador (tele 1920x1080 y móvil):
entradilla, revelación comentada, marcador con puestos compartidos en empate, fin de ronda con
premios. 186 tests en verde. Capturas en `docs/img/movil-*.png` y `tv-*.png` (`tools/capturas.py`,
usa su propio servidor en el puerto 8790 y una carpeta de datos temporal).
Voz: comprobado que la tele, tras un clic, elige «Microsoft Helena» (es-ES) y manda cada oración a
`speechSynthesis.speak`; **no se ha oído**, porque el navegador integrado de Claude no reproduce voz.
Falta que el usuario lo oiga en Chrome. Depurar desde la consola de la tele con `window.__voice`
(`enabled`, `locked`, `queued`, `voiceName`, `speaking`). Puestos: `Game._ranks()` (los empates comparten puesto); premios de ronda solo con ganador
claro; la presentadora solo habla del líder o del último si lo son sin empate.

## Categorías personales (estrella, peor, especialista) — diciembre 2026

- Ajuste `settings.picks` (por defecto activo; casilla «Categorías personales» en el lobby del anfitrión).
  Si está activo y hay ≥2 categorías, `start()` pasa a la fase **`picking`** (`PICK_TIME` = 60 s): cada
  móvil elige ⭐ estrella, 👎 peor y 🎓 especialidad (mensaje `{t:"picks", star, worst, specialist}` →
  `Game.set_picks`). Cuando todos están listos el plazo baja a `PICK_DONE`; el anfitrión puede saltarlo con
  «Continuar» (`next`). Alicia: señales `elegir.inicio` / `elegir.fin`.
- Puntos (`_apply_taste`, constantes `STAR_*`/`WORST_*`): estrella acierto ×1,5, fallo o sin responder −50 %
  de la base (nunca por debajo de 0); peor acierto ×0,5, fallo respondido +25 % de la base. No se aplica en
  desempates, preguntas colectivas, «¿Lo conoces?» ni en la ronda especialista. `Result.taste` lo marca.
- **Especialistas**: categorías con `especialista = true` en `[categoria]`. Fuera del pool normal
  (`enabled_categories` las excluye). Solo admiten tipos con `standalone = True` (el móvil muestra toda la
  pregunta: test, slider, rango, cronologia, clasifica, parejas, senala, mapa); el resto va a «no disponibles».
  En la elección aparece la pseudo-categoría `_especialista` (🎓) si alguien conectado tiene especialidad.
  `_ask_specialist` crea una `SpecialPart` por especialidad (misma pregunta para quien la comparte); quien no
  tiene especialidad queda `exempt` (descansa). `_qs(cur, pid)` da la pregunta de cada jugador. La tele no
  carga plugin: pantalla `specialistScreen` en `tv.js`; Alicia no lee el enunciado (señal `especialista`).
  Las vistas: `_specialist_public` y la rama `parts` de `_reveal_public` (con `answerTexts`, que salen del
  nuevo gancho `QuestionType.answer_text`).
- F5 con 46 preguntas de Pokémon, astronomía, fútbol y cine. Fuentes en `docs/especialistas.md`.
- Tests: `tests/test_picks.py` (marcados `@pytest.mark.picks`). `tests/conftest.py` apaga `picks` en el resto
  de tests para que sigan empezando directamente en el primer turno.

## Pendiente / ideas

- Pasan 235 pruebas con `.venv\Scripts\python -m pytest -q -p no:cacheprovider`. Hay 7.654 originales
  contando mapas. Las 12 mecánicas suman 40 originales y 1.730 variantes en 11 categorías normales.
  F4 incluye el segundo catálogo `questions/extra.py` y `questions/sensory.py`. Ver `docs/adaptaciones.md` y `tests/test_adaptations.py`. Solo `load_library` genera variantes.
  El editor permite revisar tanto originales como variantes. El motor reserva las claves de origen y reutiliza
  las lecturas por enunciado. Prueba visual en Edge con seis jugadores simulados y sonido silenciado.
- F0 corregida. El podio respeta el desempate y la selección de especialidades filtra los tipos apagados.
- Que el usuario escuche la voz del navegador en su tele y ajuste `rate`/`pitch` en `voice.js` si no le
  gusta; revisar el tono de las frases (`presentadora/frases.toml`, escritas por un agente y
  repasadas).
- Grabar con IndexTTS las frases sin huecos en la ruta de su campo `audio` (`tools/voz.py --csv`).
- Más pantallas intermedias propuestas al usuario (sin hacer): predicción/apuesta de quién acierta,
  minijuego relámpago entre rondas, «dedicatoria» de quien elige categoría, resumen de la ronda con
  la mejor y la peor respuesta.
- Reescritura de enunciados con IA en vivo (oobabooga) queda para el futuro (decisión del usuario).
- En las pruebas con bots se han marcado algunas preguntas como usadas en `data/historial.json`.

## Trampas

- Tests nuevos que necesiten la fase de elección: márcalos con `@pytest.mark.picks` (si no, `conftest` la apaga).

- No meter lógica de un tipo de pregunta en el motor ni en las pantallas.
- Chrome no deja hablar a `speechSynthesis` sin un clic previo en la tele (se desbloquea con el mismo
  gesto que el audio de `sound.js`).
- Nombres de jugadores: no sabemos el género; las frases no deben concordar con `{nombre}`.
