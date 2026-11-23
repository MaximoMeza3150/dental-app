from django.contrib import admin

from .models import Cita, Condicion, Evolucion, Hallazgo, Odontograma, Paciente


class HallazgoInline(admin.TabularInline):
    model = Hallazgo
    extra = 0


@admin.register(Odontograma)
class OdontogramaAdmin(admin.ModelAdmin):
    inlines = [HallazgoInline]


@admin.register(Paciente)
class PacienteAdmin(admin.ModelAdmin):
    list_display = ('apellidos', 'nombres', 'dni', 'clinica')
    search_fields = ('apellidos', 'nombres', 'dni')
    list_filter = ('clinica',)


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ('inicio', 'paciente', 'profesional', 'estado', 'clinica')
    list_filter = ('clinica', 'estado')


admin.site.register(Evolucion)
admin.site.register(Condicion)
