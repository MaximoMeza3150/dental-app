from django.urls import path

from . import views

app_name = 'web'
urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('ingresar/', views.ingresar, name='ingresar'),
    path('salir/', views.salir, name='salir'),
    path('agenda/', views.agenda, name='agenda'),
    path('pacientes/', views.pacientes, name='pacientes'),
    path('pacientes/<int:pk>/', views.paciente, name='paciente'),
    path('pacientes/<int:pk>/odontograma/', views.odontograma, name='odontograma'),
    path('pacientes/<int:pk>/odontograma/marcar/', views.odontograma_marcar, name='odontograma_marcar'),
    path('presupuestos/<int:pk>/', views.presupuesto, name='presupuesto'),
    path('presupuestos/<int:pk>/plan/', views.plan_pago_crear, name='plan_pago_crear'),
    path('presupuestos/<int:pk>/cuotas/<int:cuota_id>/pagar/', views.cuota_pagar, name='cuota_pagar'),
]
