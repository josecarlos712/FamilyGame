# Arquitectura

```
                 ┌──────────── PC (servidor) ────────────┐
 Tele  ─/tv──────┤ Starlette + Uvicorn                    │
   ws /ws/tv  ◄──┤   GameServer ── Game (motor puro)      │◄── preguntas/*.toml
                 │      │            ├ Presenter          │◄── question_types/*/type.py
 Móviles ─/──────┤      │            ├ Settings / Players │
   ws /ws/phone ◄┤   ticker (5/s) ──►└ QuestionHistory ───┼──► data/historial.json
                 └────────────────────────────────────────┘
```

| Módulo | Responsabilidad |
|---|---|
| `src/main.py` | Arranque, argumentos, resumen en consola. |
| `familygame/config.py` | Lee `config.toml` con valores por defecto. |
| `familygame/questions/base.py` | Clase base `QuestionType`, `FieldReader`, `Evaluation`. |
| `familygame/questions/registry.py` | Carga dinámica de `question_types/*/type.py`. |
| `familygame/categories.py` | Lee los `.toml`, valida cada pregunta y recoge errores. |
| `familygame/game/engine.py` | Máquina de estados de la partida. Sin E/S ni reloj: recibe `now`. |
| `familygame/host/presenter.py` | La presentadora: lee `presentadora/personalidades/<id>/frases.toml`, elige frases sin repetir y detecta el audio grabado. |
| `familygame/host/splice.py` | Monta las frases con huecos uniendo trozos y valores grabados (variantes, portadoras, índice, ensamblado, manifiesto). |
| `familygame/host/namevoice.py` | Genera en segundo plano los nombres de los jugadores que aún no tienen clips. |
| `familygame/host/director.py` | Qué señal encaja en cada momento (revelación, marcador); funciones puras sobre datos simples. |
| `familygame/game/players.py` | Jugadores, paleta con contraste y reglas de nombre. |
| `familygame/game/picker.py` | Elección de pregunta sin repetir e historial entre partidas. |
| `familygame/server.py` | HTTP, WebSockets, fotos, QR y recursos de los tipos. |
| `web/` | Pantallas de tele (`tv.html`) y móvil (`phone.html`) en JS sin compilar. |

El motor es determinista con un `Random` inyectado y el tiempo como parámetro, por eso los tests
recorren partidas enteras en milisegundos (`tests/test_engine.py`).

## Fases

```
lobby → [picking] → choosing → [briefing] → reading → answering → reveal → interlude
interlude → choosing | finished | tiebreak
tiebreak → [briefing] → reading → answering → reveal → finished | tiebreak
```

| Fase | Termina cuando |
|---|---|
| `picking` | Elección opcional de estrella, peor categoría y especialidad. Termina al confirmar todos los conectados, al cumplirse el plazo o si avanza el anfitrión. |
| `briefing` | La tele presenta las reglas antes de leer el enunciado. El anfitrión puede continuar. |
| `choosing` | Se sortea una mecánica (ruleta, moneda, rival, elección; ver `docs/mecanicas-categoria.md`); quien actúa tiene `elegir_categoria` s tras la intro, o el motor actúa por él (1,5 s si está desconectado). |
| `reading` | La tele comunica `readingStart` y `readingEnd` con el identificador de lectura. Sin voz se usa el plazo previsto. Si se pierde la tele hay un tiempo de respaldo. |
| `answering` | Todos los conectados respondieron (o están exentos), o se acaba `tiempo` + 0,6 s de margen de red. Sin límite el anfitrión puede cerrar las respuestas. |
| `reveal` | Se pulsa «Continuar» o se agota el plazo si el avance automático está activo. |
| `interlude` | Marcador entre preguntas: `intermedio` s y después «Continuar» del anfitrión o de quien elige a continuación (`waitingNext`), salvo avance automático. Al terminar una ronda se reparten los premios. |
| `tiebreak` | Tras la presentación empieza el desempate. Sus ganadores encabezan la clasificación aunque se mantenga el empate a puntos. |

Si no queda ningún móvil conectado, todos los relojes se congelan.

Si una desconexión deja la elección sin preguntas compatibles, `pausedReason = noQuestions`
conserva el turno y el marcador. El anfitrión puede cambiar varios filtros antes de reanudar.
Al reanudar se comprueba que la partida vuelve a ser jugable y se repite la elección.

La estrella y la peor requieren dos categorías distintas con preguntas habilitadas que puedan salir
con el número de móviles conectados. En las categorías mixtas, los ajustes de puntuación se aplican
solo a las preguntas individuales, excluidas las de «¿Cuánto conoces…?».

El ajuste de avance manual espera confirmación en las reglas, la solución y el marcador. El automático
da tiempo para leer cada fase y continúa. Los tiempos y la bonificación quedan fijados al abrir cada
pregunta. En modo sin límite se desactiva la bonificación y el tiempo deja de decidir el desempate.
El móvil del anfitrión envía `repeat`, `skipReading` o `closeAnswers` con el `readingId` vigente.
La repetición durante las respuestas conserva lo enviado y no reinicia el tiempo.

## Puntuación

| Concepto | Valor |
|---|---|
| Acierto | puntos base × (1 + factor × tiempo restante / tiempo total). Factor normal 0,5, reducido 0,25 y sin rapidez 0 |
| Puntos base | dificultad 1/2/3 → 100/150/200, o `puntos` |
| Cerrar categoría | +100 |
| «¿Lo conoces?» | amigo que acierta +100; conocido +100 por acierto ajeno y −50 por fallo; −50 si no elige |

Constantes en la cabecera de `engine.py`.

## Ronda

Una ronda termina cuando cada jugador conectado ha elegido categoría una vez (orden de llegada).
En el modo «rondas», la partida acaba al terminar la última.

## Revisión y ceremonia

El anfitrión abre y cierra la revisión con `reviewPause` y `reviewResume`. Se verifica la lectura
vigente y la especialidad en `rejectQuestion`. La revisión se guarda antes de anular el turno.
Si ya se ha puntuado se conserva el resultado. Ver [editor](editor.md).
En `finished` el anfitrión envía `ceremony` con `page`. El valor −1 vuelve al podio y 0 abre
la primera página. Ver [ceremonia](ceremonia.md).

## Protocolo WebSocket

Mensajes JSON con un campo `t`.

### Móvil → servidor (`/ws/phone`)

| `t` | Campos | Quién |
|---|---|---|
| `hello` | `token` (o `null`) | todos, al conectar |
| `join` | `name`, `color`, `avatar` (`{kind:"icon", value}` o `{kind:"photo", data:"data:image/jpeg;base64,..."}`) | sin jugador |
| `profile` | igual que `join` | jugador, fuera de partida |
| `settings` | `changes` con las reglas de victoria y `picks` | anfitrión en el lobby |
| `settings` | `changes` con sonido, presentadora, ritmo, director, accesibilidad, `toggleMechanic`, `toggleType` o `toggleCategory` | anfitrión, también durante la partida |
| `picks` | `star`, `worst`, `specialist` | cada jugador durante la elección personal |
| `reviewPause`, `reviewResume`, `repeat`, `skipReading`, `closeAnswers` | `readingId` | anfitrión |
| `rejectQuestion` | `readingId`, `category`, `reason`, `settled` | anfitrión |
| `ceremony` | `page` | anfitrión tras acabar |
| `start` | — | anfitrión |
| `choose` | `category` (id) | quien actúa en `rival`/`eleccion` (ver `docs/mecanicas-categoria.md`) |
| `spin` | — | quien actúa en `ruleta`/`moneda` |
| `answer` | `readingId`, `stage`, `value` (lo que valide el tipo) | participantes |
| `unavailable` | `readingId`, `stage`, `reason` | participantes |
| `next` | — | anfitrión o siguiente jugador según la fase |
| `kick` | `player` | anfitrión |
| `leave` | — | jugador |
| `lobby` | — | anfitrión (termina y vuelve al lobby) |
| `reload` | — | anfitrión (relee los `.toml` y `presentadora/personalidades/<id>/frases.toml`) |

### Servidor → móvil

| `t` | Contenido |
|---|---|
| `welcome` | `id`, `token` (si el token era válido), `types`, `icons`, `mapsKey`, `joinUrl` |
| `joined` | `id`, `token` (el móvil lo guarda para reconectar) |
| `state` | `now` (reloj del servidor) y `state` con la vista del jugador |
| `error` | `msg` para mostrar |
| `kicked` / `left` / `replaced` | el móvil vuelve a la pantalla de perfil |

La tele (`/ws/tv`) recibe `welcome` y `state` con la vista completa (categorías, marcador
entre preguntas en `interlude`, lo que dice la presentadora en `host` —`{seq, lines}`, `null` en el lobby—,
registro de eventos). Las respuestas de los demás jugadores nunca viajan a un móvil
antes de la revelación.

Los relojes se sincronizan con `now`: cada pantalla calcula su desfase y cuenta hacia el `deadline`
del servidor.

## Seguridad (red de casa)

- Fotos: solo JPEG/PNG/WebP comprobando la firma del archivo, máx. 400 KB, en memoria.
- Recursos de tipos: solo extensiones de una lista blanca, nunca `.py`, sin salir de la carpeta.
- Imágenes de preguntas: solo dentro de `preguntas/`.
- Textos de jugadores y archivos se insertan siempre como texto (`h()`), nunca como HTML.
- Mensajes de más de 700 KB se rechazan.

No hay contraseñas: cualquiera en la misma wifi puede entrar mientras haya sitio.

## Presentadora

Comenta la partida por la tele (bocadillo + audio grabado de Alicia; sin grabación no se lee, solo se muestra). Las señales, los
huecos y el formato de `presentadora/personalidades/<id>/frases.toml` están en `docs/presentadora.md`. El motor solo
describe lo que ha pasado (`host/director.py` elige la señal) y deja la frase en la vista como
`host`; la tele habla cuando cambia `seq`. Para las frases fijas con audio, la tele pide
`/voz/{id}`: sirve el archivo al que apunta el campo `audio` de esa frase, solo si es una
grabación real (`is_real_audio`); si no, la frase es un puntero y no suena. Las frases con huecos se
ensamblan con `splice.py` (trozos + valores, WAV en caché en `data/voz_cache/`); si falta una pieza no
suenan. Si una lectura de pregunta no tiene grabación, la tele no envía `readingStart` y el servidor usa
el plazo previsto. Los ajustes `presenter` (frases) y
`presenterVoice` (voz) los cambia el anfitrión en cualquier fase. «Recargar» también relee las frases.
Con `frases.toml` ausente o vacío, la partida va igual y ella se calla.

## Sonido

`web/js/sound.js` sintetiza efectos y la melodía de serie con WebAudio, y reproduce las canciones de
`musica/` con un `<audio>` enganchado al mismo bus (volumen, atenuado y silencio local valen igual).
El ajuste `track` es la ruta relativa de la canción (`""` = melodía de serie) y `music` significa
sonando/parada. `src/familygame/music.py` (`MusicLibrary`) lista la carpeta, valida las rutas (la tele
pide el archivo en `/music/<ruta>`) y guarda favoritos y última canción en `data/musica.json`. El
móvil del anfitrión pide la lista con `{t: "music"}` y marca favoritas con `{t: "musicFav", track}`;
el servidor contesta solo a ese móvil con `{t: "music", tracks, favorites}`. Al acabar una canción la
tele envía `{t: "ended", track, play}` (`play` = `trackPlay`, que sube en cada cambio): el servidor
elige otra al azar (`MusicLibrary.pick_next`) y la publica en el siguiente `state`; si varias teles
avisan a la vez, solo cuenta la primera. `musicVolume` (0-100) escala solo el bus de música. Solo suena
la tele: `web/js/tv.js` compara el estado anterior con el nuevo y decide qué efecto toca
(`soundCues`). Los ajustes `music`, `sfx` y `volume` viven en `Settings` del motor, los cambia el
anfitrión con el mensaje `settings` **en cualquier fase** y
llegan a la tele en cada `state`.

## Salidas, reconexión y pausa

- `Game.away` guarda a quien sale durante una partida (`Away`: jugador, motivo `left`/`kicked`,
  posición). `reclaim` (salió solo; lo reconoce el servidor por IP en `welcome.claimable` y el móvil
  confirma con `claim`), `readmit`, `forget_away` y `assign_away` son acciones del anfitrión.
- `Game.pause/unpause`: los relojes se congelan en `tick` y las vistas llevan `pausedAt` para que
  tele y móviles paren también su cuenta atrás (`freezeClock` en `ui.js`).
- Ausencia (`presence`, `_check_afk`): el móvil manda `ping` con `visible`; un cierre de conexión o un
  latido silencioso de `HEARTBEAT_TIMEOUT` s también cuentan. Pasados `AFK_GRACE` s se pausa solo.
- `Game.checkpoint` (`"save"`/`"clear"`) pide al servidor escribir o borrar `data/autoguardado.json`.
- Mensajes nuevos del móvil: `ping`, `pause`, `unpause`, `host`, `readmit`, `forget`, `assign`, `claim`.
