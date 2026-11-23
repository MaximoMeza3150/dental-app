from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from clinico.models import Cita, Condicion, Hallazgo, Odontograma, Paciente
from core.models import Clinica, Membresia, Pais, Plan, Profesional, Usuario
from presupuestos.models import PlanPago, Pago, Presupuesto, PresupuestoItem, Tratamiento


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('sembrar_catalogos', verbosity=0)
        pe = Pais.objects.get(iso='PE')
        cls.cons = Plan.objects.get(nombre='Consultorio')
        cls.gratis = Plan.objects.get(nombre='Gratis')
        cls.a = Clinica.objects.create(pais=pe, codigo='150421', nombre='Sonrisa Norte', plan=cls.cons, estado='activa')
        cls.b = Clinica.objects.create(pais=pe, codigo='150422', nombre='Dental Sur', plan=cls.cons, estado='activa')
        cls.ana = cls.usuario(cls.a, 'ana@a.pe', 'dentista')
        cls.prof_a = Profesional.objects.create(membresia=cls.ana)
        cls.recep = cls.usuario(cls.a, 'rec@a.pe', 'recepcion')
        cls.beto = cls.usuario(cls.b, 'beto@b.pe', 'dentista')
        cls.pa = Paciente.objects.create(clinica=cls.a, dni='11111111', nombres='María', apellidos='Quispe')
        cls.pb = Paciente.objects.create(clinica=cls.b, dni='22222222', nombres='Luis', apellidos='Rojas')

    @classmethod
    def usuario(cls, clinica, email, rol):
        u = Usuario.objects.create_user(email, 'clave-segura-1')
        return Membresia.objects.create(clinica=clinica, usuario=u, rol=rol, estado='activo')

    def entrar(self, clinica, email, clave='clave-segura-1'):
        cache.clear()
        self.client.post(reverse('web:inicio'), {'pais': 'PE', 'codigo': clinica.codigo})
        return self.client.post(reverse('web:ingresar'), {'email': email, 'password': clave})


class IngresoTests(Base):
    def test_codigo_valido_lleva_al_login_y_muestra_el_nombre(self):
        cache.clear()
        r = self.client.post(reverse('web:inicio'), {'pais': 'PE', 'codigo': '150421'})
        self.assertRedirects(r, reverse('web:ingresar'))
        self.assertContains(self.client.get(reverse('web:ingresar')), 'Sonrisa Norte')

    def test_codigo_inexistente_y_clinica_suspendida_dan_el_mismo_mensaje(self):
        cache.clear()
        Clinica.objects.filter(pk=self.b.pk).update(estado='suspendida')
        r1 = self.client.post(reverse('web:inicio'), {'pais': 'PE', 'codigo': '999999'})
        r2 = self.client.post(reverse('web:inicio'), {'pais': 'PE', 'codigo': '150422'})
        self.assertContains(r1, 'No encontramos una clínica')
        self.assertContains(r2, 'No encontramos una clínica')

    def test_limite_de_intentos_frena_la_enumeracion(self):
        cache.clear()
        for _ in range(10):
            self.client.post(reverse('web:inicio'), {'pais': 'PE', 'codigo': '000000'})
        r = self.client.post(reverse('web:inicio'), {'pais': 'PE', 'codigo': '150421'})
        self.assertEqual(r.status_code, 429)

    def test_correo_no_invitado_no_entra_aunque_la_clave_sea_correcta(self):
        Usuario.objects.create_user('intruso@gmail.com', 'clave-segura-1')
        r = self.entrar(self.a, 'intruso@gmail.com')
        self.assertContains(r, 'aún no está habilitado')
        self.assertRedirects(self.client.get(reverse('web:agenda')), reverse('web:inicio'))

    def test_usuario_de_otra_clinica_no_entra_con_el_codigo_ajeno(self):
        r = self.entrar(self.a, 'beto@b.pe')
        self.assertContains(r, 'aún no está habilitado')

    def test_membresia_suspendida_o_invitada_no_entra(self):
        for estado in ('suspendido', 'invitado'):
            Membresia.objects.filter(pk=self.recep.pk).update(estado=estado)
            self.assertContains(self.entrar(self.a, 'rec@a.pe'), 'aún no está habilitado')

    def test_clave_incorrecta(self):
        self.assertContains(self.entrar(self.a, 'ana@a.pe', 'mala'), 'incorrectos')

    def test_entrar_correctamente_lleva_a_la_agenda(self):
        self.assertRedirects(self.entrar(self.a, 'ana@a.pe'), reverse('web:agenda'))

    def test_si_suspenden_la_membresia_la_sesion_se_corta(self):
        self.entrar(self.a, 'ana@a.pe')
        Membresia.objects.filter(pk=self.ana.pk).update(estado='suspendido')
        self.assertRedirects(self.client.get(reverse('web:agenda')), reverse('web:inicio'))


class AislamientoTests(Base):
    def test_no_se_puede_ver_un_paciente_de_otra_clinica(self):
        self.entrar(self.a, 'ana@a.pe')
        self.assertEqual(self.client.get(reverse('web:paciente', args=[self.pb.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('web:odontograma', args=[self.pb.pk])).status_code, 404)

    def test_no_se_puede_ver_un_presupuesto_ajeno(self):
        pr = Presupuesto.objects.create(clinica=self.b, paciente=self.pb)
        self.entrar(self.a, 'ana@a.pe')
        self.assertEqual(self.client.get(reverse('web:presupuesto', args=[pr.pk])).status_code, 404)

    def test_no_se_puede_marcar_hallazgo_en_paciente_ajeno(self):
        self.entrar(self.a, 'ana@a.pe')
        r = self.client.post(reverse('web:odontograma_marcar', args=[self.pb.pk]), {'pieza': 16, 'condicion': 'caries'})
        self.assertEqual(r.status_code, 404)
        self.assertFalse(Hallazgo.objects.exists())

    def test_la_lista_de_pacientes_solo_trae_los_de_mi_clinica(self):
        self.entrar(self.a, 'ana@a.pe')
        r = self.client.get(reverse('web:pacientes'))
        self.assertContains(r, 'Quispe')
        self.assertNotContains(r, 'Rojas')

    def test_dentista_solo_ve_sus_citas_y_recepcion_ve_todas(self):
        otra = Usuario.objects.create_user('carlos@a.pe', 'x')
        mc = Membresia.objects.create(clinica=self.a, usuario=otra, rol='dentista', estado='activo')
        pc = Profesional.objects.create(membresia=mc)
        ini = timezone.now().replace(hour=15, minute=0, second=0, microsecond=0)
        while ini.weekday() > 4:
            ini += timedelta(days=1)
        Cita.objects.create(clinica=self.a, paciente=self.pa, profesional=self.prof_a, inicio=ini, fin=ini + timedelta(hours=1), motivo='Limpieza-ANA')
        Cita.objects.create(clinica=self.a, paciente=self.pa, profesional=pc, inicio=ini, fin=ini + timedelta(hours=1), motivo='Control-CARLOS')
        url = reverse('web:agenda') + '?semana=' + ini.date().isoformat()
        self.entrar(self.a, 'ana@a.pe')
        r = self.client.get(url)
        self.assertContains(r, 'Limpieza-ANA'); self.assertNotContains(r, 'Control-CARLOS')
        self.client.logout()
        self.entrar(self.a, 'rec@a.pe')
        r = self.client.get(url)
        self.assertContains(r, 'Limpieza-ANA'); self.assertContains(r, 'Control-CARLOS')


class OdontogramaTests(Base):
    def test_pagina_y_registro_de_hallazgo(self):
        self.entrar(self.a, 'ana@a.pe')
        r = self.client.post(reverse('web:odontograma_marcar', args=[self.pa.pk]), {'pieza': 16, 'condicion': 'caries', 'superficie': 'oclusal'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Hallazgo.objects.get().pieza_fdi, 16)
        page = self.client.get(reverse('web:odontograma', args=[self.pa.pk]) + '?pieza=16')
        self.assertContains(page, 'Diente 16, primer molar, caries O')

    def test_pieza_invalida_no_se_guarda(self):
        self.entrar(self.a, 'ana@a.pe')
        self.client.post(reverse('web:odontograma_marcar', args=[self.pa.pk]), {'pieza': 19, 'condicion': 'caries'})
        self.assertFalse(Hallazgo.objects.exists())

    def test_recepcion_no_puede_registrar_hallazgos(self):
        self.entrar(self.a, 'rec@a.pe')
        r = self.client.post(reverse('web:odontograma_marcar', args=[self.pa.pk]), {'pieza': 16, 'condicion': 'caries'})
        self.assertEqual(r.status_code, 404)

    def test_plan_gratis_incluye_odontograma_pero_un_plan_sin_el_modulo_se_bloquea(self):
        from core.models import PlanModulo
        PlanModulo.objects.filter(plan=self.cons, modulo__codigo='odontograma').delete()
        self.entrar(self.a, 'ana@a.pe')
        self.assertEqual(self.client.get(reverse('web:odontograma', args=[self.pa.pk])).status_code, 403)


class PlanPagoTests(Base):
    def setUp(self):
        t = Tratamiento.objects.create(clinica=self.a, nombre='Ortodoncia', precio=Decimal('1000.00'))
        self.pr = Presupuesto.objects.create(clinica=self.a, paciente=self.pa, estado='aprobado')
        PresupuestoItem.objects.create(presupuesto=self.pr, tratamiento=t, cantidad=1, precio=Decimal('1000.00'))

    def test_reparte_el_saldo_y_la_ultima_cuota_absorbe_el_redondeo(self):
        plan = PlanPago.generar(self.pr, Decimal('100'), 3, date(2026, 12, 15))
        montos = [c.monto for c in plan.cuotas.all()]
        self.assertEqual(montos, [Decimal('300.00'), Decimal('300.00'), Decimal('300.00')])
        self.pr2 = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        t = Tratamiento.objects.get(clinica=self.a)
        PresupuestoItem.objects.create(presupuesto=self.pr2, tratamiento=t, cantidad=1, precio=Decimal('100.00'))
        p2 = PlanPago.generar(self.pr2, 0, 3, date(2026, 12, 15))
        self.assertEqual(sum(c.monto for c in p2.cuotas.all()), Decimal('100.00'))
        self.assertEqual([c.monto for c in p2.cuotas.all()][-1], Decimal('33.34'))

    def test_vencimientos_mensuales_respetan_fin_de_mes(self):
        plan = PlanPago.generar(self.pr, 0, 3, date(2026, 1, 31))
        self.assertEqual([c.vence_el for c in plan.cuotas.all()], [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)])

    def test_prima_mayor_al_total_se_rechaza(self):
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            PlanPago.generar(self.pr, Decimal('1500'), 3, date(2026, 12, 1))

    def test_flujo_web_crea_plan_registra_la_prima_y_cobra_una_cuota(self):
        self.entrar(self.a, 'rec@a.pe')
        self.client.post(reverse('web:plan_pago_crear', args=[self.pr.pk]),
                         {'prima': '250', 'cuotas': '3', 'frecuencia': 'mensual', 'primer_vencimiento': '2026-12-10'})
        self.assertEqual(self.pr.plan_pago.cuotas.count(), 3)
        self.assertEqual(self.pr.pagado, Decimal('250.00'))
        c = self.pr.plan_pago.cuotas.first()
        self.client.post(reverse('web:cuota_pagar', args=[self.pr.pk, c.pk]), {'metodo': 'yape_plin'})
        c.refresh_from_db(); self.assertTrue(c.pagada)
        self.assertEqual(self.pr.saldo, Decimal('500.00'))
        self.client.post(reverse('web:cuota_pagar', args=[self.pr.pk, c.pk]), {'metodo': 'efectivo'})
        self.assertEqual(Pago.objects.count(), 2)   # no se cobra dos veces la misma cuota

    def test_no_se_cobra_una_cuota_de_otro_presupuesto(self):
        otro = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        self.entrar(self.a, 'rec@a.pe')
        plan = PlanPago.generar(self.pr, 0, 2, date(2026, 12, 10))
        r = self.client.post(reverse('web:cuota_pagar', args=[otro.pk, plan.cuotas.first().pk]), {'metodo': 'efectivo'})
        self.assertEqual(r.status_code, 404)

    def test_plan_gratis_no_puede_crear_planes_de_pago(self):
        Clinica.objects.filter(pk=self.a.pk).update(plan=self.gratis)
        self.entrar(self.a, 'rec@a.pe')
        r = self.client.post(reverse('web:plan_pago_crear', args=[self.pr.pk]), {'prima': '0', 'cuotas': '2', 'primer_vencimiento': '2026-12-10'})
        self.assertEqual(r.status_code, 404)
        self.assertFalse(PlanPago.objects.exists())

    def test_pagina_del_presupuesto_con_plan(self):
        PlanPago.generar(self.pr, 0, 2, date(2026, 12, 10))
        self.entrar(self.a, 'rec@a.pe')
        self.assertContains(self.client.get(reverse('web:presupuesto', args=[self.pr.pk])), 'Plan de pago')
