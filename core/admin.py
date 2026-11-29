from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (Clinica, ClinicaModulo, Membresia, Modulo, Pais, Plan, PlanModulo, Profesional,
                     Usuario)


class PlanModuloInline(admin.TabularInline):
    model = PlanModulo
    extra = 0


class ClinicaModuloInline(admin.TabularInline):
    model = ClinicaModulo
    extra = 0


class MembresiaInline(admin.TabularInline):
    model = Membresia
    extra = 0
    fk_name = 'clinica'
    raw_id_fields = ('usuario',)


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'precio_mensual', 'max_profesionales')
    inlines = [PlanModuloInline]


@admin.register(Clinica)
class ClinicaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'pais', 'codigo', 'plan', 'estado', 'negativas_ocultadas')
    list_filter = ('pais', 'plan', 'estado')
    search_fields = ('nombre', 'codigo')
    inlines = [ClinicaModuloInline, MembresiaInline]

    @admin.display(description='Reseñas negativas ocultadas por la clínica (30 días)')
    def negativas_ocultadas(self, obj):
        from perfiles.servicios import negativas_ocultadas
        d = negativas_ocultadas(obj)
        if not d['negativas']:
            return '—'
        alerta = ' ⚠' if d['porcentaje'] > 20 else ''
        return f"{d['ocultadas_por_clinica']} de {d['negativas']} ({d['porcentaje']}%){alerta}"

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:     # alta "lista para usar": catálogo de tratamientos sin precios
            from presupuestos.catalogo import sembrar
            sembrar(obj)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    ordering = ('email',)
    list_display = ('email', 'nombre', 'is_staff')
    fieldsets = ((None, {'fields': ('email', 'password')}), ('Datos', {'fields': ('nombre',)}),
                 ('Permisos', {'fields': ('is_active', 'is_staff', 'is_superuser')}))
    add_fieldsets = ((None, {'classes': ('wide',), 'fields': ('email', 'password1', 'password2')}),)
    search_fields = ('email', 'nombre')


admin.site.register(Pais)
admin.site.register(Modulo)
admin.site.register(Profesional)
