"""Todo vive bajo /ceoassist (oatech.com.co/ceoassist). La raíz solo redirige, por si alguien entra a la dirección de Railway."""
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView
from django.views.static import serve as servir
from django.http import HttpResponse

from organizar import api, views, views_calendarios, views_finanzas as fin, views_menu as menu_v, views_mercado as merc, views_viajes as via
from motor import leer

admin.site.site_header = 'MiAliada · equipo'
admin.site.site_title = 'MiAliada'

app = [
    path('', views.inicio, name='inicio'),
    path('agenda/', views.agenda, name='agenda'),
    path('pagos/', fin.pagos, name='pagos'),
    path('finanzas/', fin.pagos),
    path('finanzas/pagos/<int:pk>/concepto', fin.concepto_cambiar, name='concepto_cambiar'),
    path('finanzas/fondos/', fin.bolsillos, name='bolsillos'),
    path('finanzas/fondos/nuevo', fin.bolsillo_nuevo, name='bolsillo_nuevo'),
    path('finanzas/fondos/<int:pk>', fin.bolsillo, name='bolsillo'),
    path('finanzas/fondos/<int:pk>/gasto', fin.bolsillo_gasto, name='bolsillo_gasto'),
    path('finanzas/fondos/<int:pk>/accion', fin.bolsillo_accion, name='bolsillo_accion'),
    # Rutas viejas (antes «bolsillos»): avisos al celular y enlaces ya enviados
    path('finanzas/bolsillos/', RedirectView.as_view(pattern_name='bolsillos', permanent=True)),
    path('finanzas/bolsillos/<int:pk>', RedirectView.as_view(pattern_name='bolsillo', permanent=True)),
    path('mercado/', merc.mercado, name='mercado'),
    path('mercado/lista/', merc.lista_mercado, name='mercado_lista'),
    path('mercado/lista/agregar', merc.agregar, name='mercado_agregar'),
    path('mercado/lista/guardar', merc.guardar_proxima, name='mercado_guardar'),
    path('finanzas/listas/', fin.listas, name='listas'),
    path('finanzas/listas/nueva', fin.lista_nueva, name='lista_nueva'),
    path('finanzas/listas/<int:pk>', fin.lista, name='lista'),
    path('finanzas/listas/<int:pk>/editar', fin.lista_editar, name='lista_editar'),
    path('finanzas/items/<int:pk>', fin.item_accion, name='item_accion'),
    path('mercado/menu/', menu_v.menu, name='mercado_menu'),
    path('mercado/menu/casilla', menu_v.casilla, name='menu_casilla'),
    path('mercado/menu/lista', menu_v.generar, name='menu_lista'),
    path('viajes/', via.viajes, name='viajes'),
    path('viajes/<int:pk>', via.viaje, name='viaje'),
    path('viajes/<int:pk>/agregar', via.viaje_agregar, name='viaje_agregar'),
    path('viajes/<int:pk>/sugeridas', via.viaje_sugeridas, name='viaje_sugeridas'),
    path('viajes/<int:pk>/accion', via.viaje_accion, name='viaje_accion'),
    path('cumpleanos/', views.cumpleanos, name='cumpleanos'),
    path('bienestar/', views.bienestar, name='bienestar'),
    path('tareas/', views.tareas, name='tareas'),
    path('archivo/', views.archivo, name='archivo'),
    path('archivo/<int:pk>/', views.archivo_detalle, name='archivo_detalle'),
    path('archivo/<int:pk>/foto', views.archivo_foto, name='archivo_foto'),
    path('archivo/<int:pk>/borrar', views.archivo_borrar, name='archivo_borrar'),
    path('descubrimientos/', views.descubrimientos, name='descubrimientos'),
    path('descubrimientos/<int:pk>/borrar', views.enlace_borrar, name='enlace_borrar'),
    path('memoria/', views.memoria, name='memoria'),
    path('memoria/cosa/<int:pk>/borrar', views.cosa_borrar, name='cosa_borrar'),
    path('contactos/nuevo', views.contacto, name='contacto_nuevo'),
    path('contactos/rapido', views.contacto, {'rapido': True}, name='contacto_rapido'),
    path('contactos/<int:pk>/clasificar', views.contacto_clasificar, name='contacto_clasificar'),
    path('contactos/<int:pk>', views.contacto, name='contacto'),
    path('contactos/<int:pk>/borrar', views.contacto_borrar, name='contacto_borrar'),
    path('registro/nuevo', views.registro, name='registro_nuevo'),
    path('registro/<int:pk>', views.registro, name='registro'),
    path('registro/<int:pk>/borrar', views.registro_borrar, name='registro_borrar'),
    path('ajustes/', views.ajustes, name='ajustes'),
    path('ajustes/pantalla', views.diagnostico, name='diagnostico'),
    path('ajustes/salud', views.salud, name='ajustes_salud'),
    path('ajustes/calendarios/agregar', views_calendarios.agregar, name='calendario_agregar'),
    path('ajustes/calendarios/<int:pk>/sincronizar', views_calendarios.sincronizar, name='calendario_sincronizar'),
    path('ajustes/calendarios/<int:pk>/quitar', views_calendarios.quitar, name='calendario_quitar'),
    path('ajustes/exportar', views.exportar, name='exportar'),
    path('ajustes/empezar-de-cero', views.empezar_de_cero, name='empezar_de_cero'),
    path('ajustes/borrar-cuenta', views.borrar_cuenta, name='borrar_cuenta'),
    path('equipo/', views.equipo, name='equipo'),
    path('equipo/probar-sentry', views.probar_sentry, name='probar_sentry'),
    path('privacidad/', views.privacidad, name='privacidad'),

    path('entrar/', auth_views.LoginView.as_view(template_name='cuentas/entrar.html', redirect_authenticated_user=True), name='entrar'),
    path('salir/', auth_views.LogoutView.as_view(), name='salir'),
    path('crear-cuenta/', views.crear_cuenta, name='crear_cuenta'),

    path('api/entender', api.entender),
    path('api/guardar', api.guardar),
    path('api/hecho', api.hecho),
    path('api/gasto/deshacer', api.gasto_deshacer),
    path('api/registro/restaurar', api.registro_restaurar),
    path('api/gasto/concepto', api.gasto_concepto),
    path('api/editar', api.editar),
    path('api/lista', api.lista),
    path('api/viaje', api.viaje),
    path('api/fondo', api.fondo),
    path('api/menu', api.menu),
    path('api/mercado/cerrar', api.mercado_cerrar),
    path('api/mercado/comparar', api.mercado_comparar),
    path('api/escuchar', api.escuchar),
    path('api/ruido', api.ruido),
    path('api/evento', api.evento),
    path('api/leer', leer.leer),
    path('api/tirilla/juntar', leer.juntar),
    path('api/archivo/guardar', api.archivo_guardar),
    path('api/lugar', leer.lugar),
    path('api/lugar/guardar', api.guardar_lugar),
    path('api/vapid', api.vapid),
    path('api/suscripcion', api.suscripcion),
    path('api/probar-aviso', api.probar_aviso),

    path('manifest.webmanifest', views.manifiesto),
    path('sw.js', views.sw),
    path('salud', views.salud_servidor),
    path('admin/', admin.site.urls),
]

LANDING = settings.BASE_DIR / 'landing' / 'mialiada'


def landing(request):
    return HttpResponse((LANDING / 'index.html').read_text(encoding='utf-8'), content_type='text/html; charset=utf-8')


urlpatterns = [
    # Página comercial de MiAliada (oatech.com.co/mialiada): estática, sin cuenta.
    path('mialiada/', landing),
    path('mialiada/<path:path>', servir, {'document_root': LANDING}),
    path(settings.PREFIJO.strip('/') + '/', include(app)),
    path('salud', views.salud_servidor),
    path('', RedirectView.as_view(url=settings.PREFIJO + '/', permanent=False)),
]
