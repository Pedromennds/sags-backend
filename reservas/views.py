from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from usuarios.permissions import RequerPermissao, SenhaJaDefinida, usuario_tem_permissao

# @action sobrescreve por completo as DEFAULT_PERMISSION_CLASSES do projeto,
# então toda ação custom abaixo reafirma explicitamente IsAuthenticated +
# SenhaJaDefinida, além da permissão granular específica da ação.
_BASE = [IsAuthenticated, SenhaJaDefinida]

from .conflitos import conflito_da_reserva
from .models import RegistroAuditoria, Reserva
from .serializers import RegistroAuditoriaSerializer, ReservaSerializer


class ReservaViewSet(ModelViewSet):
    """
    list/retrieve: qualquer usuário logado (com senha já trocada — padrão).
    create: exige 'solicitar'; se tipo == fixa, exige também
        'gerenciar_grade_fixa' (grade fixa não é autosserviço).
    update/partial_update/destroy: desligados de propósito — mudança de
        status passa pelas ações abaixo, que deixam claro quem fez o quê
        (e geram registro de auditoria), em vez de um PUT genérico.
    """

    queryset = Reserva.objects.select_related("sala", "sala__bloco", "horario", "usuario").all()
    serializer_class = ReservaSerializer
    http_method_names = ["get", "post", "head", "options"]  # sem put/patch/delete

    def get_queryset(self):
        qs = super().get_queryset()
        mine = self.request.query_params.get("minhas")
        if mine:
            qs = qs.filter(usuario=self.request.user)
        status_ = self.request.query_params.get("status")
        if status_:
            qs = qs.filter(status__in=status_.split(","))
        tipo = self.request.query_params.get("tipo")
        if tipo:
            qs = qs.filter(tipo=tipo)
        sala = self.request.query_params.get("sala")
        if sala:
            qs = qs.filter(sala_id=sala)
        return qs

    def perform_create(self, serializer):
        usuario = self.request.user
        tipo = serializer.validated_data.get("tipo")

        if not usuario_tem_permissao(usuario, "solicitar"):
            raise PermissionDenied("Permissão necessária: solicitar")
        if tipo == Reserva.Tipo.FIXA and not usuario_tem_permissao(usuario, "gerenciar_grade_fixa"):
            raise PermissionDenied("Permissão necessária: gerenciar_grade_fixa")

        status_inicial = Reserva.Status.CONFIRMADA if tipo == Reserva.Tipo.FIXA else Reserva.Status.PENDENTE
        reserva = serializer.save(usuario=usuario, status=status_inicial)
        RegistroAuditoria.objects.create(
            usuario=usuario,
            reserva=reserva,
            acao=RegistroAuditoria.Acao.CRIACAO,
            detalhes=f"Reserva criada ({reserva.get_tipo_display()}).",
        )

    @action(detail=True, methods=["post"], permission_classes=_BASE + [RequerPermissao("aprovar")])
    def aprovar(self, request, pk=None):
        reserva = self.get_object()
        if reserva.status != Reserva.Status.PENDENTE:
            raise ValidationError("Só é possível aprovar uma reserva pendente.")
        conflito = conflito_da_reserva(reserva)
        if conflito:
            raise ValidationError(f"Não é possível aprovar: {conflito}")
        reserva.status = Reserva.Status.CONFIRMADA
        reserva.save(update_fields=["status", "atualizado_em"])
        RegistroAuditoria.objects.create(
            usuario=request.user, reserva=reserva,
            acao=RegistroAuditoria.Acao.APROVACAO, detalhes="Solicitação aprovada.",
        )
        return Response(ReservaSerializer(reserva).data)

    @action(detail=True, methods=["post"], permission_classes=_BASE + [RequerPermissao("aprovar")])
    def recusar(self, request, pk=None):
        reserva = self.get_object()
        if reserva.status != Reserva.Status.PENDENTE:
            raise ValidationError("Só é possível recusar uma reserva pendente.")
        motivo = request.data.get("motivo", "")
        reserva.status = Reserva.Status.RECUSADA
        reserva.save(update_fields=["status", "atualizado_em"])
        RegistroAuditoria.objects.create(
            usuario=request.user, reserva=reserva,
            acao=RegistroAuditoria.Acao.RECUSA, detalhes=motivo or "Solicitação recusada.",
        )
        return Response(ReservaSerializer(reserva).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """O próprio solicitante pode cancelar a própria reserva; quem tem
        'aprovar' pode cancelar qualquer uma."""
        reserva = self.get_object()
        dono = reserva.usuario_id == request.user.id
        if not (dono or usuario_tem_permissao(request.user, "aprovar")):
            raise PermissionDenied("Você só pode cancelar suas próprias reservas.")
        if reserva.status in Reserva.STATUS_INATIVOS:
            raise ValidationError("Essa reserva já está cancelada ou foi recusada.")
        motivo = request.data.get("motivo", "")
        reserva.status = Reserva.Status.CANCELADA
        reserva.save(update_fields=["status", "atualizado_em"])
        detalhes = "Cancelada pelo solicitante." if dono else "Cancelada por um aprovador."
        if motivo:
            detalhes += f" Motivo: {motivo}"
        RegistroAuditoria.objects.create(
            usuario=request.user, reserva=reserva,
            acao=RegistroAuditoria.Acao.CANCELAMENTO,
            detalhes=detalhes,
        )
        return Response(ReservaSerializer(reserva).data)


class RegistroAuditoriaViewSet(ReadOnlyModelViewSet):
    queryset = RegistroAuditoria.objects.select_related("usuario", "reserva").all()
    serializer_class = RegistroAuditoriaSerializer
    permission_classes = [RequerPermissao("ver_auditoria")]
