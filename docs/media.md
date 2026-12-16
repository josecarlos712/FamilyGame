# Preguntas de observación y sonido

Los cuatro tipos funcionan en la red local. Sus formatos aparecen en el editor de preguntas.

| Tipo | Campos propios | Dinámica |
|---|---|---|
| `memoria` | `recurso`, `detalle`, `observar` (por defecto, 6 s), opciones de tipo test | La tele muestra la escena durante la observación. Después la retira, muestra `detalle` y abre las opciones. |
| `oculta` | `recurso`, `descubrir` (hasta 12 s por defecto), opciones de tipo test | La tele descubre la imagen de derecha a izquierda durante el tiempo de respuesta. |
| `senala` | `recurso`, `x`, `y`, `radio` (por defecto, 0,08) | Se marca un punto de la imagen en el móvil y se confirma. La tele muestra la zona correcta y las marcas al finalizar. |
| `audio` | `sonido` (`timbre`, `sirena`, `reloj`), opciones de tipo test | La tele sintetiza el sonido. Si el navegador requiere interacción, usa «Reproducir sonido» en la tele. |

Guarda las imágenes en la carpeta `media` del tipo y usa su nombre de archivo en `recurso`. Coloca los objetivos de `senala` con coordenadas de 0 a 1, con origen arriba a la izquierda. Por ejemplo, `x = 0.5` e `y = 0.5` sitúan el punto en el centro. El radio se mide en ese mismo espacio de coordenadas.

Para Memoria y Señala, el juego adapta hasta doce tests por categoría normal y por modalidad.
Conserva el enunciado, las opciones y la respuesta del test de origen. Elige preguntas repartidas
por el archivo, con cuatro opciones breves que se entiendan sin imagen.

- **Memoria de tarjetas.** La tele muestra cuatro tarjetas con un color y un símbolo propios durante
  siete segundos. Después aparece el enunciado del test y se responde con el símbolo asociado.
- **Señala la palabra.** Las cuatro opciones del test aparecen como palabras en una sopa compacta.
  Basta tocar una letra de la respuesta correcta. Al revelar se ilumina la palabra entera en la tele
  y en el móvil. Solo entran opciones de una palabra que tengan una única ubicación.

Otras dos modalidades aprovechan el banco y funcionan sin descargar archivos.

- **Campanadas**. La tele reproduce una serie de sonidos. El jugador compara la cantidad que acaba de
  oír con la respuesta numérica del test y elige menor, igual o mayor.
- **Pictogramas**. La tele destapa poco a poco una pista visual asociada a la respuesta correcta.
  El móvil mantiene las opciones del test.

Las ilustraciones de las mesas, las formas y las banderas de la categoría **Ojo y oído** son dibujos propios. Los audios son imitaciones sintetizadas con Web Audio. El diseño de las banderas de Japón, Francia y Ucrania se contrastó con [la presentación de Naciones Unidas que describe las tres banderas](https://www.un.org/depts/los/convention_agreements/ICSP15/22/presen/ICSP15/2022%200517%20%20--%20Ecosystem%20Approach%20--%20UN%20Fish%20Stocks%20Agreement%2015th%20informal%20consultations_db.pdf#page=6).
