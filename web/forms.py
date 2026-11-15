from django import forms

from calendario.models import ExcecaoCalendario
from salas.models import Bloco, Sala
from usuarios.models import Permissao, Usuario


class LoginForm(forms.Form):
    email = forms.EmailField(label="E-mail institucional")
    password = forms.CharField(label="Senha", widget=forms.PasswordInput)


class UsuarioCriarForm(forms.ModelForm):
    senha_inicial = forms.CharField(
        label="Senha inicial", widget=forms.PasswordInput, min_length=8
    )
    permissoes = forms.ModelMultipleChoiceField(
        queryset=Permissao.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Usuario
        fields = ["email", "nome", "papel", "permissoes"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Usuario.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Já existe um usuário com este e-mail.")
        return email

    def save(self, commit=True):
        senha_inicial = self.cleaned_data["senha_inicial"]
        permissoes = self.cleaned_data["permissoes"]
        usuario = Usuario.objects.create_user(
            email=self.cleaned_data["email"],
            nome=self.cleaned_data["nome"],
            papel=self.cleaned_data.get("papel", ""),
            password=senha_inicial,
        )
        usuario.permissoes.set(permissoes)
        return usuario


class UsuarioEditarForm(forms.ModelForm):
    permissoes = forms.ModelMultipleChoiceField(
        queryset=Permissao.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Usuario
        fields = ["nome", "papel", "permissoes"]


class BlocoForm(forms.ModelForm):
    class Meta:
        model = Bloco
        fields = ["nome", "andares"]


class SalaForm(forms.ModelForm):
    class Meta:
        model = Sala
        fields = ["numero", "bloco", "andar", "capacidade", "projetor", "ar_condicionado", "status"]


class ExcecaoCalendarioForm(forms.ModelForm):
    class Meta:
        model = ExcecaoCalendario
        fields = ["titulo", "tipo", "data_inicio", "data_fim", "bloco"]
        widgets = {
            "data_inicio": forms.DateInput(attrs={"type": "date"}),
            "data_fim": forms.DateInput(attrs={"type": "date"}),
        }
