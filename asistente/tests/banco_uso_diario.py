"""Banco de frases reales de uso diario (español de Colombia), escrito a partir de lo que de verdad dijeron Osvaldo y su esposa y de las
variaciones obvias: órdenes con recuérdame / recuerda / anota / graba / incluye / agrega / pon / avísame / guarda, cortesías, dictado informal.
Mide tipo, TÍTULO LIMPIO, fecha/hora/monto/repetición y que lo que ya existe se reconozca (no se duplique).
Ahora fijo: jueves 26 de noviembre de 2026, 2:30 p. m. (Bogotá). Contactos y agenda de ejemplo: ver preparar() + extras en el test."""


def C(frase, tipo, **campos):
    return {'bloque': {'cita': 'citas', 'tarea': 'pendientes', 'pago': 'pagos', 'cumpleanos': 'cumpleaños', 'medicamento': 'medicamentos'}.get(tipo, tipo),
            'f': frase, 'a': 'crear', 't': tipo, 'c': campos}


def K(frase, *subs):
    return {'bloque': 'consultas', 'f': frase, 'a': 'consultar', 's': list(subs)}


def E(frase):
    return {'bloque': 'cambios', 'f': frase, 'a': 'editar', 's': []}


def YA(frase, *subs):
    """Ya está guardado: se reconoce y se responde, sin proponer un duplicado."""
    return {'bloque': 'ya existe', 'f': frase, 'a': 'consultar', 's': list(subs)}


BANCO = [
    # ---- Cumpleaños que YA existen (Amparito, 6 de junio): no se duplican ----
    YA('recuérdame el cumple de Amparito', 'amparito', '6 de junio'),
    YA('recuerda cuando cumple años Amparito', 'amparito', '6 de junio'),
    YA('recuérdame el cumpleaños de Amparo', 'amparito', '6 de junio'),
    YA('anota el cumpleaños de Amparito el 6 de junio', 'ya tengo', '6 de junio'),
    YA('guarda el cumple de Amparito', '6 de junio'),
    YA('avísame el cumpleaños de Amparito', '6 de junio'),
    YA('incluye el cumpleaños de Amparito 6 de junio', 'ya tengo'),
    YA('agrega el cumple de Amparito', '6 de junio'),
    YA('graba el cumpleaños de Amparito', '6 de junio'),
    YA('pon el cumpleaños de Amparito el 6 de junio', 'ya tengo'),
    # ---- Cumpleaños nuevos: título desde la persona ----
    C('incluye el cumpleaños de Laura Gómez el 14 de marzo', 'cumpleanos', titulo='Cumpleaños de Laura Gómez', fecha='2027-03-14', rep='YEARLY'),
    C('recuérdame el cumple de Hernando el 3 de marzo', 'cumpleanos', titulo='Cumpleaños de Hernando', fecha='2027-03-03', rep='YEARLY'),
    C('agrega el cumpleaños de Marta el 20 de enero', 'cumpleanos', titulo='Cumpleaños de Marta', fecha='2027-01-20'),
    C('anota que el 15 de julio cumple años Sofía', 'cumpleanos', titulo='Cumpleaños de Sofía', fecha='2027-07-15'),
    C('el cumpleaños de Pedro es el 4 de mayo', 'cumpleanos', titulo='Cumpleaños de Pedro', fecha='2027-05-04'),
    C('apúntame el cumple de mi suegra el 2 de septiembre', 'cumpleanos', titulo='Cumpleaños de mi suegra', fecha='2027-09-02'),
    C('recuerda el cumpleaños de Mateo el 30 de noviembre', 'cumpleanos', titulo='Cumpleaños de Mateo', fecha='2026-11-30'),
    C('guarda el cumpleaños de Valentina el 9 de abril', 'cumpleanos', titulo='Cumpleaños de Valentina', fecha='2027-04-09'),
    C('avísame cuando cumpla años Ricardo el 21 de agosto', 'cumpleanos', titulo='Cumpleaños de Ricardo', fecha='2027-08-21'),
    C('pon el cumpleaños de Gabriel el 1 de octubre', 'cumpleanos', titulo='Cumpleaños de Gabriel', fecha='2027-10-01'),
    C('graba el cumple de Camila el 8 de febrero', 'cumpleanos', titulo='Cumpleaños de Camila', fecha='2027-02-08'),
    C('el aniversario de bodas es el 9 de octubre', 'cumpleanos', titulo='Aniversario de bodas', fecha='2027-10-09'),
    # ---- Citas ----
    C('graba una cita médica para el viernes a la 1', 'cita', titulo='Cita médica', fecha='2026-11-27', hora='13:00'),
    C('favor me agendas una cita para de odontología mañana a las 11', 'cita', titulo='Cita de odontología', fecha='2026-11-27', hora='11:00'),
    C('recuérdame la cita con el dentista el lunes a las 9', 'cita', titulo='Cita con el dentista', fecha='2026-11-30', hora='09:00'),
    C('anota reunión con Pedro el martes a las 3 de la tarde', 'cita', titulo='Reunión con Pedro', fecha='2026-12-01', hora='15:00'),
    C('agrega una cita con la ginecóloga el miércoles a las 8 de la mañana', 'cita', titulo='Cita con la ginecóloga', fecha='2026-12-02', hora='08:00'),
    C('pon una cita con el abogado mañana a las 10', 'cita', titulo='Cita con el abogado', fecha='2026-11-27', hora='10:00'),
    C('avísame de la reunión con el banco el viernes a las 2', 'cita', titulo='Reunión con el banco', fecha='2026-11-27', hora='14:00'),
    C('incluye una reunión con el equipo el lunes a las 8', 'cita', titulo='Reunión con el equipo', fecha='2026-11-30', hora='08:00'),
    C('tengo cita con el cardiólogo el sábado a las 9', 'cita', titulo='Cita con el cardiólogo', fecha='2026-11-28', hora='09:00'),
    C('me puedes anotar una cita con la dermatóloga el 3 de diciembre a las 4 de la tarde', 'cita', titulo='Cita con la dermatóloga', fecha='2026-12-03', hora='16:00'),
    C('por favor recuérdame que tengo examen de laboratorio mañana a las 7', 'cita', titulo='Examen de laboratorio', fecha='2026-11-27', hora='07:00'),
    C('agéndame un almuerzo con Laura el domingo a las 12', 'cita', titulo='Almuerzo con Laura', fecha='2026-11-29', hora='12:00'),
    C('guarda la cita del pediatra para el viernes a las 9 y media', 'cita', titulo='Cita del pediatra', fecha='2026-11-27', hora='09:30'),
    C('recuerda que el lunes tengo junta a las 8', 'cita', titulo='Junta', fecha='2026-11-30', hora='08:00'),
    C('cita con el oftalmólogo el 10 de diciembre a las 11 de la mañana', 'cita', titulo='Cita con el oftalmólogo', fecha='2026-12-10', hora='11:00'),
    C('graba una reunión con el contador mañana a las 4', 'cita', titulo='Reunión con el contador', fecha='2026-11-27', hora='16:00'),
    C('ponme una cita con el odontólogo pa mañana a las 3', 'cita', titulo='Cita con el odontólogo', fecha='2026-11-27', hora='15:00'),
    C('hola, quisiera que me anotes una cita con el dentista el lunes a las 9', 'cita', titulo='Cita con el dentista', fecha='2026-11-30', hora='09:00'),
    C('necesito agendar una cita médica para el jueves de la otra semana a las 3', 'cita', titulo='Cita médica', hora='15:00'),
    C('anótame una cita para control con el cardiólogo el martes a las 10', 'cita', titulo='Cita de control con el cardiólogo', fecha='2026-12-01', hora='10:00'),
    C('recuérdame la entrevista de trabajo el miércoles a las 2', 'cita', titulo='Entrevista de trabajo', fecha='2026-12-02', hora='14:00'),
    C('agenda clase de yoga todos los lunes a las 6 de la mañana', 'cita', titulo='Clase de yoga', rep='MO', hora='06:00'),
    # ---- Pendientes ----
    C('recuérdame llamar a Juan Carlos mañana', 'tarea', titulo='Llamar a Juan Carlos', fecha='2026-11-27'),
    C('anota comprar leche', 'tarea', titulo='Comprar leche'),
    C('apunta que tengo que sacar el carro del taller el lunes', 'tarea', titulo='Sacar el carro del taller', fecha='2026-11-30'),
    C('recuérdame enviar la propuesta a Camila el viernes', 'tarea', titulo='Enviar la propuesta a Camila', fecha='2026-11-27'),
    C('pon un recordatorio para llamar al plomero mañana', 'tarea', titulo='Llamar al plomero', fecha='2026-11-27'),
    C('graba tarea imprimir los contratos', 'tarea', titulo='Imprimir los contratos'),
    C('agrega a mis pendientes renovar la cédula', 'tarea', titulo='Renovar la cédula'),
    C('recuérdame regar las matas el sábado', 'tarea', titulo='Regar las matas', fecha='2026-11-28'),
    C('incluye comprar el regalo de Paula', 'tarea', titulo='Comprar el regalo de Paula'),
    C('no se me puede olvidar recoger a Sofía en el colegio mañana a las 2', 'tarea', titulo='Recoger a Sofía en el colegio', fecha='2026-11-27', hora='14:00'),
    C('recuerda llamar al banco el lunes', 'tarea', titulo='Llamar al banco', fecha='2026-11-30'),
    C('avísame que hay que revisar el correo de la DIAN mañana', 'tarea', titulo='Revisar el correo de la DIAN', fecha='2026-11-27'),
    C('guarda para mañana confirmar la reserva del restaurante', 'tarea', titulo='Confirmar la reserva del restaurante', fecha='2026-11-27'),
    C('por favor recuérdame mañana a las 5 llamar a mi hermana', 'tarea', titulo='Llamar a mi hermana', fecha='2026-11-27', hora='17:00'),
    C('ponme tarea de preparar la presentación para el lunes', 'tarea', titulo='Preparar la presentación', fecha='2026-11-30'),
    C('anótame pedir las cotizaciones del toldo', 'tarea', titulo='Pedir las cotizaciones del toldo'),
    # ---- Pagos ----
    C('recuérdame pagar la luz el 15 por 180 mil', 'pago', titulo='Pagar la luz', monto=180000, fecha='2026-12-15'),
    C('anota pagar el arriendo el 5 de cada mes', 'pago', titulo='Pagar el arriendo', rep='MONTHLY'),
    C('graba el pago de la tarjeta Visa el 20 por 800 mil', 'pago', titulo='Pago de la tarjeta Visa', monto=800000, fecha='2026-12-20'),
    C('agrega pagar el internet mañana', 'pago', titulo='Pagar el internet', fecha='2026-11-27'),
    C('pon pagar el seguro del carro el 3 de diciembre por 450 mil', 'pago', titulo='Pagar el seguro del carro', monto=450000, fecha='2026-12-03'),
    C('incluye el pago del colegio de Sofía el 10 de diciembre por 1.200.000', 'pago', titulo='Pago del colegio de Sofía', monto=1200000, fecha='2026-12-10'),
    C('avísame que debo pagar el predial el 30', 'pago', titulo='Pagar el predial', fecha='2026-11-30'),
    C('guarda el pago del gas el viernes por 60 mil', 'pago', titulo='Pago del gas', monto=60000, fecha='2026-11-27'),
    C('recuerda pagar la administración el 8 por 350 mil', 'pago', titulo='Pagar la administración', monto=350000, fecha='2026-12-08'),
    C('por favor recuérdame pagar el celular mañana', 'pago', titulo='Pagar el celular', fecha='2026-11-27'),
    C('anótame pagar la nómina el 30 de noviembre', 'pago', titulo='Pagar la nómina', fecha='2026-11-30'),
    # ---- Medicamentos ----
    C('recuérdame tomar losartán todos los días a las 8 de la mañana', 'medicamento', titulo='Tomar losartán', rep='DAILY', hora='08:00'),
    C('anota que tengo que tomar metformina a las 7 de la noche', 'medicamento', titulo='Tomar metformina', hora='19:00'),
    C('grábame un recordatorio para tomar la pastilla de la tiroides a las 6 de la mañana', 'medicamento', titulo='Tomar la pastilla de la tiroides', hora='06:00'),
    C('avísame de tomar la insulina a las 9 de la noche', 'medicamento', titulo='Tomar la insulina', hora='21:00'),
    C('pon recordatorio de tomar omeprazol cada mañana', 'medicamento', titulo='Tomar omeprazol'),

    # ---- Imperativos "en segunda persona" (paga, toma, llama, compra, lleva…): el título queda en infinitivo, sin la orden ----
    C('Paga la tarjeta de crédito pasado mañana', 'pago', titulo='Pagar la tarjeta de crédito', fecha='2026-11-28'),
    C('paga el arriendo el 5', 'pago', titulo='Pagar el arriendo', fecha='2026-12-05'),
    C('págame la luz mañana', 'pago', titulo='Pagar la luz', fecha='2026-11-27'),
    C('paga el internet el viernes por 90 mil', 'pago', titulo='Pagar el internet', fecha='2026-11-27', monto=90000),
    C('pagas el gas el lunes', 'pago', titulo='Pagar el gas', fecha='2026-11-30'),
    C('llama a Juan Carlos mañana', 'tarea', titulo='Llamar a Juan Carlos', fecha='2026-11-27'),
    C('llámame al contador el lunes', 'tarea', titulo='Llamar al contador', fecha='2026-11-30'),
    C('compra leche mañana', 'tarea', titulo='Comprar leche', fecha='2026-11-27'),
    C('compra el regalo de mi mamá el sábado', 'tarea', titulo='Comprar el regalo de mi mamá', fecha='2026-11-28'),
    C('lleva el carro al taller el martes', 'tarea', titulo='Llevar el carro al taller', fecha='2026-12-01'),
    C('lleva a Sofía al médico el viernes a las 3', 'tarea', titulo='Llevar a Sofía al médico', fecha='2026-11-27', hora='15:00'),
    C('toma la pastilla de la tiroides a las 6 de la mañana', 'medicamento', titulo='Tomar la pastilla de la tiroides', hora='06:00'),
    C('toma losartán todos los días a las 8 de la mañana', 'medicamento', titulo='Tomar losartán', rep='DAILY', hora='08:00'),
    C('tómate la vitamina D a las 7 de la noche', 'medicamento', titulo='Tomar la vitamina D', hora='19:00'),
    C('renueva el seguro antes del 30 de diciembre', 'tarea', titulo='Renovar el seguro'),
    C('envía la factura al cliente el lunes', 'tarea', titulo='Enviar la factura al cliente', fecha='2026-11-30'),
    C('revisa el correo del banco mañana', 'tarea', titulo='Revisar el correo del banco', fecha='2026-11-27'),
    C('recoge a los niños el viernes a las 12', 'tarea', titulo='Recoger a los niños', fecha='2026-11-27', hora='12:00'),
    C('saca la basura mañana a las 7', 'tarea', titulo='Sacar la basura', fecha='2026-11-27', hora='07:00'),
    C('entrega el informe el jueves de la otra semana', 'tarea', titulo='Entregar el informe'),
    # ---- Los ejemplos que muestra la barra de cada pantalla (si da Enter vacío se usa uno: tienen que entenderse perfecto) ----
    C('Pagar la tarjeta el 25 por 1 millón', 'pago', titulo='Pagar la tarjeta', fecha='2026-12-25', monto=1000000),
    C('Pagar el arriendo el 5 de cada mes', 'pago', titulo='Pagar el arriendo', rep='MONTHLY'),
    C('Pagar la luz el 12 por 80 mil', 'pago', titulo='Pagar la luz', fecha='2026-12-12', monto=80000),
    C('Pagar la luz el 25 por 80 mil', 'pago', titulo='Pagar la luz', fecha='2026-12-25', monto=80000),
    YA('Cumpleaños de mamá el 15 de febrero', 'ya tengo', '15 de febrero'),
    YA('Cumple de mamá el 15 de febrero', 'ya tengo', '15 de febrero'),
    C('Dentista mañana a las 3 p. m.', 'cita', titulo='Dentista', fecha='2026-11-27', hora='15:00'),
    C('Junta con Carlos el lunes a las 9', 'cita', titulo='Junta con Carlos', fecha='2026-11-30', hora='09:00'),
    C('Cita médica el viernes a las 10', 'cita', titulo='Cita médica', fecha='2026-11-27', hora='10:00'),
    C('Losartán todos los días a las 7', 'medicamento', titulo='Losartán', rep='DAILY', hora='07:00'),
    C('Losartán todos los días a las 7 a. m.', 'medicamento', titulo='Losartán', rep='DAILY', hora='07:00'),
    C('Vitamina D todas las noches a las 8', 'medicamento', titulo='Vitamina D', rep='DAILY', hora='20:00'),
    C('Vitamina D todas las noches', 'medicamento', titulo='Vitamina D', rep='DAILY'),
    C('Metformina cada 12 horas', 'medicamento', titulo='Metformina'),
    C('Llamar al plomero el viernes', 'tarea', titulo='Llamar al plomero', fecha='2026-11-27'),
    C('Comprar pan', 'tarea', titulo='Comprar pan'),
    C('Renovar el seguro antes del 30', 'tarea', titulo='Renovar el seguro'),
    # ---- Consultas ----
    K('qué tengo mañana', 'dentista'),
    K('cuándo es mi próxima cita', 'junta'),
    K('cuándo es mi próxima cita con el dentista', 'dentista'),
    K('qué pagos tengo en diciembre', 'arriendo'),
    K('cuánto debo este mes', '$'),
    K('cuándo cumple Amparito', '6 de junio'),
    K('cuándo es el cumpleaños de Amparito', '6 de junio'),
    K('qué cumpleaños vienen', 'carlos'),
    K('dónde dejé el pasaporte', 'caja fuerte'),
    K('qué me falta por hacer', 'banco'),
    K('tengo algo el lunes', 'equipo'),
    K('dime cuál es mi próxima cita', 'junta'),
    K('qué tengo hoy', 'junta'),
    K('qué tengo con el contador', 'contador'),
    K('a qué hora es la junta', 'junta'),
    # ---- Cambios sobre lo guardado ----
    E('cancela la cita con el dentista'),
    E('pasa la reunión con el contador para el jueves'),
    E('ya llamé al banco'),
    E('ya pagué el recibo de la luz'),
]


# SELLADO: frases escritas DESPUÉS de cerrar los fallos del banco de arriba, sin ajustar nada contra ellas: miden el acierto real
SELLADO = [
    C('recuérdame llevar el carro a la revisión técnico mecánica el 12 de diciembre', 'tarea', titulo='Llevar el carro a la revisión técnico mecánica', fecha='2026-12-12'),
    C('graba que mañana tengo reunión de padres a las 7 de la noche', 'cita', titulo='Reunión de padres', fecha='2026-11-27', hora='19:00'),
    C('apunta cita con el psicólogo el jueves 3 de diciembre a las 5', 'cita', titulo='Cita con el psicólogo', fecha='2026-12-03', hora='17:00'),
    C('avísame el lunes que tengo que renovar el pase', 'tarea', titulo='Renovar el pase', fecha='2026-11-30'),
    C('incluye pagar la cuota del gimnasio el 1 de diciembre por 120 mil', 'pago', titulo='Pagar la cuota del gimnasio', monto=120000, fecha='2026-12-01'),
    C('pon el cumpleaños de Andrés Felipe el 17 de enero', 'cumpleanos', titulo='Cumpleaños de Andrés Felipe', fecha='2027-01-17'),
    C('recuérdame tomar vitaminas todos los días a las 7 de la mañana', 'medicamento', titulo='Tomar vitaminas', hora='07:00'),
    C('agéndame peluquería el sábado a las 10', 'cita', titulo='Peluquería', fecha='2026-11-28', hora='10:00'),
    C('anota la clase de inglés los martes y jueves a las 6 de la tarde', 'cita', titulo='Clase de inglés', rep='TU', hora='18:00'),
    C('guarda que mañana hay que llevar la maleta al taller', 'tarea', titulo='Llevar la maleta al taller', fecha='2026-11-27'),
    C('por favor agrega una reunión con la junta el viernes a las 8', 'cita', titulo='Reunión con la junta', fecha='2026-11-27', hora='08:00'),
    C('registra el pago del soat el 15 de diciembre por 520 mil', 'pago', titulo='Pago del soat', monto=520000, fecha='2026-12-15'),
    C('me recuerdas pagar el gas el viernes', 'pago', titulo='Pagar el gas', fecha='2026-11-27'),
    C('recuerda llamar a la tía Marta mañana a las 6 de la tarde', 'tarea', titulo='Llamar a la tía Marta', fecha='2026-11-27', hora='18:00'),
    C('anótame cita con el fisioterapeuta el martes a las 4', 'cita', titulo='Cita con el fisioterapeuta', fecha='2026-12-01', hora='16:00'),
    C('incluye el cumple de mi hermano el 25 de abril', 'cumpleanos', titulo='Cumpleaños de mi hermano', fecha='2027-04-25'),
    C('agenda vacuna de la gripe el viernes a las 9', 'cita', titulo='Vacuna de la gripe', fecha='2026-11-27', hora='09:00'),
    C('pon recordatorio de pagar la tarjeta el 25', 'pago', titulo='Pagar la tarjeta', fecha='2026-12-25'),
    C('graba un recordatorio para el viernes: llamar al contador', 'tarea', titulo='Llamar al contador', fecha='2026-11-27'),
    C('avísame de la cita con el notario el lunes a las 3', 'cita', titulo='Cita con el notario', fecha='2026-11-30', hora='15:00'),
    C('hay que comprar el regalo de mi mamá', 'tarea', titulo='Comprar el regalo de mi mamá'),
    C('recordatorio: pagar el recibo del agua mañana', 'pago', titulo='Pagar el recibo del agua', fecha='2026-11-27'),
    C('apunta la reunión con Valentina el miércoles a las 11 y media', 'cita', titulo='Reunión con Valentina', fecha='2026-12-02', hora='11:30'),
    C('graba tomar acetaminofén a las 2 de la tarde', 'medicamento', titulo='Tomar acetaminofén', hora='14:00'),
    C('incluye el aniversario de mis papás el 12 de junio', 'cumpleanos', titulo='Aniversario de mis papás', fecha='2027-06-12'),
    YA('recuérdame el cumpleaños de Carlos', '16 de diciembre'),
    YA('anota el cumple de mi mamá', '5 de enero'),
    YA('guarda el cumpleaños de Amparito el 7 de junio', '6 de junio', 'pasa'),
    K('cuándo cumple años Carlos', '16 de diciembre'),
    K('tengo algo el martes', 'contador'),
    K('qué cumpleaños hay en diciembre', 'carlos'),
    K('cuándo es mi cita con el dentista', 'dentista'),
    K('dime qué pagos tengo en diciembre', 'arriendo'),
    E('mueve la junta directiva para mañana'),
    E('borra la cita del dentista'),
]
