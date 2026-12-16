# FamilyGame

Trivial familiar en red local para hasta seis jugadores. Arrancar con `iniciar.bat` (tele en `/tv`, móviles en `/`, puerto 8765). Editor local con `editor.bat` (127.0.0.1:8766). Pruebas con `.venv\Scripts\python -m pytest`.

- Motor y puntuación en `src/familygame/game/engine.py`, pantallas en `web/`. Consultar `docs/arquitectura.md`.
- Cada tipo vive en `question_types/<tipo>/` con Python, tele, móvil y formato de editor. Ver `docs/tipos-de-pregunta.md`. Reiniciar tras añadir un tipo. Recargar en el lobby solo relee las categorías.
- Categorías en `preguntas/`. Se ignoran nombres que empiezan por `_`. Para añadir contenido, seguir `docs/editor.md` y validar con `EditorService.review()`.

Estado actual: test, slider, rango, mapa y conoces. Se han propuesto mecánicas en el chat, sin implementación ni decisión pendiente de ejecutar. Para prototipar, la cronología permite reutilizar fechas de Años 80 y 90 con una sola respuesta por móvil. Revisar empates entre fechas. Las votaciones colectivas requerirían evaluar las respuestas en conjunto.
