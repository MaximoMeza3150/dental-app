from django import template

register = template.Library()


@register.filter
def estrellas(n):
    """4 -> '★★★★☆'. Con decimales no redondea hacia arriba (4.6 -> 4 llenas): el número va al lado."""
    try:
        n = max(0, min(5, int(float(n))))
    except (TypeError, ValueError):
        return ''
    return '★' * n + '☆' * (5 - n)


@register.filter
def soles(x):
    if x is None:
        return ''
    return f'S/ {x:,.2f}'.replace('.00', '')


@register.filter
def iniciales(x):
    """'Dra. Ana Torres' -> 'AT' (sin el título)."""
    palabras = [p for p in str(x).replace('.', ' ').split() if p.lower() not in ('dr', 'dra')]
    return ''.join(p[0] for p in palabras[:2]).upper() or '?'
