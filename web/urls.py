from django.urls import path

from . import perfiles_views as pv, portal, precios, publico, views

app_name = 'web'
urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('ingresar/', views.ingresar, name='ingresar'),
    path('salir/', views.salir, name='salir'),
    path('activar/<str:uidb64>/<str:token>/', portal.activar, name='activar'),
    # personal de la clínica
    path('agenda/', views.agenda, name='agenda'),
    path('pacientes/', views.pacientes, name='pacientes'),
    path('pacientes/<int:pk>/', views.paciente, name='paciente'),
    path('pacientes/<int:pk>/odontograma/', views.odontograma, name='odontograma'),
    path('pacientes/<int:pk>/odontograma/marcar/', views.odontograma_marcar, name='odontograma_marcar'),
    path('pacientes/<int:pk>/invitar/', portal.invitar_paciente, name='invitar_paciente'),
    path('pacientes/<int:pk>/quitar-acceso/', portal.quitar_acceso_paciente, name='quitar_acceso_paciente'),
    path('pacientes/<int:paciente_id>/presupuestos/nuevo/', precios.presupuesto_nuevo, name='presupuesto_nuevo'),
    path('tratamientos/', precios.tratamientos, name='tratamientos'),
    path('tratamientos/nuevo/', precios.tratamiento_editar, name='tratamiento_nuevo'),
    path('tratamientos/<int:pk>/', precios.tratamiento_editar, name='tratamiento_editar'),
    path('presupuestos/<int:pk>/', views.presupuesto, name='presupuesto'),
    path('presupuestos/<int:pk>/items/', precios.presupuesto_item_agregar, name='presupuesto_item_agregar'),
    path('presupuestos/<int:pk>/items/<int:item_id>/quitar/', precios.presupuesto_item_quitar, name='presupuesto_item_quitar'),
    path('presupuestos/<int:pk>/enviar/', precios.presupuesto_enviar, name='presupuesto_enviar'),
    path('presupuestos/<int:pk>/firma-consulta/', precios.presupuesto_firma_consulta, name='presupuesto_firma_consulta'),
    path('presupuestos/<int:pk>/nueva-version/', precios.presupuesto_nueva_version, name='presupuesto_nueva_version'),
    path('presupuestos/<int:pk>/plan/', views.plan_pago_crear, name='plan_pago_crear'),
    path('presupuestos/<int:pk>/cuotas/<int:cuota_id>/pagar/', views.cuota_pagar, name='cuota_pagar'),
    path('mi-perfil/', pv.perfil_editar, name='mi_perfil'),
    path('publicacion/', pv.publicacion, name='publicacion'),
    path('publicacion/odontologo/<int:prof_id>/', pv.perfil_editar, name='perfil_odontologo'),
    path('resenas/', pv.resenas, name='resenas'),
    path('resenas/<int:pk>/', pv.resena_accion, name='resena_accion'),
    # portal del paciente
    path('mi-salud/', portal.portal, name='portal'),
    path('mi-salud/presupuestos/<int:pk>/', portal.portal_presupuesto, name='portal_presupuesto'),
    path('mi-salud/presupuestos/<int:pk>/responder/', portal.portal_responder, name='portal_responder'),
    path('mi-salud/calificar/<int:cita_id>/', portal.portal_calificar, name='portal_calificar'),
    path('mi-salud/resenas/<int:pk>/', portal.portal_resena_editar, name='portal_resena_editar'),
    path('mi-salud/resenas/<int:pk>/retirar/', portal.portal_resena_retirar, name='portal_resena_retirar'),
    # página pública de la clínica
    path('c/<slug:slug>/', publico.clinica_publica, name='clinica_publica'),
    path('c/<slug:slug>/odontologos/<int:prof_id>/', publico.odontologo_publico, name='odontologo_publico'),
    path('c/<slug:slug>/resenas/<int:resena_id>/reportar/', publico.reportar, name='reportar'),
]
