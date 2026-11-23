from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from clinico.models import Cita, Condicion, Hallazgo, Odontograma, Paciente
from core.models import Clinica, Membresia, Pais, Plan, Profesional, Usuario
from presupuestos.models import Presupuesto, PresupuestoItem, Tratamiento


class Command(BaseCommand):
    help = 'Crea una clínica de demostración (código 150421) con usuarios, pacientes, citas y un presupuesto.'

    def handle(self, *a, **o):
        call_command('sembrar_catalogos', verbosity=0)
        c, _ = Clinica.objects.get_or_create(pais=Pais.objects.get(iso='PE'), codigo='150421', defaults=dict(
            nombre='Dental Sonrisa Norte', plan=Plan.objects.get(nombre='Consultorio'), estado='activa'))

        def usuario(email, nombre, rol):
            u, _ = Usuario.objects.get_or_create(email=email, defaults={'nombre': nombre})
            u.set_password('demo1234'); u.save()
            m, _ = Membresia.objects.get_or_create(clinica=c, usuario=u, defaults={'rol': rol, 'estado': 'activo'})
            return m
        dr = Profesional.objects.get_or_create(membresia=usuario('dentista@demo.pe', 'Dra. Ana Torres', 'dentista'))[0]
        dr2 = Profesional.objects.get_or_create(membresia=usuario('dentista2@demo.pe', 'Dr. Carlos Vega', 'dentista'))[0]
        usuario('recepcion@demo.pe', 'Recepción', 'recepcion')
        usuario('admin@demo.pe', 'Administrador', 'admin')
        p, _ = Paciente.objects.get_or_create(clinica=c, dni='45678901', defaults=dict(nombres='María', apellidos='Quispe', telefono='999 888 777'))
        p2, _ = Paciente.objects.get_or_create(clinica=c, dni='40123456', defaults=dict(nombres='Luis', apellidos='Rojas'))
        lunes = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
        lunes -= timedelta(days=lunes.weekday())
        if not Cita.objects.filter(clinica=c).exists():
            for d, h, pac, prof, mot in [(0, 9, p, dr, 'Control'), (1, 10, p2, dr2, 'Limpieza'), (2, 15, p, dr, 'Resina 16'), (3, 11, p2, dr, 'Ortodoncia')]:
                ini = lunes + timedelta(days=d, hours=h - 9)
                Cita.objects.create(clinica=c, paciente=pac, profesional=prof, inicio=ini, fin=ini + timedelta(hours=1), motivo=mot)
        if not Odontograma.objects.filter(paciente=p).exists():
            od = Odontograma.objects.create(paciente=p, profesional=dr, fecha=timezone.now())
            for pieza, cond, sup in [(16, 'caries', 'oclusal'), (26, 'obturado', 'oclusal'), (36, 'obturado', 'oclusal'),
                                     (36, 'obturado', 'mesial'), (46, 'ausente', 'completa'), (38, 'ausente', 'completa'),
                                     (21, 'corona', 'completa'), (35, 'endodoncia', 'completa')]:
                Hallazgo.objects.create(odontograma=od, pieza_fdi=pieza, condicion=Condicion.objects.get(codigo=cond), superficie=sup)
        if not Presupuesto.objects.filter(clinica=c).exists():
            t = Tratamiento.objects.create(clinica=c, nombre='Resina oclusal', precio=120)
            t2 = Tratamiento.objects.create(clinica=c, nombre='Ortodoncia (tratamiento completo)', precio=1800)
            pr = Presupuesto.objects.create(clinica=c, paciente=p, estado='aprobado')
            PresupuestoItem.objects.create(presupuesto=pr, tratamiento=t, pieza_fdi=16, cantidad=1, precio=120)
            PresupuestoItem.objects.create(presupuesto=pr, tratamiento=t2, cantidad=1, precio=1800)
        self.stdout.write(self.style.SUCCESS('Demo lista: país Perú, código 150421. Usuarios: dentista@demo.pe, recepcion@demo.pe, admin@demo.pe (clave demo1234).'))
