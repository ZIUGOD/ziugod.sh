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
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

from .forms import AdminSignInForm
from .views import LoginView

admin.site.login_form = AdminSignInForm

urlpatterns = [
    # Changing one's own password from the admin goes to the site page, which
    # also locks the private notes again with the new one.
    path(
        "admin/password_change/",
        RedirectView.as_view(pattern_name="password_change"),
    ),
    path("admin/", admin.site.urls),
    path("", include("features.notes.urls")),
    # Django's account pages, one by one: the rest of "django.contrib.auth.urls"
    # is the reset of a password by e-mail, which this site does not send. An
    # administrator sets a new password instead.
    path("accounts/login/", LoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "accounts/password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    # Vault pages and our password change.
    path("accounts/", include("features.vault.urls")),
]
