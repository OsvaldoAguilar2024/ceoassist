from django.core.management.base import BaseCommand

from organizar import calendarios


class Command(BaseCommand):
    help = 'Actualiza los calendarios conectados (también corre solo cada 30 minutos dentro del servidor).'

    def handle(self, *args, **opts):
        self.stdout.write(f'Calendarios actualizados: {calendarios.sincronizar_pendientes(limite=50)}')
