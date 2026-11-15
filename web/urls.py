from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("", views.painel, name="raiz"),
    path("entrar/", views.login_view, name="login"),
    path("sair/", views.logout_view, name="logout"),
    path("trocar-senha/", views.trocar_senha, name="trocar_senha"),
    path("painel/", views.painel, name="painel"),
    path("perfil/", views.perfil, name="perfil"),
    # Salas
    path("salas/", views.salas_lista, name="salas_lista"),
    path("salas/<int:sala_id>/", views.sala_detalhe, name="sala_detalhe"),
    path("salas/<int:sala_id>/reservar/", views.sala_reservar, name="sala_reservar"),
    path("salas/<int:sala_id>/reservar/aviso/", views.sala_reserva_aviso, name="sala_reserva_aviso"),
    path("salas/<int:sala_id>/grade.pdf", views.sala_grade_pdf, name="sala_grade_pdf"),
    # Minhas reservas
    path("minhas-reservas/", views.minhas_reservas, name="minhas_reservas"),
    path("minhas-reservas/<int:reserva_id>/cancelar/", views.reserva_cancelar, name="reserva_cancelar"),
    # Solicitações (aprovação)
    path("solicitacoes/", views.aprovacoes, name="aprovacoes"),
    path("solicitacoes/<int:reserva_id>/aprovar/", views.reserva_aprovar, name="reserva_aprovar"),
    path("solicitacoes/<int:reserva_id>/recusar/", views.reserva_recusar, name="reserva_recusar"),
    # Administração
    path("administracao/salas/", views.admin_salas, name="admin_salas"),
    path("administracao/salas/nova/", views.admin_sala_form, name="admin_sala_nova"),
    path("administracao/salas/<int:sala_id>/editar/", views.admin_sala_form, name="admin_sala_editar"),
    path("administracao/salas/<int:sala_id>/excluir/", views.admin_sala_excluir, name="admin_sala_excluir"),
    path("administracao/blocos/", views.admin_blocos, name="admin_blocos"),
    path("administracao/blocos/novo/", views.admin_bloco_form, name="admin_bloco_novo"),
    path("administracao/blocos/<int:bloco_id>/editar/", views.admin_bloco_form, name="admin_bloco_editar"),
    path("administracao/blocos/<int:bloco_id>/excluir/", views.admin_bloco_excluir, name="admin_bloco_excluir"),
    path("administracao/grade-fixa/", views.grade_fixa, name="grade_fixa"),
    path("administracao/grade-fixa/linha/", views.grade_fixa_linha, name="grade_fixa_linha"),
    path("administracao/grade-fixa/contagem/", views.grade_fixa_contagem, name="grade_fixa_contagem"),
    path("administracao/grade-fixa/importar/", views.grade_fixa_importar, name="grade_fixa_importar"),
    path("administracao/grade-fixa/publicar/", views.grade_fixa_publicar, name="grade_fixa_publicar"),
    path("administracao/usuarios/", views.gestao_usuarios, name="gestao_usuarios"),
    path("administracao/usuarios/novo/", views.usuario_form, name="usuario_novo"),
    path("administracao/usuarios/<int:usuario_id>/editar/", views.usuario_form, name="usuario_editar"),
    path("administracao/usuarios/<int:usuario_id>/excluir/", views.usuario_excluir, name="usuario_excluir"),
    path("administracao/calendario/", views.calendario_lista, name="calendario_lista"),
    path("administracao/calendario/nova/", views.calendario_form, name="calendario_nova"),
    path("administracao/calendario/<int:excecao_id>/excluir/", views.calendario_excluir, name="calendario_excluir"),
    path("administracao/auditoria/", views.auditoria, name="auditoria"),
]
