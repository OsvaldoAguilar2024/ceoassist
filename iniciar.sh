#!/bin/sh
# Arranque en Railway (igual que AcompañApp): prepara la base de datos y levanta el servidor.
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput -v 0
# Para crear o reponer el acceso del equipo: poner ADMIN_CORREO en Variables; el enlace para la contraseña sale en los registros
if [ -n "$ADMIN_CORREO" ]; then python manage.py equipo "$ADMIN_CORREO" || true; fi
# Avisos automáticos: corren dentro del servidor; uno solo de los procesos trabaja a la vez
export AVISOS_AUTO="${AVISOS_AUTO:-1}"
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 2 --threads 4 --timeout 30 --access-logfile -
