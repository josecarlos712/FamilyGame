# Reparto de las preguntas del banco

Al cargar el juego, 875 tests y 505 preguntas numéricas permiten crear 1.730 variantes.
Una variante puede agrupar varias preguntas. Las doce mecánicas conservan también sus 40 preguntas
originales. Las cifras cambian al editar el banco.

| Mecánica | Variantes | Con originales | Objetivo |
| --- | ---: | ---: | ---: |
| Memoria visual | 132 | 135 | 50 |
| Señala | 132 | 135 | 50 |
| Cronología | 172 | 176 | 150 |
| Clasifica | 147 | 151 | 150 |
| Audio | 107 | 110 | 100 |
| Imagen oculta | 121 | 124 | 100 |
| Mentiroso | 119 | 122 | 100 |
| Parejas | 198 | 202 | 150 |
| Conexión | 98 | 101 | 100 |
| Infiltrado | 152 | 155 | 150 |
| Pistas | 254 | 258 | 150 |
| Votación | 98 | 101 | 100 |

El reparto por categoría es Geografía (233), Cine y TV (217), Arte (215), Historia (202),
Deportes (196), Ciencia (157), Cultura (146), La que se avecina (108), Animales y naturaleza (99),
Años 80 y 90 (94) y Tecnología (63). Las especialidades se mantienen aparte: desde que La que se avecina y Años 80 y 90 pasaron a especialidad, sus adaptaciones ya no salen en las rondas normales (igual que Tecnología).

El [segundo catálogo](adaptaciones-extra.md) aporta 720 variantes. Hay otras 65 votaciones
en `salon.py` y 89 variantes en `sensory.py` con pictogramas y campanadas. Las doce mecánicas
suman 1.770 versiones jugables antes de los rechazos.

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
