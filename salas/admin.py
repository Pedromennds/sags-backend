from django.contrib import admin

from .models import Bloco, Sala


@admin.register(Bloco)
class BlocoAdmin(admin.ModelAdmin):
    list_display = ("nome", "andares")
    search_fields = ("nome",)


@admin.register(Sala)
class SalaAdmin(admin.ModelAdmin):
    list_display = (
        "numero",
        "bloco",
        "andar",
        "capacidade",
        "projetor",
        "ar_condicionado",
        "status",
    )
    list_filter = ("bloco", "status", "projetor", "ar_condicionado")
    search_fields = ("numero",)
