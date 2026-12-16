# Reparto de las preguntas del banco

Al cargar el juego, 773 tests y 378 preguntas numéricas de fechas permiten crear 1.475 variantes.
Una variante puede agrupar varias preguntas. Las doce mecánicas conservan también sus 40 preguntas
originales. Las cifras cambian al editar el banco.

| Mecánica | Variantes |
| --- | ---: |
| Memoria visual | 132 |
| Señala | 132 |
| Cronología | 139 |
| Clasifica | 116 |
| Audio | 71 |
| Imagen oculta | 68 |
| Mentiroso | 119 |
| Parejas | 198 |
| Conexión | 84 |
| Infiltrado | 129 |
| Pistas | 254 |
| Votación | 33 |

El reparto por categoría es Geografía (211), Arte (198), Historia (173), Cine y TV (171),
Deportes (170), Ciencia (136), Cultura (128), La que se avecina (101), Años 80 y 90 (80),
Animales y naturaleza (60) y Tecnología (47). Las especialidades se mantienen aparte.

El [segundo catálogo](adaptaciones-extra.md) aporta 619 variantes. Las doce mecánicas suman
1.515 versiones jugables antes de los rechazos.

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
