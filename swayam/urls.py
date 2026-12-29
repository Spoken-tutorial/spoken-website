from django.urls import path

from . import views


app_name = 'swayam'


urlpatterns = [

    path(
        'sso/start/',
        views.sso_start,
        name='sso-start',
    ),

    path(
        'sso/callback/',
        views.sso_callback,
        name='sso-callback',
    ),

    path(
        'save-progress/',
        views.save_progress,
        name='save-progress',
    ),
    path(
        'page-views/',
        views.swayam_page_views,
        name='swayam_page_views',
    ),
    path(
        'sso/login/',
        views.sso_login,
        name='sso-login',
    ),
]