# Reparto de las preguntas del banco

Al cargar el juego, 699 tests y 296 preguntas numéricas de fechas permiten crear 856 variantes.
Una variante puede agrupar varias preguntas. Las doce mecánicas conservan también sus 40 preguntas
originales. Las cifras cambian al editar el banco.

| Mecánica | Variantes |
| --- | ---: |
| Memoria visual | 132 |
| Señala | 132 |
| Cronología | 111 |
| Clasifica | 80 |
| Audio | 71 |
| Imagen oculta | 68 |
| Mentiroso | 67 |
| Parejas | 55 |
| Conexión | 37 |
| Infiltrado | 37 |
| Pistas | 33 |
| Votación | 33 |

El reparto por categoría es Deportes (116), Historia (107), Ciencia (95), Arte (90), Cine y TV (87),
Geografía (81), Cultura (72), Animales y naturaleza (60), Años 80 y 90 (56), La que se avecina (48)
y Tecnología (44). La categoría de especialista se mantiene aparte.

## Cómo funciona

El director elige primero la mecánica dentro de la categoría que toca. De este modo, el volumen de
tests influye menos en la frecuencia con la que se juega a cada cosa. Si se desactiva Test, las
variantes de otras mecánicas siguen disponibles. Cada una se controla con su propio interruptor.

En Memoria, por ejemplo, se ven en la tele las opciones del test sobre dónde viven los osos polares.
Cuando desaparecen las tarjetas, aparece la pregunta y hay que recordar el símbolo de la opción
correcta. Al revelar la solución vuelven a verse los textos junto a sus símbolos.

## Mantenimiento

`src/familygame/categories.py` añade las variantes en `load_library`. Los TOML y el editor conservan
los originales. Cada variante guarda en `source_keys` todas las preguntas utilizadas. Si una ya se
jugó, se descartan sus variantes en esa partida. Jugar una variante reserva también sus originales.
Si se agotan todas las preguntas permitidas, el juego avisa y vuelve a admitir repeticiones.
Dos enunciados idénticos en la misma categoría comparten la clave de locución `reading_key`.

Los generadores están en `src/familygame/questions/`.

- `grouped.py` agrupa hechos para [cronologías, clasificaciones y parejas](adaptaciones-grupo.md).
- `individual.py` selecciona [pistas, mentiras, conexiones e infiltrados](adaptaciones-individual.md).
- `visual.py` prepara [tarjetas y sopas de letras](media.md).
- `salon.py` asocia pictogramas, campanadas y votaciones. Las votaciones son situaciones de humor
  inspiradas en una respuesta del banco y se resuelven por la elección del grupo.

Las adaptaciones heredan los datos del banco. Las comprobaciones de contenido y las fuentes de
contraste se recogen en las notas enlazadas. Para recorrer las fases con tres jugadores simulados
ejecuta `.venv\Scripts\python -m pytest tests/test_adaptations.py -q`.
