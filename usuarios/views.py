from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet
from rest_framework.views import APIView

from reservas.models import RegistroAuditoria

from .models import Permissao, Usuario
from .permissions import RequerPermissao
from .serializers import (
    LoginSerializer,
    PermissaoSerializer,
    TrocarSenhaSerializer,
    UsuarioAdminSerializer,
    UsuarioCriarSerializer,
    UsuarioSerializer,
)


class LoginView(APIView):
    """
    POST /api/auth/login/  {email, password}

    Devolve o token de autenticação e os dados do usuário — incluindo
    deve_alterar_senha, que o front-end usa para decidir se manda o
    usuário direto pra tela de troca de senha antes de liberar o resto.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        usuario = serializer.validated_data["usuario"]
        token, _ = Token.objects.get_or_create(user=usuario)
        return Response(
            {
                "token": token.key,
                "usuario": UsuarioSerializer(usuario).data,
            }
        )


class LogoutView(APIView):
    """POST /api/auth/logout/ — invalida o token atual."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.user.auth_token.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TrocarSenhaView(APIView):
    """
    POST /api/auth/trocar-senha/  {senha_atual, senha_nova}

    Único endpoint que um usuário com deve_alterar_senha=True consegue
    chamar além do login — todos os outros ficam bloqueados pela
    permission SenhaJaDefinida até essa troca acontecer.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = TrocarSenhaSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        usuario = serializer.save()
        return Response(UsuarioSerializer(usuario).data)


class MeView(APIView):
    """GET /api/auth/me/ — dados do usuário autenticado (pro front-end saber quem é)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UsuarioSerializer(request.user).data)


class PermissaoViewSet(ReadOnlyModelViewSet):
    """
    GET /api/permissoes/ — lista de permissões existentes, para montar os
    checkboxes do painel de usuários sem depender de dado mocado no front.
    """

    queryset = Permissao.objects.all()
    serializer_class = PermissaoSerializer
    permission_classes = [RequerPermissao("gerenciar_usuarios")]


class UsuarioAdminViewSet(ModelViewSet):
    """
    CRUD de usuários para o painel da PROGRAD (gerenciar_usuarios) — é como
    o usuário master cria os demais acessos sem precisar abrir o /admin do
    Django.

    'Excluir' aqui não apaga a linha (um usuário pode ter reservas/registros
    de auditoria antigos ligados a ele): desativa o acesso (is_active=False)
    e passa a bloquear login, exatamente como pedido no front.
    """

    queryset = Usuario.objects.all().prefetch_related("permissoes")
    permission_classes = [RequerPermissao("gerenciar_usuarios")]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        # Por padrão só mostra quem está ativo — "excluir" desativa em vez de
        # apagar, então sem esse filtro o usuário "voltava" assim que a lista
        # era recarregada. ?incluir_inativos=1 mostra todo mundo, se precisar.
        if self.request.query_params.get("incluir_inativos") != "1":
            qs = qs.filter(is_active=True)
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return UsuarioCriarSerializer
        return UsuarioAdminSerializer

    def perform_create(self, serializer):
        usuario = serializer.save()
        RegistroAuditoria.objects.create(
            usuario=self.request.user,
            acao=RegistroAuditoria.Acao.CRIACAO_USUARIO,
            detalhes=f"Usuário {usuario.nome} ({usuario.email}) pré-cadastrado com papel '{usuario.papel}'.",
        )

    def perform_update(self, serializer):
        usuario = serializer.save()
        RegistroAuditoria.objects.create(
            usuario=self.request.user,
            acao=RegistroAuditoria.Acao.ATUALIZACAO_USUARIO,
            detalhes=f"Dados/permissões de {usuario.nome} ({usuario.email}) atualizados.",
        )

    def destroy(self, request, *args, **kwargs):
        usuario = self.get_object()
        if usuario.id == request.user.id:
            raise ValidationError("Você não pode desativar o próprio usuário.")
        motivo = request.data.get("motivo", "")
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        RegistroAuditoria.objects.create(
            usuario=request.user,
            acao=RegistroAuditoria.Acao.DESATIVACAO_USUARIO,
            detalhes=f"Usuário {usuario.nome} ({usuario.email}) desativado. Motivo: {motivo or 'não informado'}.",
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
