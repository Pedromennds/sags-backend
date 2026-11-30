"""
Carrega no banco real os mesmos dados de exemplo que hoje vivem em
sags-react/src/data/mockData.js — blocos, salas (gerados com a mesma lógica
de andar/número do front-end), horários da grade oficial, usuários de
exemplo com suas permissões, reservas (fixas e avulsas) e exceções de
calendário.

Uso:
    python manage.py seed_mock_data            # não apaga nada que já existe
    python manage.py seed_mock_data --limpar    # apaga os dados das 8 tabelas antes

Observações sobre o que foi adaptado em relação ao mockData.js:
- Duas reservas avulsas do mock citam solicitantes ("Secretaria de
  Matemática" e "PROGRAD — Pró-reitoria de Graduação") que não existem na
  lista `usuarios` do mock. Criei esses dois usuários aqui também, com
  e-mail institucional inventado, só para a reserva ter a quem apontar.
- `minhasReservas` do mock não é importado: é só a mesma tabela `reservas`
  filtrada pelo usuário logado, então no backend real isso vira uma
  consulta (usuario=request.user), não uma tabela própria.
- Todo usuário de exemplo é criado com a senha "sags2026" (deve_alterar_senha
  = False, porque são dados de teste, não um pré-cadastro real).
"""

import random
from datetime import date, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from calendario.models import ExcecaoCalendario, Horario
from reservas.models import Reserva
from salas.models import Bloco, Sala
from usuarios.models import Permissao, Usuario

SENHA_PADRAO_SEED = "sags2026"

PERMISSOES = [
    ("solicitar", "Solicitar reservas avulsas"),
    ("aprovar", "Aprovar ou recusar solicitações"),
    ("gerenciar_salas", "Gerenciar cadastro de salas"),
    ("gerenciar_calendario", "Gerenciar calendário e exceções"),
    ("gerenciar_usuarios", "Gerenciar usuários e papéis"),
    ("gerenciar_grade_fixa", "Cadastrar grade fixa do semestre"),
    ("ver_auditoria", "Ver histórico e auditoria"),
]

USUARIOS = [
    {
        "email": "responsavel.prograd@exemplo.edu.br",
        "nome": "Pedro Jorge",
        "papel": "Responsável PROGRAD",
        "permissoes": [
            "solicitar", "aprovar", "gerenciar_salas", "gerenciar_calendario",
            "gerenciar_usuarios", "gerenciar_grade_fixa", "ver_auditoria",
        ],
    },
    {
        "email": "docente1@exemplo.edu.br",
        "nome": "Luanna Lobato",
        "papel": "Docente",
        "permissoes": ["solicitar"],
    },
    {
        "email": "docente2@exemplo.edu.br",
        "nome": "Thiago Bittar",
        "papel": "Docente",
        "permissoes": ["solicitar"],
    },
    {
        "email": "secretaria.computacao@exemplo.edu.br",
        "nome": "Secretaria de Computação",
        "papel": "Secretaria de curso",
        "permissoes": ["solicitar"],
    },
    {
        "email": "aprovacoes.prograd@exemplo.edu.br",
        "nome": "Setor de Aprovações PROGRAD",
        "papel": "Setor PROGRAD",
        "permissoes": ["aprovar", "ver_auditoria"],
    },
    # Inferidos a partir de reservas avulsas que citam um solicitante sem
    # usuário correspondente no mock original — ver observações no topo do arquivo.
    {
        "email": "secretaria.matematica@exemplo.edu.br",
        "nome": "Secretaria de Matemática",
        "papel": "Secretaria de curso",
        "permissoes": ["solicitar"],
    },
    {
        "email": "prograd@exemplo.edu.br",
        "nome": "PROGRAD — Pró-reitoria de Graduação",
        "papel": "Setor PROGRAD",
        "permissoes": ["solicitar"],
    },
]

HORARIOS = [
    ("07:10", "08:00", Horario.Turno.MANHA),
    ("08:00", "08:50", Horario.Turno.MANHA),
    ("08:50", "09:40", Horario.Turno.MANHA),
    ("10:00", "10:50", Horario.Turno.MANHA),
    ("10:50", "11:40", Horario.Turno.MANHA),
    ("11:40", "12:30", Horario.Turno.MANHA),
    ("13:00", "13:50", Horario.Turno.TARDE),
    ("13:50", "14:40", Horario.Turno.TARDE),
    ("14:40", "15:30", Horario.Turno.TARDE),
    ("15:50", "16:40", Horario.Turno.TARDE),
    ("16:40", "17:30", Horario.Turno.TARDE),
    ("17:30", "18:20", Horario.Turno.TARDE),
    ("18:20", "19:05", Horario.Turno.NOITE),
    ("19:15", "20:00", Horario.Turno.NOITE),
    ("20:00", "20:45", Horario.Turno.NOITE),
    ("21:00", "21:45", Horario.Turno.NOITE),
    ("21:45", "22:30", Horario.Turno.NOITE),
]

EXCECOES = [
    ("Feriado de Tiradentes", ExcecaoCalendario.Tipo.FERIADO, "2026-04-21", "2026-04-21", None),
    ("Semana Nacional de Ciência e Tecnologia", ExcecaoCalendario.Tipo.EVENTO, "2026-10-19", "2026-10-23", "Bloco Didático I"),
    ("Dedetização programada", ExcecaoCalendario.Tipo.BLOQUEIO, "2026-09-20", "2026-09-21", "Bloco Didático II"),
]


def _hora(s):
    h, m = s.split(":")
    return time(int(h), int(m))


class Command(BaseCommand):
    help = "Popula o banco com os dados de exemplo do mockData.js do sags-react."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limpar",
            action="store_true",
            help="Apaga os dados existentes das 8 tabelas antes de popular.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["limpar"]:
            self.stdout.write("Limpando dados existentes...")
            Reserva.objects.all().delete()
            ExcecaoCalendario.objects.all().delete()
            Horario.objects.all().delete()
            Sala.objects.all().delete()
            Bloco.objects.all().delete()
            Usuario.objects.filter(is_superuser=False).delete()
            Permissao.objects.all().delete()

        random.seed(42)  # reprodutível entre execuções

        permissoes = self._criar_permissoes()
        usuarios = self._criar_usuarios(permissoes)
        blocos = self._criar_blocos()
        salas_por_bloco = {b.nome: self._gerar_salas(b) for b in blocos}
        horarios = self._criar_horarios()
        self._criar_reservas(salas_por_bloco, horarios, usuarios)
        self._criar_excecoes(blocos)

        self.stdout.write(self.style.SUCCESS("Dados de exemplo carregados com sucesso."))

    def _criar_permissoes(self):
        permissoes = {}
        for codigo, nome in PERMISSOES:
            obj, _ = Permissao.objects.get_or_create(codigo=codigo, defaults={"nome": nome})
            permissoes[codigo] = obj
        self.stdout.write(f"  {len(permissoes)} permissões ok")
        return permissoes

    def _criar_usuarios(self, permissoes):
        usuarios = {}
        for dados in USUARIOS:
            usuario, criado = Usuario.objects.get_or_create(
                email=dados["email"],
                defaults={"nome": dados["nome"], "papel": dados["papel"]},
            )
            if criado:
                usuario.set_password(SENHA_PADRAO_SEED)
                usuario.deve_alterar_senha = False
                usuario.save()
            usuario.permissoes.set([permissoes[codigo] for codigo in dados["permissoes"]])
            usuarios[dados["nome"]] = usuario
        self.stdout.write(f"  {len(usuarios)} usuários ok (senha: {SENHA_PADRAO_SEED})")
        return usuarios

    def _criar_blocos(self):
        blocos = [
            Bloco.objects.get_or_create(nome="Bloco Didático I", defaults={"andares": 3})[0],
            Bloco.objects.get_or_create(nome="Bloco Didático II", defaults={"andares": 3})[0],
        ]
        self.stdout.write(f"  {len(blocos)} blocos ok")
        return blocos

    def _gerar_salas(self, bloco):
        """Replica gerarSalas() do mockData.js: mesma ordem (andar, depois número)."""
        salas = []
        contador_manutencao = 0
        for andar in range(1, 4):
            for n in range(1, 11):
                numero = f"{andar}{n:02d}"
                if int(numero) > 310:
                    continue
                contador_manutencao += 1
                status = (
                    Sala.Status.MANUTENCAO
                    if contador_manutencao % 11 == 0
                    else Sala.Status.DISPONIVEL
                )
                sala, _ = Sala.objects.get_or_create(
                    bloco=bloco,
                    numero=numero,
                    defaults={
                        "andar": andar,
                        "capacidade": random.choice([30, 40, 50, 60]),
                        "projetor": random.random() > 0.35,
                        "ar_condicionado": random.random() > 0.5,
                        "status": status,
                    },
                )
                salas.append(sala)
        self.stdout.write(f"  {len(salas)} salas ok em {bloco.nome}")
        return salas

    def _criar_horarios(self):
        horarios = []
        for inicio, fim, turno in HORARIOS:
            horario, _ = Horario.objects.get_or_create(
                inicio=_hora(inicio), fim=_hora(fim), defaults={"turno": turno}
            )
            horarios.append(horario)
        self.stdout.write(f"  {len(horarios)} horários ok")
        return horarios

    def _criar_reservas(self, salas_por_bloco, horarios, usuarios):
        salas_b1 = salas_por_bloco["Bloco Didático I"]
        h = horarios  # h[1] = 2º horário (índice 0-based) etc.

        # (índice da sala no Bloco I, dia da semana, índice do horário, usuário,
        #  codigo_materia, nome_materia, professor, status)
        fixas = [
            (2, "seg", 1, "Luanna Lobato", "ESW202", "Engenharia de Software II", "Luanna Lobato", "confirmada"),
            (2, "qua", 1, "Luanna Lobato", "ESW202", "Engenharia de Software II", "Luanna Lobato", "confirmada"),
            (5, "ter", 7, "Thiago Bittar", "EDA101", "Estrutura de Dados", "Thiago Bittar", "confirmada"),
        ]
        for idx_sala, dia, idx_horario, nome_usuario, cod, nome_mat, prof, status in fixas:
            Reserva.objects.get_or_create(
                tipo=Reserva.Tipo.FIXA,
                sala=salas_b1[idx_sala],
                dia_semana=dia,
                horario=h[idx_horario],
                defaults={
                    "usuario": usuarios[nome_usuario],
                    "status": status,
                    "codigo_materia": cod,
                    "nome_materia": nome_mat,
                    "professor_responsavel": prof,
                },
            )

        # (índice da sala, índice do horário, usuário, motivo, data, status, horas_atras)
        avulsas = [
            (0, 0, "Secretaria de Computação", "Reunião de colegiado do curso", "2026-09-19", "pendente", 58),
            (8, 8, "Thiago Bittar", "Aula de reposição de Estrutura de Dados", "2026-09-18", "pendente", 34),
            (12, 13, "Secretaria de Matemática", "Monitoria de Cálculo I", "2026-09-23", "pendente", 29),
            (3, 6, "PROGRAD — Pró-reitoria de Graduação", "Reunião de planejamento do próximo semestre", "2026-09-16", "pendente", 9),
            (15, 2, "Luanna Lobato", "Apresentação de projeto final de TCC", "2026-09-25", "pendente", 3),
        ]
        for idx_sala, idx_horario, nome_usuario, motivo, data_str, status, horas in avulsas:
            ano, mes, dia = (int(x) for x in data_str.split("-"))
            reserva, _ = Reserva.objects.get_or_create(
                tipo=Reserva.Tipo.AVULSA,
                sala=salas_b1[idx_sala],
                data=date(ano, mes, dia),
                horario=h[idx_horario],
                defaults={
                    "usuario": usuarios[nome_usuario],
                    "status": status,
                    "motivo": motivo,
                },
            )
            # auto_now_add força o valor no save(); sobrescrevemos via update()
            # só pra manter o "solicitado há X horas" do mock nos dados de teste.
            Reserva.objects.filter(pk=reserva.pk).update(
                solicitado_em=timezone.now() - timedelta(hours=horas)
            )

        self.stdout.write(f"  {len(fixas)} reservas fixas + {len(avulsas)} avulsas ok")

    def _criar_excecoes(self, blocos):
        blocos_por_nome = {b.nome: b for b in blocos}
        for titulo, tipo, inicio, fim, escopo in EXCECOES:
            ai = date(*(int(x) for x in inicio.split("-")))
            af = date(*(int(x) for x in fim.split("-")))
            ExcecaoCalendario.objects.get_or_create(
                titulo=titulo,
                data_inicio=ai,
                defaults={
                    "tipo": tipo,
                    "data_fim": af,
                    "bloco": blocos_por_nome.get(escopo),
                },
            )
        self.stdout.write(f"  {len(EXCECOES)} exceções de calendário ok")
