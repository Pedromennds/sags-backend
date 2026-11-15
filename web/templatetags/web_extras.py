from datetime import date

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .lucide_icons import ICONES

register = template.Library()

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
DIAS_SEMANA_LONGO = [
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
]


@register.filter
def iniciais(nome):
    """Replica o `iniciaisDe` do React: primeira letra de até 2 palavras."""
    if not nome:
        return ""
    return "".join(parte[0] for parte in nome.split(" ") if parte)[:2]


@register.filter
def primeiro_nome(nome):
    if not nome:
        return ""
    return nome.split(" ")[0]


@register.simple_tag
def icon(nome, tamanho=24, classe="", estilo=""):
    """SVG inline equivalente ao componente do lucide-react (mesmos atributos)."""
    corpo = ICONES[nome]
    extra = f" {classe}" if classe else ""
    attr_estilo = format_html(' style="{}"', estilo) if estilo else ""
    return format_html(
        '<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{0}" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" class="lucide lucide-{1}{2}" aria-hidden="true"{3}>{4}</svg>',
        tamanho, nome, extra, attr_estilo, mark_safe(corpo),
    )


@register.simple_tag
def data_de_hoje_por_extenso():
    """Mesmo texto do `dataDeHojePorExtenso()` do React: "Segunda-feira, 02 de novembro"."""
    hoje = date.today()
    texto = f"{DIAS_SEMANA_LONGO[hoje.weekday()]}, {hoje.day:02d} de {MESES[hoje.month - 1]}"
    return texto[0].upper() + texto[1:]


@register.filter
def data_longa(valor):
    """`toLocaleDateString('pt-BR', {day:'2-digit', month:'long'})` → "02 de novembro"."""
    if not valor:
        return ""
    return f"{valor.day:02d} de {MESES[valor.month - 1]}"


@register.filter
def data_curta(valor):
    """`dd/mm/aaaa`."""
    return valor.strftime("%d/%m/%Y") if valor else ""


@register.filter
def data_longa_ano(valor):
    """`02 de novembro de 2026` (usado nas exceções do calendário)."""
    if not valor:
        return ""
    return f"{valor.day:02d} de {MESES[valor.month - 1]} de {valor.year}"


@register.filter
def texto_salas_associadas(quantidade):
    quantidade = int(quantidade or 0)
    if quantidade == 0:
        return "Nenhuma sala associada a esse bloco"
    if quantidade == 1:
        return "1 sala associada a esse bloco"
    return f"{quantidade} salas associadas a esse bloco"


@register.filter
def date_hora(valor):
    """`dd/mm/aaaa, hh:mm` no fuso local (mesmo formato do toLocaleString('pt-BR') do React)."""
    from django.utils import timezone

    if not valor:
        return ""
    return timezone.localtime(valor).strftime("%d/%m/%Y, %H:%M")
