from rest_framework import serializers

from .conflitos import conflito_da_reserva, motivo_indisponibilidade
from .models import RegistroAuditoria, Reserva


class ReservaSerializer(serializers.ModelSerializer):
    sala_numero = serializers.CharField(source="sala.numero", read_only=True)
    bloco_nome = serializers.CharField(source="sala.bloco.nome", read_only=True)
    horario_label = serializers.SerializerMethodField()
    usuario_nome = serializers.CharField(source="usuario.nome", read_only=True)
    conflito = serializers.SerializerMethodField()

    class Meta:
        model = Reserva
        fields = [
            "id", "tipo", "sala", "sala_numero", "bloco_nome", "horario", "horario_label",
            "usuario", "usuario_nome", "status",
            "dia_semana", "codigo_materia", "nome_materia", "professor_responsavel",
            "data", "motivo",
            "solicitado_em", "atualizado_em", "conflito",
        ]
        read_only_fields = ["usuario", "status", "solicitado_em", "atualizado_em"]
        # Os UniqueConstraints do modelo viram só mensagens genéricas no DRF; a checagem
        # de conflito (com mensagem clara) fica em validate() e em perform_create.
        validators = []

    def get_horario_label(self, obj):
        return str(obj.horario)

    def get_conflito(self, obj):
        return conflito_da_reserva(obj)

    def validate(self, dados):
        tipo = dados.get("tipo", getattr(self.instance, "tipo", None))

        if tipo == Reserva.Tipo.FIXA:
            faltando = [
                campo for campo in ("dia_semana", "codigo_materia", "nome_materia", "professor_responsavel")
                if not dados.get(campo)
            ]
            if faltando:
                raise serializers.ValidationError(
                    f"Reserva fixa exige: {', '.join(faltando)}."
                )
            if dados.get("data"):
                raise serializers.ValidationError("Reserva fixa não deve ter 'data' (é recorrente por dia da semana).")

        elif tipo == Reserva.Tipo.AVULSA:
            faltando = [campo for campo in ("data", "motivo") if not dados.get(campo)]
            if faltando:
                raise serializers.ValidationError(
                    f"Reserva avulsa exige: {', '.join(faltando)}."
                )
            if dados.get("dia_semana"):
                raise serializers.ValidationError(
                    "Reserva avulsa não deve ter 'dia_semana' (use 'data')."
                )
            if self.instance is None:
                motivo = motivo_indisponibilidade(dados["sala"], dados["horario"], dados["data"])
                if motivo:
                    raise serializers.ValidationError(motivo)

        return dados


class RegistroAuditoriaSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.nome", read_only=True, default=None)

    class Meta:
        model = RegistroAuditoria
        fields = ["id", "usuario", "usuario_nome", "reserva", "acao", "detalhes", "criado_em"]
        read_only_fields = fields
