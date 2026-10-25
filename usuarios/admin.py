from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Permissao, Usuario


@admin.register(Permissao)
class PermissaoAdmin(admin.ModelAdmin):
    list_display = ("nome", "codigo")
    search_fields = ("nome", "codigo")


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    model = Usuario
    ordering = ("nome",)
    list_display = ("nome", "email", "papel", "deve_alterar_senha", "is_active", "is_staff")
    list_filter = ("papel", "deve_alterar_senha", "is_active", "is_staff")
    search_fields = ("nome", "email")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dados do SAGS", {"fields": ("nome", "papel", "permissoes", "deve_alterar_senha")}),
        (
            "Permissões do sistema",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                # Cria o pré-cadastro: nome, e-mail e senha inicial.
                "fields": ("email", "nome", "password1", "password2"),
            },
        ),
    )
    filter_horizontal = ("permissoes", "groups", "user_permissions")
