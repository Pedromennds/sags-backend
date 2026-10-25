from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models


class Permissao(models.Model):
    """
    Permissão granular que pode ser atribuída a um ou mais usuários
    (ex.: aprovar solicitações, gerenciar salas). Um usuário pode ter
    várias — por isso é M2M em Usuario, não uma FK única.
    """

    codigo = models.SlugField(max_length=50, unique=True)
    nome = models.CharField(max_length=100)

    class Meta:
        verbose_name = "Permissão"
        verbose_name_plural = "Permissões"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class UsuarioManager(BaseUserManager):
    """
    Usuário é criado por um administrador (pré-cadastro), não por
    autosserviço: sempre recebe nome, e-mail e uma senha inicial que
    ele deve trocar no primeiro acesso.
    """

    use_in_migrations = True

    def _criar_usuario(self, email, nome, password, **extra_fields):
        if not email:
            raise ValueError("O usuário precisa de um e-mail.")
        if not nome:
            raise ValueError("O usuário precisa de um nome.")
        email = self.normalize_email(email)
        usuario = self.model(email=email, nome=nome, **extra_fields)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, nome, password, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        # Quem faz o pré-cadastro define a senha inicial; o usuário troca no
        # primeiro login.
        extra_fields.setdefault("deve_alterar_senha", True)
        return self._criar_usuario(email, nome, password, **extra_fields)

    def create_superuser(self, email, nome, password, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        # O usuário master escolhe a própria senha na criação, não precisa
        # trocar no primeiro acesso.
        extra_fields.setdefault("deve_alterar_senha", False)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser precisa ter is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser precisa ter is_superuser=True.")

        return self._criar_usuario(email, nome, password, **extra_fields)


class Usuario(AbstractBaseUser, PermissionsMixin):
    """Usuário do SAGS. Login por e-mail; sem autocadastro (ver UsuarioManager)."""

    email = models.EmailField("e-mail", unique=True)
    nome = models.CharField(max_length=150)
    papel = models.CharField(
        max_length=100,
        blank=True,
        help_text="Rótulo livre exibido na tela (ex.: Docente, Secretaria de curso)",
    )
    permissoes = models.ManyToManyField(
        Permissao, related_name="usuarios", blank=True
    )

    # Força a troca de senha no primeiro login quando o usuário foi criado
    # por um administrador com senha inicial.
    deve_alterar_senha = models.BooleanField(default=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = UsuarioManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["nome"]

    class Meta:
        verbose_name = "Usuário"
        verbose_name_plural = "Usuários"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    def get_full_name(self):
        return self.nome

    def get_short_name(self):
        return self.nome.split(" ")[0]
