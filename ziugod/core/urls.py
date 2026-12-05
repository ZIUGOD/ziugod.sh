"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from .views import LoginView

urlpatterns = [
    # Changing one's own password from the admin goes to the site page, which
    # also locks the private notes again with the new one.
    path(
        "admin/password_change/",
        RedirectView.as_view(pattern_name="password_change"),
    ),
    path("admin/", admin.site.urls),
    path("", include("features.notes.urls")),
    # Our login view wins over the one in the include below (first match).
    path("accounts/login/", LoginView.as_view(), name="login"),
    # Vault pages and our password change, for the same reason.
    path("accounts/", include("features.vault.urls")),
    # default django auth system. Includes login, logout, password_change and password_reset,
    path("accounts/", include("django.contrib.auth.urls")),
]
