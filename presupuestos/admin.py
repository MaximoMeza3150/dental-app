from django.contrib import admin

from .models import CambioPrecio, Pago, Presupuesto, PresupuestoItem, PresupuestoVersion, Tratamiento


class ItemInline(admin.TabularInline):
    model = PresupuestoItem
    extra = 0


@admin.register(Presupuesto)
class PresupuestoAdmin(admin.ModelAdmin):
    list_display = ('id', 'paciente', 'estado', 'clinica')
    inlines = [ItemInline]




class VersionInline(admin.TabularInline):
    model = PresupuestoVersion
    extra = 0
    readonly_fields = ('version', 'cerrada_en', 'cerrada_por', 'motivo', 'detalle')


PresupuestoAdmin.inlines = [ItemInline, VersionInline]


@admin.register(Tratamiento)
class TratamientoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'clinica', 'categoria', 'tipo_precio', 'precio', 'precio_max', 'activo')
    list_filter = ('clinica', 'categoria', 'tipo_precio')


admin.site.register(CambioPrecio)
admin.site.register(Pago)
