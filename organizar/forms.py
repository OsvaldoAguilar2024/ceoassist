from datetime import datetime
from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from asistente.textos import rrule_en_palabras

from asistente.conceptos import OPCIONES as CONCEPTOS
from asistente.dinero import OPCIONES as MONEDAS, leer, numero

from .models import Bolsillo, Contacto, Cosa, Enlace, ItemLista, Lista, Registro, Viaje, zona

CLASE = ('bg-gray-50 border border-gray-300 text-gray-900 text-sm rounded-lg focus:ring-primary-500 focus:border-primary-500 '
         'block w-full p-2.5 dark:bg-gray-700 dark:border-gray-600 dark:text-white')
REPETICIONES = [('', 'No se repite'), ('FREQ=DAILY', 'Todos los días'), ('FREQ=WEEKLY', 'Cada semana'),
                ('FREQ=WEEKLY;INTERVAL=2', 'Cada quince días'), ('FREQ=MONTHLY', 'Cada mes (mismo día)'), ('FREQ=YEARLY', 'Cada año')]
AVISOS = [(0, 'A la hora'), (15, '15 minutos antes'), (30, '30 minutos antes'), (60, '1 hora antes'), (120, '2 horas antes'),
          (1440, '1 día antes'), (2880, '2 días antes'), (10080, '1 semana antes')]


class Estilo:
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            w = f.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs['class'] = 'casilla'
            elif isinstance(w, forms.CheckboxSelectMultiple):
                w.attrs['class'] = 'casilla'
            else:
                w.attrs['class'] = CLASE


class MontoField(forms.DecimalField):
    """Monto como lo escribe y lo lee la persona: "500.000" en pesos, no "500000.00"."""
    moneda = None

    def to_python(self, value):
        if value in self.empty_values:
            return None
        d = leer(value)
        if d is None:
            raise forms.ValidationError('Escribe solo el monto, por ejemplo 500.000.', code='invalid')
        return d

    def prepare_value(self, value):
        return numero(value, self.moneda) if isinstance(value, (int, float, Decimal)) else value


class RegistroForm(Estilo, forms.ModelForm):
    estado = forms.ChoiceField(label='Estado (solo pagos)', choices=[('por_pagar', 'Por pagar (te aviso)'), ('pagado', 'Ya lo pagué')], required=False,
                               help_text='«Ya lo pagué» guarda el gasto con la fecha de hoy y lo descuenta del bolsillo.')
    monto = MontoField(label='Monto', required=False, max_digits=14, decimal_places=2,
                       widget=forms.TextInput(attrs={'inputmode': 'decimal', 'autocomplete': 'off', 'placeholder': 'Ej. 500.000'}))
    field_order = ['tipo', 'estado', 'titulo', 'fecha', 'hora', 'repeticion', 'aviso_antes', 'avisar', 'monto', 'concepto', 'bolsillo', 'fecha_limite', 'nota']
    fecha = forms.DateField(label='Fecha', required=False, widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    hora = forms.TimeField(label='Hora', required=False, widget=forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'))
    repeticion = forms.ChoiceField(label='Repetición', choices=REPETICIONES, required=False)
    aviso_antes = forms.TypedChoiceField(label='Avisarme', choices=AVISOS, coerce=int, initial=0)
    concepto = forms.ChoiceField(label='Concepto del gasto (solo pagos)', choices=[('', 'Automático')] + CONCEPTOS, required=False)

    class Meta:
        model = Registro
        fields = ['tipo', 'titulo', 'fecha', 'hora', 'repeticion', 'aviso_antes', 'avisar', 'monto', 'concepto', 'bolsillo', 'fecha_limite', 'nota']
        widgets = {'fecha_limite': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'), 'nota': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *a, usuario=None, **k):
        super().__init__(*a, **k)
        self.usuario = usuario
        self.pagado = False
        self.fields['bolsillo'].queryset = Bolsillo.objects.filter(usuario=usuario, archivado=False) if usuario else Bolsillo.objects.none()
        self.fields['bolsillo'].empty_label = 'Ninguno'
        self.fields['bolsillo'].label = 'Bolsillo (solo pagos)'
        self.fields['monto'].moneda = getattr(usuario, 'moneda', None)
        r = self.instance
        self.initial.setdefault('estado', 'pagado' if (r and r.pk and r.tipo == 'pago' and r.hecho_en and not r.repeticion) else 'por_pagar')
        if r and r.repeticion and r.repeticion not in dict(REPETICIONES):
            self.fields['repeticion'].choices = REPETICIONES + [(r.repeticion, rrule_en_palabras(r.repeticion).capitalize())]
        if r and r.aviso_antes not in dict(AVISOS):
            self.fields['aviso_antes'].choices = AVISOS + [(r.aviso_antes, f'{r.aviso_antes} minutos antes')]
        if r and r.pk and r.inicio:
            local = timezone.localtime(r.inicio, zona(usuario))
            self.initial['fecha'] = local.date()
            self.initial['hora'] = None if r.todo_el_dia else local.time()

    def clean(self):
        c = super().clean()
        self.pagado = c.get('tipo') == 'pago' and c.get('estado') == 'pagado'
        if self.pagado:  # un gasto que ya ocurrió: fecha de hoy si no hay, sin hora, repetición ni avisos
            if not c.get('fecha'):
                c['fecha'] = timezone.localtime(timezone.now(), zona(self.usuario)).date()
            hoy = timezone.localtime(timezone.now(), zona(self.usuario)).date()
            if c['fecha'] > hoy:  # un gasto que ya se hizo nunca queda en el futuro
                c['fecha'] = hoy
            c['hora'], c['repeticion'], c['aviso_antes'], c['avisar'] = None, '', 0, False
            c['fecha_limite'] = None
        if c.get('repeticion') and not c.get('fecha'):
            self.add_error('fecha', 'Para repetir hace falta la primera fecha.')
        return c

    def _post_clean(self):
        # Fecha y hora se combinan en `inicio` antes de que el modelo valide (si no, la
        # validación de "repetir sin fecha" apunta a un campo que el formulario no tiene).
        cd = getattr(self, 'cleaned_data', {})
        f, h = cd.get('fecha'), cd.get('hora')
        r = self.instance
        r.usuario = self.usuario
        r.todo_el_dia = bool(f and not h)
        r.inicio = datetime.combine(f, h or datetime.min.time(), tzinfo=zona(self.usuario)) if f else None
        super()._post_clean()

    def _update_errors(self, errors):
        # Los errores del modelo sobre `inicio` se muestran en el campo Fecha.
        d = getattr(errors, 'error_dict', None)
        if d and 'inicio' in d:
            d.setdefault('fecha', [])
            if not self.has_error('fecha'):
                d['fecha'] += d['inicio']
            del d['inicio']
            if not d['fecha']:
                del d['fecha']
            if not d:
                return
        super()._update_errors(errors)

    def save(self, commit=True):
        r = super().save(commit=False)
        r.repeticion = self.cleaned_data.get('repeticion') or ''
        if r.tipo == 'pago':
            if self.pagado:
                r.hecho_en = r.hecho_en or timezone.now()
                r.avisar, r.aviso_antes, r.repeticion = False, 0, ''
            elif r.hecho_en and not r.repeticion:
                r.hecho_en = None  # lo volvió a poner por pagar
            from . import finanzas
            previo = r.concepto or finanzas.concepto_para(self.usuario, r.titulo)
            elegido = self.cleaned_data.get('concepto') or previo or 'otros'
            if self.cleaned_data.get('concepto') and elegido != previo:
                finanzas.aprender(self.usuario, r.titulo, elegido)  # la corrección se recuerda para pagos parecidos
            r.concepto = elegido
        else:
            r.concepto, r.bolsillo = '', None
        if not r.pk:
            r.origen = 'manual'
        if commit:
            r.save()
            self.save_m2m()
            if r.tipo == 'pago' and self.pagado and r.bolsillo_id:
                from . import finanzas
                self.aviso_bolsillo = finanzas.revisar_bolsillo(r.bolsillo)
        return r


class ContactoForm(Estilo, forms.ModelForm):
    class Meta:
        model = Contacto
        fields = ['nombre', 'relacion', 'cumpleanos', 'telefono', 'apodos', 'notas']
        labels = {'relacion': 'Quién es (tu hermano, tu socia…)', 'telefono': 'Celular (opcional)', 'apodos': 'Otros nombres con que le dices'}
        widgets = {'telefono': forms.TextInput(attrs={'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'off'}),
                   'cumpleanos': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'), 'notas': forms.Textarea(attrs={'rows': 3})}


class ContactoRapidoForm(Estilo, forms.ModelForm):
    """Para guardar de afán: solo nombre, celular y una nota. Después se pasa a contacto normal desde su ficha."""
    class Meta:
        model = Contacto
        fields = ['nombre', 'telefono', 'notas']
        labels = {'nombre': 'Nombre (o como lo recuerdes)', 'telefono': 'Celular', 'notas': 'Nota (quién es, para qué trabajo, dónde lo conociste)'}
        widgets = {'telefono': forms.TextInput(attrs={'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'off'}), 'notas': forms.Textarea(attrs={'rows': 3})}


class CosaForm(Estilo, forms.ModelForm):
    class Meta:
        model = Cosa
        fields = ['nombre', 'lugar']


class EnlaceForm(Estilo, forms.ModelForm):
    class Meta:
        model = Enlace
        fields = ['url', 'categoria', 'lugar', 'nota']
        widgets = {'nota': forms.Textarea(attrs={'rows': 2})}


class RegistroUsuarioForm(Estilo, UserCreationForm):
    acepto = forms.BooleanField(label='Acepto la política de tratamiento de datos', required=True)

    class Meta:
        model = get_user_model()
        fields = ['nombre', 'correo']


ZONAS = [('America/Bogota', 'Colombia (Bogotá)'), ('America/Mexico_City', 'México (CDMX)'), ('America/Lima', 'Perú (Lima)'),
         ('America/Panama', 'Panamá'), ('America/Guayaquil', 'Ecuador'), ('America/Caracas', 'Venezuela'), ('America/Santiago', 'Chile'),
         ('America/Argentina/Buenos_Aires', 'Argentina'), ('America/New_York', 'EE. UU. (Este)'), ('America/Los_Angeles', 'EE. UU. (Pacífico)'),
         ('Europe/Madrid', 'España')]


class PerfilForm(Estilo, forms.ModelForm):
    zona_horaria = forms.ChoiceField(label='País y zona horaria', choices=ZONAS, help_text='De aquí salen la hora de tus avisos y las noticias de tu país.')
    moneda = forms.ChoiceField(label='Moneda', choices=MONEDAS, help_text='En esta moneda se escriben tus pagos, bolsillos y listas.')

    class Meta:
        model = get_user_model()
        fields = ['nombre', 'trato', 'celular', 'zona_horaria', 'moneda']


class BolsilloForm(Estilo, forms.ModelForm):
    class Meta:
        model = Bolsillo
        fields = ['nombre', 'presupuesto']
        labels = {'nombre': 'Para qué es (regalos, cenas, viaje…)', 'presupuesto': 'Presupuesto'}
        widgets = {'presupuesto': forms.NumberInput(attrs={'min': 0, 'step': 'any', 'inputmode': 'decimal'})}

    def __init__(self, *a, usuario=None, **k):
        super().__init__(*a, **k)
        self.usuario = usuario

    def clean_nombre(self):
        n = self.cleaned_data['nombre'].strip()
        if self.usuario and Bolsillo.objects.filter(usuario=self.usuario, nombre__iexact=n).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Ya tienes un bolsillo con ese nombre.')
        return n

    def clean_presupuesto(self):
        p = self.cleaned_data['presupuesto']
        if p <= 0:
            raise forms.ValidationError('El presupuesto debe ser mayor que cero.')
        return p


class ListaForm(Estilo, forms.ModelForm):
    class Meta:
        model = Lista
        fields = ['nombre', 'bolsillo']
        labels = {'nombre': 'Nombre de la lista (Mercado, Regalos de Navidad…)', 'bolsillo': 'Sale de este bolsillo (opcional)'}

    def __init__(self, *a, usuario=None, **k):
        super().__init__(*a, **k)
        self.fields['bolsillo'].queryset = Bolsillo.objects.filter(usuario=usuario, archivado=False) if usuario else Bolsillo.objects.none()
        self.fields['bolsillo'].empty_label = 'Ninguno'
        self.fields['bolsillo'].required = False


class ItemForm(Estilo, forms.ModelForm):
    class Meta:
        model = ItemLista
        fields = ['nombre', 'cantidad', 'valor']
        widgets = {'valor': forms.NumberInput(attrs={'min': 0, 'step': 'any', 'inputmode': 'decimal'})}


class ViajeForm(Estilo, forms.ModelForm):
    presupuesto = MontoField(label='Presupuesto (opcional)', required=False, max_digits=14, decimal_places=2,
                             widget=forms.TextInput(attrs={'inputmode': 'decimal', 'autocomplete': 'off', 'placeholder': 'Ej. 8.000.000'}))

    class Meta:
        model = Viaje
        fields = ['destino', 'ida', 'vuelta', 'presupuesto']
        labels = {'destino': 'A dónde viajas', 'ida': 'Salida', 'vuelta': 'Regreso'}
        widgets = {'destino': forms.TextInput(attrs={'placeholder': 'Cartagena, Madrid, Miami…', 'maxlength': 80}),
                   'ida': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'), 'vuelta': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def clean(self):
        d = super().clean()
        if d.get('ida') and d.get('vuelta') and d['vuelta'] < d['ida']:
            self.add_error('vuelta', 'El regreso no puede ser antes de la salida.')
        if d.get('presupuesto') is not None and d['presupuesto'] < 0:
            self.add_error('presupuesto', 'El presupuesto no puede ser negativo.')
        return d
