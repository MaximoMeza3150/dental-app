from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from clinico.models import Cita, Condicion, Hallazgo, Odontograma, Paciente
from core.models import Clinica, ClinicaModulo, Membresia, Modulo, Pais, Plan, Profesional, Usuario
from perfiles import servicios as ps
from perfiles.models import ConfigPublicacion, Formacion, PerfilProfesional
from presupuestos import servicios as sp
from presupuestos.catalogo import sembrar
from presupuestos.models import Presupuesto, Tratamiento

# Precios que "puso la clínica demo". La app no sugiere precios: esto es solo para ver la demostración.
PRECIOS_DEMO = {
    'Consulta y evaluación': ('fijo', 50, None),
    'Limpieza dental (profilaxis + destartraje)': ('fijo', 150, None),
    'Curación con resina simple (1 cara)': ('fijo', 100, None),
    'Curación con resina compuesta (2 caras)': ('fijo', 180, None),
    'Endodoncia molar': ('rango', 600, 850),
    'Extracción de tercera molar retenida': ('desde', 500, None),
    'Ortodoncia: instalación de brackets metálicos': ('fijo', 1000, None),
    'Ortodoncia: control mensual': ('fijo', 170, None),
    'Corona de zirconio': ('fijo', 1400, None),
    'Implante (cirugía + implante)': ('rango', 2600, 3200),
    'Ortodoncia con alineadores': ('a_evaluar', None, None),
    'Blanqueamiento en consultorio': ('fijo', 550, None),
}
OPINIONES = [
    (5, 'Muy puntual y me explicó todo el tratamiento con calma.'),
    (5, 'Excelente trato, no sentí dolor.'),
    (4, 'Buena atención, la espera fue un poco larga.'),
    (5, ''),
    (4, 'Muy limpio el consultorio y amable la doctora.'),
]


class Command(BaseCommand):
    help = 'Crea una clínica de demostración (código 150421) con usuarios, pacientes, citas, presupuestos y reseñas.'

    def handle(self, *a, **o):
        call_command('sembrar_catalogos', verbosity=0)
        c, _ = Clinica.objects.get_or_create(pais=Pais.objects.get(iso='PE'), codigo='150421', defaults=dict(
            nombre='Dental Sonrisa Norte', plan=Plan.objects.get(nombre='Consultorio'), estado='activa'))
        if not c.slug_publico:
            Clinica.objects.filter(pk=c.pk).update(slug_publico='sonrisa-norte')
            c.refresh_from_db()
        # El plan Consultorio no trae perfiles y reseñas: se activa a mano, como haría la plataforma.
        ClinicaModulo.objects.get_or_create(clinica=c, modulo=Modulo.objects.get(codigo='perfil_resenas'))

        def usuario(email, nombre, rol):
            u, _ = Usuario.objects.get_or_create(email=email, defaults={'nombre': nombre})
            u.set_password('demo1234'); u.save()
            m, _ = Membresia.objects.get_or_create(clinica=c, usuario=u, defaults={'rol': rol, 'estado': 'activo'})
            return m
        dr = Profesional.objects.get_or_create(membresia=usuario('dentista@demo.pe', 'Dra. Ana Torres', 'dentista'))[0]
        dr2 = Profesional.objects.get_or_create(membresia=usuario('dentista2@demo.pe', 'Dr. Carlos Vega', 'dentista'))[0]
        admin = usuario('admin@demo.pe', 'Administrador', 'admin').usuario
        usuario('recepcion@demo.pe', 'Recepción', 'recepcion')
        p, _ = Paciente.objects.get_or_create(clinica=c, dni='45678901', defaults=dict(nombres='María', apellidos='Quispe', telefono='999 888 777'))
        p2, _ = Paciente.objects.get_or_create(clinica=c, dni='40123456', defaults=dict(nombres='Luis', apellidos='Rojas'))

        # María entra a su web con paciente@demo.pe
        m_pac = usuario('paciente@demo.pe', 'María Quispe', 'paciente')
        Paciente.objects.filter(pk=p.pk).update(usuario=m_pac.usuario, email='paciente@demo.pe')
        p.refresh_from_db()

        # Catálogo (sin precios) + los precios que la clínica demo ya definió
        sembrar(c)
        for nombre, (tipo, precio, maximo) in PRECIOS_DEMO.items():
            t = Tratamiento.objects.get(clinica=c, nombre=nombre)
            if t.tipo_precio == 'sin_precio':
                sp.actualizar_precio(t, admin, tipo, Decimal(precio) if precio else None, Decimal(maximo) if maximo else None)

        ahora = timezone.localtime()
        lunes = ahora.replace(hour=9, minute=0, second=0, microsecond=0) - timedelta(days=ahora.weekday())
        if not Cita.objects.filter(clinica=c).exists():
            for d, h, pac, prof, mot in [(0, 9, p, dr, 'Control'), (1, 10, p2, dr2, 'Limpieza'), (2, 15, p, dr, 'Resina 16'), (3, 11, p2, dr, 'Ortodoncia')]:
                ini = lunes + timedelta(days=d, hours=h - 9)
                Cita.objects.create(clinica=c, paciente=pac, profesional=prof, inicio=ini, fin=ini + timedelta(hours=1), motivo=mot)
            # una atención reciente de María, lista para que la califique desde su web
            ini = ahora.replace(minute=0, second=0, microsecond=0) - timedelta(days=2)
            Cita.objects.create(clinica=c, paciente=p, profesional=dr, inicio=ini, fin=ini + timedelta(hours=1),
                                motivo='Limpieza', estado='atendida')
        if not Odontograma.objects.filter(paciente=p).exists():
            od = Odontograma.objects.create(paciente=p, profesional=dr, fecha=timezone.now())
            for pieza, cond, sup in [(16, 'caries', 'oclusal'), (26, 'obturado', 'oclusal'), (36, 'obturado', 'oclusal'),
                                     (36, 'obturado', 'mesial'), (46, 'ausente', 'completa'), (38, 'ausente', 'completa'),
                                     (21, 'corona', 'completa'), (35, 'endodoncia', 'completa')]:
                Hallazgo.objects.create(odontograma=od, pieza_fdi=pieza, condicion=Condicion.objects.get(codigo=cond), superficie=sup)

        if not Presupuesto.objects.filter(clinica=c).exists():
            t = lambda n: Tratamiento.objects.get(clinica=c, nombre=n)
            # 1) aceptado, con precios fijos: listo para plan de pago
            pr = Presupuesto.objects.create(clinica=c, paciente=p, creado_por=dr.membresia.usuario)
            sp.agregar_item(pr, t('Curación con resina simple (1 cara)'), pieza_fdi=16)
            sp.agregar_item(pr, t('Ortodoncia: instalación de brackets metálicos'))
            sp.enviar(pr, dr.membresia.usuario)
            sp.responder(pr, m_pac.usuario, True)
            # 2) enviado, con rango y "a evaluar": María lo ve en su web y puede aceptarlo
            pr2 = Presupuesto.objects.create(clinica=c, paciente=p, creado_por=dr.membresia.usuario)
            sp.agregar_item(pr2, t('Endodoncia molar'), pieza_fdi=36)
            sp.agregar_item(pr2, t('Corona de zirconio'), pieza_fdi=36)
            sp.agregar_item(pr2, t('Ortodoncia con alineadores'))
            sp.enviar(pr2, dr.membresia.usuario)

        # Perfil de la Dra. Torres, aceptado y publicado; cinco reseñas para que se vea el promedio
        perfil = PerfilProfesional.de(dr)
        if not perfil.acepta_publicar:
            dr.colegiatura, dr.especialidad = '12345', 'Endodoncia'
            dr.save()
            perfil.rne, perfil.anios_experiencia, perfil.idiomas = '4567', 9, 'Español, inglés'
            perfil.presentacion = ('Cirujana dentista con especialidad en endodoncia. Me gusta explicar cada paso '
                                   'para que el paciente decida con calma.')
            perfil.consentimiento_en = timezone.now()
            perfil.colegiatura_verificada_el, perfil.colegiatura_verificada_por = timezone.localdate(), admin
            perfil.save()
            Formacion.objects.create(perfil=perfil, tipo='titulo', titulo='Cirujano Dentista',
                                     institucion='Universidad Peruana Cayetano Heredia', anio=2015)
            Formacion.objects.create(perfil=perfil, tipo='especialidad', titulo='Segunda especialidad en Endodoncia',
                                     institucion='Universidad Nacional Mayor de San Marcos', anio=2019)
        cfg = ConfigPublicacion.de(c)
        cfg.mostrar_cv = cfg.mostrar_resenas = True
        cfg.save()
        if not dr.resenas.exists():
            for i, (estrellas, texto) in enumerate(OPINIONES):
                pac, _ = Paciente.objects.get_or_create(clinica=c, dni=f'7000000{i}', defaults=dict(
                    nombres=['Rosa', 'Jorge', 'Carmen', 'Pedro', 'Lucía'][i], apellidos=['Huamán', 'Díaz', 'Flores', 'Mendoza', 'Castro'][i]))
                ini = ahora - timedelta(days=5 + i)
                cita = Cita.objects.create(clinica=c, paciente=pac, profesional=dr, inicio=ini, fin=ini + timedelta(hours=1),
                                           motivo='Atención', estado='atendida')
                ps.guardar_resena(pac, cita, {'puntaje': estrellas, 'comentario': texto, 'autoriza_publicar': True})

        self.stdout.write(self.style.SUCCESS(
            'Demo lista: país Perú, código 150421. Personal: dentista@demo.pe, recepcion@demo.pe, admin@demo.pe. '
            'Paciente: paciente@demo.pe. Clave de todos: demo1234. Página pública: /c/sonrisa-norte/'))
