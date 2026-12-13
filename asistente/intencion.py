"""Reglas de palabras clave: ¿crear o consultar?, y el tipo. Mismo patrón de entender() de AcompañApp, en Python."""
import re

from .estado_pago import es_gasto_hecho

TIPOS = ['cita', 'tarea', 'pago', 'cumpleanos', 'medicamento', 'dato', 'enlace']

CONSULTA = re.compile(r'^(?:(?:y|oye|oiga|dime|me dices|me puedes decir|me podrias decir|sabes|por favor|quisiera saber|quiero saber|necesito saber|una pregunta|a ver) )*(?:que tengo|que hay|que me toca|tengo algo|tengo pendiente|que tengo pendiente|'
                      r'cuales son|cual es|cual era|cuales eran|cuando es|cuando son|cuando tengo|cuando era|cuando cumple|cuanto debo|cuanto tengo que pagar|'
                      r'donde deje|donde estan|donde esta|donde guarde|que habia guardado|que guarde|que pagos|mis pagos|mis pendientes|mis citas|'
                      r'mis gastos|los gastos|gastos de|gastos en|gastos del|en que gaste|en que he gastado|en que gastamos|total de (?:mis )?gastos|suma(?:me)? (?:mis |los )?gastos|muestrame (?:mis |los )?gastos|que se de|que sabes de|que sabemos de|que le gusta a|que le gusta al|que tengo con|que tengo pendiente con|que me falta|que vence|que se vence|a que hora|que dia es|mi agenda|mi dia|como tengo|que cumpleanos|quien cumple|resumen)\b')
CREAR = re.compile(r'\b(recuerdame|recuerdeme|recordarme|me recuerdas|me recuerda|recordar|no me dejes olvidar|no se me puede olvidar|no me puedo olvidar|que no se me olvide|'
                   r'agenda|agendame|agendar|programa|programame|anota|anotame|apunta|apuntame|guarda|guardame|pon|ponme|crea|agrega|incluye|incluyeme|anade|anademe|'
                   r'tengo que|tengo|debo|hay que|necesito|quiero)\b')
PAGO = re.compile(r'\b(liquidar|nomina|girar|giro|pagar|pago|pagos|pagarle|abonar|abono|consignar|consignarle|transferir|transferirle|factura|recibo|cuota|tarjeta|arriendo|'
                  r'administracion|predial|impuesto|matricula|pension|servicios publicos|la luz|el agua|el gas|internet|le debo(?! \w+(?:ar|er|ir)\b)|debo(?! \w+(?:ar|er|ir)\b)|deuda|prestamo|'
                  r'credito|seguro|soat|netflix|suscripcion)\b')
CUMPLE = re.compile(r'\b(cumpleanos|cumple|cumpla|cumples|cumplen|aniversario|natalicio)\b')
MEDICAMENTO = re.compile(r'\b(tomar(?:me)?|tomarse|tome)\b.*\b(pastilla\w*|capsula\w*|jarabe|gotas|medicamento\w*|remedio\w*|dosis|'
                         r'losartan|metformina|insulina|omeprazol|acetaminofen|ibuprofeno|levotiroxina|atorvastatina|vitaminas?|suplementos?|antibiotico|antihistaminico|pastas|aspirina|loratadina)\b|\b(pastilla|medicamento|remedio)s? (?:de|del|para)\b')
CITA = re.compile(r'\b(cita|reunion|junta|consulta|odontolog\w*|medic[oa]|doctor[a]?|dentista|almuerzo con|cena con|desayuno con|comida con|cafe con|'
                  r'entrevista|clase|evento|concierto|vuelo|partido|misa|boda|matrimonio|bautizo|grado|graduacion|fiesta|reservacion|reserva|'
                  r'webinar|llamada con|videollamada|zoom|meet|teams|examen|control|sesion|masaje|desayuno|cena|almuerzo|turno|visita|audiencia|presentacion|charla|'
                  r'entrenamiento|partida|revision|llamada|instalacion|taller|seminario|conferencia|terapia|fisioterapia|vacuna|peluqueria|corte de pelo|manicure|encuentro|asamblea|cafe)\b')
ENLACE = re.compile(r'(https?://\S+|www\.\S+)')
DATO = re.compile(r'\b(esta|estan|queda|quedan|guarde|deje|la clave|el codigo|la contrasena|el numero de|(?:mi|su|el|la) (?:numero|cuenta|cedula|pin|usuario|placa|talla|clave|codigo|contrasena|correo|email|telefono|celular|direccion|whatsapp)\b|numero de (?:cuenta|cedula|telefono|celular|serie|poliza)|la placa|la talla|le gusta|le gustan|'
                  r'es alergic\w*|prefiere|su talla)\b')
# Un medicamento nombrado a secas con su horario o frecuencia ("Losartán todos los días a las 7", "Metformina cada 12 horas")
DROGA_SOLA = re.compile(r'^(?:losartan|metformina|insulina|omeprazol|acetaminofen|ibuprofeno|levotiroxina|atorvastatina|vitaminas?(?: \w)?|suplementos?|antibiotico|antihistaminico|aspirina|loratadina|pastillas?|jarabe|gotas)\b')
VERBOS_TAREA = re.compile(r'\b(llevarle|llevar|enviarle|entregarle|pasarle|devolverle|estudiar|pedir|cotizar|imprimir|cargar|redactar|descargar|cerrar|apagar|regar|tramitar|solicitar|felicitar|preparar|cuadrar|llamar|llamarle|comprar|enviar|mandar|escribir|escribirle|revisar|recoger|llevar|traer|buscar|devolver|confirmar|'
                          r'preguntar|reservar|renovar|cancelar|sacar|hacer|preparar|organizar|limpiar|arreglar|terminar|entregar|firmar|imprimir)\b')


# Una pregunta sobre lo propio se CONSULTA, nunca crea un registro. Por voz no llegan los "¿?", así que se reconoce por la forma:
# empieza con una palabra de pregunta, o con "debo / tengo / hay / me toca / me falta" seguida de algo indefinido ("algo", "citas", "pendientes").
TIEMPO_INICIAL = re.compile(r'^(?:(?:y|listo|bueno|ok|okay|vale|perfecto|dale|claro|gracias|oye|oiga|dime|me dices|me puedes decir|me podrias decir|sabes|a ver|entonces|pues|por favor|una pregunta|quiero saber|quisiera saber|necesito saber)\s+)*'
                            r'(?:(?:hoy|manana|pasado manana|esta semana|la proxima semana|este mes|esta noche|esta tarde|esta manana|ahora|'
                            r'el (?:proximo )?(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)|este (?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)|'
                            r'el \d{1,2}(?: de \w+)?|el dia \d{1,2}(?: de \w+)?|en \w+ dias|para (?:hoy|manana|el \w+))\s+)*')
PALABRA_PREGUNTA = re.compile(r'^(?:que|cual|cuales|cuando|cuanto|cuantos|cuanta|cuantas|donde|quien|quienes|como (?:esta|estan|voy|tengo|va|es que|se llama|se llamaba|se llamaban)|a que hora|hay(?! que)|habra|'
                              r'existe|alguien|algun|alguna|ya pague|ya esta|esta pagad\w+|vence|vencen|se vence|'
                              r'es verdad|sera que|tengo algo|tengo alguna|tengo algun|estoy (?:libre|disponible|ocupad\w+)|estare (?:libre|disponible|ocupad\w+)|tengo (?:libre|hueco|espacio|tiempo))\b')
VERBO_PROPIO = re.compile(r'^(?:debo|tengo|tendre|tendria|toca|me toca|me tocan|me falta|me faltan|me queda|me quedan|hay|voy a tener)\b')
INDEFINIDO = re.compile(r'\b(algo|alguna|algun|algunos|algunas|nada|ningun\w*|cuanto|cuantos|cuantas|pendientes|vencimientos|citas|pagos|cuentas|facturas|reuniones|'
                        r'eventos|compromisos|tareas|cosas|hueco|huecos|espacio|tiempo libre)\b')
EMPIEZA_ACCION = re.compile(r'^(?:avisame|avisa|recuerda|graba|grabame|registra|registrame|incluye|incluyeme|anade|anademe|recuerdame|recuerdeme|recordarme|recordar|agenda|agendame|anota|anotame|apunta|apuntame|guarda|guardame|pon|ponme|crea|agrega|programa|programame|'
                            r'que no se me olvide|que no se me pase|que no se me vaya a pasar|no vaya a ser que se me pase|no se me puede pasar|no se te olvide|no se te vaya a olvidar|que me recuerden|no me dejes|necesito que|quiero que|quiero (?:pagar|llamar|comprar|ir))\b')


PREFIJO_ORDEN = re.compile(r'^(?:(?:por favor|favor|porfa|hola|oye|incluye|incluyeme|anade|anademe|recuerda|graba|grabame|registra|registrame|avisame|avisa|me avisas|me anotas|me agendas|me recuerdas|me guardas|me apuntas|recuerdame|recuerdeme|acuerdame|recordarme|recordar|me recuerdas|agendame|anotame|apuntame|ponme|pon|anota|apunta|guarda|crea|agrega|no me dejes olvidar|que no se me olvide|'
                           r'no se me puede olvidar|tengo que|debo|hay que|necesito|quiero|un recordatorio para|recordatorio para|un recordatorio de|recordatorio de|recordatorio)\s+(?:que\s+)?)+')


ACCION_EN_FRASE = re.compile(r'\b(grabame|registrame|incluyeme|ponme|ponlo|ponla|recuerdame|recuerdamelo|acuerdame|anotame|anotalo|guardame|guardalo|agendame|avisame|apuntame)\b')


def es_pregunta_propia(t):
    """¿Es una pregunta ("mañana debo pagar algo", "tengo citas el viernes", "qué me falta hacer") y no una orden de guardar?"""
    q = TIEMPO_INICIAL.sub('', t).strip()
    if ACCION_EN_FRASE.search(t):
        return False
    if EMPIEZA_ACCION.match(q) or EMPIEZA_ACCION.match(t):
        return False
    if re.match(r'^(?:se )?(?:vence|vencen)\b', q) and re.search(r'\d|\bmil\b|\bmillon', q):
        return False  # "se vence el SOAT el 3 de enero y son 520 mil" es un dato, no una pregunta
    if re.match(r'^(?:me )?(?:acuerdas|recuerdas|puedes recordar|ayudas a recordar|ayudame a recordar|puedes decir|dices)\s+(?=(?:donde|cuando|que|cual|cuanto|quien))', q):
        return True
    if PALABRA_PREGUNTA.match(q):
        return True
    if VERBO_PROPIO.match(q):
        # "debo pagar la luz el 15" crea; "debo pagar algo mañana" pregunta. "tengo que llamar…" crea siempre.
        if re.match(r'^(?:tengo|debo|hay) que\b', q):
            return bool(re.search(r'\b(algo|alguna|algun\w*|nada|ningun\w*)\b', q))
        return bool(INDEFINIDO.search(q)) or bool(re.match(r'^(?:tengo|hay) cumpleanos(?! (?:de|del)\b)', q))
    return False


def intencion(t, tiene_fecha=False, tiene_monto=False):
    """t = frase compacta (normalizada). Devuelve (accion, tipo o None)."""
    if ENLACE.search(t):
        return 'crear', 'enlace'
    if CONSULTA.search(t) and not re.match(r'^(recuerdame|agenda|anota|apunta|guarda)\b', t) and not ACCION_EN_FRASE.search(t):
        return 'consultar', None
    if es_pregunta_propia(t):
        return 'consultar', None
    if re.match(r'^(?:oye )?(?:guardame|anotame|anota|apunta|guarda)\s+(?:este |ese |el )?(?:dato|dato que)\b', t):
        return 'crear', 'dato'
    if re.search(r'\b(tecnico|tecnica|mecanico|plomero|electricista)\b.*\b(vuelve|volvia|viene|vendra|llega|pasa|pasara)\b', t):
        return 'crear', 'cita'
    q = PREFIJO_ORDEN.sub('', t).strip()
    q = PREFIJO_ORDEN.sub('', TIEMPO_INICIAL.sub('', q)).strip() or q  # "acuérdame que mañana debo enviar…" → "enviar…"
    primera = q.split(' ', 1)[0] if q else ''
    # "Tarea: …" y "recuérdame <verbo de tarea> …": lo que cuenta es el verbo, no los sustantivos que lo acompañan
    # ("confirmar asistencia a la boda" es una tarea, no una cita; "imprimir los tiquetes del vuelo" tampoco)
    if re.match(r'^(tarea|pendiente|por hacer)\b', t) or re.match(r'^(tarea|pendiente)\b', q) or re.search(r'\b(una tarea|tarea para|tarea de)\b', t):
        return 'crear', 'tarea'
    if re.match(r'^cancelar\b', q) and re.search(r'\b(arriendo|cuota|factura|recibo|deuda|predial|impuesto|administracion|pension|matricula|servicios publicos)\b', t):
        return 'crear', 'pago'
    if re.match(r'^(pagar|pagale|pagales|pagame|pagarle|pago|paga|abonar|abonale|abonarle|consigna|consignale|consignarle|transfiere|transferile|gira|girale|deposita|depositale|consignar|transferir|girar|liquidar|cancelar la cuota)\b', q) and (PAGO.search(t) or tiene_monto):
        return 'crear', 'pago'
    if es_gasto_hecho(q, tiene_fecha, tiene_monto):
        return 'crear', 'pago'  # "gasté 120.000 en el restaurante", "pagué la luz", "restaurante 120000"
    if tiene_monto and re.match(r'^(cobrar|cobrarle|cobrales|pasale|mandar|mandarle|enviar|enviarle|pasarle|girar|girarle|depositar|depositarle|prestar|prestarle|darle|dar|entregarle)\b', q):
        return 'crear', 'pago'
    if re.match(r'^(?:ya )?(?:quede|quedamos|quedo|quedaron|acordamos|acorde)\b.*\b(?:con|en|de)\b', t) and re.search(r'\b(almorzar|cenar|desayunar|tomar cafe|tomarnos|ver|verme|vernos|verlo|verla|reunir|reunirnos|encontrar|encontrarnos|juntar|juntarnos|cita)\b', t):
        return 'crear', 'cita'
    if VERBOS_TAREA.match(q) and not re.match(r'^(llamar|llama)\b.*\b(con|a las)\b.*\b(cita|reunion)\b', q) and not re.search(r'\bcumpleanos\b', t):
        return 'crear', 'tarea'
    if re.match(r'^(cita|reunion|junta|consulta|entrevista|audiencia|vuelo)\b', t):
        return 'crear', 'cita'
    if re.search(r'\b(cumpleanos|cumple|cumpla|cumplen)\b', t) or (re.search(r'\b(aniversario|natalicio)\b', t) and not VERBOS_TAREA.search(t)):
        return 'crear', 'cumpleanos'
    if MEDICAMENTO.search(t):
        return 'crear', 'medicamento'
    if DROGA_SOLA.match(q) and (tiene_fecha or re.search(r'\b(cada|todos|todas|diari\w*|\d+ (?:horas|dias)|a las|noche|manana|tarde)\b', t)):
        return 'crear', 'medicamento'
    if PAGO.search(t) or (tiene_monto and re.search(r'\b(debo|deber|cobrar|pagar|pago)\b', t)):
        return 'crear', 'pago'
    if CITA.search(t):
        return 'crear', 'cita'
    if re.match(r'^(agenda|agendame|agendar|programa|programame|pon en la agenda|ponme|apartame|reservame|reserva)\b', t) and tiene_fecha:
        return 'crear', 'cita'
    if VERBOS_TAREA.search(t):
        return 'crear', 'tarea'
    if DATO.search(t) and not tiene_fecha:
        return 'crear', 'dato'
    if tiene_fecha:
        return 'crear', 'tarea'
    if CREAR.search(t):
        return 'crear', None
    return 'no_entendido', None
