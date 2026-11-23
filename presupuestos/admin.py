from django.contrib import admin

from .models import Pago, Presupuesto, PresupuestoItem, Tratamiento


class ItemInline(admin.TabularInline):
    model = PresupuestoItem
    extra = 0


@admin.register(Presupuesto)
class PresupuestoAdmin(admin.ModelAdmin):
    list_display = ('id', 'paciente', 'estado', 'clinica')
    inlines = [ItemInline]


admin.site.register(Tratamiento)
admin.site.register(Pago)
