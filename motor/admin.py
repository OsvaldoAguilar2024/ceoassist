from django.contrib import admin

from .models import LlamadaIA


@admin.register(LlamadaIA)
class LlamadaIAAdmin(admin.ModelAdmin):
    list_display = ['creada', 'usuario', 'enviado', 'valida', 'modelo', 'tokens']
    list_filter = ['valida', 'modelo']
    search_fields = ['enviado']
