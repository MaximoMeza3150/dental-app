"""Quién entra a qué. Todo se filtra por la clínica de la sesión: nunca por un id que mande el navegador."""
from functools import wraps

from django.contrib.auth import logout
from django.http import Http404
from django.shortcuts import redirect

from clinico.models import Paciente
from core.models import Clinica, Membresia

ROL = Membresia.Rol


def _cargar(request):
    cid = request.session.get('clinica_id')
    if not cid or not request.user.is_authenticated:
        return None
    clinica = Clinica.objects.filter(pk=cid).select_related('pais').first()
    membresia = Membresia.acceso(clinica, request.user.email) if clinica else None
    if membresia is None:
        logout(request)
        return None
    request.clinica, request.membresia = clinica, membresia
    return membresia


def clinica_requerida(vista):
    """Pantallas del personal (administración, odontólogos y recepción). Un paciente va a su portal."""
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        m = _cargar(request)
        if m is None:
            return redirect('web:inicio')
        if not m.es_personal:
            return redirect('web:portal')
        return vista(request, *args, **kwargs)
    return envoltura


def paciente_requerido(vista):
    """Portal del paciente: su membresía es de rol paciente y está enlazada a su ficha en esta clínica."""
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        m = _cargar(request)
        if m is None:
            return redirect('web:inicio')
        if m.rol != ROL.PACIENTE:
            return redirect('web:agenda')
        request.paciente = Paciente.objects.filter(clinica=request.clinica, usuario=request.user).first()
        if request.paciente is None:
            logout(request)
            return redirect('web:inicio')
        return vista(request, *args, **kwargs)
    return envoltura


def exigir_rol(request, *roles):
    if request.membresia.rol not in roles:
        raise Http404


def exigir_modulo(request, codigo):
    if not request.clinica.tiene_modulo(codigo):
        raise Http404
