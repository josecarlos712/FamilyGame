# Especialidades

Las categorías con `especialista = true` solo salen en la ronda «Especialista», para quien las elija.
Solo admiten tipos que se juegan en el móvil (test, slider, rango, mapa…).

| Categoría | Archivo | Preguntas |
|---|---|---|
| La que se avecina | `la_que_se_avecina.toml` | 216 |
| Años 80 y 90 | `anos_80_90.toml` | 199 |
| Tecnología | `tecnologia.toml` | 254 |
| Sistema solar | `especialista_astronomia.toml` | 111 |
| Clair Obscur: Expedition 33 | `especialista_clair_obscur.toml` | 111 |
| Fórmula 1 | `especialista_formula1.toml` | 109 |
| Cocina | `especialista_cocina.toml` | 120 |
| Marvel | `especialista_marvel.toml` | 115 |
| Disney | `especialista_disney.toml` | 113 |
| Minecraft | `especialista_minecraft.toml` | 110 |
| Los Simpson | `especialista_simpson.toml` | 114 |
| Música española | `especialista_musica_espanola.toml` | 113 |
| Anime | `especialista_anime.toml` | 112 |
| Coches | `especialista_coches.toml` | 109 |

Cine y Goyas, Historia de Madrid y Barça y Pokémon se retiraron a `preguntas/_olvidados/`.
Las tres primeras dejaron de ser categorías normales: ya no salen en rondas normales ni generan
adaptaciones (pistas, conexión, infiltrado…). Sus lecturas grabadas por Alicia quedan sin uso.

## Fuentes

Cada archivo lleva sus fuentes en un comentario `# Fuentes:` antes de las preguntas (Wikipedia en
español e inglés y wikis fandom). Se investigaron con subagentes en diciembre de 2026.

## Criterios

- Todas las especialidades tienen al menos 100 preguntas (lo comprueba `tests/test_specialist_bank.py`).
- En especialidades de una obra (series, películas, juegos), solo contenido: lore, personajes,
  argumentos y detalles ocultos. Nada de estudio, actores, directores, estrenos, ventas ni premios.
- Por revisar: algunos nombres en español no tienen traducción oficial comprobada (lugares de
  Clair Obscur, títulos de episodios de Los Simpson). Wikipedia limitó peticiones (error 429) y
  parte de los datos salen solo de la Wikipedia en inglés.

## Validación


El test de los paquetes carga los plugins reales y exige al menos 100 preguntas autónomas por
especialidad. Para Sistema solar también revisa las preguntas de tipo test con `EditorService.review`
en un banco temporal vacío, para evitar que la detección de duplicados rechace las propias
preguntas ya guardadas.
