# Adaptaciones de preguntas de tipo test

El banco aporta 174 adaptaciones repartidas por 11 categorías. Se cargan a partir de las preguntas
que ya están disponibles en cada categoría.

| Mecánica | Variantes | Cómo se preparan |
| --- | ---: | --- |
| Pistas | 33 | Dos o tres pistas escritas para la respuesta y las opciones de un test. Las pistas se apoyan en su explicación o en otros tests de la categoría. |
| Mentiroso | 67 | El enunciado y la solución del test se convierten en pregunta abierta. Una opción falsa elegida a mano entra en la votación junto con las respuestas inventadas. |
| Infiltrado | 37 | Dos conceptos comparables del banco. La tele anuncia el tema y cada jugador recibe su palabra en el móvil. |
| Conexión | 37 | Las opciones de uno o varios tests pasan a una pregunta de preferencia. |

Cada entrada de [individual.py](../src/familygame/questions/individual.py) cita sus fuentes mediante
el enunciado original y su respuesta esperada. Las mismas referencias permiten encontrar el dato en
el TOML correspondiente. Por ejemplo, las pistas sobre Júpiter enlazan los tests del planeta más
grande, la luna Europa y la luna Ganimedes. Las pistas de la ballena azul aprovechan la explicación
sobre el peso de su corazón y el test sobre el mayor mamífero marino. Las de Nicole Kidman toman
los datos sobre rodaje y premios de la explicación del test sobre «Los otros». El catálogo reutiliza
los hechos del banco.

`variants(category)` devuelve los campos de cada plugin y los objetos test de origen. Se descarta una
adaptación si falta alguna de sus referencias, si el mismo enunciado aparece en varios tests o si
ha cambiado la respuesta correcta de una referencia. Mentiroso también comprueba que sigue
existiendo su alternativa. Las opciones de Infiltrado y Conexión proceden de las preguntas
referenciadas. Los especialistas quedan fuera del catálogo.

Para añadir una adaptación, incorpora una entrada bajo el identificador de la categoría y ejecuta
`.venv\Scripts\python -m pytest -q tests/test_individual.py`. La prueba carga el banco real, comprueba
el origen de las adaptaciones y pasa cada una por el plugin que usará la partida.
