from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from usuarios.permissions import usuario_tem_permissao

from .helpers import eh_requisicao_parcial


def requer_sessao(view_func):
    """
    login_required + equivalente ao SenhaJaDefinida da API: barra qualquer
    página enquanto o usuário ainda está com a senha inicial, mandando pra
    tela de troca de senha (exceto a própria tela de troca, senão vira loop).
    """

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.deve_alterar_senha and request.resolver_match.url_name != "trocar_senha":
            return redirect("web:trocar_senha")
        return wrapper_sem_senha_check(view_func)(request, *args, **kwargs)

    return wrapper


def wrapper_sem_senha_check(view_func):
    return view_func


def requer_permissao(codigo):
    """Decorator de view pra permissões granulares (ex.: gerenciar_salas)."""

    def decorator(view_func):
        @wraps(view_func)
        @requer_sessao
        def wrapper(request, *args, **kwargs):
            if not usuario_tem_permissao(request.user, codigo):
                # Navegação comum: mesmo comportamento do RequirePermissao do React
                # (volta ao painel). Requisições HTMX/POST seguem barradas com 403.
                if request.method == "GET" and not eh_requisicao_parcial(request):
                    return redirect("web:painel")
                from django.core.exceptions import PermissionDenied

                raise PermissionDenied(f"Permissão necessária: {codigo}")
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
