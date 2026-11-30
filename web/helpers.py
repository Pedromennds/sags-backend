"""Regras e utilitários compartilhados pelas views (espelham os do front React: tempoUtil.js)."""
import json
from datetime import date, datetime, timedelta

from django.http import HttpResponse
from django.utils import timezone

ANTECEDENCIA_MINIMA_HORAS = 48


def horas_uteis_desde(momento):
    """Horas decorridas contando só dias de semana (SLA de 24h da PROGRAD)."""
    if not momento:
        return 0
    inicio = timezone.localtime(momento)
    fim = timezone.localtime(timezone.now())
    if inicio >= fim:
        return 0
    horas = 0
    cursor = inicio
    while cursor < fim:
        if cursor.weekday() < 5:  # 0..4 = seg..sex
            horas += 1
        cursor += timedelta(hours=1)
    return horas


def formatar_espera(horas):
    if horas < 1:
        return "menos de 1h"
    if horas < 24:
        return f"{horas}h úteis"
    dias, resto = divmod(horas, 24)
    return f"{dias}d úteis" if resto == 0 else f"{dias}d {resto}h úteis"


_INDICE_DIA = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}


def proxima_data_para_dia(dia_id):
    """Próxima ocorrência do dia da semana a partir de amanhã (YYYY-MM-DD)."""
    alvo = _INDICE_DIA[dia_id]
    data = timezone.localdate() + timedelta(days=1)
    while data.weekday() != alvo:
        data += timedelta(days=1)
    return data


NOMES_DIA = [
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
]


def rotulo_data(data):
    """'04/12 (quinta-feira)' — a data curta com o dia da semana (igual ao rotuloData do React)."""
    return f"{data:%d/%m} ({NOMES_DIA[data.weekday()]})"


def primeira_data_valida(hora):
    """Primeira data cujo horário `hora` ainda respeita a antecedência mínima de 48h."""
    data = (timezone.localtime() + timedelta(hours=ANTECEDENCIA_MINIMA_HORAS)).date()
    if horas_ate_data_hora(data.isoformat(), hora) < ANTECEDENCIA_MINIMA_HORAS:
        data += timedelta(days=1)
    return data


def horas_ate_data_hora(data_iso, hora):
    """Horas corridas entre agora e data+hora (negativo se já passou)."""
    alvo = timezone.make_aware(datetime.combine(date.fromisoformat(data_iso), hora))
    return round((alvo - timezone.now()).total_seconds() / 3600)


def primeiro_erro(form):
    """Primeira mensagem de erro do formulário (o React mostra só uma, como no ApiError)."""
    for erros in form.errors.values():
        if erros:
            return erros[0]
    return ""


def eh_requisicao_parcial(request):
    """True quando o HTMX pede só um fragmento (filtros, modais).

    A navegação "boosted" (hx-boost) também envia HX-Request, mas quer a página
    inteira (o HTMX troca o <body>); por isso o cabeçalho HX-Boosted a exclui.
    """
    return (
        request.headers.get("HX-Request") == "true"
        and request.headers.get("HX-Boosted") != "true"
    )


def hx_redirect(url):
    resposta = HttpResponse(status=204)
    resposta["HX-Redirect"] = url
    return resposta


def com_toast(resposta, mensagem, tipo="sucesso"):
    """Dispara um toast no navegador via cabeçalho HX-Trigger."""
    resposta["HX-Trigger"] = json.dumps({"sagsToast": {"mensagem": mensagem, "tipo": tipo}})
    return resposta
