from django.contrib import admin

from .models import Aviso, Contacto, Correccion, Cosa, Enlace, Registro, Suscripcion


@admin.register(Registro)
class RegistroAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'tipo', 'usuario', 'inicio', 'repeticion', 'monto', 'origen', 'creado']
    list_filter = ['tipo', 'origen']
    search_fields = ['titulo', 'frase_original']


@admin.register(Correccion)
class CorreccionAdmin(admin.ModelAdmin):
    list_display = ['creada', 'frase', 'campos', 'origen']
    list_filter = ['origen']
    search_fields = ['frase']


admin.site.register([Contacto, Enlace, Cosa, Aviso, Suscripcion])
