from rest_framework.permissions import BasePermission


class SenhaJaDefinida(BasePermission):
    """
    Bloqueia qualquer endpoint da API enquanto o usuário ainda está com a
    senha inicial (deve_alterar_senha=True). Fica no backend — não depende
    do front-end lembrar de checar isso antes de deixar o usuário navegar.
    """

    message = "É necessário trocar a senha inicial antes de continuar."

    def has_permission(self, request, view):
        usuario = request.user
        return bool(usuario and usuario.is_authenticated and not usuario.deve_alterar_senha)


def usuario_tem_permissao(usuario, codigo):
    """Superusuário sempre passa; os demais precisam ter a Permissao atribuída."""
    if not (usuario and usuario.is_authenticated):
        return False
    if usuario.is_superuser:
        return True
    return usuario.permissoes.filter(codigo=codigo).exists()


def RequerPermissao(codigo):
    """
    Fábrica de permission class do DRF pra uma permissão granular específica
    (ex.: RequerPermissao("gerenciar_salas")). Criada como fábrica porque o
    código muda por view, e BasePermission não recebe argumento no
    permission_classes do DRF.
    """

    class _RequerPermissao(BasePermission):
        message = f"Permissão necessária: {codigo}"

        def has_permission(self, request, view):
            return usuario_tem_permissao(request.user, codigo)

    _RequerPermissao.__name__ = f"RequerPermissao_{codigo}"
    return _RequerPermissao


class ExigePermissaoParaEscrita:
    """
    Mixin para ViewSets: list/retrieve usam só as DEFAULT_PERMISSION_CLASSES
    (logado + senha já trocada). create/update/partial_update/destroy também
    exigem a permissão granular indicada em `permissao_escrita`.
    """

    permissao_escrita = None

    def get_permissions(self):
        permissions = [cls() for cls in self.permission_classes]
        if self.action in ("create", "update", "partial_update", "destroy") and self.permissao_escrita:
            permissions.append(RequerPermissao(self.permissao_escrita)())
        return permissions
