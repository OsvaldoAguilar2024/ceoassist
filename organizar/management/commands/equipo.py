"""Marca a un usuario como parte del equipo CEO Assistant (ve la pantalla Equipo y el /admin). Copiado de AcompañApp.

    python manage.py equipo correo@ejemplo.com
En Railway: poner ADMIN_CORREO=correo en Variables (la persona debe haber creado su cuenta antes).
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Agrega un usuario al equipo CEO Assistant.'

    def add_arguments(self, parser):
        parser.add_argument('correo')

    def handle(self, *args, correo, **opciones):
        u = get_user_model().objects.filter(correo__iexact=correo.strip()).first()
        if not u:
            self.stdout.write(f'Aún no existe la cuenta {correo}: créala en /ceoassist/crear-cuenta y vuelve a desplegar.')
            return
        if not (u.is_staff and u.is_superuser):
            u.is_staff = u.is_superuser = True
            u.save(update_fields=['is_staff', 'is_superuser'])
        self.stdout.write(f'{u.nombre} es parte del equipo CEO Assistant.')
