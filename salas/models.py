from django.db import models


class Bloco(models.Model):
    """Bloco/prédio do campus onde as salas estão localizadas."""

    nome = models.CharField(max_length=100, unique=True)
    andares = models.PositiveSmallIntegerField()

    class Meta:
        verbose_name = "Bloco"
        verbose_name_plural = "Blocos"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Sala(models.Model):
    class Status(models.TextChoices):
        DISPONIVEL = "disponivel", "Disponível"
        MANUTENCAO = "manutencao", "Manutenção"

    numero = models.CharField(
        max_length=10, help_text="Ex.: 205 (andar + número de 2 dígitos)"
    )
    bloco = models.ForeignKey(Bloco, on_delete=models.PROTECT, related_name="salas")
    andar = models.PositiveSmallIntegerField()
    capacidade = models.PositiveIntegerField()
    projetor = models.BooleanField(default=False)
    ar_condicionado = models.BooleanField(default=False)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DISPONIVEL
    )

    class Meta:
        verbose_name = "Sala"
        verbose_name_plural = "Salas"
        ordering = ["bloco", "numero"]
        unique_together = ("bloco", "numero")

    def __str__(self):
        return f"{self.numero} · {self.bloco.nome}"
