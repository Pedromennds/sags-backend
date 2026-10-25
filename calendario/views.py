from rest_framework.viewsets import ModelViewSet

from usuarios.permissions import ExigePermissaoParaEscrita

from .models import ExcecaoCalendario, Horario
from .serializers import ExcecaoCalendarioSerializer, HorarioSerializer


class HorarioViewSet(ExigePermissaoParaEscrita, ModelViewSet):
    """Faixas de horário da grade oficial — raramente mudam, por isso a
    mesma permissão de calendário em vez de uma categoria própria."""

    queryset = Horario.objects.all()
    serializer_class = HorarioSerializer
    permissao_escrita = "gerenciar_calendario"


class ExcecaoCalendarioViewSet(ExigePermissaoParaEscrita, ModelViewSet):
    queryset = ExcecaoCalendario.objects.select_related("bloco").all()
    serializer_class = ExcecaoCalendarioSerializer
    permissao_escrita = "gerenciar_calendario"
