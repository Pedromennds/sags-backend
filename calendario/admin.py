from django.contrib import admin

from .models import ExcecaoCalendario, Horario


@admin.register(Horario)
class HorarioAdmin(admin.ModelAdmin):
    list_display = ("inicio", "fim", "turno")
    list_filter = ("turno",)


@admin.register(ExcecaoCalendario)
class ExcecaoCalendarioAdmin(admin.ModelAdmin):
    list_display = ("titulo", "tipo", "data_inicio", "data_fim", "bloco")
    list_filter = ("tipo", "bloco")
    date_hierarchy = "data_inicio"
