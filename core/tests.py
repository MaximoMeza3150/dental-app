from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from clinico.models import Cita, Hallazgo, Condicion, Odontograma, Paciente
from core.models import Clinica, ClinicaModulo, Membresia, Modulo, Pais, Plan, Profesional, Usuario
from presupuestos.models import Presupuesto, PresupuestoItem, Tratamiento


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('sembrar_catalogos', verbosity=0)
        cls.pe = Pais.objects.get(iso='PE')
        cls.plan = Plan.objects.get(nombre='Consultorio')
        cls.a = Clinica.objects.create(pais=cls.pe, codigo='150421', nombre='Sonrisa Norte', plan=cls.plan,
                                       estado='activa')
        cls.b = Clinica.objects.create(pais=cls.pe, codigo='150422', nombre='Dental Sur', plan=cls.plan,
                                       estado='activa')

    def dentista(self, clinica, email):
        u = Usuario.objects.create_user(email, 'x')
        m = Membresia.objects.create(clinica=clinica, usuario=u, rol='dentista', estado='activo')
        return Profesional.objects.create(membresia=m)


class ClinicaTests(Base):
    def test_codigo_debe_tener_6_digitos(self):
        for malo in ('12345', '1234567', '12a456'):
            c = Clinica(pais=self.pe, codigo=malo, nombre='X', plan=self.plan)
            with self.assertRaises(ValidationError):
                c.full_clean()

    def test_codigo_unico_por_pais(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Clinica.objects.create(pais=self.pe, codigo='150421', nombre='Otra', plan=self.plan)
        otro = Pais.objects.create(iso='CO', nombre='Colombia')
        Clinica.objects.create(pais=otro, codigo='150421', nombre='Otra', plan=self.plan)

    def test_modulos_por_plan(self):
        self.assertTrue(self.a.tiene_modulo('odontograma'))
        self.assertFalse(self.a.tiene_modulo('facturacion'))

    def test_modulo_manual_y_vencimiento(self):
        mod = Modulo.objects.get(codigo='facturacion')
        ClinicaModulo.objects.create(clinica=self.a, modulo=mod, vence_el=date.today() + timedelta(days=5))
        self.assertTrue(self.a.tiene_modulo('facturacion'))
        self.assertFalse(self.a.tiene_modulo('facturacion', hoy=date.today() + timedelta(days=6)))
        self.assertFalse(self.b.tiene_modulo('facturacion'))

    def test_clinica_suspendida_pierde_todo(self):
        self.a.estado = 'suspendida'
        self.assertFalse(self.a.tiene_modulo('agenda'))


class AccesoTests(Base):
    def test_solo_correo_habilitado_ingresa(self):
        u = Usuario.objects.create_user('Doctora@Ejemplo.pe', 'x')
        m = Membresia.objects.create(clinica=self.a, usuario=u, rol='dentista')
        self.assertIsNone(Membresia.acceso(self.a, 'doctora@ejemplo.pe'))
        m.estado = 'activo'
        m.save()
        self.assertEqual(Membresia.acceso(self.a, 'DOCTORA@ejemplo.pe'), m)

    def test_membresia_no_abre_otra_clinica(self):
        self.dentista(self.a, 'doc@ejemplo.pe')
        self.assertIsNone(Membresia.acceso(self.b, 'doc@ejemplo.pe'))

    def test_correo_desconocido_o_clinica_suspendida(self):
        self.assertIsNone(Membresia.acceso(self.a, 'nadie@ejemplo.pe'))
        self.dentista(self.a, 'doc@ejemplo.pe')
        self.a.estado = 'suspendida'
        self.assertIsNone(Membresia.acceso(self.a, 'doc@ejemplo.pe'))

    def test_profesional_exige_rol_dentista(self):
        u = Usuario.objects.create_user('rec@ejemplo.pe', 'x')
        m = Membresia.objects.create(clinica=self.a, usuario=u, rol='recepcion', estado='activo')
        with self.assertRaises(ValidationError):
            Profesional(membresia=m).full_clean()


class AislamientoTests(Base):
    def setUp(self):
        self.pa = Paciente.objects.create(clinica=self.a, dni='111', nombres='A', apellidos='A')
        self.pb = Paciente.objects.create(clinica=self.b, dni='111', nombres='B', apellidos='B')
        self.da = self.dentista(self.a, 'da@ejemplo.pe')
        self.db = self.dentista(self.b, 'db@ejemplo.pe')

    def test_mismo_dni_en_dos_clinicas_pero_no_dos_veces_en_una(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Paciente.objects.create(clinica=self.a, dni='111', nombres='C', apellidos='C')

    def test_cita_no_mezcla_clinicas(self):
        ahora = timezone.now()
        c = Cita(clinica=self.a, paciente=self.pb, profesional=self.da, inicio=ahora,
                 fin=ahora + timedelta(hours=1))
        with self.assertRaises(ValidationError):
            c.full_clean()
        c = Cita(clinica=self.a, paciente=self.pa, profesional=self.db, inicio=ahora,
                 fin=ahora + timedelta(hours=1))
        with self.assertRaises(ValidationError):
            c.full_clean()
        Cita(clinica=self.a, paciente=self.pa, profesional=self.da, inicio=ahora,
             fin=ahora + timedelta(hours=1)).full_clean()

    def test_cita_fin_despues_de_inicio(self):
        ahora = timezone.now()
        c = Cita(clinica=self.a, paciente=self.pa, profesional=self.da, inicio=ahora, fin=ahora)
        with self.assertRaises(ValidationError):
            c.full_clean()

    def test_consulta_por_clinica_no_filtra_datos_ajenos(self):
        self.assertEqual(list(Paciente.objects.filter(clinica=self.a)), [self.pa])


class ClinicoYPresupuestoTests(Base):
    def setUp(self):
        self.pa = Paciente.objects.create(clinica=self.a, dni='111', nombres='A', apellidos='A')
        self.da = self.dentista(self.a, 'da@ejemplo.pe')

    def test_pieza_fdi(self):
        odo = Odontograma.objects.create(paciente=self.pa, profesional=self.da, fecha=timezone.now())
        caries = Condicion.objects.get(codigo='caries')
        for ok in (11, 18, 28, 48, 51, 85):
            Hallazgo(odontograma=odo, condicion=caries, pieza_fdi=ok).full_clean()
        for mal in (0, 9, 19, 29, 49, 56, 90):
            with self.assertRaises(ValidationError):
                Hallazgo(odontograma=odo, condicion=caries, pieza_fdi=mal).full_clean()

    def test_total_presupuesto(self):
        t = Tratamiento.objects.create(clinica=self.a, nombre='Resina', precio=100)
        p = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        PresupuestoItem.objects.create(presupuesto=p, tratamiento=t, cantidad=2, precio=100)
        PresupuestoItem.objects.create(presupuesto=p, tratamiento=t, cantidad=1, precio=50)
        self.assertEqual(p.total, 250)

    def test_item_con_tratamiento_de_otra_clinica(self):
        t = Tratamiento.objects.create(clinica=self.b, nombre='Resina', precio=100)
        p = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        with self.assertRaises(ValidationError):
            PresupuestoItem(presupuesto=p, tratamiento=t, precio=100).full_clean()

    def test_presupuesto_con_paciente_de_otra_clinica(self):
        with self.assertRaises(ValidationError):
            Presupuesto(clinica=self.b, paciente=self.pa).full_clean()
