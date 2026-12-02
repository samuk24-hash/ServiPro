from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction

from .models import Servicio, Solicitud, Trabajador, Usuario


class BootstrapMixin:
    """Agrega clases de Bootstrap a los campos sin repetirlo en cada formulario."""

    def _aplicar_estilos(self):
        for campo in self.fields.values():
            widget = campo.widget
            if "class" in widget.attrs:
                continue
            if isinstance(widget, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
                continue
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = "form-select"
            else:
                widget.attrs["class"] = "form-control"


class LoginForm(BootstrapMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Usuario"
        self.fields["password"].label = "Contraseña"
        self._aplicar_estilos()


class RegistroClienteForm(BootstrapMixin, UserCreationForm):
    class Meta:
        model = Usuario
        fields = ("username", "first_name", "last_name", "email", "telefono")
        labels = {
            "username": "Usuario",
            "first_name": "Nombres",
            "last_name": "Apellidos",
            "email": "Correo electrónico",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ("first_name", "last_name", "email"):
            self.fields[nombre].required = True
        self.fields["password1"].label = "Contraseña"
        self.fields["password2"].label = "Repite la contraseña"
        self._aplicar_estilos()

    rol = Usuario.CLIENTE

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.rol = self.rol
        if commit:
            usuario.save()
        return usuario


class RegistroTrabajadorForm(RegistroClienteForm):
    """Registro del trabajador: queda PENDIENTE hasta que la empresa lo apruebe."""

    rol = Usuario.TRABAJADOR

    servicios = forms.ModelMultipleChoiceField(
        queryset=Servicio.objects.none(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        label="Servicios que ofreces",
        error_messages={"required": "Elige al menos un servicio."},
    )
    experiencia_anios = forms.IntegerField(label="Años de experiencia", min_value=0, max_value=60, initial=1)
    descripcion = forms.CharField(
        label="Cuéntanos sobre tu experiencia",
        widget=forms.Textarea(attrs={"rows": 4}),
        max_length=1000,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["servicios"].queryset = Servicio.objects.filter(activo=True)
        self._aplicar_estilos()

    @transaction.atomic
    def save(self, commit=True):
        usuario = super().save(commit=True)
        trabajador = Trabajador.objects.create(
            usuario=usuario,
            experiencia_anios=self.cleaned_data["experiencia_anios"],
            descripcion=self.cleaned_data["descripcion"],
        )
        trabajador.servicios.set(self.cleaned_data["servicios"])
        return usuario


class SolicitudForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Solicitud
        fields = ("direccion", "descripcion")
        widgets = {
            "direccion": forms.TextInput(attrs={"placeholder": "Barrio, calle, número"}),
            "descripcion": forms.Textarea(attrs={"rows": 4, "placeholder": "Cuéntanos qué necesitas que se haga"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._aplicar_estilos()


class CalificacionForm(BootstrapMixin, forms.Form):
    puntaje = forms.ChoiceField(
        label="Tu calificación",
        choices=[(str(i), str(i)) for i in range(1, 6)],
        widget=forms.RadioSelect(attrs={"class": "btn-check"}),
        error_messages={"required": "Elige un puntaje de 1 a 5."},
    )
    comentario = forms.CharField(
        label="Comentario (opcional)", required=False, max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "¿Cómo fue la experiencia?"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._aplicar_estilos()

    def clean_puntaje(self):
        return int(self.cleaned_data["puntaje"])
