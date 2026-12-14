# Notas para quien trabaje en este repo

## Versión visible de la app (obligatorio en cada PR)
- La versión que ve la persona (hoja "Más" y pantalla Ajustes, junto a "by oatech.com.co") sale de **un solo lugar**: `VERSION_APP` en `config/settings.py`.
- **Cada PR nuevo debe subirla en 0.01** (1.53 = PR #53; el PR #54 es 1.54, el siguiente 1.55…). Súbela en el mismo PR, antes de pedir revisión.
- No se deriva sola: Railway no entrega el número de PR, y el hash del commit (`VERSION_CODIGO`) no es legible para la persona.
