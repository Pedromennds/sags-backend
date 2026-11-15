from django.conf import settings
from django.db import migrations, models


def separar_recusadas(apps, schema_editor):
    """Recusas antigas ficaram como "cancelada"; a auditoria diz quais foram recusas de fato."""
    Reserva = apps.get_model("reservas", "Reserva")
    RegistroAuditoria = apps.get_model("reservas", "RegistroAuditoria")
    ids = RegistroAuditoria.objects.filter(acao="recusa", reserva__isnull=False).values_list("reserva_id", flat=True)
    Reserva.objects.filter(id__in=list(ids), status="cancelada").update(status="recusada")


def voltar_para_cancelada(apps, schema_editor):
    Reserva = apps.get_model("reservas", "Reserva")
    Reserva.objects.filter(status="recusada").update(status="cancelada")


class Migration(migrations.Migration):

    dependencies = [
        ('calendario', '0001_initial'),
        ('reservas', '0003_alter_registroauditoria_acao'),
        ('salas', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='reserva',
            name='unique_reserva_fixa_ativa',
        ),
        migrations.RemoveConstraint(
            model_name='reserva',
            name='unique_reserva_avulsa_ativa',
        ),
        migrations.AlterField(
            model_name='reserva',
            name='status',
            field=models.CharField(choices=[('pendente', 'Pendente'), ('confirmada', 'Confirmada'), ('cancelada', 'Cancelada'), ('recusada', 'Recusada'), ('concluida', 'Concluída')], default='pendente', max_length=20),
        ),
        migrations.RunPython(separar_recusadas, voltar_para_cancelada),
        migrations.AddConstraint(
            model_name='reserva',
            constraint=models.UniqueConstraint(condition=models.Q(('tipo', 'fixa'), models.Q(('status__in', ('cancelada', 'recusada')), _negated=True)), fields=('sala', 'dia_semana', 'horario'), name='unique_reserva_fixa_ativa'),
        ),
        migrations.AddConstraint(
            model_name='reserva',
            constraint=models.UniqueConstraint(condition=models.Q(('tipo', 'avulsa'), models.Q(('status__in', ('cancelada', 'recusada')), _negated=True)), fields=('sala', 'data', 'horario'), name='unique_reserva_avulsa_ativa'),
        ),
    ]
