def navegacion(request):
    """Datos del menú: qué secciones ve este usuario según su rol y los módulos de su clínica."""
    clinica, m = getattr(request, 'clinica', None), getattr(request, 'membresia', None)
    if clinica is None or m is None:
        return {}
    return {'nav_perfiles': clinica.tiene_modulo('perfil_resenas'), 'nav_rol': m.rol}
