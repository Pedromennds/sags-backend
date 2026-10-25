from django.db.models import ProtectedError
from rest_framework.exceptions import ValidationError
from rest_framework.viewsets import ModelViewSet

from usuarios.permissions import ExigePermissaoParaEscrita

from .models import Bloco, Sala
from .serializers import BlocoSerializer, SalaSerializer


class BlocoViewSet(ExigePermissaoParaEscrita, ModelViewSet):
    queryset = Bloco.objects.all()
    serializer_class = BlocoSerializer
    permissao_escrita = "gerenciar_salas"

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError(
                "Não é possível excluir um bloco que ainda tem salas cadastradas. "
                "Remova ou realoque as salas primeiro."
            )


class SalaViewSet(ExigePermissaoParaEscrita, ModelViewSet):
    queryset = Sala.objects.select_related("bloco").all()
    serializer_class = SalaSerializer
    permissao_escrita = "gerenciar_salas"

    def get_queryset(self):
        qs = super().get_queryset()
        bloco = self.request.query_params.get("bloco")
        status_ = self.request.query_params.get("status")
        if bloco:
            qs = qs.filter(bloco_id=bloco)
        if status_:
            qs = qs.filter(status=status_)
        return qs
