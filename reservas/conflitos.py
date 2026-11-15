"""Conflitos de uma solicitação avulsa com o que já ocupa (ou bloqueia) a sala na data pedida."""
from calendario.models import ExcecaoCalendario
from salas.models import Sala

from .models import Reserva

_SIGLA_DIA = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]


def conflito_da_reserva(reserva):
    """Devolve o motivo que impede aprovar a solicitação, ou None quando o horário está livre.

    Só solicitações avulsas pendentes são avaliadas. Considera: sala em manutenção,
    feriado/bloqueio no calendário (da sala ou de todos os blocos) e aula fixa
    ativa no mesmo dia da semana e horário. Eventos do calendário não impedem.
    """
    if reserva.tipo != Reserva.Tipo.AVULSA or reserva.status != Reserva.Status.PENDENTE or not reserva.data:
        return None

    sala = reserva.sala
    if sala.status == Sala.Status.MANUTENCAO:
        return "Sala em manutenção."

    excecao = (
        ExcecaoCalendario.objects.filter(
            data_inicio__lte=reserva.data,
            data_fim__gte=reserva.data,
            tipo__in=[ExcecaoCalendario.Tipo.FERIADO, ExcecaoCalendario.Tipo.BLOQUEIO],
        )
        .filter(bloco__isnull=True)
        .first()
        or ExcecaoCalendario.objects.filter(
            data_inicio__lte=reserva.data,
            data_fim__gte=reserva.data,
            tipo__in=[ExcecaoCalendario.Tipo.FERIADO, ExcecaoCalendario.Tipo.BLOQUEIO],
            bloco_id=sala.bloco_id,
        ).first()
    )
    if excecao:
        return f"Data bloqueada no calendário: {excecao.titulo}."

    fixa = (
        Reserva.objects.filter(
            sala=sala,
            horario=reserva.horario,
            tipo=Reserva.Tipo.FIXA,
            dia_semana=_SIGLA_DIA[reserva.data.weekday()],
        )
        .exclude(status__in=Reserva.STATUS_INATIVOS)
        .first()
    )
    if fixa:
        return f"Horário ocupado pela aula fixa {fixa.nome_materia} (Prof. {fixa.professor_responsavel})."
    return None
