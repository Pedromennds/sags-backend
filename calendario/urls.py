from rest_framework.routers import DefaultRouter

from .views import ExcecaoCalendarioViewSet, HorarioViewSet

router = DefaultRouter()
router.register("horarios", HorarioViewSet, basename="horario")
router.register("excecoes-calendario", ExcecaoCalendarioViewSet, basename="excecao-calendario")

urlpatterns = router.urls
