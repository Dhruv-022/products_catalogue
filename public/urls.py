from django.urls import path
from . import views
from django.conf import settings
from django.conf.urls.static import static

app_name = "public"


urlpatterns = [
    path(
        "",
        views.home,
        name="home"
    ),
    path(
        "about/",
        views.about,
        name="about"
    ),
    path(
        "products/",
        views.products,
        name="products"
    ),
    path(
        "contact/",
        views.contact,
        name="contact"
    ),
    path(
        "supplier-einvoice/",
        views.supplier_einvoice_view,
        name="supplier_einvoice"
    ),
]


if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )