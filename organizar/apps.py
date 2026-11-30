from django.apps import AppConfig


class OrganizarConfig(AppConfig):
    name = 'organizar'
    verbose_name = 'Organizar'

    def ready(self):
        from . import avisos
        avisos.iniciar()  # solo arranca dentro del servidor (AVISOS_AUTO=1, lo pone iniciar.sh)
