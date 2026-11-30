"""Página pública de la clínica: perfiles de sus odontólogos y reseñas, solo si la clínica lo activó."""
from django.contrib import messages
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.models import Clinica, Membresia, Profesional
from perfiles import servicios as ps
from perfiles.models import MODULO, ConfigPublicacion, PerfilProfesional, Resena, ResenaModeracion


def _clinica(slug):
    c = Clinica.objects.filter(slug_publico=slug).first()
    if c is None or not c.puede_ingresar() or not c.tiene_modulo(MODULO):
        raise Http404
    cfg = ConfigPublicacion.de(c)
    if not (cfg.mostrar_cv or cfg.mostrar_resenas):
        raise Http404
    return c


def _ficha(prof):
    perfil = PerfilProfesional.de(prof)
    cv, res = ps.cv_visible(perfil), ps.resenas_visibles(perfil)
    if not (cv or res):
        return None
    return {'prof': prof, 'perfil': perfil, 'cv': cv, 'resenas': res, 'resumen': ps.resumen(prof) if res else None,
            'verificada': cv and perfil.colegiatura_vigente()}


def clinica_publica(request, slug):
    c = _clinica(slug)
    profs = Profesional.objects.filter(membresia__clinica=c, membresia__estado=Membresia.Estado.ACTIVO).select_related(
        'membresia__usuario')
    fichas = [f for f in (_ficha(p) for p in profs) if f]
    return render(request, 'web/publico_clinica.html', {'c': c, 'fichas': fichas})


def odontologo_publico(request, slug, prof_id):
    c = _clinica(slug)
    prof = get_object_or_404(Profesional, pk=prof_id, membresia__clinica=c, membresia__estado=Membresia.Estado.ACTIVO)
    f = _ficha(prof)
    if f is None:
        raise Http404
    lista = Resena.objects.filter(profesional=prof, estado=Resena.Estado.PUBLICADA).select_related('paciente')[:50] \
        if f['resenas'] else []
    return render(request, 'web/publico_odontologo.html', {
        'c': c, 'f': f, 'lista': lista, 'formacion': f['perfil'].formacion.all() if f['cv'] else [],
        'motivos': ResenaModeracion.Motivo.choices, 'estrellas': range(1, 6)})


@require_POST
def reportar(request, slug, resena_id):
    c = _clinica(slug)
    r = get_object_or_404(Resena, pk=resena_id, clinica=c, estado=Resena.Estado.PUBLICADA)
    k = f'reporte:{request.META.get("REMOTE_ADDR", "?")}'
    n = cache.get(k, 0) + 1
    cache.set(k, n, 3600)
    motivo = request.POST.get('motivo', '')
    if n > 10:
        messages.error(request, 'Demasiados reportes desde esta conexión. Inténtalo más tarde.')
    elif motivo not in ResenaModeracion.Motivo.values:
        messages.error(request, 'Elige un motivo para reportar.')
    else:
        r.reportes.create(motivo=motivo, detalle=request.POST.get('detalle', '')[:300],
                          reportado_por=request.user if request.user.is_authenticated else None)
        messages.success(request, 'Gracias. El equipo de la plataforma revisará este reporte.')
    return redirect('web:odontologo_publico', slug=c.slug_publico, prof_id=r.profesional_id)
