"""Regras de criação de reservas compartilhadas entre a API (React) e as telas HTMX."""
from django.db import IntegrityError, transaction

from usuarios.permissions import usuario_tem_permissao

from .models import RegistroAuditoria, Reserva


def criar_fixas_em_lote(usuario, sala, materia, slots):
    """Cadastra uma mesma aula fixa em vários dias/horários de uma vez, tudo ou nada.

    `materia` traz codigo_materia, nome_materia e professor_responsavel; `slots` é uma
    lista de (dia_semana, Horario). Devolve (reservas, erro): se algum horário já estiver
    ocupado ou a validação falhar, nada é criado e `erro` explica o motivo.
    """
    if not usuario_tem_permissao(usuario, "solicitar"):
        return None, "Permissão necessária: solicitar"
    if not usuario_tem_permissao(usuario, "gerenciar_grade_fixa"):
        return None, "Permissão necessária: gerenciar_grade_fixa"

    faltando = [c for c in ("codigo_materia", "nome_materia", "professor_responsavel") if not materia.get(c)]
    if faltando:
        return None, f"Reserva fixa exige: {', '.join(faltando)}."

    unicos, vistos = [], set()
    for dia, horario in slots:
        if (dia, horario.pk) not in vistos:
            vistos.add((dia, horario.pk))
            unicos.append((dia, horario))
    if not unicos:
        return None, "Informe pelo menos um dia e horário."

    ocupadas = {
        (r.dia_semana, r.horario_id): r
        for r in Reserva.objects.filter(sala=sala, tipo=Reserva.Tipo.FIXA)
        .exclude(status__in=Reserva.STATUS_INATIVOS)
    }
    conflitos = [
        f"{Reserva.DiaSemana(dia).label} {horario} ({ocupadas[(dia, horario.pk)].nome_materia})"
        for dia, horario in unicos
        if (dia, horario.pk) in ocupadas
    ]
    if conflitos:
        return None, "Já ocupado: " + "; ".join(conflitos) + "."

    try:
        with transaction.atomic():
            criadas = [
                Reserva.objects.create(
                    tipo=Reserva.Tipo.FIXA, sala=sala, horario=horario, usuario=usuario,
                    status=Reserva.Status.CONFIRMADA, dia_semana=dia,
                    codigo_materia=materia["codigo_materia"],
                    nome_materia=materia["nome_materia"],
                    professor_responsavel=materia["professor_responsavel"],
                )
                for dia, horario in unicos
            ]
    except IntegrityError:
        return None, "Um dos horários acabou de ser ocupado. Atualize a página e tente de novo."

    for reserva in criadas:
        RegistroAuditoria.objects.create(
            usuario=usuario, reserva=reserva, acao=RegistroAuditoria.Acao.CRIACAO,
            detalhes=f"Reserva criada ({reserva.get_tipo_display()}).",
        )
    return criadas, None
