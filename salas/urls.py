from rest_framework.routers import DefaultRouter

from .views import BlocoViewSet, SalaViewSet

router = DefaultRouter()
router.register("blocos", BlocoViewSet, basename="bloco")
router.register("salas", SalaViewSet, basename="sala")

urlpatterns = router.urls
