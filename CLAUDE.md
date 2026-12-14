# Notas para quien trabaje en este repo

## Versión visible de la app (obligatorio en cada PR)
- La versión que ve la persona (hoja "Más" y pantalla Ajustes, junto a "by oatech.com.co") sale de **un solo lugar**: `VERSION_APP` en `config/settings.py`.
- **Cada PR nuevo debe subirla en 0.01** (1.53 = PR #53; el PR #54 es 1.54, el siguiente 1.55…). Súbela en el mismo PR, antes de pedir revisión.
- No se deriva sola: Railway no entrega el número de PR, y el hash del commit (`VERSION_CODIGO`) no es legible para la persona.

## Botón de volver en pantallas secundarias (obligatorio)
- Toda pantalla a la que se entra desde otra (detalle de una lista, viaje, fondo, foto de Mi archivo, persona…) lleva **al principio del contenido, antes del título**: `{% url 'nombre' as atras %}{% include "_volver.html" with href=atras texto="Mi archivo" %}`.
- Nunca un link pequeño ("‹ …", "← …", texto subrayado). El estilo vive en `.boton-volver` (frontend/estilo.css): botón grande con flecha, crece con letra grande y sirve en modo oscuro. Si cambias el estilo, corre `npm run build` en `frontend/` y sube también `static/css/app.css`.
