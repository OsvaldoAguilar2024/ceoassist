from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    ordering = ['nombre']
    list_display = ['nombre', 'correo', 'is_staff', 'last_login']
    search_fields = ['nombre', 'correo']
    fieldsets = ((None, {'fields': ('correo', 'nombre', 'trato', 'celular', 'zona_horaria', 'password')}),
                 ('Permisos', {'fields': ('is_active', 'is_staff', 'is_superuser')}))
    add_fieldsets = ((None, {'fields': ('correo', 'nombre', 'password1', 'password2')}),)
    filter_horizontal = []
    list_filter = []
