"""Corte 2: precios de la clínica, presupuestos estimados con versiones, portal del paciente, perfiles y reseñas."""
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from clinico.models import Cita, Paciente
from core.models import ClinicaModulo, Membresia, Modulo, Profesional, Usuario
from perfiles import servicios as ps
from perfiles.models import ConfigPublicacion, PerfilProfesional, Resena, ResenaModeracion
from presupuestos import servicios as sp
from presupuestos.catalogo import INICIAL, sembrar
from presupuestos.models import CambioPrecio, PlanPago, Presupuesto, Tratamiento

from .tests import Base

D = Decimal


class Corte2Base(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.admin = cls.usuario(cls.a, 'adm@a.pe', 'admin')
        cls.resina = Tratamiento.objects.create(clinica=cls.a, nombre='Resina', tipo_precio='fijo', precio=D('100'))
        cls.endo = Tratamiento.objects.create(clinica=cls.a, nombre='Endodoncia molar', tipo_precio='rango',
                                              precio=D('600'), precio_max=D('850'))
        cls.alin = Tratamiento.objects.create(clinica=cls.a, nombre='Alineadores', tipo_precio='a_evaluar')
        cls.sin = Tratamiento.objects.create(clinica=cls.a, nombre='Sellantes')
        cls.ajeno = Tratamiento.objects.create(clinica=cls.b, nombre='Resina B', tipo_precio='fijo', precio=D('90'))
        # María tiene acceso a su web
        cls.u_maria = Usuario.objects.create_user('maria@correo.pe', 'clave-segura-1')
        Membresia.objects.create(clinica=cls.a, usuario=cls.u_maria, rol='paciente', estado='activo')
        Paciente.objects.filter(pk=cls.pa.pk).update(usuario=cls.u_maria)
        cls.pa.refresh_from_db()

    def presupuesto(self, *tratamientos, enviar=True):
        pr = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        for t in tratamientos:
            sp.agregar_item(pr, t)
        if enviar:
            sp.enviar(pr, self.ana.usuario)
        return pr


class CatalogoTests(Corte2Base):
    def test_la_siembra_crea_tratamientos_sin_precio_y_no_duplica(self):
        n = sembrar(self.b)
        self.assertEqual(n, len(INICIAL))
        self.assertEqual(sembrar(self.b), 0)
        self.assertFalse(Tratamiento.objects.filter(clinica=self.b).exclude(nombre='Resina B')
                         .exclude(tipo_precio='sin_precio').exists())

    def test_reglas_de_cada_tipo_de_precio(self):
        t = Tratamiento(clinica=self.a, nombre='X')
        for tipo, p, m in [('fijo', None, None), ('desde', D('0'), None), ('rango', D('500'), D('400')),
                           ('rango', D('500'), None), ('a_evaluar', D('10'), None), ('fijo', D('10'), D('20'))]:
            t.tipo_precio, t.precio, t.precio_max = tipo, p, m
            with self.assertRaises(ValidationError, msg=tipo):
                t.full_clean()
        self.assertEqual(self.endo.texto_precio, 'S/ 600 – S/ 850')

    def test_odontologo_edita_precio_y_queda_en_la_bitacora(self):
        self.entrar(self.a, 'ana@a.pe')
        r = self.client.post(reverse('web:tratamiento_editar', args=[self.resina.pk]),
                             {'nombre': 'Resina', 'categoria': 'operatoria', 'unidad': 'pieza', 'tipo_precio': 'desde',
                              'precio': '120', 'incluye_igv': 'on', 'activo': 'on'})
        self.assertRedirects(r, reverse('web:tratamientos'))
        self.resina.refresh_from_db()
        self.assertEqual((self.resina.tipo_precio, self.resina.precio), ('desde', D('120.00')))
        c = CambioPrecio.objects.get(tratamiento=self.resina)
        self.assertEqual((c.antes, c.despues, c.usuario.email), ('S/ 100', 'desde S/ 120', 'ana@a.pe'))

    def test_recepcion_ve_precios_pero_no_los_edita(self):
        self.entrar(self.a, 'rec@a.pe')
        self.assertContains(self.client.get(reverse('web:tratamientos')), 'S/ 600 – S/ 850')
        r = self.client.post(reverse('web:tratamiento_editar', args=[self.resina.pk]), {'tipo_precio': 'fijo', 'precio': '1'})
        self.assertEqual(r.status_code, 404)

    def test_no_se_edita_un_tratamiento_de_otra_clinica(self):
        self.entrar(self.a, 'ana@a.pe')
        self.assertEqual(self.client.get(reverse('web:tratamiento_editar', args=[self.ajeno.pk])).status_code, 404)


class PresupuestoTests(Corte2Base):
    def test_totales_estimados_con_rango_y_a_evaluar(self):
        pr = self.presupuesto(self.resina, self.endo, self.alin)
        self.assertEqual((pr.total, pr.total_max), (D('700'), D('950')))
        self.assertTrue(pr.es_rango and pr.tiene_a_evaluar)
        self.assertFalse(sp.puede_plan_de_pago(pr))

    def test_no_se_cotiza_sin_precio_ni_con_tratamiento_ajeno(self):
        pr = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        for t in (self.sin, self.ajeno):
            with self.assertRaises(ValidationError):
                sp.agregar_item(pr, t)

    def test_precio_propio_para_un_paciente(self):
        pr = Presupuesto.objects.create(clinica=self.a, paciente=self.pa)
        i = sp.agregar_item(pr, self.endo, precio=D('700'))
        self.assertEqual((i.tipo_precio, i.precio), ('fijo', D('700')))

    def test_enviado_no_se_edita_y_el_cambio_pide_motivo_y_nueva_aceptacion(self):
        pr = self.presupuesto(self.resina)
        with self.assertRaises(ValidationError):
            sp.agregar_item(pr, self.endo)
        sp.responder(pr, self.u_maria, True)
        with self.assertRaises(ValidationError):
            sp.nueva_version(pr, self.ana.usuario, '  ')
        sp.nueva_version(pr, self.ana.usuario, 'En la radiografía se vio que necesita endodoncia')
        pr.refresh_from_db()
        self.assertEqual((pr.version, pr.estado, pr.respondido_en), (2, 'borrador', None))
        v = pr.versiones.get()
        self.assertEqual((v.version, v.detalle['estado'], v.detalle['total']), (1, 'aprobado', '100.00'))
        sp.agregar_item(pr, self.endo)
        sp.enviar(pr, self.ana.usuario)
        self.assertEqual(Presupuesto.objects.get(pk=pr.pk).estado, 'enviado')

    def test_vencido_no_se_puede_aceptar(self):
        pr = self.presupuesto(self.resina)
        Presupuesto.objects.filter(pk=pr.pk).update(vigencia_hasta=timezone.localdate() - timedelta(days=1))
        pr.refresh_from_db()
        with self.assertRaises(ValidationError):
            sp.responder(pr, self.u_maria, True)

    def test_flujo_web_del_odontologo(self):
        self.entrar(self.a, 'ana@a.pe')
        r = self.client.post(reverse('web:presupuesto_nuevo', args=[self.pa.pk]))
        pr = Presupuesto.objects.get(paciente=self.pa)
        self.client.post(reverse('web:presupuesto_item_agregar', args=[pr.pk]), {'tratamiento': self.endo.pk, 'pieza_fdi': '36', 'cantidad': '1'})
        self.client.post(reverse('web:presupuesto_item_agregar', args=[pr.pk]), {'tratamiento': self.ajeno.pk})
        self.assertEqual(pr.items.count(), 1)
        self.client.post(reverse('web:presupuesto_enviar', args=[pr.pk]), {'dias': '15'})
        pr.refresh_from_db()
        self.assertEqual(pr.estado, 'enviado')
        self.assertEqual(pr.vigencia_hasta, timezone.localdate() + timedelta(days=15))
        page = self.client.get(reverse('web:presupuesto', args=[pr.pk]))
        self.assertContains(page, 'Precios estimados')
        self.assertContains(page, 'S/ 600 – S/ 850')

    def test_recepcion_registra_firma_en_consulta_pero_no_arma_presupuestos(self):
        pr = self.presupuesto(self.resina)
        self.entrar(self.a, 'rec@a.pe')
        self.assertEqual(self.client.post(reverse('web:presupuesto_nuevo', args=[self.pa.pk])).status_code, 404)
        self.client.post(reverse('web:presupuesto_firma_consulta', args=[pr.pk]), {'acepta': '1'})
        pr.refresh_from_db()
        self.assertEqual((pr.estado, pr.aceptado_como, pr.respondido_por.email), ('aprobado', 'consulta', 'rec@a.pe'))

    def test_plan_de_pago_solo_con_aceptacion_y_precios_fijos(self):
        con_rango = self.presupuesto(self.resina, self.endo)
        sp.responder(con_rango, self.u_maria, True)
        fijo = self.presupuesto(self.resina)
        self.entrar(self.a, 'rec@a.pe')
        datos = {'prima': '0', 'cuotas': '2', 'frecuencia': 'mensual', 'primer_vencimiento': '2026-12-10'}
        self.client.post(reverse('web:plan_pago_crear', args=[con_rango.pk]), datos)
        self.client.post(reverse('web:plan_pago_crear', args=[fijo.pk]), datos)   # aún sin aceptar
        self.assertFalse(PlanPago.objects.exists())
        sp.responder(fijo, self.u_maria, True)
        self.client.post(reverse('web:plan_pago_crear', args=[fijo.pk]), datos)
        self.assertTrue(PlanPago.objects.filter(presupuesto=fijo).exists())
        with self.assertRaises(ValidationError):
            sp.nueva_version(Presupuesto.objects.get(pk=fijo.pk), self.ana.usuario, 'cambio')


class PortalTests(Corte2Base):
    def entrar_maria(self):
        return self.entrar(self.a, 'maria@correo.pe')

    def test_el_paciente_entra_a_su_portal_y_no_a_las_pantallas_del_personal(self):
        self.assertRedirects(self.entrar_maria(), reverse('web:portal'))
        for url in (reverse('web:agenda'), reverse('web:pacientes'), reverse('web:tratamientos'),
                    reverse('web:paciente', args=[self.pa.pk])):
            self.assertRedirects(self.client.get(url), reverse('web:portal'))

    def test_el_personal_no_entra_al_portal(self):
        self.entrar(self.a, 'ana@a.pe')
        self.assertRedirects(self.client.get(reverse('web:portal')), reverse('web:agenda'))

    def test_ve_y_acepta_solo_sus_presupuestos_enviados(self):
        mio = self.presupuesto(self.resina, self.endo)
        borrador = self.presupuesto(self.resina, enviar=False)
        otra = Paciente.objects.create(clinica=self.a, dni='33333333', nombres='Ana', apellidos='Paz')
        ajeno = Presupuesto.objects.create(clinica=self.a, paciente=otra)
        sp.agregar_item(ajeno, self.resina); sp.enviar(ajeno, self.ana.usuario)
        self.entrar_maria()
        self.assertContains(self.client.get(reverse('web:portal_presupuesto', args=[mio.pk])), 'Precios estimados')
        for pr in (borrador, ajeno):
            self.assertEqual(self.client.get(reverse('web:portal_presupuesto', args=[pr.pk])).status_code, 404)
            self.assertEqual(self.client.post(reverse('web:portal_responder', args=[pr.pk]), {'acepta': '1'}).status_code, 404)
        self.client.post(reverse('web:portal_responder', args=[mio.pk]), {'acepta': '1'})
        mio.refresh_from_db()
        self.assertEqual((mio.estado, mio.aceptado_como, mio.respondido_por), ('aprobado', 'portal', self.u_maria))

    def test_invitacion_crea_acceso_y_enlace_para_la_contrasena(self):
        self.entrar(self.a, 'rec@a.pe')
        self.client.post(reverse('web:invitar_paciente', args=[self.pa.pk]), {'email': 'Nuevo@Correo.pe'})
        enlace = self.client.get(reverse('web:paciente', args=[self.pa.pk])).context['enlace_activacion']
        self.pa.refresh_from_db()
        self.assertEqual(self.pa.usuario.email, 'nuevo@correo.pe')
        self.assertFalse(self.pa.usuario.has_usable_password())
        self.client.logout()
        ruta = enlace.split('testserver')[1]
        self.client.post(ruta, {'password1': 'Sonrisa-2026x', 'password2': 'Sonrisa-2026x'})
        self.assertEqual(self.client.get(ruta).status_code, 400)        # el enlace ya no sirve
        self.assertRedirects(self.entrar(self.a, 'nuevo@correo.pe', 'Sonrisa-2026x'), reverse('web:portal'))

    def test_no_se_invita_con_el_correo_del_personal_y_el_dentista_no_invita(self):
        self.entrar(self.a, 'rec@a.pe')
        self.client.post(reverse('web:invitar_paciente', args=[self.pa.pk]), {'email': 'ana@a.pe'})
        self.assertEqual(Membresia.objects.get(usuario__email='ana@a.pe').rol, 'dentista')
        self.client.logout()
        self.entrar(self.a, 'ana@a.pe')
        self.assertEqual(self.client.post(reverse('web:invitar_paciente', args=[self.pa.pk]), {'email': 'x@y.pe'}).status_code, 404)

    def test_quitar_acceso(self):
        self.entrar(self.a, 'rec@a.pe')
        self.client.post(reverse('web:quitar_acceso_paciente', args=[self.pa.pk]))
        self.client.logout()
        self.assertContains(self.entrar_maria(), 'aún no está habilitado')


class ResenasBase(Corte2Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        ClinicaModulo.objects.create(clinica=cls.a, modulo=Modulo.objects.get(codigo='perfil_resenas'))
        cls.a.slug_publico = 'sonrisa-norte'; cls.a.save()
        ahora = timezone.now()
        cls.cita = Cita.objects.create(clinica=cls.a, paciente=cls.pa, profesional=cls.prof_a, estado='atendida',
                                       inicio=ahora - timedelta(days=2, hours=1), fin=ahora - timedelta(days=2))

    def opinar(self, cita=None, paciente=None, **datos):
        d = {'puntaje': 5, 'comentario': 'Muy buena atención', 'autoriza_publicar': True}
        d.update(datos)
        return ps.guardar_resena(paciente or self.pa, cita or self.cita, d)

    def publicar(self):
        cfg = ConfigPublicacion.de(self.a); cfg.mostrar_cv = cfg.mostrar_resenas = True; cfg.save()


class ResenaTests(ResenasBase):
    def test_se_publica_sola_y_solo_una_por_cita(self):
        r = self.opinar()
        self.assertEqual(r.estado, 'publicada')
        with self.assertRaises(ValidationError):
            self.opinar()

    def test_solo_citas_atendidas_propias_y_dentro_de_30_dias(self):
        ahora = timezone.now()
        pendiente = Cita.objects.create(clinica=self.a, paciente=self.pa, profesional=self.prof_a,
                                        inicio=ahora - timedelta(hours=3), fin=ahora - timedelta(hours=2))
        vieja = Cita.objects.create(clinica=self.a, paciente=self.pa, profesional=self.prof_a, estado='atendida',
                                    inicio=ahora - timedelta(days=40), fin=ahora - timedelta(days=40) + timedelta(hours=1))
        otra = Paciente.objects.create(clinica=self.a, dni='33333333', nombres='Ana', apellidos='Paz')
        for cita, pac in ((pendiente, self.pa), (vieja, self.pa), (self.cita, otra)):
            with self.assertRaises(ValidationError):
                self.opinar(cita, pac)

    def test_filtro_automatico_detiene_datos_personales_e_insultos(self):
        for texto in ('Llámame al 987 654 321', 'Mi DNI es 45678901', 'Escríbeme a yo@correo.com',
                      'Mira www.otraclinica.pe', 'La doctora es una idiota'):
            Resena.objects.all().delete()
            self.assertEqual(self.opinar(comentario=texto).estado, 'por_revisar', texto)

    def test_sin_autorizacion_solo_la_ve_la_clinica(self):
        self.assertEqual(self.opinar(autoriza_publicar=False).estado, 'privada')

    def test_el_paciente_edita_y_retira(self):
        r = self.opinar()
        ps.guardar_resena(self.pa, self.cita, {'puntaje': 2, 'comentario': 'Esperé mucho'}, resena=r)
        r.refresh_from_db(); self.assertEqual((r.puntaje, r.estado), (2, 'publicada'))
        ps.retirar_resena(self.pa, r)
        self.assertEqual(Resena.objects.get(pk=r.pk).estado, 'retirada')

    def test_flujo_web_del_paciente(self):
        self.entrar(self.a, 'maria@correo.pe')
        self.assertContains(self.client.get(reverse('web:portal')), '¿Cómo te atendieron?')
        self.client.post(reverse('web:portal_calificar', args=[self.cita.pk]),
                         {'puntaje': '4', 'trato': '5', 'comentario': 'Bien', 'firma': 'anonimo', 'autoriza_publicar': 'on'})
        r = Resena.objects.get()
        self.assertEqual((r.puntaje, r.trato, r.firma, r.origen, r.estado), (4, 5, 'anonimo', 'web', 'publicada'))
        self.assertEqual(r.nombre_publico, 'Paciente verificado')

    def test_el_personal_no_puede_escribir_resenas_por_el_paciente(self):
        self.entrar(self.a, 'adm@a.pe')
        r = self.client.post(reverse('web:portal_calificar', args=[self.cita.pk]), {'puntaje': '5', 'autoriza_publicar': 'on'})
        self.assertRedirects(r, reverse('web:agenda'))
        self.assertFalse(Resena.objects.exists())


class ModeracionTests(ResenasBase):
    def test_ocultar_exige_motivo_de_la_lista(self):
        r = self.opinar(puntaje=1, comentario='No me gustó')
        with self.assertRaises(ValidationError):
            ps.moderar(r, self.admin.usuario, 'ocultar', 'clinica', motivo='es negativa')
        ps.moderar(r, self.admin.usuario, 'ocultar', 'clinica', motivo='no_relacionado')
        r.refresh_from_db(); self.assertEqual(r.estado, 'oculta')
        m = r.moderaciones.get()
        self.assertEqual((m.nivel, m.motivo, m.usuario.email), ('clinica', 'no_relacionado', 'adm@a.pe'))

    def test_lo_que_oculta_la_plataforma_solo_lo_restituye_la_plataforma(self):
        r = self.opinar()
        ps.moderar(r, None, 'ocultar', 'plataforma', motivo='spam')
        with self.assertRaises(ValidationError):
            ps.moderar(r, self.admin.usuario, 'restituir', 'clinica')
        ps.moderar(r, None, 'restituir', 'plataforma')
        self.assertEqual(Resena.objects.get(pk=r.pk).estado, 'publicada')

    def test_la_plataforma_restituye_lo_que_oculto_la_clinica_y_se_ve_la_alerta(self):
        r = self.opinar(puntaje=1)
        ps.moderar(r, self.admin.usuario, 'ocultar', 'clinica', motivo='ofensivo')
        self.assertEqual(ps.negativas_ocultadas(self.a)['porcentaje'], 100)
        ps.moderar(r, None, 'restituir', 'plataforma')
        self.assertEqual(Resena.objects.get(pk=r.pk).estado, 'publicada')

    def test_web_solo_el_admin_oculta_y_el_dentista_responde_las_suyas(self):
        r = self.opinar()
        self.entrar(self.a, 'ana@a.pe')
        self.assertEqual(self.client.post(reverse('web:resena_accion', args=[r.pk]), {'accion': 'ocultar', 'motivo': 'spam'}).status_code, 404)
        self.client.post(reverse('web:resena_accion', args=[r.pk]), {'accion': 'responder', 'respuesta': '¡Gracias, María!'})
        self.assertEqual(Resena.objects.get(pk=r.pk).respuesta, '¡Gracias, María!')
        self.client.logout()
        self.entrar(self.a, 'adm@a.pe')
        self.client.post(reverse('web:resena_accion', args=[r.pk]), {'accion': 'ocultar', 'motivo': 'spam'})
        self.assertEqual(Resena.objects.get(pk=r.pk).estado, 'oculta')

    def test_un_admin_de_otra_clinica_no_modera(self):
        r = self.opinar()
        self.usuario(self.b, 'admb@b.pe', 'admin')
        ClinicaModulo.objects.create(clinica=self.b, modulo=Modulo.objects.get(codigo='perfil_resenas'))
        self.entrar(self.b, 'admb@b.pe')
        self.assertEqual(self.client.post(reverse('web:resena_accion', args=[r.pk]), {'accion': 'ocultar', 'motivo': 'spam'}).status_code, 404)

    def test_el_dentista_solo_ve_sus_resenas(self):
        self.opinar()
        otra = Usuario.objects.create_user('carlos@a.pe', 'clave-segura-1')
        Profesional.objects.create(membresia=Membresia.objects.create(clinica=self.a, usuario=otra, rol='dentista', estado='activo'))
        self.entrar(self.a, 'carlos@a.pe')
        self.assertNotContains(self.client.get(reverse('web:resenas')), 'Muy buena atención')


class PublicacionTests(ResenasBase):
    def url(self):
        return reverse('web:odontologo_publico', args=['sonrisa-norte', self.prof_a.pk])

    def test_todo_apagado_por_defecto(self):
        self.opinar()
        self.assertEqual(self.client.get(reverse('web:clinica_publica', args=['sonrisa-norte'])).status_code, 404)

    def test_el_cv_necesita_la_aceptacion_del_odontologo(self):
        self.publicar()
        perfil = PerfilProfesional.de(self.prof_a)
        perfil.presentacion = 'Endodoncista con 10 años'; perfil.save()
        self.assertFalse(ps.cv_visible(perfil))
        self.assertNotContains(self.client.get(self.url()), 'Endodoncista con 10 años')
        self.entrar(self.a, 'adm@a.pe')       # el administrador no puede aceptar por él
        self.client.post(reverse('web:perfil_odontologo', args=[self.prof_a.pk]), {'accion': 'aceptar'})
        self.assertFalse(PerfilProfesional.de(self.prof_a).acepta_publicar)
        self.client.logout()
        self.entrar(self.a, 'ana@a.pe')
        self.client.post(reverse('web:mi_perfil'), {'accion': 'aceptar'})
        self.client.logout()
        self.assertContains(self.client.get(self.url()), 'Endodoncista con 10 años')

    def test_especialista_solo_con_rne(self):
        Profesional.objects.filter(pk=self.prof_a.pk).update(especialidad='Endodoncia')
        perfil = PerfilProfesional.de(Profesional.objects.get(pk=self.prof_a.pk))
        self.assertEqual(perfil.titulo_especialidad, '')
        perfil.rne = '1234'
        self.assertEqual(perfil.titulo_especialidad, 'Especialista en Endodoncia')

    def test_promedio_solo_desde_cinco_resenas(self):
        self.publicar()
        self.opinar(puntaje=4)
        self.assertIsNone(ps.resumen(self.prof_a)['promedio'])
        ahora = timezone.now()
        for i in range(4):
            p = Paciente.objects.create(clinica=self.a, dni=f'5000000{i}', nombres='P', apellidos=f'X{i}')
            c = Cita.objects.create(clinica=self.a, paciente=p, profesional=self.prof_a, estado='atendida',
                                    inicio=ahora - timedelta(days=3), fin=ahora - timedelta(days=3) + timedelta(hours=1))
            self.opinar(c, p, puntaje=5)
        self.assertEqual(ps.resumen(self.prof_a)['promedio'], '4.8')
        self.assertContains(self.client.get(self.url()), '4.8')

    def test_las_ocultas_no_se_ven_y_se_pueden_reportar(self):
        self.publicar()
        r1 = self.opinar(comentario='Excelente trato')
        page = self.client.get(self.url())
        self.assertContains(page, 'Excelente trato')
        self.assertNotContains(page, 'Quispe')            # nunca el apellido completo
        self.client.post(reverse('web:reportar', args=['sonrisa-norte', r1.pk]), {'motivo': 'spam'})
        self.assertEqual(r1.reportes.get().motivo, 'spam')
        ps.moderar(r1, self.admin.usuario, 'ocultar', 'clinica', motivo='duplicada')
        self.assertNotContains(self.client.get(self.url()), 'Excelente trato')

    def test_sin_el_modulo_no_hay_pagina(self):
        self.publicar()
        ClinicaModulo.objects.filter(clinica=self.a).delete()
        self.assertEqual(self.client.get(self.url()).status_code, 404)
