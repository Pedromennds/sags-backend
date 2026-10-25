from rest_framework import serializers

from .models import ExcecaoCalendario, Horario


class HorarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Horario
        fields = ["id", "inicio", "fim", "turno"]


class ExcecaoCalendarioSerializer(serializers.ModelSerializer):
    escopo = serializers.CharField(read_only=True)
    bloco_nome = serializers.CharField(source="bloco.nome", read_only=True, default=None)

    class Meta:
        model = ExcecaoCalendario
        fields = [
            "id", "titulo", "tipo", "data_inicio", "data_fim",
            "bloco", "bloco_nome", "escopo",
        ]

    def validate(self, dados):
        inicio = dados.get("data_inicio", getattr(self.instance, "data_inicio", None))
        fim = dados.get("data_fim", getattr(self.instance, "data_fim", None))
        if inicio and fim and fim < inicio:
            raise serializers.ValidationError("data_fim não pode ser anterior a data_inicio.")
        return dados
