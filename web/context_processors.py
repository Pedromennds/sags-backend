"""Dados de navegação disponíveis em todos os templates (equivalente ao navConfig.js do React)."""
from django.urls import reverse

PERMISSOES_ADMIN = {
    "gerenciar_salas", "gerenciar_usuarios", "gerenciar_calendario",
    "gerenciar_grade_fixa", "ver_auditoria",
}

# (id, rótulo, nome da rota, permissão exigida)
SECOES_ADMIN = [
    ("salas", "Gerenciar salas", "web:admin_salas", "gerenciar_salas"),
    ("blocos", "Blocos didáticos", "web:admin_blocos", "gerenciar_salas"),
    ("grade-fixa", "Grade fixa do semestre", "web:grade_fixa", "gerenciar_grade_fixa"),
    ("usuarios", "Usuários e papéis", "web:gestao_usuarios", "gerenciar_usuarios"),
    ("calendario", "Calendário", "web:calendario_lista", "gerenciar_calendario"),
    ("auditoria", "Auditoria", "web:auditoria", "ver_auditoria"),
]

# Rotas que pertencem a cada aba principal (para marcar a aba ativa).
ROTAS_POR_ABA = {
    "painel": {"painel", "raiz"},
    "salas": {"salas_lista", "sala_detalhe"},
    "minhas-reservas": {"minhas_reservas"},
    "usuario": {"perfil"},
    "solicitacoes": {"aprovacoes"},
    "administracao": {
        "admin_salas", "admin_blocos", "grade_fixa", "gestao_usuarios",
        "calendario_lista", "auditoria",
    },
}


def sags(request):
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {}

    codigos = set(usuario.permissoes.values_list("codigo", flat=True))
    rota = request.resolver_match.url_name if request.resolver_match else ""

    secoes_admin = [
        {"id": sid, "label": rotulo, "url": reverse(nome)}
        for sid, rotulo, nome, perm in SECOES_ADMIN
        if perm in codigos
    ]

    abas = [
        ("painel", "Painel", reverse("web:painel"), True),
        ("salas", "Salas", reverse("web:salas_lista"), True),
        ("minhas-reservas", "Minhas reservas", reverse("web:minhas_reservas"), True),
        ("usuario", "Usuário", reverse("web:perfil"), True),
        ("solicitacoes", "Solicitações", reverse("web:aprovacoes"), "aprovar" in codigos),
        (
            "administracao", "Administração",
            secoes_admin[0]["url"] if secoes_admin else "",
            bool(codigos & PERMISSOES_ADMIN),
        ),
    ]
    abas_visiveis = [
        {"id": aid, "label": rotulo, "url": url, "ativa": rota in ROTAS_POR_ABA[aid]}
        for aid, rotulo, url, visivel in abas
        if visivel
    ]

    return {
        "perm": codigos,
        "e_admin": bool(codigos & PERMISSOES_ADMIN),
        "abas_nav": abas_visiveis,
        "secoes_admin": secoes_admin,
    }
