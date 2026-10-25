from django.db import models


class Horario(models.Model):
    """Faixa de horário fixa da grade oficial de aulas (ex.: 07:10–08:00)."""

    class Turno(models.TextChoices):
        MANHA = "manha", "Manhã"
        TARDE = "tarde", "Tarde"
        NOITE = "noite", "Noite"

    inicio = models.TimeField()
    fim = models.TimeField()
    turno = models.CharField(max_length=10, choices=Turno.choices)

    class Meta:
        verbose_name = "Horário"
        verbose_name_plural = "Horários"
        ordering = ["inicio"]
        unique_together = ("inicio", "fim")

    def __str__(self):
        return f"{self.inicio.strftime('%H:%M')}–{self.fim.strftime('%H:%M')}"


class ExcecaoCalendario(models.Model):
    """
    Feriados, eventos e bloqueios que alteram o funcionamento normal do
    calendário. `bloco` nulo significa que a exceção vale para todos os blocos.
    """

    class Tipo(models.TextChoices):
        FERIADO = "feriado", "Feriado"
        EVENTO = "evento", "Evento"
        BLOQUEIO = "bloqueio", "Bloqueio"

    titulo = models.CharField(max_length=150)
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    data_inicio = models.DateField()
    data_fim = models.DateField()
    bloco = models.ForeignKey(
        "salas.Bloco",
        on_delete=models.CASCADE,
        related_name="excecoes_calendario",
        null=True,
        blank=True,
        help_text="Deixe em branco para aplicar a todos os blocos",
    )

    class Meta:
        verbose_name = "Exceção de calendário"
        verbose_name_plural = "Exceções de calendário"
        ordering = ["-data_inicio"]

    def __str__(self):
        return f"{self.titulo} ({self.data_inicio} a {self.data_fim})"

    @property
    def escopo(self):
        return self.bloco.nome if self.bloco else "Todos os blocos"
