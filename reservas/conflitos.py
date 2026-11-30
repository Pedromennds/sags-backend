"""Conflitos de uma reserva com o que já ocupa (ou bloqueia) a sala na data pedida."""
from calendario.models import ExcecaoCalendario
from salas.models import Sala

from .models import Reserva

_SIGLA_DIA = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]


def motivo_indisponibilidade(sala, horario, data, ignorar_id=None):
    """Devolve por que a sala não pode ser reservada em `data` (date) no `horario`, ou None se está livre.

    Considera: sala em manutenção, feriado/bloqueio no calendário (da sala ou de todos
    os blocos), aula fixa ativa no mesmo dia da semana e horário, e outra solicitação
    avulsa ativa (pendente, confirmada ou concluída) na mesma data e horário.
    Eventos do calendário não impedem. `ignorar_id` exclui uma reserva da checagem
    (a própria reserva, ao avaliar se ela ainda pode ser aprovada).
    """
    if sala.status == Sala.Status.MANUTENCAO:
        return "Sala em manutenção."

    excecao = (
        ExcecaoCalendario.objects.filter(
            data_inicio__lte=data,
            data_fim__gte=data,
            tipo__in=[ExcecaoCalendario.Tipo.FERIADO, ExcecaoCalendario.Tipo.BLOQUEIO],
        )
        .filter(bloco__isnull=True)
        .first()
        or ExcecaoCalendario.objects.filter(
            data_inicio__lte=data,
            data_fim__gte=data,
            tipo__in=[ExcecaoCalendario.Tipo.FERIADO, ExcecaoCalendario.Tipo.BLOQUEIO],
            bloco_id=sala.bloco_id,
        ).first()
    )
    if excecao:
        return f"Data bloqueada no calendário: {excecao.titulo}."

    fixa = (
        Reserva.objects.filter(
            sala=sala,
            horario=horario,
            tipo=Reserva.Tipo.FIXA,
            dia_semana=_SIGLA_DIA[data.weekday()],
        )
        .exclude(status__in=Reserva.STATUS_INATIVOS)
        .first()
    )
    if fixa:
        return f"Horário ocupado pela aula fixa {fixa.nome_materia} (Prof. {fixa.professor_responsavel})."

    outras = Reserva.objects.filter(
        sala=sala, horario=horario, tipo=Reserva.Tipo.AVULSA, data=data
    ).exclude(status__in=Reserva.STATUS_INATIVOS)
    if ignorar_id:
        outras = outras.exclude(pk=ignorar_id)
    outra = outras.first()
    if outra:
        if outra.status == Reserva.Status.PENDENTE:
            return "Já existe uma solicitação avulsa aguardando aprovação para essa sala, data e horário."
        return "Essa sala já está reservada nessa data e horário."
    return None


def conflito_da_reserva(reserva):
    """Devolve o motivo que impede aprovar a solicitação, ou None quando o horário está livre.

    Só solicitações avulsas pendentes são avaliadas (ver `motivo_indisponibilidade`).
    """
    if reserva.tipo != Reserva.Tipo.AVULSA or reserva.status != Reserva.Status.PENDENTE or not reserva.data:
        return None
    return motivo_indisponibilidade(reserva.sala, reserva.horario, reserva.data, ignorar_id=reserva.pk)
