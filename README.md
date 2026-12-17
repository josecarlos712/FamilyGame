# FamilyGame

Trivial familiar para jugar en la tele: las preguntas se ven en una pantalla común y
cada jugador (hasta 6) responde a la vez desde su móvil.

![Pregunta en la tele: cuatro opciones y quién ha respondido ya](docs/img/tv-question.png)

| Lobby | Elegir categoría | Resultados |
|---|---|---|
| ![Lobby con QR y jugadores](docs/img/tv-lobby.png) | ![Elección de categoría](docs/img/tv-choosing.png) | ![Resultados de la pregunta](docs/img/tv-reveal.png) |
| **Marcador de fin de ronda** | **Podio** | |
| ![Marcador de fin de ronda](docs/img/tv-interlude-ronda.png) | ![Podio final](docs/img/tv-finished.png) | |

Preguntas de mapa (Google Maps): la tele revela la solución con la marca de cada jugador y el móvil
la muestra sobre el mapa.

| Tele | Móvil |
|---|---|
| ![Revelación de una pregunta de mapa en la tele](docs/img/tv-mapa-reveal.jpg) | ![Solución en el mapa del móvil](docs/img/movil-mapa-reveal.jpg) |

En el móvil:

| Perfil | Elegir | Responder | Resultado |
|---|---|---|---|
| ![Perfil en el móvil](docs/img/movil-lobby.png) | ![Elegir categoría en el móvil](docs/img/movil-choosing.png) | ![Responder en el móvil](docs/img/movil-question.png) | ![Resultado en el móvil](docs/img/movil-reveal.png) |

Documentación detallada:

- [docs/preguntas.md](docs/preguntas.md): todos los campos de los archivos de preguntas, con ejemplos.
- [docs/tipos-de-pregunta.md](docs/tipos-de-pregunta.md): cómo programar un tipo de respuesta nuevo.
- [docs/arquitectura.md](docs/arquitectura.md): módulos, fases de la partida, puntuación y protocolo.

## Arrancar

Doble clic en **`iniciar.bat`** (la primera vez crea el entorno e instala dependencias).

- **Tele:** `http://localhost:8765/tv` (se abre sola). Ponla a pantalla completa con F11.
- **Móviles:** escanean el QR de la tele o abren la dirección que aparece debajo
  (los móviles tienen que estar en la misma red wifi que el PC).

A mano: `.venv\Scripts\python src\main.py [--puerto 8765] [--sin-internet]`.

## Cómo se juega

1. Cada jugador entra con nombre, icono (o foto de la galería) y un color.
2. El primero en entrar es el **anfitrión** 👑: elige cómo se gana, qué categorías se juegan y empieza.
3. Por turnos se elige la categoría con una mecánica sorteada: ruleta, cara o cruz (mejor/peor categoría), un rival elige por ti o eliges entre 3 (`docs/mecanicas-categoria.md`). **Todos responden a la vez.**
4. Acertar da puntos (más cuanto antes respondas). Tras cada resultado la tele muestra el
   **Marcador** (cambios de puesto, puntos ganados, rachas calientes y frías) y, al acabar una
   ronda, «Fin de la ronda N» con premios (Más puntos de la ronda, Más aciertos, Velocidad punta,
   Gafe oficial). La partida espera a «Continuar» (anfitrión o quien elige después).
5. **Categorías personales** (opción de ajustes): al empezar cada jugador elige en el móvil una
   ⭐ **estrella** (acierto ×1,5; fallo resta el 50 % de los puntos base, sin bajar de 0), una
   👎 **peor** (acierto ×0,5; si fallas aun así ganas +25 %) y una 🎓 **especialidad** (categorías de
   nicho con `especialista = true`). En la porción «Especialista» cada uno responde en su móvil una
   pregunta de lo suyo; quien no tiene especialidad descansa.
6. **Victoria** (la elige el anfitrión): llegar a X puntos, jugar X rondas, o cerrar X categorías
   (con N aciertos en una categoría).
   Cerrar una categoría da +100 en cualquier modo.

## Presentadora

**Alicia**, la presentadora (cotilla y cariñosa, como en una cena de Navidad, con bromas aptas para toda la
familia) habla en la tele con su voz grabada (IndexTTS) y un bocadillo de texto: dice una frase de
introducción y luego la pregunta tal cual, y comenta los resultados y el marcador. No hay voz del
navegador: lo que no tiene grabación no se lee en voz alta, solo aparece en el bocadillo o en pantalla
(por ahora las preguntas y las instrucciones de las mecánicas no están grabadas).

- El anfitrión tiene en la cabecera del móvil un botón 🗣/💬/🤐 (con voz / solo texto / apagada).
- La tecla **M** en la tele la silencia.
- Chrome exige un clic en la tele antes de dejarla hablar.
- Todas sus frases están en `presentadora/frases.toml`, agrupadas por situación; guía en
  [docs/presentadora.md](docs/presentadora.md). Para añadir una, copia una línea en su sección con
  una clave nueva y pulsa «Recargar preguntas».
- Cada frase lleva un puntero `audio` a su grabación, en `presentadora/audio/<situación>/`. Mientras
  en esa ruta no haya un audio de verdad (no existe o está vacío), la frase no suena. `tools\voz.py`
  dice cuáles faltan.
- Las frases con huecos (`{nombre}`…) se montan en el servidor con trozos grabados y los nombres de
  los jugadores (ver `presentadora/voz/README.md`). Todas las grabaciones son solo locales (no van a
  git).
- Lo que lee en cada pregunta está aparte, por categorías: `presentadora/audio/preguntas/<categoria>/`
  (`lecturas.toml` y sus audios). `tools\voz.py --sincronizar` lo actualiza al añadir preguntas.

### Accesibilidad

En **Ritmo, categorías y mecánicas** puedes cambiar el tiempo, el premio por rapidez, las reglas,
el avance, la lectura, el tamaño del texto y las animaciones. Sin límite se espera a todos o a que
el anfitrión cierre las respuestas. La rapidez deja de dar puntos en ese modo.
Pulsa una vez en la tele para activar la voz. Alicia solo lee lo que tiene grabado: hoy, sus
frases (las de huecos, a trozos), no los enunciados ni las opciones, que se ven en pantalla. El anfitrión puede pedir que repita la
pregunta o pasar directamente a las respuestas.

### Director del concurso y recuerdos de Alicia

En **Ritmo, categorías y mecánicas**, el anfitrión puede activar o desactivar el director incluso durante
la partida. Está activo de serie. Una vez elegida la categoría, alterna formatos y dificultades, busca
una pregunta más fácil si nadie acertó e intercala preguntas sociales cuando hay suficientes jugadores.
La ruleta, la moneda y el turno de elección funcionan igual. Siempre se respetan los tipos desactivados.

Alicia recuerda remontadas, cambios de líder, rachas y aciertos después de fallar en la categoría
estrella. Puede comentarlos durante la revelación. Al guardar la partida se conservan los recuerdos y
el ritmo del concurso. Al empezar una nueva se reinician.

### Rechazar una pregunta

Al pulsar **Rechazar pregunta** se pausa la partida para que el anfitrión elija un motivo y añada una nota.
Antes de puntuar se anula el turno y se vuelve a elegir. Al ver la solución o el marcador se respetan
los puntos ya otorgados. En especialistas se indica qué especialidad se aparta.
La pregunta queda fuera del juego hasta revisarla en **Preguntas apartadas** de `editor.bat`.
Allí se puede recuperar, corregir o eliminar con confirmación. Usa **Recargar** en el vestíbulo
para incorporar los cambios. [Detalles del banco de revisión](docs/editor.md).

### Premios y resumen

Al acabar la partida, el anfitrión puede abrir **Premios y resumen** desde el podio y pasar las
páginas de la tele. Alicia anuncia premios, se ve la evolución de los puntos acumulados y se recuerdan
respuestas destacadas. [Criterios de la ceremonia](docs/ceremonia.md).

### Especialidades

Cada jugador puede elegir entre 14 especialidades (La que se avecina, Años 80 y 90, Tecnología, Sistema solar,
Clair Obscur, Fórmula 1, Cocina, Marvel, Disney, Minecraft, Los Simpson, Música española, Anime y Coches),
todas con más de 100 preguntas y 1.906 en total. [Temas y fuentes](docs/especialistas.md).

### Variantes de las preguntas

El juego aprovecha el banco de tests y fechas para ofrecer [1.465 variantes en doce mecánicas](docs/adaptaciones.md).
Si sale una variante, se reservan sus preguntas de origen para que no vuelvan a salir en esa partida.
El menú muestra por separado las preguntas originales y sus variantes.

## Añadir preguntas (sin tocar código)

La forma cómoda es el **editor de preguntas**: doble clic en **`editor.bat`**, elige categoría y
mecánica, pega las preguntas en un texto sencillo, revísalas (usa el mismo validador que el juego) y
pulsa «Añadir». Funciona aparte del juego. Formato y detalles en [docs/editor.md](docs/editor.md).

```
¿En qué año llegó Colón a América?
- 1453
+ 1492
- 1512
tiempo: 10
```

También se pueden escribir los archivos a mano:
Cada archivo `.toml` de la carpeta **`preguntas/`** es una categoría, es decir, un tema (puedes usar subcarpetas). Cada pregunta elige su mecánica con `tipo`
(test, slider, rango, mapa, conoces); las de mapa se saltan solas sin clave de Google Maps.
Copia `preguntas/_PLANTILLA.toml`, quítale el guion bajo y escribe. Ahí están documentados todos
los campos. Ejemplo mínimo:

```toml
[categoria]
nombre = "Mi categoría"
icono = "🎲"
color = "#4dabf7"

[[pregunta]]
enunciado = "¿Cuál es la capital de Australia?"
opciones = ["Sídney", "Canberra", "Melbourne"]
correcta = "Canberra"
tiempo = 15
```

Tipos disponibles: `test`, `slider` (un número con tolerancia), `rango` (doble slider con
criterio solapar / contener / coincidir) y `mapa` (punto + radio en metros, o una zona).
Cada pregunta define su propio `tiempo` (2 a 300 s).

Con el servidor arrancado, el anfitrión puede pulsar **«Recargar preguntas»** en el lobby para
ver los cambios sin reiniciar. Las preguntas con errores se ignoran y la tele las lista en el lobby
(archivo y motivo); el resto de la categoría sigue funcionando.

## Guardar la partida y volver al menú

El anfitrión tiene en su móvil, durante la partida, el botón **«💾 Guardar y volver al menú»**
(y «Terminar sin guardar» si no quiere conservarla). La partida se guarda en
`data/partida_guardada.json` con los puntos, categorías cerradas, rondas y fotos.

- Si había una pregunta abierta, se descarta y vuelve a elegir quien tenía el turno.
- En el menú (lobby) aparece la tarjeta **«Partida guardada»** con **Continuar** y **Descartar**.
  Sobrevive a cerrar y volver a abrir el programa: los móviles recuperan su jugador solos.
- Al continuar, quien no está conectado queda como «desconectado» y se salta su turno; quien se
  haya unido después entra con 0 puntos. Solo hay una partida guardada (guardar otra la sustituye).
- No se puede guardar durante un desempate.

**Autoguardado:** al acabar cada pregunta se guarda solo en `data/autoguardado.json`. Si se va la
luz o se cierra el programa, al volver a abrirlo el lobby ofrece continuar esa partida. Se borra
cuando la partida termina o se vuelve al lobby sin más.

## Salir, echar, volver y pausa

El botón **👥** de la cabecera del móvil abre la pantalla **Jugadores**, en cualquier momento.

- **Salir:** cualquiera puede salir de la partida. Su plaza queda reservada con sus puntos
  y categorías cerradas, pero **desaparece de la clasificación** mientras esté fuera.
- **Volver:** si vuelve a abrir el juego desde el mismo móvil (misma IP de la red local), aunque
  escriba otro nombre, el juego le pregunta «¿Ya estabas jugando? Soy …» y recupera su estado.
  Las IP solo se guardan en memoria, no en disco.
- **Echar:** el anfitrión puede echar a alguien (móvil estropeado, por ejemplo). A quien se echa
  **no** se le reconoce solo; su móvil le ofrece «Reintentar» o entrar como nuevo, y el anfitrión
  puede **readmitirlo** (recupera su estado) o **liberar** su plaza. Si ya ha entrado con otro
  móvil, el anfitrión puede decir «es él» y se le asigna el estado.
- **Plazas:** las reservadas cuentan para el máximo de 6 hasta que el anfitrión las libera.
- **Mando:** si el anfitrión se va o se desconecta, pasa al siguiente y la tele lo anuncia.
  El anfitrión también puede dar el mando a otra persona.
- **Dos pestañas:** si alguien abre el juego en otra pestaña, la anterior avisa y deja de funcionar;
  «Usar esta pestaña» la recupera.
- **Pausa:** cualquiera puede pausar con ⏸ (los relojes se congelan en la tele y los móviles).
  La reanuda el anfitrión, o quien la pausó.
- **Pausa automática por ausencia:** el móvil avisa cuando su pestaña se oculta (bloqueo de pantalla,
  minimizar, cambiar de app), manda un latido cada 4 s y el servidor nota si se cierra la conexión
  o el latido se corta 15 s. Con 4 s de margen, la partida se pausa sola y **solo el anfitrión**
  reanuda. Al reanudar se sigue sin quien siga ausente (no vuelve a pausar por él).
- **Quien entra con la partida empezada:** el anfitrión elige si empieza con 0 puntos, con la media
  o con unos puntos fijos (en la pantalla Jugadores).

## Sonido

La tele reproduce efectos (acierto, fallo, cuenta atrás, marcador, fanfarria…) y música
de fondo. Los efectos y la melodía de serie se generan en el navegador con WebAudio; además puedes
poner tus propias canciones.

- **Tus canciones:** mete MP3, OGG, M4A, WAV, FLAC… en la carpeta `musica/` (vale con subcarpetas;
  no se sube a GitHub). El anfitrión las ve en su móvil, botón 👥 → «Música de la tele», tanto en el
  lobby como durante la partida: tocar una la pone en la tele, tocar la que suena la para o la
  reanuda (sigue por donde iba), hay buscador (sin importar tildes) y ☆ para marcarlas como
  favoritas, que salen las primeras. Los favoritos y la última canción se guardan en
  `data/musica.json`; ↻ vuelve a leer la carpeta sin reiniciar.
- **Volumen de la música:** un slider en esa misma tarjeta regula solo la música de fondo (el
  volumen general sigue en la tarjeta «Sonido de la tele» del lobby).
- **Siguiente canción:** cuando una canción termina, la tele pasa a otra al azar (evita repetir las
  últimas que sonaron). Si la música está parada, no avanza.

- **Silenciar o ajustar:** el anfitrión tiene un botón 🔊/🔇 en la cabecera de su móvil (en cualquier
  pantalla) y, en el lobby, la tarjeta «Sonido de la tele» con música, efectos y volumen.
- **Solo en esa tele:** pulsa **M** en el teclado de la tele para silenciarla sin tocar el ajuste.
- **Primer clic:** los navegadores bloquean el audio hasta que hay un clic o una tecla; la tele
  muestra un aviso abajo a la derecha hasta que se activa.
- La música baja de volumen mientras hay una pregunta abierta.

## Mapas

Las preguntas `mapa` usan Google Maps. Pon tu clave de la *Maps JavaScript API* en
**`config.local.toml`** (archivo local que Git ignora, así la clave no se sube al repositorio):

```toml
[mapas]
google_maps_api_key = "tu-clave"
```

`config.local.toml` pisa los valores de `config.toml`. Restringe la clave por referente HTTP en la
consola de Google, porque viaja a los navegadores. Sin clave o sin internet, esas preguntas no se
ofrecen; si el mapa falla en un móvil concreto, a ese jugador la pregunta no le cuenta.

## Crear un tipo de pregunta nuevo

Copia `question_types/_plantilla` a una carpeta nueva (sin `_` delante) y edita:

| Archivo | Qué hace |
|---|---|
| `type.py` | Clase que hereda de `QuestionType`: lee y valida los campos del archivo, valida la respuesta del móvil y decide si es correcta. |
| `tv.js` | `renderTV(canvas, q, ctx)`: lo que se ve en la tele y cómo se revela la solución. |
| `phone.js` | `renderPhone(canvas, q, ctx)`: los controles para responder; envía con `ctx.submit(valor)`. |
| `style.css` | Estilos del tipo (opcional). |

El juego descubre la carpeta al arrancar; el valor de `type_id` es lo que se escribe en `tipo = "..."`.

## Decisiones de partida

- **Empates:** pregunta de desempate a muerte súbita entre los empatados (se prefieren sliders:
  gana el más cercano). Tras 3 intentos sin desempate, victoria compartida.
- **Nombres repetidos:** no se permiten (sin distinguir mayúsculas ni tildes).
- **Colores:** paleta fija de 12, todos legibles sobre el fondo de la tele; cada color, un jugador.
- **Desconexiones:** el móvil se reconecta solo y recupera su jugador. Si quien elige se va, la
  categoría sale al azar. Si no queda nadie conectado, el reloj se congela. El anfitrión puede
  sacar a un jugador. Se puede entrar con la partida empezada (con 0 puntos).
- **Repeticiones:** una pregunta no sale dos veces en la misma partida; además se prefieren las que
  no salieron en partidas anteriores (`data/historial.json`). Si se agotan, se avisa y se repiten.
- **Categorías grandes y pequeñas:** «Al azar» elige categoría con la misma probabilidad para todas,
  tenga 200 preguntas o 10. El anfitrión puede limitar cuántas categorías se ofrecen cada turno.
- **Fotos:** se reducen a 256 px en el móvil, se guardan en el propio móvil para la próxima vez y
  el servidor solo las tiene en memoria durante la sesión.

## Configuración

`config.toml`: puerto, clave de mapas, máximo de jugadores y segundos de cada fase.

## Desarrollo

```powershell
.venv\Scripts\python -m pytest
```

Página de pruebas **`http://<pc>:8765/espejo`**: la tele y de 1 a 6 móviles lado a lado en el propio PC.

Las capturas de este README se regeneran con `.venv\Scripts\python tools\capturas.py` (usa Edge
en modo headless y las escenas congeladas de `tools/demo.py`).

Estructura: `src/familygame` (motor, carga de preguntas, servidor), `question_types/` (tipos),
`preguntas/` (categorías), `web/` (pantallas de tele y móvil), `tests/`.
