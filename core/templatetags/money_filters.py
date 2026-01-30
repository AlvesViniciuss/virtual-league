# Arquivo: core/templatetags/money_filters.py
from django import template

register = template.Library()

@register.filter(name='money')
def money(value):
    """
    Formata números completos com pontos:
    100000 -> 100.000
    5000000 -> 5.000.000
    """
    try:
        # Garante que é número e remove casas decimais
        val = int(float(value))
        # Formata com vírgula (padrão US) e troca por ponto (BR)
        return f"{val:,}".replace(",", ".")
    except (ValueError, TypeError):
        return value

@register.filter(name='compact_money')
def compact_money(value):
    """
    Transforma valores:
    130000000 -> 130 M
    500000 -> 500 K
    """
    try:
        value = float(value)
    except (ValueError, TypeError):
        return value

    if value >= 1_000_000:
        formatted = f"{value / 1_000_000:.1f}"
        return f"{formatted.replace('.0', '')} M"
    
    elif value >= 1_000:
        formatted = f"{value / 1_000:.0f}"
        return f"{formatted} K"
    
    return str(int(value))

@register.simple_tag(takes_context=True)
def param_replace(context, **kwargs):
    """
    Substitui um parametro na URL mantendo os outros.
    Ex: Se a URL é ?nome=neymar&page=1, e chamamos com page=2,
    ele retorna ?nome=neymar&page=2
    """
    d = context['request'].GET.copy()
    for k, v in kwargs.items():
        d[k] = v
    return d.urlencode()