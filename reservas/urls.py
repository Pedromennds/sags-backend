from rest_framework.routers import DefaultRouter

from .views import RegistroAuditoriaViewSet, ReservaViewSet

router = DefaultRouter()
router.register("reservas", ReservaViewSet, basename="reserva")
router.register("auditoria", RegistroAuditoriaViewSet, basename="auditoria")

urlpatterns = router.urls
