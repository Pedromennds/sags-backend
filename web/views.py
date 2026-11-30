"""
Views do front HTMX do SAGS.

Mesmos modelos, mesma autenticação por e-mail e as mesmas regras de negócio da API
(DRF) usada pelo front React — o que muda é só a camada de apresentação: aqui o
servidor devolve HTML (páginas completas e fragmentos para o HTMX) em vez de JSON.
"""
import calendar
import json
from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, ProtectedError, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils import timezone

from calendario.models import ExcecaoCalendario, Horario
from reservas.conflitos import conflito_da_reserva, motivo_indisponibilidade
from reservas.models import RegistroAuditoria, Reserva
from reservas.servicos import criar_fixas_em_lote
from salas.models import Bloco, Sala
from usuarios.models import Permissao, Usuario
from usuarios.permissions import usuario_tem_permissao

from .context_processors import PERMISSOES_ADMIN
from .decorators import requer_permissao, requer_sessao
from .forms import (
    BlocoForm,
    ExcecaoCalendarioForm,
    LoginForm,
    SalaForm,
    UsuarioCriarForm,
    UsuarioEditarForm,
)
from .helpers import (
    ANTECEDENCIA_MINIMA_HORAS,
    com_toast,
    eh_requisicao_parcial,
    formatar_espera,
    horas_ate_data_hora,
    horas_uteis_desde,
    hx_redirect,
    primeira_data_valida,
    primeiro_erro,
    proxima_data_para_dia,
    rotulo_data,
)
from .pdf import gerar_pdf_grade

DIAS = list(Reserva.DiaSemana.choices)  # [("seg", "Segunda"), ...]
ROTULO_DIA = dict(DIAS)
MESES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


def _eh_htmx(request):
    return eh_requisicao_parcial(request)


def _codigos(usuario):
    return set(usuario.permissoes.values_list("codigo", flat=True))


# --------------------------------------------------------------------------
# Autenticação
# --------------------------------------------------------------------------

def login_view(request):
    if request.user.is_authenticated:
        return redirect("web:painel")

    form = LoginForm(request.POST or None)
    erro = None
    if request.method == "POST" and form.is_valid():
        usuario = authenticate(
            request,
            username=form.cleaned_data["email"],
            password=form.cleaned_data["password"],
        )
        if usuario is None:
            erro = "E-mail ou senha inválidos."
        else:
            login(request, usuario)
            if usuario.deve_alterar_senha:
                return redirect("web:trocar_senha")
            return redirect("web:painel")

    return render(request, "web/login.html", {"form": form, "erro": erro})


def logout_view(request):
    if request.method == "POST":
        logout(request)
    return redirect("web:login")


def _validar_troca_de_senha(usuario, atual, nova, confirmacao, msg_confirmacao):
    """Mesmas regras do TrocarSenhaSerializer da API (mín. 8 caracteres, senha atual correta)."""
    if len(nova) < 8:
        return "A nova senha precisa ter pelo menos 8 caracteres."
    if nova != confirmacao:
        return msg_confirmacao
    if not usuario.check_password(atual):
        return "Senha atual incorreta."
    return None


@login_required
def trocar_senha(request):
    # Quem já trocou a senha não tem o que fazer aqui.
    if not request.user.deve_alterar_senha:
        return redirect("web:painel")

    erro = None
    if request.method == "POST":
        erro = _validar_troca_de_senha(
            request.user,
            request.POST.get("senha_atual", ""),
            request.POST.get("senha_nova", ""),
            request.POST.get("confirmar_senha", ""),
            "A confirmação não bate com a nova senha.",
        )
        if erro is None:
            request.user.set_password(request.POST["senha_nova"])
            request.user.deve_alterar_senha = False
            request.user.save(update_fields=["password", "deve_alterar_senha"])
            update_session_auth_hash(request, request.user)  # mantém a sessão após mudar o hash
            return redirect("web:painel")
    return render(request, "web/trocar_senha.html", {"erro": erro})


@requer_sessao
def perfil(request):
    erro_senha = None
    if request.method == "POST":
        if request.POST.get("acao") == "senha":
            erro_senha = _validar_troca_de_senha(
                request.user,
                request.POST.get("senha_atual", ""),
                request.POST.get("senha_nova", ""),
                request.POST.get("confirmar_senha", ""),
                "As senhas não coincidem.",
            )
            if erro_senha is None:
                request.user.set_password(request.POST["senha_nova"])
                request.user.save(update_fields=["password"])
                update_session_auth_hash(request, request.user)
                messages.success(request, "Senha atualizada com sucesso.")
                return redirect("web:perfil")
        else:
            messages.success(request, "Dados pessoais atualizados.")
            return redirect("web:perfil")
    return render(request, "web/perfil.html", {"erro_senha": erro_senha})


# --------------------------------------------------------------------------
# Painel
# --------------------------------------------------------------------------

@requer_sessao
def painel(request):
    usuario = request.user
    e_admin = bool(_codigos(usuario) & PERMISSOES_ADMIN)
    base = Reserva.objects.select_related("sala", "sala__bloco", "horario", "usuario")
    todas_salas = Sala.objects.all()
    # order_by explícito: com annotate/GROUP BY o Meta.ordering do Django é ignorado
    blocos = Bloco.objects.annotate(total_salas=Count("salas")).order_by("nome")

    contexto = {
        "titulo_pagina": f"Bem-vindo, {usuario.nome.split(' ')[0]}",
        "blocos": blocos,
    }
    if e_admin:
        reservas = base.all()
        hoje = timezone.localdate()
        sigla_hoje = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"][hoje.weekday()]
        # Salas (não reservas) com ao menos uma reserva confirmada hoje: aula fixa do dia da semana ou avulsa na data
        com_reserva_hoje = (
            Reserva.objects.filter(status__in=[Reserva.Status.CONFIRMADA, Reserva.Status.CONCLUIDA])
            .filter(Q(tipo=Reserva.Tipo.FIXA, dia_semana=sigla_hoje) | Q(tipo=Reserva.Tipo.AVULSA, data=hoje))
            .values("sala").distinct().count()
        )
        contexto.update(
            total_salas=todas_salas.count(),
            salas_disponiveis=todas_salas.filter(status=Sala.Status.DISPONIVEL).count(),
            salas_manutencao=todas_salas.filter(status=Sala.Status.MANUTENCAO).count(),
            com_reserva_hoje=com_reserva_hoje,
            lista_pendentes=list(reservas.filter(status=Reserva.Status.PENDENTE)[:2]),
        )
    else:
        minhas = base.filter(usuario=usuario)
        contexto.update(
            confirmadas=minhas.filter(status=Reserva.Status.CONFIRMADA).count(),
            pendentes=minhas.filter(status=Reserva.Status.PENDENTE).count(),
            canceladas=minhas.filter(status__in=Reserva.STATUS_INATIVOS).count(),
            proximas=list(
                minhas.exclude(status__in=[*Reserva.STATUS_INATIVOS, Reserva.Status.CONCLUIDA])[:2]
            ),
        )
    return render(request, "web/painel.html", contexto)


# --------------------------------------------------------------------------
# Salas (consulta)
# --------------------------------------------------------------------------

SALAS_POR_PAGINA = 15
CAPACIDADES = [30, 40, 50, 60]


@requer_sessao
def salas_lista(request):
    busca = (request.GET.get("busca") or "").strip()
    bloco_id = request.GET.get("bloco") or ""
    capacidade = request.GET.get("capacidade") or ""
    disponiveis = bool(request.GET.get("disponiveis"))

    qs = Sala.objects.select_related("bloco")
    if busca:
        qs = qs.filter(numero__contains=busca)
    if bloco_id.isdigit():
        qs = qs.filter(bloco_id=int(bloco_id))
    if capacidade.isdigit():
        qs = qs.filter(capacidade__gte=int(capacidade))
    if disponiveis:
        qs = qs.filter(status=Sala.Status.DISPONIVEL)
    salas = list(qs)

    # "Mostrar mais" por bloco: o limite de cada bloco vem em ?lim_<id>=N
    limites = {}
    for chave, valor in request.GET.items():
        if chave.startswith("lim_") and valor.isdigit():
            limites[chave[4:]] = int(valor)
    filtros_atuais = {
        k: v for k, v in (
            ("busca", busca), ("bloco", bloco_id), ("capacidade", capacidade),
            ("disponiveis", "1" if disponiveis else ""),
        ) if v
    }

    grupos = []
    for bloco in Bloco.objects.all():
        do_bloco = [s for s in salas if s.bloco_id == bloco.id]
        if not do_bloco:
            continue
        limite = limites.get(str(bloco.id), SALAS_POR_PAGINA)
        visiveis = do_bloco[:limite]
        restantes = len(do_bloco) - len(visiveis)
        params = dict(filtros_atuais)
        params.update({f"lim_{k}": v for k, v in limites.items()})
        params[f"lim_{bloco.id}"] = limite + SALAS_POR_PAGINA
        grupos.append({
            "bloco": bloco,
            "visiveis": visiveis,
            "restantes": restantes,
            "proximo_lote": min(restantes, SALAS_POR_PAGINA),
            "url_mais": f"{reverse('web:salas_lista')}?{urlencode(params)}",
        })

    contexto = {
        "grupos": grupos,
        "subtitulo": f"{len(salas)} salas encontradas",
        "blocos": Bloco.objects.all(),
        "capacidades": CAPACIDADES,
        "filtro_busca": busca,
        "filtro_bloco": bloco_id,
        "filtro_capacidade": capacidade,
        "filtro_disponiveis": disponiveis,
    }
    if _eh_htmx(request):
        contexto["oob"] = True
        resposta = render(request, "web/partials/salas_resultado.html", contexto)
    else:
        resposta = render(request, "web/salas_lista.html", contexto)
    patch_vary_headers(resposta, ["HX-Request", "HX-Boosted"])
    return resposta


@requer_sessao
def sala_detalhe(request, sala_id):
    sala = get_object_or_404(Sala.objects.select_related("bloco"), pk=sala_id)
    fixas = (
        Reserva.objects.filter(sala=sala, tipo=Reserva.Tipo.FIXA)
        .exclude(status__in=Reserva.STATUS_INATIVOS)
        .select_related("usuario")
    )
    ocupacoes = {(r.dia_semana, r.horario_id): r for r in fixas}

    linhas = [
        {
            "horario": h,
            "celulas": [
                {"dia": sigla, "rotulo": nome_dia, "ocupacao": ocupacoes.get((sigla, h.id))}
                for sigla, nome_dia in DIAS
            ],
        }
        for h in Horario.objects.all()
    ]

    return render(request, "web/sala_detalhe.html", {
        "sala": sala,
        "titulo_pagina": f"Sala {sala.numero}",
        "em_manutencao": sala.status == Sala.Status.MANUTENCAO,
        "dias": DIAS,
        "linhas": linhas,
    })


@requer_sessao
def sala_grade_pdf(request, sala_id):
    sala = get_object_or_404(Sala.objects.select_related("bloco"), pk=sala_id)
    fixas = (
        Reserva.objects.filter(sala=sala, tipo=Reserva.Tipo.FIXA)
        .exclude(status__in=Reserva.STATUS_INATIVOS)
    )
    conteudo = gerar_pdf_grade(sala, list(Horario.objects.all()), DIAS, list(fixas))
    resposta = HttpResponse(conteudo, content_type="application/pdf")
    resposta["Content-Disposition"] = f'attachment; filename="grade-sala-{sala.numero}.pdf"'
    return resposta


# --- Reserva a partir da grade da sala (mesmas regras do POST /api/reservas/) ---

def criar_reserva(usuario, sala, horario, tipo, dados):
    """Valida e cria a reserva como o ReservaViewSet. Devolve (reserva, mensagem_de_erro)."""
    if tipo == Reserva.Tipo.FIXA:
        faltando = [
            campo for campo in ("dia_semana", "codigo_materia", "nome_materia", "professor_responsavel")
            if not dados.get(campo)
        ]
        if faltando:
            return None, f"Reserva fixa exige: {', '.join(faltando)}."
    else:
        faltando = [campo for campo in ("data", "motivo") if not dados.get(campo)]
        if faltando:
            return None, f"Reserva avulsa exige: {', '.join(faltando)}."
        horas = horas_ate_data_hora(dados["data"], horario.inicio)
        if horas < ANTECEDENCIA_MINIMA_HORAS:
            return None, (
                "Essa data não atende à antecedência mínima de 48h — escolha uma data mais "
                "distante ou peça apoio direto à PROGRAD."
            )
        motivo_indisp = motivo_indisponibilidade(sala, horario, date.fromisoformat(dados["data"]))
        if motivo_indisp:
            return None, motivo_indisp

    if not usuario_tem_permissao(usuario, "solicitar"):
        return None, "Permissão necessária: solicitar"
    if tipo == Reserva.Tipo.FIXA and not usuario_tem_permissao(usuario, "gerenciar_grade_fixa"):
        return None, "Permissão necessária: gerenciar_grade_fixa"

    status_inicial = Reserva.Status.CONFIRMADA if tipo == Reserva.Tipo.FIXA else Reserva.Status.PENDENTE
    try:
        with transaction.atomic():
            reserva = Reserva.objects.create(
                tipo=tipo, sala=sala, horario=horario, usuario=usuario, status=status_inicial,
                dia_semana=dados.get("dia_semana") or None,
                codigo_materia=dados.get("codigo_materia", ""),
                nome_materia=dados.get("nome_materia", ""),
                professor_responsavel=dados.get("professor_responsavel", ""),
                data=dados.get("data") or None,
                motivo=dados.get("motivo", ""),
            )
    except IntegrityError:
        return None, "Esse horário já está ocupado para essa sala."

    RegistroAuditoria.objects.create(
        usuario=usuario, reserva=reserva, acao=RegistroAuditoria.Acao.CRIACAO,
        detalhes=f"Reserva criada ({reserva.get_tipo_display()}).",
    )
    return reserva, None


def _aviso_data(sala, horario, data_iso):
    """Estado do aviso do modal avulso para a data escolhida.

    estado: neutro (sem data), livre, antecedencia (menos de 48h) ou indisponivel
    (manutenção, bloqueio, aula fixa ou outra solicitação naquele dia e horário).
    """
    if not data_iso:
        return {"estado": "neutro"}
    try:
        data = date.fromisoformat(data_iso)
    except ValueError:
        return {"estado": "neutro"}
    quando = f"{rotulo_data(data)} às {horario.inicio:%H:%M}"
    if horas_ate_data_hora(data_iso, horario.inicio) < ANTECEDENCIA_MINIMA_HORAS:
        minima = primeira_data_valida(horario.inicio)
        return {
            "estado": "antecedencia",
            "mensagem": f"Faltam menos de 48h para {quando}. Escolha uma data a partir de {rotulo_data(minima)}.",
        }
    motivo = motivo_indisponibilidade(sala, horario, data)
    if motivo:
        return {"estado": "indisponivel", "mensagem": f"Indisponível em {quando}. {motivo}"}
    return {"estado": "livre", "mensagem": f"Sala livre em {quando}."}


def _slots_da_requisicao(origem, dia, horario):
    """Pares (dia, Horario) da aula fixa: os do formulário, ou só a célula clicada na grade."""
    dias, horarios = origem.getlist("slot_dia"), origem.getlist("slot_horario")
    if not dias:
        return [(dia, horario)], None
    por_id = Horario.objects.in_bulk([h for h in horarios if h.isdigit()])
    slots = []
    for d, h in zip(dias, horarios):
        if d not in ROTULO_DIA or not h.isdigit() or int(h) not in por_id:
            return [(dia, horario)], "Dia ou horário inválido."
        slots.append((d, por_id[int(h)]))
    return slots, None


def _contexto_modal_reserva(sala, horario, dia, tipo, valores, slots, erro=None):
    ocupados = {
        f"{r.dia_semana}-{r.horario_id}": r.nome_materia
        for r in Reserva.objects.filter(sala=sala, tipo=Reserva.Tipo.FIXA)
        .exclude(status__in=Reserva.STATUS_INATIVOS)
    }
    return {
        "sala": sala,
        "horario": horario,
        "dia": dia,
        "dia_rotulo": ROTULO_DIA[dia],
        "tipo": tipo,
        "valores": valores,
        "erro": erro,
        "hoje_iso": timezone.localdate().isoformat(),
        "aviso": _aviso_data(sala, horario, valores.get("data")) if tipo == "avulsa" else {"estado": "neutro"},
        "dias": DIAS,
        "horarios": Horario.objects.all(),
        "slots": [{"dia": d, "horario_id": h.id} for d, h in slots],
        "ocupados_json": json.dumps(ocupados),
    }


@requer_sessao
def sala_reservar(request, sala_id):
    """GET: devolve o modal de reserva. POST: cria a reserva (avulsa, ou aula fixa em um ou mais horários)."""
    sala = get_object_or_404(Sala, pk=sala_id)
    origem = request.POST if request.method == "POST" else request.GET

    dia = origem.get("dia")
    if dia not in ROTULO_DIA:
        raise Http404
    horario = get_object_or_404(Horario, pk=origem.get("horario"))
    tipo = "fixa" if origem.get("tipo") == "fixa" else "avulsa"
    slots, erro_slots = _slots_da_requisicao(origem, dia, horario)

    if request.method == "POST":
        valores = {
            "data": origem.get("data", ""),
            "motivo": origem.get("motivo", "").strip(),
            "codigo_materia": origem.get("codigo_materia", "").strip(),
            "nome_materia": origem.get("nome_materia", "").strip(),
            "professor_responsavel": origem.get("professor_responsavel", "").strip(),
        }
        if tipo == "fixa":
            if erro_slots:
                erro = erro_slots
            else:
                criadas, erro = criar_fixas_em_lote(
                    request.user, sala,
                    {k: valores[k] for k in ("codigo_materia", "nome_materia", "professor_responsavel")},
                    slots,
                )
        else:
            _, erro = criar_reserva(request.user, sala, horario, tipo, {"data": valores["data"], "motivo": valores["motivo"]})
        if erro:
            return render(request, "web/partials/reserva_modal.html",
                          _contexto_modal_reserva(sala, horario, dia, tipo, valores, slots, erro))
        if tipo == "fixa":
            n = len(criadas)
            messages.success(
                request,
                "Aula fixa cadastrada na grade do semestre." if n == 1
                else f"Aula fixa cadastrada em {n} horários da grade do semestre.",
            )
        else:
            messages.success(request, "Solicitação enviada. Você será avisado assim que houver uma decisão.")
        return hx_redirect(reverse("web:sala_detalhe", args=[sala.id]))

    data = origem.get("data") or proxima_data_para_dia(dia).isoformat()
    valores = {"data": data, "motivo": "", "codigo_materia": "", "nome_materia": "", "professor_responsavel": ""}
    return render(request, "web/partials/reserva_modal.html",
                  _contexto_modal_reserva(sala, horario, dia, tipo, valores, slots))


@requer_sessao
def sala_reserva_aviso(request, sala_id):
    """Fragmento do aviso da data escolhida (antecedência, indisponibilidade ou sala livre)."""
    sala = get_object_or_404(Sala, pk=sala_id)
    horario = get_object_or_404(Horario, pk=request.GET.get("horario"))
    return render(request, "web/partials/reserva_aviso.html",
                  {"aviso": _aviso_data(sala, horario, request.GET.get("data", ""))})


# --------------------------------------------------------------------------
# Minhas reservas
# --------------------------------------------------------------------------

FILTROS_STATUS = [
    {"id": "todas", "label": "Todas"},
    {"id": "confirmada", "label": "Confirmadas"},
    {"id": "pendente", "label": "Pendentes"},
    {"id": "concluida", "label": "Concluídas"},
    {"id": "cancelada", "label": "Canceladas"},
    {"id": "recusada", "label": "Recusadas"},
]


@requer_sessao
def minhas_reservas(request):
    todas = list(
        Reserva.objects.filter(usuario=request.user).select_related("sala", "sala__bloco", "horario")
    )
    status = request.GET.get("status") or "todas"
    busca = (request.GET.get("busca") or "").strip().lower()
    de = request.GET.get("de") or ""
    ate = request.GET.get("ate") or ""

    def passa(r):
        if status != "todas" and r.status != status:
            return False
        titulo = r.nome_materia if r.tipo == "fixa" else r.motivo
        if busca and busca not in r.sala.numero.lower() and busca not in (titulo or "").lower():
            return False
        # Aula fixa é recorrente (sem data específica) — o filtro de período só vale pra avulsas.
        if r.tipo != "fixa":
            if de and (not r.data or r.data.isoformat() < de):
                return False
            if ate and (not r.data or r.data.isoformat() > ate):
                return False
        return True

    contexto = {
        "reservas": [r for r in todas if passa(r)],
        "filtros_status": FILTROS_STATUS,
        "filtro_status": status,
        "filtro_busca": request.GET.get("busca") or "",
        "filtro_de": de,
        "filtro_ate": ate,
        "subtitulo": f"{len(todas)} reservas no total",
    }
    if _eh_htmx(request):
        contexto["oob"] = True
        return render(request, "web/partials/mr_lista.html", contexto)
    return render(request, "web/minhas_reservas.html", contexto)


@requer_sessao
def reserva_cancelar(request, reserva_id):
    reserva = get_object_or_404(Reserva.objects.select_related("sala"), pk=reserva_id)
    dono = reserva.usuario_id == request.user.id
    if not (dono or usuario_tem_permissao(request.user, "aprovar")):
        raise PermissionDenied("Você só pode cancelar suas próprias reservas.")

    if request.method == "POST":
        if reserva.status not in Reserva.STATUS_INATIVOS:
            motivo = request.POST.get("motivo", "").strip()
            reserva.status = Reserva.Status.CANCELADA
            reserva.save(update_fields=["status", "atualizado_em"])
            detalhes = "Cancelada pelo solicitante." if dono else "Cancelada por um aprovador."
            if motivo:
                detalhes += f" Motivo: {motivo}"
            RegistroAuditoria.objects.create(
                usuario=request.user, reserva=reserva,
                acao=RegistroAuditoria.Acao.CANCELAMENTO, detalhes=detalhes,
            )
            messages.info(request, "Reserva cancelada. A sala foi liberada automaticamente.")
        return redirect("web:minhas_reservas")

    titulo = reserva.nome_materia if reserva.tipo == "fixa" else reserva.motivo
    return render(request, "web/partials/confirm_dialog.html", {
        "titulo": "Cancelar reserva",
        "mensagem": f"{titulo} · Sala {reserva.sala.numero}. A sala será liberada para outras solicitações.",
        "acao_url": reverse("web:reserva_cancelar", args=[reserva.id]),
        "texto_confirmar": "Cancelar reserva",
        "exigir_motivo": True,
        "rotulo_motivo": "Por que você está cancelando?",
        "placeholder_motivo": "Ex: A atividade foi remarcada.",
    })


# --------------------------------------------------------------------------
# Solicitações (aprovação)
# --------------------------------------------------------------------------

FILTROS_SOLICITACOES = [
    {"id": "pendente", "label": "Pendentes"},
    {"id": "aprovada", "label": "Aprovadas"},
    {"id": "recusada", "label": "Recusadas"},
]
ROTULO_SUBTITULO_SOLICITACOES = {
    "pendente": "aguardando decisão",
    "aprovada": "aprovadas",
    "recusada": "recusadas",
}


@requer_permissao("aprovar")
def aprovacoes(request):
    busca = (request.GET.get("busca") or "").strip().lower()
    status = request.GET.get("status")
    if status not in ROTULO_SUBTITULO_SOLICITACOES:
        status = "pendente"

    consulta = Reserva.objects.select_related("sala", "sala__bloco", "horario", "usuario")
    if status == "pendente":
        consulta = consulta.filter(status=Reserva.Status.PENDENTE)
    elif status == "aprovada":
        consulta = consulta.filter(
            tipo=Reserva.Tipo.AVULSA, status__in=[Reserva.Status.CONFIRMADA, Reserva.Status.CONCLUIDA]
        )
    else:
        consulta = consulta.filter(status=Reserva.Status.RECUSADA)

    itens = []
    for r in consulta:
        titulo = r.nome_materia if r.tipo == "fixa" else r.motivo
        if busca and not (
            busca in r.sala.numero.lower()
            or busca in r.usuario.nome.lower()
            or busca in (titulo or "").lower()
        ):
            continue
        horas = horas_uteis_desde(r.solicitado_em)
        itens.append({
            "reserva": r, "horas": horas, "espera": formatar_espera(horas), "atrasada": horas >= 24,
            "conflito": conflito_da_reserva(r) if status == "pendente" else None,
        })
    if status == "pendente":
        itens.sort(key=lambda i: i["horas"], reverse=True)
    else:
        itens.sort(key=lambda i: i["reserva"].atualizado_em, reverse=True)

    destacar = request.GET.get("id")
    contexto = {
        "itens": itens,
        "destacar_id": int(destacar) if destacar and destacar.isdigit() else None,
        "filtro_busca": request.GET.get("busca") or "",
        "filtros_status": FILTROS_SOLICITACOES,
        "filtro_status": status,
        "subtitulo": f"{len(itens)} solicitações {ROTULO_SUBTITULO_SOLICITACOES[status]}",
    }
    if _eh_htmx(request):
        contexto["oob"] = True
        return render(request, "web/partials/ap_lista.html", contexto)
    return render(request, "web/aprovacoes.html", contexto)


@requer_permissao("aprovar")
def reserva_aprovar(request, reserva_id):
    reserva = get_object_or_404(Reserva, pk=reserva_id)
    if request.method == "POST":
        if reserva.status != Reserva.Status.PENDENTE:
            messages.warning(request, "Só é possível aprovar uma reserva pendente.")
        elif conflito_da_reserva(reserva):
            messages.warning(request, f"Não é possível aprovar: {conflito_da_reserva(reserva)}")
        else:
            reserva.status = Reserva.Status.CONFIRMADA
            reserva.save(update_fields=["status", "atualizado_em"])
            RegistroAuditoria.objects.create(
                usuario=request.user, reserva=reserva,
                acao=RegistroAuditoria.Acao.APROVACAO, detalhes="Solicitação aprovada.",
            )
            messages.success(request, "Solicitação aprovada e o solicitante será avisado.")
    return redirect("web:aprovacoes")


@requer_permissao("aprovar")
def reserva_recusar(request, reserva_id):
    reserva = get_object_or_404(Reserva.objects.select_related("usuario"), pk=reserva_id)
    if request.method == "POST":
        if reserva.status != Reserva.Status.PENDENTE:
            messages.warning(request, "Só é possível recusar uma reserva pendente.")
        else:
            motivo = request.POST.get("motivo", "").strip()
            reserva.status = Reserva.Status.RECUSADA
            reserva.save(update_fields=["status", "atualizado_em"])
            RegistroAuditoria.objects.create(
                usuario=request.user, reserva=reserva,
                acao=RegistroAuditoria.Acao.RECUSA, detalhes=motivo or "Solicitação recusada.",
            )
            messages.info(request, "Solicitação recusada. O solicitante será avisado.")
        return redirect("web:aprovacoes")
    return render(request, "web/partials/recusar_modal.html", {"reserva": reserva})


# --------------------------------------------------------------------------
# Administração: salas
# --------------------------------------------------------------------------

@requer_permissao("gerenciar_salas")
def admin_salas(request):
    return render(request, "web/admin_salas.html", {
        "salas": Sala.objects.select_related("bloco"),
        "blocos": Bloco.objects.all(),
        "secao_ativa": "salas",
    })


@requer_permissao("gerenciar_salas")
def admin_sala_form(request, sala_id=None):
    sala = get_object_or_404(Sala, pk=sala_id) if sala_id else None
    contexto = {"sala": sala, "blocos": Bloco.objects.all()}
    if request.method == "POST":
        form = SalaForm(request.POST, instance=sala)
        if form.is_valid():
            form.save()
            return hx_redirect(reverse("web:admin_salas"))
        contexto["erro"] = primeiro_erro(form)
    else:
        form = SalaForm(instance=sala)
    contexto["form"] = form
    return render(request, "web/partials/sala_modal.html", contexto)


@requer_permissao("gerenciar_salas")
def admin_sala_excluir(request, sala_id):
    sala = get_object_or_404(Sala, pk=sala_id)
    if request.method == "POST":
        numero = sala.numero
        sala.delete()
        messages.info(request, f"Sala {numero} excluída.")
        return redirect("web:admin_salas")
    return render(request, "web/partials/confirm_dialog.html", {
        "titulo": "Excluir sala",
        "mensagem": (
            f"Tem certeza que deseja excluir a sala {sala.numero}? Essa ação também remove "
            "o histórico de reservas dessa sala e não pode ser desfeita."
        ),
        "acao_url": reverse("web:admin_sala_excluir", args=[sala.id]),
        "texto_confirmar": "Excluir sala",
    })


# --------------------------------------------------------------------------
# Administração: blocos didáticos
# --------------------------------------------------------------------------

@requer_permissao("gerenciar_salas")
def admin_blocos(request):
    return render(request, "web/admin_blocos.html", {
        "blocos": Bloco.objects.annotate(total_salas=Count("salas")),
        "secao_ativa": "blocos",
    })


@requer_permissao("gerenciar_salas")
def admin_bloco_form(request, bloco_id=None):
    bloco = get_object_or_404(Bloco, pk=bloco_id) if bloco_id else None
    contexto = {"bloco": bloco, "total_salas": bloco.salas.count() if bloco else 0}
    if request.method == "POST":
        form = BlocoForm(request.POST, instance=bloco)
        if form.is_valid():
            form.save()
            messages.success(request, "Bloco atualizado." if bloco else "Bloco criado.")
            return hx_redirect(reverse("web:admin_blocos"))
        contexto["erro"] = primeiro_erro(form)
    else:
        form = BlocoForm(instance=bloco)
    contexto["form"] = form
    return render(request, "web/partials/bloco_modal.html", contexto)


@requer_permissao("gerenciar_salas")
def admin_bloco_excluir(request, bloco_id):
    bloco = get_object_or_404(Bloco, pk=bloco_id)
    total = bloco.salas.count()
    if request.method == "POST":
        nome = bloco.nome
        try:
            bloco.delete()
            messages.info(request, f"{nome} excluído.")
        except ProtectedError:
            # Bloco é PROTECT em relação às salas — apagar um bloco com salas cadastradas falha.
            messages.warning(
                request,
                "Não foi possível excluir o bloco. Verifique se não há salas cadastradas nele.",
            )
        return redirect("web:admin_blocos")

    from .templatetags.web_extras import texto_salas_associadas

    if total > 0:
        mensagem = (
            f"O {bloco.nome} possui {texto_salas_associadas(total).lower()}. "
            "Remova ou realoque essas salas antes de excluir o bloco."
        )
    else:
        mensagem = f"Tem certeza que deseja excluir o {bloco.nome}?"
    return render(request, "web/partials/confirm_dialog.html", {
        "titulo": "Excluir bloco didático",
        "mensagem": mensagem,
        "acao_url": reverse("web:admin_bloco_excluir", args=[bloco.id]),
        "texto_confirmar": "Excluir bloco",
    })


# --------------------------------------------------------------------------
# Administração: calendário (exceções)
# --------------------------------------------------------------------------

def _mes_da_requisicao(valor):
    try:
        ano, mes = valor.split("-")
        return date(int(ano), int(mes), 1)
    except (AttributeError, ValueError):
        hoje = timezone.localdate()
        return date(hoje.year, hoje.month, 1)


def _semanas_do_mes(ano, mes, excecoes):
    """Grade de 7 colunas (domingo a sábado), com os dias vizinhos preenchendo as pontas."""
    primeiro = date(ano, mes, 1)
    ultimo = date(ano, mes, calendar.monthrange(ano, mes)[1])
    cursor = primeiro - timedelta(days=(primeiro.weekday() + 1) % 7)  # volta até o domingo
    hoje = timezone.localdate()

    dias = []
    while cursor <= ultimo or (cursor.weekday() + 1) % 7 != 0:
        excecao = next((e for e in excecoes if e.data_inicio <= cursor <= e.data_fim), None)
        dias.append({
            "data": cursor, "fora_do_mes": cursor.month != mes,
            "hoje": cursor == hoje, "excecao": excecao,
        })
        cursor += timedelta(days=1)
        if len(dias) > 42:
            break
    return [dias[i:i + 7] for i in range(0, len(dias), 7)]


@requer_permissao("gerenciar_calendario")
def calendario_lista(request):
    mes_ref = _mes_da_requisicao(request.GET.get("mes"))
    excecoes = list(ExcecaoCalendario.objects.select_related("bloco"))
    anterior = (mes_ref - timedelta(days=1)).replace(day=1)
    proximo = (mes_ref + timedelta(days=32)).replace(day=1)

    contexto = {
        "secao_ativa": "calendario",
        "ano": mes_ref.year,
        "nome_mes": MESES[mes_ref.month - 1],
        "mes_param": mes_ref.strftime("%Y-%m"),
        "mes_anterior": anterior.strftime("%Y-%m"),
        "mes_proximo": proximo.strftime("%Y-%m"),
        "semanas": _semanas_do_mes(mes_ref.year, mes_ref.month, excecoes),
        "fora_do_mes": [
            e for e in excecoes
            if e.data_inicio.year != mes_ref.year or e.data_inicio.month != mes_ref.month
        ],
    }
    if _eh_htmx(request):
        return render(request, "web/partials/calendario_area.html", contexto)
    return render(request, "web/calendario.html", contexto)


@requer_permissao("gerenciar_calendario")
def calendario_form(request):
    mes_param = (request.POST if request.method == "POST" else request.GET).get("mes", "")
    contexto = {"blocos": Bloco.objects.all(), "mes_param": mes_param}
    if request.method == "POST":
        form = ExcecaoCalendarioForm(request.POST)
        if form.is_valid():
            inicio, fim = form.cleaned_data["data_inicio"], form.cleaned_data["data_fim"]
            if fim < inicio:
                contexto["erro"] = "data_fim não pode ser anterior a data_inicio."
            else:
                form.save()
                url = reverse("web:calendario_lista")
                return hx_redirect(f"{url}?mes={mes_param}" if mes_param else url)
        else:
            contexto["erro"] = primeiro_erro(form)
    else:
        form = ExcecaoCalendarioForm()
    contexto["form"] = form
    return render(request, "web/partials/excecao_modal.html", contexto)


@requer_permissao("gerenciar_calendario")
def calendario_excluir(request, excecao_id):
    excecao = get_object_or_404(ExcecaoCalendario, pk=excecao_id)
    if request.method == "POST":
        excecao.delete()
    mes = request.POST.get("mes", "")
    url = reverse("web:calendario_lista")
    return redirect(f"{url}?mes={mes}" if mes else url)


# --------------------------------------------------------------------------
# Administração: grade fixa do semestre
# --------------------------------------------------------------------------

CAMPOS_LINHA = ("sala", "dia", "horario", "codigo", "materia", "professor")


def _contexto_grade_base():
    blocos = Bloco.objects.prefetch_related(
        Prefetch("salas", queryset=Sala.objects.order_by("numero"), to_attr="salas_lista")
    )
    return {"blocos_salas": blocos, "dias": DIAS, "horarios": Horario.objects.all()}


def _linha_vazia():
    return {campo: "" for campo in CAMPOS_LINHA}


def _linhas_do_post(post):
    listas = [post.getlist(campo) for campo in CAMPOS_LINHA]
    tamanho = max((len(lista) for lista in listas), default=0)
    linhas = []
    for i in range(tamanho):
        linhas.append({
            campo: (lista[i].strip() if i < len(lista) else "")
            for campo, lista in zip(CAMPOS_LINHA, listas)
        })
    return linhas


def _linha_completa(linha):
    return all(linha[campo] for campo in CAMPOS_LINHA)


def _contagem(linhas):
    completas = sum(1 for linha in linhas if _linha_completa(linha))
    return {"completas": completas, "incompletas": len(linhas) - completas}


@requer_permissao("gerenciar_grade_fixa")
def grade_fixa(request):
    linhas = [_linha_vazia()]
    return render(request, "web/grade_fixa.html", {
        "secao_ativa": "grade-fixa", "linhas": linhas, **_contagem(linhas), **_contexto_grade_base(),
    })


@requer_permissao("gerenciar_grade_fixa")
def grade_fixa_linha(request):
    """Fragmento com uma linha vazia ("Adicionar linha")."""
    return render(request, "web/partials/gf_linha.html", {"linha": _linha_vazia(), **_contexto_grade_base()})


@requer_permissao("gerenciar_grade_fixa")
def grade_fixa_contagem(request):
    linhas = _linhas_do_post(request.POST)
    return render(request, "web/partials/gf_contagem.html", {**_contagem(linhas), "oob": True})


@requer_permissao("gerenciar_grade_fixa")
def grade_fixa_importar(request):
    texto = request.POST.get("csv", "").strip()
    linhas_texto = [l for l in texto.split("\n") if l.strip()]
    if not linhas_texto:
        resposta = HttpResponse(status=204)
        return com_toast(resposta, "Cole ao menos uma linha no formato indicado antes de importar.", "aviso")

    horarios = list(Horario.objects.all())
    dias_validos = {sigla for sigla, _ in DIAS}
    linhas = []
    for linha_texto in linhas_texto:
        partes = [p.strip() for p in linha_texto.split(",")]
        partes += [""] * (6 - len(partes))
        numero_sala, dia_id, horario_id, codigo, nome, professor = partes[:6]
        sala = Sala.objects.filter(numero=numero_sala).first()
        horario = next(
            (h for h in horarios if str(h.id) == horario_id or h.inicio.strftime("%H:%M:%S") == horario_id),
            None,
        )
        linhas.append({
            "sala": str(sala.id) if sala else "",
            "dia": dia_id if dia_id in dias_validos else "",
            "horario": str(horario.id) if horario else "",
            "codigo": codigo, "materia": nome, "professor": professor,
        })

    contexto = {"linhas": linhas, **_contagem(linhas), **_contexto_grade_base()}
    html = render_to_string("web/partials/gf_linhas.html", contexto, request=request)
    resposta = HttpResponse(html)
    resposta["HX-Trigger-After-Swap"] = '{"gfAtualizar": true}'  # recalcula "N completas · M incompletas"
    return com_toast(resposta, f"{len(linhas)} linhas importadas — revise antes de publicar.", "info")


@requer_permissao("gerenciar_grade_fixa")
def grade_fixa_publicar(request):
    if request.method != "POST":
        return redirect("web:grade_fixa")

    linhas = _linhas_do_post(request.POST)
    validas = [l for l in linhas if _linha_completa(l)]
    restantes = [l for l in linhas if not _linha_completa(l)]

    sucesso, erros = 0, []
    salas = {str(s.id): s for s in Sala.objects.filter(id__in=[l["sala"] for l in validas if l["sala"].isdigit()])}
    horarios = {str(h.id): h for h in Horario.objects.all()}
    for linha in validas:
        sala, horario = salas.get(linha["sala"]), horarios.get(linha["horario"])
        if not sala or not horario or linha["dia"] not in ROTULO_DIA:
            erros.append(f"{linha['codigo'] or linha['materia']}: sala, dia ou horário inválido")
            continue
        _, erro = criar_reserva(request.user, sala, horario, Reserva.Tipo.FIXA, {
            "dia_semana": linha["dia"], "codigo_materia": linha["codigo"],
            "nome_materia": linha["materia"], "professor_responsavel": linha["professor"],
        })
        if erro:
            erros.append(f"{linha['codigo'] or linha['materia']}: {erro}")
        else:
            sucesso += 1

    if not erros:
        messages.success(request, f"Grade fixa publicada: {sucesso} aulas cadastradas para o semestre.")
    else:
        extra = f" (+{len(erros) - 1})" if len(erros) > 1 else ""
        messages.warning(request, f"{sucesso} aulas cadastradas, {len(erros)} falharam: {erros[0]}{extra}")

    linhas_pagina = restantes or [_linha_vazia()]
    return render(request, "web/grade_fixa.html", {
        "secao_ativa": "grade-fixa", "linhas": linhas_pagina, **_contagem(linhas_pagina), **_contexto_grade_base(),
    })


# --------------------------------------------------------------------------
# Administração: auditoria
# --------------------------------------------------------------------------

FILTROS_ACAO = [
    {"id": "todas", "label": "Todas as ações"},
    {"id": "aprovacao", "label": "Aprovações"},
    {"id": "recusa", "label": "Recusas"},
    {"id": "cancelamento", "label": "Cancelamentos"},
    {"id": "usuarios", "label": "Usuários"},
]

ACAO_CONFIG = {
    "criacao": {"verbo": "criou", "icone": "circle-plus", "classe": "acao-aprovou"},
    "atualizacao": {"verbo": "atualizou", "icone": "pencil", "classe": ""},
    "aprovacao": {"verbo": "aprovou", "icone": "circle-check", "classe": "acao-aprovou"},
    "recusa": {"verbo": "recusou", "icone": "circle-x", "classe": "acao-recusou"},
    "cancelamento": {"verbo": "cancelou", "icone": "ban", "classe": "acao-cancelou"},
    "criacao_usuario": {"verbo": "cadastrou um usuário", "icone": "user-plus", "classe": "acao-aprovou"},
    "atualizacao_usuario": {"verbo": "atualizou um usuário", "icone": "user-cog", "classe": ""},
    "desativacao_usuario": {"verbo": "desativou um usuário", "icone": "user-x", "classe": "acao-recusou"},
}


@requer_permissao("ver_auditoria")
def auditoria(request):
    filtro = request.GET.get("acao") or "todas"
    registros = RegistroAuditoria.objects.select_related("usuario")
    if filtro == "usuarios":
        registros = registros.filter(acao__endswith="_usuario")
    elif filtro != "todas":
        registros = registros.filter(acao=filtro)

    lista = list(registros)
    for registro in lista:
        registro.cfg = ACAO_CONFIG.get(
            registro.acao, {"verbo": registro.acao, "icone": "history", "classe": ""}
        )

    contexto = {
        "registros": lista, "filtros_acao": FILTROS_ACAO, "filtro_acao": filtro, "secao_ativa": "auditoria",
    }
    if _eh_htmx(request):
        contexto["oob"] = True
        return render(request, "web/partials/aud_lista.html", contexto)
    return render(request, "web/auditoria.html", contexto)


# --------------------------------------------------------------------------
# Administração: usuários e papéis
# --------------------------------------------------------------------------

@requer_permissao("gerenciar_usuarios")
def gestao_usuarios(request):
    usuarios = Usuario.objects.filter(is_active=True).prefetch_related("permissoes")
    return render(request, "web/gestao_usuarios.html", {"usuarios": usuarios, "secao_ativa": "usuarios"})


@requer_permissao("gerenciar_usuarios")
def usuario_form(request, usuario_id=None):
    usuario = get_object_or_404(Usuario, pk=usuario_id) if usuario_id else None
    FormClass = UsuarioEditarForm if usuario else UsuarioCriarForm
    contexto = {"usuario": usuario, "permissoes": Permissao.objects.all()}

    if request.method == "POST":
        form = FormClass(request.POST, instance=usuario) if usuario else FormClass(request.POST)
        contexto["selecionadas"] = [int(p) for p in request.POST.getlist("permissoes") if p.isdigit()]
        if form.is_valid():
            alvo = form.save()
            if usuario:
                RegistroAuditoria.objects.create(
                    usuario=request.user, acao=RegistroAuditoria.Acao.ATUALIZACAO_USUARIO,
                    detalhes=f"Dados/permissões de {alvo.nome} ({alvo.email}) atualizados.",
                )
                messages.success(request, f"Usuário {alvo.nome} atualizado.")
            else:
                RegistroAuditoria.objects.create(
                    usuario=request.user, acao=RegistroAuditoria.Acao.CRIACAO_USUARIO,
                    detalhes=f"Usuário {alvo.nome} ({alvo.email}) pré-cadastrado com papel '{alvo.papel}'.",
                )
                messages.success(
                    request,
                    f"Usuário {alvo.nome} criado. Avise a senha inicial a ele(a) — será exigida a troca no primeiro acesso.",
                )
            return hx_redirect(reverse("web:gestao_usuarios"))
        contexto["erro"] = primeiro_erro(form)
    else:
        form = FormClass(instance=usuario) if usuario else FormClass()
        contexto["selecionadas"] = list(usuario.permissoes.values_list("id", flat=True)) if usuario else []

    contexto["form"] = form
    return render(request, "web/partials/usuario_modal.html", contexto)


@requer_permissao("gerenciar_usuarios")
def usuario_excluir(request, usuario_id):
    usuario = get_object_or_404(Usuario, pk=usuario_id)
    if usuario.id == request.user.id:
        raise PermissionDenied("Você não pode desativar o próprio usuário.")

    if request.method == "POST":
        motivo = request.POST.get("motivo", "").strip()
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        RegistroAuditoria.objects.create(
            usuario=request.user, acao=RegistroAuditoria.Acao.DESATIVACAO_USUARIO,
            detalhes=f"Usuário {usuario.nome} ({usuario.email}) desativado. Motivo: {motivo or 'não informado'}.",
        )
        messages.info(request, f"Usuário {usuario.nome} excluído.")
        return redirect("web:gestao_usuarios")

    return render(request, "web/partials/confirm_dialog.html", {
        "titulo": "Excluir usuário",
        "mensagem": f"{usuario.nome} perderá o acesso ao SAGS. Essa ação fica registrada na auditoria.",
        "acao_url": reverse("web:usuario_excluir", args=[usuario.id]),
        "texto_confirmar": "Excluir usuário",
        "exigir_motivo": True,
        "rotulo_motivo": "Justificativa da exclusão",
        "placeholder_motivo": "Ex: Servidor desligado da instituição.",
    })


def pagina_nao_encontrada(request, exception=None):
    """
    handler404 do projeto: sob /htmx/ mostra a mesma tela "404" do React;
    fora dele (ex.: /api/) mantém a resposta padrão do Django.
    """
    if request.path.startswith("/htmx/"):
        return render(request, "web/404.html", status=404)
    from django.views.defaults import page_not_found

    return page_not_found(request, exception)
