"""Lista de TODOS los textos de ejemplo que la app le muestra a la persona (barra de cada pantalla, «Prueba diciendo», frases de ayuda y
pantallas vacías) y lo que cada uno tiene que producir. Si agregas un ejemplo nuevo en una plantilla o en views.py, regístralo aquí
(test_ejemplos_registrados.py falla si falta) con la acción que promete.

Fecha fija de prueba: lunes 14 de diciembre de 2026, 3:00 p. m. (Bogotá). Fondos de la persona de prueba: «Cenas» y «Regalos»; listas: «Mercado» y
«Regalos de Navidad». Con usuario='limpio' el ejemplo corre con una cuenta recién creada (sin listas ni fondos)."""
from datetime import datetime, timezone as utc

AHORA = datetime(2026, 12, 14, 20, 0, tzinfo=utc.utc)  # = lunes 14 dic 2026, 15:00 en Bogotá


def E(seccion, texto, accion='crear', usuario='normal', pista='', **esperado):
    """pista = la pantalla donde se ve el ejemplo (data-pista del body): se manda al intérprete igual que lo hace la barra. En Inicio, vacía."""
    return {'seccion': seccion, 'texto': texto, 'accion': accion, 'usuario': usuario, 'pista': pista, 'esperado': esperado}


REGISTRO = [
    # ---- Inicio: barra, chips «Prueba diciendo» y chips de la pantalla de inicio (organizar/views.py EJEMPLOS) ----
    E('Inicio · barra', 'Dentista mañana a las 3 p. m.', tipo='cita', titulo='dentista', fecha='2026-12-15', hora='15:00'),
    E('Inicio · barra', 'Pagar la luz el 25 por 80 mil', tipo='pago', titulo='pagar la luz', fecha='2026-12-25', monto=80000),
    E('Inicio · barra', 'Cumple de mamá el 15 de febrero', tipo='cumpleanos', fecha='2027-02-15', rep='YEARLY'),
    E('Inicio · chips', 'Recuérdame pagar la tarjeta el 25 por 1 millón', tipo='pago', titulo='pagar la tarjeta', fecha='2026-12-25', monto=1000000),
    E('Inicio · chips', 'Reunión con el equipo el próximo lunes a las 9 am', tipo='cita', titulo='reunión con el equipo', fecha='2026-12-21', hora='09:00'),
    E('Inicio · chips', 'El cumpleaños de mi mamá es el 15 de febrero', tipo='cumpleanos', fecha='2027-02-15', rep='YEARLY'),
    E('Inicio · chips', '¿Qué tengo hoy?', accion='consultar'),
    E('Inicio · chips', 'Llamar a mi hermano el viernes a las 5 pm', tipo='tarea', titulo='llamar a mi hermano', fecha='2026-12-18', hora='17:00'),
    E('Inicio · chips', 'Pagar el arriendo el 5 de cada mes', tipo='pago', titulo='pagar el arriendo', rep='MONTHLY'),
    E('Inicio · chips', '¿Qué pagos tengo pendientes?', accion='consultar'),
    E('Inicio · chips', 'Las escrituras están en la caja fuerte', tipo='dato', titulo='escrituras'),
    # ---- Mi agenda ----
    E('Agenda · barra', 'Junta con Carlos el lunes a las 9', tipo='cita', titulo='junta con carlos', fecha='2026-12-21', hora='09:00'),
    E('Agenda · barra', 'Cita médica el viernes a las 10', tipo='cita', titulo='cita médica', fecha='2026-12-18', hora='10:00'),
    # ---- Pendientes ----
    E('Pendientes · barra', 'Llamar al plomero el viernes 10 am', tipo='tarea', titulo='llamar al plomero', fecha='2026-12-18', hora='10:00'),
    E('Pendientes · barra', 'Comprar pan', tipo='tarea', titulo='comprar pan'),
    E('Pendientes · barra', 'Renovar el seguro antes del 30', tipo='tarea', titulo='renovar el seguro', fecha='2026-12-30'),
    # ---- Pagos ----
    E('Pagos · barra', 'Pagar la tarjeta el 25 por 1 millón', tipo='pago', titulo='pagar la tarjeta', fecha='2026-12-25', monto=1000000),
    E('Pagos · barra', 'Pagar el arriendo el 5 de cada mes', tipo='pago', titulo='pagar el arriendo', rep='MONTHLY'),
    E('Pagos · barra', 'Pagar la luz el 12 por 80 mil', tipo='pago', titulo='pagar la luz', fecha='2027-01-12', monto=80000),
    E('Pagos · barra', 'Pagar el agua mañana', tipo='pago', titulo='pagar el agua', fecha='2026-12-15'),
    E('Pagos · pantalla vacía', 'pagar el agua el 15 por 60 mil', tipo='pago', titulo='pagar el agua', fecha='2026-12-15', monto=60000),
    E('Pagos · pantalla vacía', 'pagar el arriendo el 5 de cada mes por 2 millones', tipo='pago', titulo='pagar el arriendo', rep='MONTHLY', monto=2000000),
    # ---- Cumpleaños ----
    E('Cumpleaños · barra', 'Cumple de Amparito el 6 de junio', tipo='cumpleanos', titulo='amparito', fecha='2027-06-06', rep='YEARLY'),
    E('Cumpleaños · barra', 'Cumple de mamá el 15 de febrero', tipo='cumpleanos', fecha='2027-02-15', rep='YEARLY'),
    E('Cumpleaños · pantalla vacía', 'el cumpleaños de mi mamá es el 15 de febrero', tipo='cumpleanos', fecha='2027-02-15', rep='YEARLY'),
    # ---- Medicamentos ----
    E('Medicamentos · barra', 'Losartán todos los días a las 7', tipo='medicamento', titulo='losartán', hora='07:00', rep='DAILY'),
    E('Medicamentos · barra', 'Vitamina D todas las noches', tipo='medicamento', titulo='vitamina d', rep='DAILY'),
    E('Medicamentos · barra', 'Metformina cada 12 horas', tipo='medicamento', titulo='metformina', rep='HOURLY'),
    E('Medicamentos · pantalla vacía', 'tomar losartán todos los días a las 7 de la mañana', tipo='medicamento', titulo='losartán', hora='07:00', rep='DAILY'),
    # ---- Mi memoria / Personas ----
    E('Memoria · barra', 'La talla de zapatos de Sofía es 34', tipo='dato', titulo='zapatos'),
    E('Memoria · barra', 'Guarda a Pedro, plomero, 3001234567', tipo='contacto', titulo='pedro'),
    E('Memoria · barra', 'El pasaporte está en la caja fuerte', tipo='dato', titulo='pasaporte'),
    E('Memoria · pantalla vacía', 'las escrituras están en la caja fuerte', tipo='dato', titulo='escrituras'),
    E('Memoria · pantalla vacía', 'la talla de zapatos de Sofía es 34', tipo='dato', titulo='zapatos'),
    E('Memoria · pantalla vacía', 'llamar a mi hermano el viernes a las 5 pm', tipo='tarea', titulo='llamar a mi hermano', fecha='2026-12-18', hora='17:00'),
    E('Memoria · pantalla vacía', 'almuerzo con mi socia Laura el jueves a las 12', tipo='cita', titulo='almuerzo con mi socia laura', fecha='2026-12-17', hora='12:00'),
    E('Persona · pantalla vacía', 'llamar a Pedro el viernes a las 5 pm', tipo='tarea', titulo='llamar a pedro', fecha='2026-12-18', hora='17:00'),
    E('Memoria · pregunta', 'las llaves del carro están en el cajón', tipo='dato', titulo='llaves'),
    # ---- Mis viajes ----
    E('Viajes · barra', 'Quiero viajar a Cartagena el 20 de diciembre', accion='viaje', destino='Cartagena', ida='2026-12-20'),
    E('Viajes · barra', 'Viaje a Madrid del 5 al 12 de marzo, presupuesto 8 millones', accion='viaje', destino='Madrid', ida='2027-03-05', vuelta='2027-03-12', presupuesto='8000000'),
    E('Viajes · barra', 'Quiero viajar a Miami el 10 de junio', accion='viaje', destino='Miami', ida='2027-06-10'),
    # ---- Mis finanzas: fondos ----
    E('Fondos · barra', 'Pagar la cena de Navidad por 300 mil del fondo de cenas', tipo='pago', titulo='cena de navidad', monto=300000, bolsillo='Cenas', fecha='2026-12-14'),
    E('Fondos · barra', 'Pagar el regalo de mamá por 150 mil del fondo de regalos', tipo='pago', titulo='regalo de mamá', monto=150000, bolsillo='Regalos', fecha='2026-12-14'),
    E('Fondos · barra', 'Crea un fondo llamado Mascotas con 500 mil', accion='fondo', nombre='Mascotas', presupuesto='500000'),
    # ---- Mis finanzas: listas ----
    E('Listas · barra', 'Agrega leche a la lista del mercado', accion='lista', lista='Mercado', items=['leche']),
    E('Listas · ayuda', 'Agrega a la lista de mercado leche, comida de gato y queso.', accion='lista', lista='Mercado', items=['leche', 'comida de gato', 'queso']),
    E('Listas · barra', 'Agrega arroz y huevos a la lista del mercado', accion='lista', lista='Mercado', items=['arroz', 'huevos']),
    E('Listas · barra', 'Crea la lista Regalos de Navidad', accion='lista', usuario='limpio', lista='Regalos de Navidad', items=[]),
    E('Listas · ayuda', 'crea una lista de regalos de Navidad', accion='lista', usuario='limpio', lista='Regalos de Navidad', items=[]),
    E('Fondos · ayuda', 'crea un fondo llamado regalos con 1 millón', accion='fondo', usuario='limpio', nombre='Regalos', presupuesto='1000000'),
    E('Lista (una) · barra', 'Agrega pan y huevos', accion='lista', pista='lista:{regalos_l}', lista='Regalos de Navidad', items=['pan', 'huevos']),
    E('Lista (una) · barra', 'Agrega leche', accion='lista', pista='lista:{regalos_l}', lista='Regalos de Navidad', items=['leche']),
    E('Lista (una) · ayuda', 'agrega mamá y Roxana a la lista regalos de navidad', accion='lista', lista='Regalos de Navidad', items=['mamá', 'roxana']),
    E('Listas · ayuda', 'qué hay en la lista del mercado', accion='consultar'),
    # ---- Fondo (uno) ----
    E('Fondo (uno) · barra', 'Pagar el regalo de mamá por 150 mil del fondo de regalos', tipo='pago', monto=150000, bolsillo='Regalos'),
    # ---- Mercado y menú semanal ----
    E('Mercado · barra', 'Agrega arroz y huevos', accion='lista', pista='mercado', lista='Mercado', items=['arroz', 'huevos']),
    E('Mercado · lista · barra', 'Agrega leche y pan', accion='lista', pista='mercado', lista='Mercado', items=['leche', 'pan']),
    E('Mercado · lista · barra', 'Agrega arroz y huevos', accion='lista', pista='mercado', lista='Mercado', items=['arroz', 'huevos']),
    E('Mercado · barra', 'El lunes almuerzo pollo con arroz', accion='menu', pista='mercado', menu=[(0, 'almuerzo', 'Pollo con arroz')]),
    E('Menú semanal · barra', 'El lunes pollo con arroz', accion='menu', pista='menu', menu=[(0, 'almuerzo', 'Pollo con arroz')]),
    E('Menú semanal · barra', 'El martes de desayuno arepa con huevo', accion='menu', pista='menu', menu=[(1, 'desayuno', 'Arepa con huevo')]),
    E('Menú semanal · barra', 'El almuerzo del jueves es pescado', accion='menu', pista='menu', menu=[(3, 'almuerzo', 'Pescado')]),
    E('Menú semanal · barra', 'El sábado en el almuerzo sancocho', accion='menu', pista='menu', menu=[(5, 'almuerzo', 'Sancocho')]),
    E('Menú semanal · ayuda', 'el martes lentejas', accion='menu', pista='menu', menu=[(1, 'almuerzo', 'Lentejas')]),
]

# Cuadros de texto que NO pasan por la barra del asistente: se prueban aparte (ver test_ejemplos_registrados.py)
CUADROS = {
    'mercado_lista · «Agrega: medio kilo de queso»': ('medio kilo de queso', 'queso'),
}
# Montos que se ven como ejemplo en formularios («Ej. 500.000», «Ej. 8.000.000», «2.000.000», «150000»)
MONTOS_DE_FORMULARIO = {'500.000': 500000, '8.000.000': 8000000, '2.000.000': 2000000, '150000': 150000}
