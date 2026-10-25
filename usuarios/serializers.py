from django.contrib.auth import authenticate
from rest_framework import serializers

from .models import Permissao, Usuario


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, dados):
        usuario = authenticate(
            request=self.context.get("request"),
            username=dados["email"],
            password=dados["password"],
        )
        if usuario is None:
            raise serializers.ValidationError("E-mail ou senha inválidos.")
        if not usuario.is_active:
            raise serializers.ValidationError("Este usuário está inativo.")
        dados["usuario"] = usuario
        return dados


class UsuarioSerializer(serializers.ModelSerializer):
    permissoes = serializers.SlugRelatedField(
        slug_field="codigo", many=True, read_only=True
    )

    class Meta:
        model = Usuario
        fields = [
            "id", "email", "nome", "papel", "permissoes",
            "deve_alterar_senha", "is_staff", "is_superuser",
        ]
        read_only_fields = fields


class PermissaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permissao
        fields = ["id", "codigo", "nome"]
        read_only_fields = fields


class UsuarioAdminSerializer(serializers.ModelSerializer):
    """
    Listagem/edição de usuários pelo painel da PROGRAD. Sem senha aqui —
    quem já existe troca a própria senha pelo fluxo de login, não por este
    endpoint.
    """

    permissoes = serializers.SlugRelatedField(
        slug_field="codigo", many=True, queryset=Permissao.objects.all()
    )

    class Meta:
        model = Usuario
        fields = ["id", "email", "nome", "papel", "permissoes", "is_active", "criado_em"]
        read_only_fields = ["id", "email", "criado_em"]


class UsuarioCriarSerializer(serializers.ModelSerializer):
    """
    Pré-cadastro feito pela PROGRAD: nome, e-mail, papel, permissões e uma
    senha inicial — o próprio usuário troca essa senha no primeiro acesso
    (deve_alterar_senha é setado por Usuario.objects.create_user).
    """

    senha_inicial = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)
    permissoes = serializers.SlugRelatedField(
        slug_field="codigo", many=True, required=False, queryset=Permissao.objects.all()
    )

    class Meta:
        model = Usuario
        fields = ["id", "email", "nome", "papel", "permissoes", "senha_inicial"]

    def validate_email(self, valor):
        valor = valor.strip().lower()
        if Usuario.objects.filter(email__iexact=valor).exists():
            raise serializers.ValidationError("Já existe um usuário com este e-mail.")
        return valor

    def create(self, validated_data):
        senha_inicial = validated_data.pop("senha_inicial")
        permissoes = validated_data.pop("permissoes", [])
        usuario = Usuario.objects.create_user(password=senha_inicial, **validated_data)
        usuario.permissoes.set(permissoes)
        return usuario


class TrocarSenhaSerializer(serializers.Serializer):
    senha_atual = serializers.CharField(write_only=True, trim_whitespace=False)
    senha_nova = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8)

    def validate_senha_atual(self, valor):
        usuario = self.context["request"].user
        if not usuario.check_password(valor):
            raise serializers.ValidationError("Senha atual incorreta.")
        return valor

    def save(self, **kwargs):
        usuario = self.context["request"].user
        usuario.set_password(self.validated_data["senha_nova"])
        usuario.deve_alterar_senha = False
        usuario.save(update_fields=["password", "deve_alterar_senha"])
        return usuario
