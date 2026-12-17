# CEO Assistant

Asistente personal con IA: la persona habla o escribe y la asistente entiende la fecha, la hora, si se repite y cuánto es,
muestra "Esto entendí" para confirmar y después avisa en el celular. Concepto y especificación técnica v2 en la carpeta del proyecto.

Vive en **oatech.com.co/ceoassist** (Cloudflare pasa esa ruta a Railway; la raíz de oatech.com.co es la web de OA Tech y no se toca).

## De dónde sale el código

Se reutiliza AcompañApp (Django 6.1 + PostgreSQL en Railway):

| Pieza | Origen |
|---|---|
| `cuentas/` (usuario por correo) | Copia de AcompañApp + zona horaria y autorización de salud |
| `motor/webpush.py` (avisos sin librerías) | Copia exacta |
| `motor/transcribir.py` (Whisper en Groq) | Copia |
| `motor/ia.py` (cliente Groq, modelos de respaldo) | Copia + `json_de()` para respuestas JSON |
| `motor/correo.py` (Resend) | Copia exacta |
| `organizar/avisos.py` (reloj de avisos con candado de Postgres) | Copia adaptada a `Registro` con RRULE |
| `static/js/app.js` (voz del navegador y grabación) | Adaptado de `voz.js` |
| `iniciar.sh`, `railway.json`, `config/settings.py` | Adaptados |
| `asistente/` (motor de frases) | Nuevo, según la especificación v2 |
| Diseño | Tailwind + Flowbite, base `themesberg/flowbite-admin-dashboard`, con la marca (marino `#0F2140`, blanco, plata) |

## Motor de frases (`asistente/`)

`segmentar` → `normalizar` → `fechas` (extractor propio: fecha, hora, RRULE, aviso previo, fecha límite) → `entidades`
(montos, personas, números, correos, salud) → `intencion` → `respaldo` (IA solo si faltan tipo o fecha, con la frase
enmascarada, nunca con salud) → borrador. Las consultas ("¿qué tengo hoy?", "¿qué pagos tengo?", "¿dónde están…?") se
responden con la base de datos, sin IA. Cada "Corregir" queda en `Correccion`; cada llamada a la IA en `LlamadaIA`
(pantalla **Equipo**).

## Mis finanzas (pestañas Pagos, Fondos y Listas)

- **Concepto de gasto** (`asistente/conceptos.py`, `organizar/finanzas.py`): cada pago recibe uno de 11 conceptos (incluye Restaurantes). Orden: lo que la persona ya corrigió
  (`ReglaConcepto`) → palabras clave → IA de respaldo (`respaldo.concepto_con_ia`, frase enmascarada, cuenta en el tope diario). Un toque en la
  etiqueta del pago lo cambia y queda aprendido. El tablero del mes (pagado vs pendiente por concepto) está en la pestaña Pagos.
- **Fondos**: presupuesto para un propósito. Gastado = pagos hechos + compras marcadas en sus listas. Avisa una vez al 80 % y al 100 %
  (mensaje en pantalla y aviso al celular). Por voz: «… del fondo de regalos»; «¿cuánto llevo gastado en regalos?».
- **Listas de compras**: ítems con cantidad, check y valor opcional; pueden colgar de un fondo. Por voz: «agrega leche a la lista del mercado»
  (`asistente/listas_voz.py`, siempre se confirma).
- **Moneda**: se define en Ajustes (`Usuario.moneda`, pesos colombianos por defecto); formato en `asistente/dinero.py`.
- Pendiente: foto de la tirilla del mercado para armar la lista con precios de referencia.

## Variables en Railway

| Variable | Valor |
|---|---|
| `SECRET_KEY` | texto largo y aleatorio |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` |
| `GROQ_API_KEY` | la carga Osvaldo (IA de respaldo y voz por internet). Sin ella todo funciona con reglas |
| `RESEND_API_KEY` | opcional, correos |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | opcionales; si faltan se generan y se guardan en la base |
| `ADMIN_CORREO` | correo de una cuenta ya creada para volverla del equipo (ve **Equipo** y `/ceoassist/admin/`) |
| `POSTHOG_KEY` | opcional, clave del proyecto en PostHog (analítica sin datos personales, `motor/analitica.py`). `POSTHOG_HOST` solo si la cuenta es de Europa: `https://eu.i.posthog.com` |
| `SENTRY_DSN` | opcional, DSN del proyecto Django en Sentry (errores sin datos personales) |
| `IA_POR_DIA` | tope de llamadas a la IA por persona al día (20) |

## Desarrollo local

```bash
pip install -r requirements.txt
DEBUG=1 python manage.py migrate
DEBUG=1 python manage.py runserver   # http://localhost:8000/ceoassist/
DEBUG=1 python manage.py test asistente
```

Estilos: `cd frontend && npm install && npm run build` (el CSS compilado queda en `static/css/app.css` y se sube al repo, así Railway no necesita Node).

## Calendarios conectados (Ajustes)

La persona pega el enlace iCal de su calendario (Google "dirección secreta en formato iCal", iCloud `webcal://`, Outlook ICS) en
Ajustes → "Calendarios conectados". `organizar/calendarios.py` lo descarga (solo http/https públicos, puertos 80/443, IP pública
validada antes de conectar, 5 MB, 10 s, 3 redirecciones) y `organizar/ics.py` lo lee (zonas horarias, todo el día, RRULE/EXDATE, cambios de una
sola vez). Cada cita queda como `Registro` de tipo cita, `origen='externo'`, con `uid_externo` (UID + fecha original), solo lectura. Se
actualiza cada 30 min desde el reloj de avisos (o `python manage.py sincronizar_calendarios`) y con "Actualizar ahora". El enlace se guarda
cifrado (Fernet con SECRET_KEY: si se cambia la SECRET_KEY hay que volver a conectar los calendarios) y nunca se muestra ni se registra.
