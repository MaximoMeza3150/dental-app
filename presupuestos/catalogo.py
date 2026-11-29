"""Catálogo inicial de tratamientos de una clínica nueva: nombres, categorías y unidades, SIN precios.

La app no sugiere precios (decisión del 29 nov 2026): cada clínica los completa en "Tratamientos y precios".
"""
from .models import Tratamiento

C, U = Tratamiento.Categoria, Tratamiento.Unidad

INICIAL = [
    ('Consulta y evaluación', C.DIAGNOSTICO, U.CONSULTA),
    ('Radiografía periapical', C.DIAGNOSTICO, U.PIEZA),
    ('Radiografía panorámica', C.DIAGNOSTICO, U.TRATAMIENTO),
    ('Limpieza dental (profilaxis + destartraje)', C.PREVENCION, U.SESION),
    ('Aplicación de flúor', C.PREVENCION, U.SESION),
    ('Sellantes', C.PREVENCION, U.PIEZA),
    ('Curación temporal / ionómero', C.OPERATORIA, U.PIEZA),
    ('Curación con resina simple (1 cara)', C.OPERATORIA, U.PIEZA),
    ('Curación con resina compuesta (2 caras)', C.OPERATORIA, U.PIEZA),
    ('Curación con resina compleja (3 o más caras)', C.OPERATORIA, U.PIEZA),
    ('Endodoncia anterior (1 conducto)', C.ENDODONCIA, U.PIEZA),
    ('Endodoncia premolar', C.ENDODONCIA, U.PIEZA),
    ('Endodoncia molar', C.ENDODONCIA, U.PIEZA),
    ('Retratamiento de endodoncia', C.ENDODONCIA, U.PIEZA),
    ('Extracción simple', C.CIRUGIA, U.PIEZA),
    ('Extracción de tercera molar erupcionada', C.CIRUGIA, U.PIEZA),
    ('Extracción de tercera molar semi-impactada', C.CIRUGIA, U.PIEZA),
    ('Extracción de tercera molar retenida', C.CIRUGIA, U.PIEZA),
    ('Ortodoncia: instalación de brackets metálicos', C.ORTODONCIA, U.TRATAMIENTO),
    ('Ortodoncia: instalación de brackets estéticos', C.ORTODONCIA, U.TRATAMIENTO),
    ('Ortodoncia: control mensual', C.ORTODONCIA, U.MES),
    ('Ortodoncia con alineadores', C.ORTODONCIA, U.TRATAMIENTO),
    ('Corona metal-porcelana', C.PROTESIS, U.PIEZA),
    ('Corona libre de metal (disilicato)', C.PROTESIS, U.PIEZA),
    ('Corona de zirconio', C.PROTESIS, U.PIEZA),
    ('Corona provisional', C.PROTESIS, U.PIEZA),
    ('Implante (cirugía + implante)', C.IMPLANTES, U.PIEZA),
    ('Pilar + corona sobre implante', C.IMPLANTES, U.PIEZA),
    ('Blanqueamiento en consultorio', C.ESTETICA, U.TRATAMIENTO),
    ('Blanqueamiento con cubetas', C.ESTETICA, U.TRATAMIENTO),
]


def sembrar(clinica):
    """Crea los tratamientos que falten. Se puede repetir sin duplicar ni tocar precios ya puestos."""
    creados = 0
    for nombre, categoria, unidad in INICIAL:
        _, nuevo = Tratamiento.objects.get_or_create(
            clinica=clinica, nombre=nombre, defaults={'categoria': categoria, 'unidad': unidad})
        creados += nuevo
    return creados
