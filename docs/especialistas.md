# Especialidades

Las categorías con `especialista = true` solo salen en la ronda «Especialista», para quien las elija.
Solo admiten tipos que se juegan en el móvil (test, slider, rango, mapa…).

| Categoría | Archivo | Preguntas |
|---|---|---|
| La que se avecina | `la_que_se_avecina.toml` | 216 |
| Años 80 y 90 | `anos_80_90.toml` | 199 |
| Tecnología | `tecnologia.toml` | 254 |
| Sistema solar | `especialista_astronomia.toml` | 12 |
| Clair Obscur: Expedition 33 | `especialista_clair_obscur.toml` | 12 |
| Fórmula 1 | `especialista_formula1.toml` | 12 |
| Cocina | `especialista_cocina.toml` | 12 |

Cine y Goyas, Historia de Madrid y Barça y Pokémon se retiraron a `preguntas/_olvidados/`.
Las tres primeras dejaron de ser categorías normales: ya no salen en rondas normales ni generan
adaptaciones (pistas, conexión, infiltrado…). Sus lecturas grabadas por Alicia quedan sin uso.

## Fuentes

- Sistema solar: [NASA, planetas](https://science.nasa.gov/solar-system/planets/) y [datos del sistema solar](https://science.nasa.gov/solar-system/solar-system-facts/).
- Clair Obscur, Fórmula 1 y Cocina: paquete inicial de 12 preguntas con datos muy conocidos, sin fuente
  enlazada todavía. Conviene revisarlas y ampliarlas con el editor.

## Validación


El test de los paquetes carga los plugins reales, exige que todas las preguntas sean autónomas y revisa sus bloques con EditorService.review en un banco temporal vacío, para evitar que la detección de duplicados rechace las propias preguntas ya guardadas.
