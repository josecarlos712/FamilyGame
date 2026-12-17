# Reparto de las preguntas del banco

Al cargar el juego, 711 tests y 487 preguntas numéricas permiten crear 1.465 variantes.
Una variante puede agrupar varias preguntas. Las doce mecánicas conservan también sus 120 preguntas
originales. Las cifras cambian al editar el banco.

| Mecánica | Variantes | Con originales | Objetivo |
| --- | ---: | ---: | ---: |
| Memoria visual | 96 | 103 | 50 |
| Señala | 96 | 103 | 50 |
| Cronología | 168 | 178 | 150 |
| Clasifica | 145 | 155 | 150 |
| Audio | 101 | 108 | 100 |
| Imagen oculta | 87 | 94 | 100 |
| Mentiroso | 88 | 101 | 100 |
| Parejas | 187 | 197 | 150 |
| Conexión | 81 | 94 | 100 |
| Infiltrado | 131 | 144 | 150 |
| Pistas | 211 | 221 | 150 |
| Votación | 74 | 87 | 100 |

El reparto por categoría es Geografía (233), Cine y TV (217), Arte (215), Historia (202),
Deportes (196), Ciencia (157), Cultura (146) y Animales y naturaleza (99). La que se avecina,
Años 80 y 90 y Tecnología ahora son especialidades y ya no generan variantes.

El recuento incluye las variantes del [segundo catálogo](adaptaciones-extra.md), de `salon.py`
y de `sensory.py`. Las doce mecánicas suman 1.585 versiones jugables antes de los rechazos.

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
