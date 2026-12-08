from django import template

from asistente.dinero import formato

register = template.Library()


@register.filter
def dinero(valor, moneda=None):
    """{{ pago.monto|dinero:user.moneda }} → $1.250.000"""
    return formato(valor, moneda)
