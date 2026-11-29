"""Reglas de publicación de perfiles y de reseñas."""
import re
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone

from clinico.models import Cita
from .models import MODULO, ConfigPublicacion, PerfilProfesional, Resena, ResenaModeracion

MIN_PARA_PROMEDIO = 5
E, A, N = Resena.Estado, ResenaModeracion.Accion, ResenaModeracion.Nivel


# ------------------------------------------------------------------ qué se ve en público
def cv_visible(perfil):
    """Tres llaves: la clínica tiene el módulo, el administrador lo encendió (clínica y odontólogo)
    y el odontólogo aceptó que se publique."""
    clinica = perfil.profesional.clinica
    cfg = ConfigPublicacion.de(clinica)
    return (clinica.tiene_modulo(MODULO) and cfg.mostrar_cv and perfil.mostrar_cv and perfil.acepta_publicar
            and perfil.profesional.membresia.estado == 'activo')


def resenas_visibles(perfil):
    clinica = perfil.profesional.clinica
    cfg = ConfigPublicacion.de(clinica)
    return (clinica.tiene_modulo(MODULO) and cfg.mostrar_resenas and perfil.mostrar_resenas
            and perfil.profesional.membresia.estado == 'activo')


def resumen(profesional):
    """Promedio solo con un mínimo de reseñas publicadas, para que una o dos no lo distorsionen."""
    pub = Resena.objects.filter(profesional=profesional, estado=E.PUBLICADA)
    agg = pub.aggregate(n=Count('id'), prom=Avg('puntaje'))
    dist = {k: pub.filter(puntaje=k).count() for k in range(5, 0, -1)}
    return {'n': agg['n'], 'promedio': f"{agg['prom']:.1f}" if agg['n'] >= MIN_PARA_PROMEDIO else None,
            'distribucion': dist, 'minimo': MIN_PARA_PROMEDIO}


# ------------------------------------------------------------------ filtro automático
_PATRONES = [
    (re.compile(r'\b\d{8}\b'), 'parece incluir un DNI'),
    (re.compile(r'(\+?51[\s-]?)?\b9\d{2}[\s-]?\d{3}[\s-]?\d{3}\b'), 'parece incluir un teléfono'),
    (re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+'), 'incluye un correo'),
    (re.compile(r'(https?://|www\.)\S+', re.I), 'incluye un enlace'),
]
_OFENSIVAS = ['idiota', 'imbecil', 'imbécil', 'estupido', 'estúpido', 'mierda', 'carajo', 'cojudo', 'huevon',
              'huevón', 'conchatumadre', 'ctm', 'puta', 'maldito']


def filtro_automatico(texto):
    """Devuelve los motivos por los que la reseña no debe publicarse sola (lista vacía = publicar)."""
    texto = texto or ''
    motivos = [m for rx, m in _PATRONES if rx.search(texto)]
    palabras = set(re.findall(r'\w+', texto.lower()))
    if palabras & set(_OFENSIVAS):
        motivos.append('parece tener lenguaje ofensivo')
    return motivos


# ------------------------------------------------------------------ el paciente opina (solo web o app)
def citas_por_calificar(paciente, hoy=None):
    ahora = timezone.now()
    desde = ahora - timedelta(days=Resena.DIAS_PARA_OPINAR)
    return (Cita.objects.filter(paciente=paciente, clinica=paciente.clinica, estado=Cita.Estado.ATENDIDA,
                                fin__gte=desde, fin__lte=ahora, resena__isnull=True)
            .select_related('profesional__membresia__usuario').order_by('-inicio'))


def puede_calificar(paciente, cita):
    return citas_por_calificar(paciente).filter(pk=cita.pk).exists()


def _estado_inicial(r):
    if not r.autoriza_publicar:
        r.motivo_filtro = ''
        return E.PRIVADA
    motivos = filtro_automatico(r.comentario)
    r.motivo_filtro = '; '.join(motivos)
    return E.POR_REVISAR if motivos else E.PUBLICADA


def guardar_resena(paciente, cita, datos, resena=None):
    """Crea o edita la reseña del paciente. Se publica sola salvo que el filtro la detenga
    o que el paciente no autorice publicarla."""
    if resena is None:
        if not puede_calificar(paciente, cita):
            raise ValidationError('Esta atención ya no se puede calificar.')
        resena = Resena(clinica=paciente.clinica, paciente=paciente, profesional=cita.profesional, cita=cita)
    elif resena.paciente_id != paciente.pk:
        raise ValidationError('No puedes editar esta reseña.')
    elif resena.estado == E.OCULTA:
        raise ValidationError('Esta reseña fue ocultada por moderación; no se puede editar.')
    for campo in ('puntaje', 'puntualidad', 'explicacion', 'trato', 'limpieza', 'comentario', 'firma',
                  'autoriza_publicar'):
        if campo in datos:
            setattr(resena, campo, datos[campo])
    resena.comentario = (resena.comentario or '').strip()
    resena.estado = _estado_inicial(resena)
    resena.full_clean()
    resena.save()
    return resena


def retirar_resena(paciente, resena):
    if resena.paciente_id != paciente.pk:
        raise ValidationError('No puedes retirar esta reseña.')
    resena.estado = E.RETIRADA
    resena.save(update_fields=['estado', 'editada_en'])


# ------------------------------------------------------------------ moderación (clínica y plataforma)
def validar_moderacion(resena, accion, nivel, motivo=''):
    """Devuelve el estado que tendrá la reseña o explica por qué no se puede."""
    if accion == A.OCULTAR:
        if motivo not in ResenaModeracion.Motivo.values:
            raise ValidationError('Elige un motivo de la lista. Una reseña no se oculta por ser negativa.')
        if resena.estado not in (E.PUBLICADA, E.POR_REVISAR):
            raise ValidationError('Esa reseña no está visible ni por revisar.')
        nuevo = E.OCULTA
    elif accion == A.APROBAR:
        if resena.estado != E.POR_REVISAR:
            raise ValidationError('Solo se aprueban reseñas detenidas por el filtro automático.')
        nuevo = E.PUBLICADA
    elif accion == A.RESTITUIR:
        if resena.estado != E.OCULTA:
            raise ValidationError('Solo se restituye una reseña oculta.')
        ultima = resena.moderaciones.filter(accion=A.OCULTAR).first()
        if nivel == N.CLINICA and ultima and ultima.nivel == N.PLATAFORMA:
            raise ValidationError('La ocultó la plataforma: solo la plataforma puede restituirla.')
        nuevo = E.PUBLICADA
    else:
        raise ValidationError('Acción no válida.')
    return nuevo


def moderar(resena, usuario, accion, nivel, motivo='', nota=''):
    nuevo = validar_moderacion(resena, accion, nivel, motivo)
    with transaction.atomic():
        ResenaModeracion.objects.create(resena=resena, accion=accion, motivo=motivo if accion == A.OCULTAR else '',
                                        nivel=nivel, usuario=usuario, nota=(nota or '')[:300])
        resena.estado = nuevo
        resena.save(update_fields=['estado'])


def responder(resena, usuario, texto):
    texto = (texto or '').strip()
    if not texto:
        raise ValidationError('Escribe la respuesta.')
    if resena.respuesta:
        raise ValidationError('Esta reseña ya tiene una respuesta.')
    resena.respuesta, resena.respondida_por, resena.respondida_en = texto[:600], usuario, timezone.now()
    resena.save(update_fields=['respuesta', 'respondida_por', 'respondida_en'])


def negativas_ocultadas(clinica, dias=30):
    """Alerta para la plataforma: qué parte de las reseñas de 1–2 estrellas ocultó la propia clínica."""
    desde = timezone.now() - timedelta(days=dias)
    neg = Resena.objects.filter(clinica=clinica, puntaje__lte=2, creada_en__gte=desde).exclude(
        estado__in=[E.PRIVADA, E.RETIRADA])
    total = neg.count()
    ocultas = neg.filter(estado=E.OCULTA, moderaciones__accion=A.OCULTAR,
                         moderaciones__nivel=N.CLINICA).distinct().count()
    return {'negativas': total, 'ocultadas_por_clinica': ocultas,
            'porcentaje': round(100 * ocultas / total) if total else 0}
