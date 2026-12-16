# Ceremonia y resumen de partida

Cuando termina el concurso, el anfitrión puede abrir el resumen y pasar sus páginas desde el móvil.
La tele enseña los premios, los puntos acumulados de cada jugador tras cada pregunta y varios momentos
de la partida. El anfitrión puede volver al podio en cualquier momento.

- El enciclopédico mide el porcentaje de aciertos entre las preguntas en las que podía participar.
- El rayo usa el tiempo medio de los aciertos individuales desde que se puede responder.
- En racha cuenta los aciertos consecutivos.
- La remontada reconoce el mayor salto de puestos en una pregunta.
- El embaucador cuenta los votos que reciben las mentiras en Mentiroso.
- Almas gemelas compara los votos de cada pareja cuando ambas personas responden, a partir de dos coincidencias posibles.
- El francotirador usa la proximidad media normalizada en slider y rango.
- El explorador y Memoria de elefante calculan el porcentaje de aciertos en mapas y en pruebas de observación.
- Sin prisas cuenta los aciertos logrados en los últimos tres segundos de las preguntas con tiempo limitado.

Las métricas con empate comparten premio. Solo aparecen premios con datos suficientes para su cálculo.
Los momentos recuperan un fallo colectivo, un acierto solitario, el último cambio de líder,
la mentira más votada y la mayor desviación numérica en proporción a la escala de la pregunta.

El motor guarda el registro por pregunta con la partida. Se excluyen anulaciones y desempates.
En partidas guardadas sin historial de puntos, la gráfica empieza con la primera pregunta puntuada tras reanudar. Los puestos anteriores se conservan para los premios.
