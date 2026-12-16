# Adaptaciones de preguntas agrupadas

Las variantes salen de las preguntas ya cargadas en cada categoría. Las parejas usan
respuestas de tipo test. Las cronologías y clasificaciones aprovechan también los
sliders que preguntan por un año concreto, tomando el valor central de la respuesta.
Cada variante conserva sus preguntas de origen para que el selector de partida pueda
evitar repetirlas. Las categorías de especialista quedan fuera.

- **Cronología**. Tres hechos con años distintos y tarjetas de hasta 65 caracteres.
- **Parejas**. Tres asociaciones entre elementos distintos, de una sola familia
  (p. ej., títulos y autores o territorios y capitales).
- **Clasifica**. Cuatro tarjetas en dos grupos. Las fechas se reparten a ambos lados
  de un año de corte, incluido en el segundo grupo. En Arte también hay una separación
  entre pinturas y obras literarias.

Las reglas de extracción están en `src/familygame/questions/grouped.py`. Las fechas
se limitan a preguntas con un año explícito como respuesta. Se priorizan las
respuestas de tipo test si varios hechos del mismo tema comparten año. La
agrupación conserva el orden del banco y el test carga las tres mecánicas con
sus plugins reales. El banco original mantiene su redacción y su procedencia.

## Contrastes de datos

- Se evita la ambigüedad entre la compra de la sastrería en 1935 y la constitución
  de la sociedad El Corte Inglés en 1940. [Historia de El Corte Inglés](https://www.elcorteingles.es/informacioncorporativa/es/quienes-somos/historia/)
- Quedan fuera las preguntas cuya formulación confunde el primer servidor web,
  que funcionaba en 1990, con la apertura pública de la web durante 1991. [Historia breve de la web en el CERN](https://home.cern/science/computing/the-birth-of-the-web/short-history-web/)
- Se conserva el dato de que los Juegos Olímpicos de Tokio 2020 se celebraron
  en 2021. La tarjeta conserva el nombre oficial del evento. [Comunicado del COI sobre las nuevas fechas](https://www.olympics.com/ioc/news/ioc-ipc-tokyo-2020-organising-committee-and-tokyo-metropolitan-government-announce-new-dates-for-the-olympic-and-paralympic-games-tokyo-2020)
- Referencias para las asociaciones de capitales, símbolos y obras de arte.
  [Archivo del World Factbook](https://www.thefactbook.org/fields/capital),
  [tabla periódica de IUPAC](https://iupac.org/what-we-do/periodic-table-of-elements/),
  [colección del Prado](https://www.museodelprado.es/coleccion)
