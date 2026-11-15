from django.conf import settings
from django.db import models


class Reserva(models.Model):
    """
    Ocupação de uma sala/horário — unifica os dois casos que existiam
    separados no front-end (grade fixa de semestre e solicitações avulsas),
    já que ambos compartilham sala, horário e status, e só diferem em quais
    campos extras preenchem.
    """

    class Tipo(models.TextChoices):
        FIXA = "fixa", "Aula fixa (grade do semestre)"
        AVULSA = "avulsa", "Solicitação avulsa"

    class DiaSemana(models.TextChoices):
        SEGUNDA = "seg", "Segunda"
        TERCA = "ter", "Terça"
        QUARTA = "qua", "Quarta"
        QUINTA = "qui", "Quinta"
        SEXTA = "sex", "Sexta"
        SABADO = "sab", "Sábado"

    class Status(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        CONFIRMADA = "confirmada", "Confirmada"
        CANCELADA = "cancelada", "Cancelada"
        RECUSADA = "recusada", "Recusada"
        CONCLUIDA = "concluida", "Concluída"

    # Status que liberam a sala/horário: a reserva deixa de ocupar o espaço.
    STATUS_INATIVOS = ("cancelada", "recusada")

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    sala = models.ForeignKey(
        "salas.Sala", on_delete=models.CASCADE, related_name="reservas"
    )
    horario = models.ForeignKey(
        "calendario.Horario", on_delete=models.PROTECT, related_name="reservas"
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reservas"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDENTE)

    # Preenchido quando tipo == FIXA (recorrente, sem data específica)
    dia_semana = models.CharField(
        max_length=3, choices=DiaSemana.choices, null=True, blank=True
    )
    codigo_materia = models.CharField(max_length=20, blank=True)
    nome_materia = models.CharField(max_length=150, blank=True)
    professor_responsavel = models.CharField(max_length=150, blank=True)

    # Preenchido quando tipo == AVULSA (pontual, com data específica)
    data = models.DateField(null=True, blank=True)
    motivo = models.TextField(blank=True)

    solicitado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Reserva"
        verbose_name_plural = "Reservas"
        ordering = ["-solicitado_em"]
        constraints = [
            # Duas aulas fixas não podem ocupar a mesma sala/dia/horário (exceto canceladas/recusadas)
            models.UniqueConstraint(
                fields=["sala", "dia_semana", "horario"],
                condition=models.Q(tipo="fixa") & ~models.Q(status__in=("cancelada", "recusada")),
                name="unique_reserva_fixa_ativa",
            ),
            # Duas avulsas não podem ocupar a mesma sala/data/horário (exceto canceladas/recusadas)
            models.UniqueConstraint(
                fields=["sala", "data", "horario"],
                condition=models.Q(tipo="avulsa") & ~models.Q(status__in=("cancelada", "recusada")),
                name="unique_reserva_avulsa_ativa",
            ),
        ]

    def __str__(self):
        quando = self.get_dia_semana_display() if self.tipo == self.Tipo.FIXA else str(self.data)
        return f"{self.sala} - {quando} ({self.horario})"


class RegistroAuditoria(models.Model):
    """Trilha de auditoria das ações realizadas sobre reservas no sistema."""

    class Acao(models.TextChoices):
        CRIACAO = "criacao", "Criação"
        ATUALIZACAO = "atualizacao", "Atualização"
        APROVACAO = "aprovacao", "Aprovação"
        RECUSA = "recusa", "Recusa"
        CANCELAMENTO = "cancelamento", "Cancelamento"
        CRIACAO_USUARIO = "criacao_usuario", "Criação de usuário"
        ATUALIZACAO_USUARIO = "atualizacao_usuario", "Atualização de usuário"
        DESATIVACAO_USUARIO = "desativacao_usuario", "Desativação de usuário"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="registros_auditoria",
    )
    reserva = models.ForeignKey(
        Reserva,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_auditoria",
    )
    acao = models.CharField(max_length=20, choices=Acao.choices)
    detalhes = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Registro de auditoria"
        verbose_name_plural = "Registros de auditoria"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.criado_em:%d/%m/%Y %H:%M} - {self.get_acao_display()} - {self.usuario}"
