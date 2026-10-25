from rest_framework import serializers

from .models import Bloco, Sala


class BlocoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bloco
        fields = ["id", "nome", "andares"]


class SalaSerializer(serializers.ModelSerializer):
    bloco_nome = serializers.CharField(source="bloco.nome", read_only=True)

    class Meta:
        model = Sala
        fields = [
            "id", "numero", "bloco", "bloco_nome", "andar",
            "capacidade", "projetor", "ar_condicionado", "status",
        ]
