from django.contrib import admin

from .models import RegistroAuditoria, Reserva


@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = (
        "sala",
        "tipo",
        "dia_semana",
        "data",
        "horario",
        "usuario",
        "status",
    )
    list_filter = ("tipo", "status", "sala__bloco", "dia_semana")
    date_hierarchy = "data"
    search_fields = ("sala__numero", "usuario__email", "nome_materia", "motivo")


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("criado_em", "acao", "usuario", "reserva")
    list_filter = ("acao",)
    date_hierarchy = "criado_em"
    readonly_fields = [f.name for f in RegistroAuditoria._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
