from rest_framework.routers import DefaultRouter

from .views import PermissaoViewSet, UsuarioAdminViewSet

router = DefaultRouter()
router.register("usuarios", UsuarioAdminViewSet, basename="usuario")
router.register("permissoes", PermissaoViewSet, basename="permissao")

urlpatterns = router.urls
