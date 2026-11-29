"""Panel de la plataforma: tú atiendes reportes y revisas lo que ocultan las clínicas."""
from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError

from . import servicios as ps
from .models import ConfigPublicacion, Formacion, PerfilProfesional, Resena, ResenaModeracion, ResenaReporte


class FormacionInline(admin.TabularInline):
    model = Formacion
    extra = 0


@admin.register(PerfilProfesional)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ('profesional', 'acepta_publicar', 'mostrar_cv', 'mostrar_resenas', 'colegiatura_verificada_el')
    inlines = [FormacionInline]
    readonly_fields = ('consentimiento_en', 'consentimiento_retirado_en')


admin.site.register(ConfigPublicacion)


class ModeracionInline(admin.TabularInline):
    model = ResenaModeracion
    extra = 0
    can_delete = False
    readonly_fields = ('fecha', 'accion', 'motivo', 'nivel', 'usuario', 'nota')
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


class ReporteInline(admin.TabularInline):
    model = ResenaReporte
    extra = 0
    readonly_fields = ('creado_en', 'motivo', 'detalle', 'reportado_por')
    fields = ('creado_en', 'motivo', 'detalle', 'reportado_por', 'estado')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Resena)
class ResenaAdmin(admin.ModelAdmin):
    list_display = ('creada_en', 'clinica', 'profesional', 'puntaje', 'estado', 'reportes_abiertos', 'ocultada_por')
    list_filter = ('estado', 'puntaje', 'clinica')
    search_fields = ('comentario', 'clinica__nombre')
    inlines = [ModeracionInline, ReporteInline]
    readonly_fields = [f.name for f in Resena._meta.fields]

    def has_add_permission(self, request):
        return False        # las reseñas solo las escribe el paciente desde la web o la app

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='Reportes abiertos')
    def reportes_abiertos(self, obj):
        return obj.reportes.filter(estado='abierto').count()

    @admin.display(description='Ocultada por')
    def ocultada_por(self, obj):
        m = obj.moderaciones.filter(accion='ocultar').first()
        return m.get_nivel_display() if m and obj.estado == 'oculta' else ''


class ModeracionPlataformaForm(forms.ModelForm):
    class Meta:
        model = ResenaModeracion
        fields = ('resena', 'accion', 'motivo', 'nota')

    def clean(self):
        datos = super().clean()
        if datos.get('resena') and datos.get('accion'):
            try:
                ps.validar_moderacion(datos['resena'], datos['accion'], ResenaModeracion.Nivel.PLATAFORMA,
                                      datos.get('motivo', ''))
            except ValidationError as e:
                raise forms.ValidationError(e.messages)
        return datos


@admin.register(ResenaModeracion)
class ModeracionAdmin(admin.ModelAdmin):
    """Agregar aquí = moderar como plataforma (ocultar, aprobar o restituir), con registro."""
    form = ModeracionPlataformaForm
    list_display = ('fecha', 'resena', 'accion', 'motivo', 'nivel', 'usuario', 'paciente_avisado')
    list_filter = ('nivel', 'accion', 'motivo')
    raw_id_fields = ('resena',)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        ps.moderar(obj.resena, request.user, obj.accion, ResenaModeracion.Nivel.PLATAFORMA, obj.motivo, obj.nota)
        obj.pk = obj.resena.moderaciones.first().pk   # el registro ya lo creó moderar()


@admin.register(ResenaReporte)
class ReporteAdmin(admin.ModelAdmin):
    list_display = ('creado_en', 'resena', 'motivo', 'estado')
    list_filter = ('estado', 'motivo')
    actions = ['marcar_resuelto']

    @admin.action(description='Marcar como resueltos')
    def marcar_resuelto(self, request, qs):
        qs.update(estado='resuelto')
