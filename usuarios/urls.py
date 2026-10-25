from django.urls import path

from .views import LoginView, LogoutView, MeView, TrocarSenhaView

urlpatterns = [
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("trocar-senha/", TrocarSenhaView.as_view(), name="auth-trocar-senha"),
    path("me/", MeView.as_view(), name="auth-me"),
]
