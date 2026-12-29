# Third Party Stuff
from django.urls import path, re_path
from django.contrib import admin
from mdldjango.views import *
from django.shortcuts import redirect
from spoken.config import EDUPYRAMIDS_URL

app_name = 'mdldjango'
admin.autodiscover()

urlpatterns = [
    # url(r'^login/$', mdl_login, name='mdl_login'),
    # url( r'^login/$',lambda request: redirect(EDUPYRAMIDS_URL + '/participant/login/'),name='mdl_login'),
    path( 'login/', mdl_login ,name='mdl_login'),
    path('forgot-password/', forget_password, name='forgot_password'),
    re_path(r'^feedback/(\d+)/$', feedback, name='feedback'),
    # url(r'^register/$', mdl_register, name='mdl_register'),
    # url(r'^register/$',lambda request: redirect(EDUPYRAMIDS_URL + '/Participant/register/'),name='mdl_register'),   
    path('register/', mdl_register, name='mdl_register'),   

    path('logout/', mdl_logout, name='mdl_logout'),
    path('index/', index, name='mdl_index'),
    re_path(r'^offline-data/(\d+)/(\d+)/$', offline_details, name='mdl_offline_workshop_details'),
]
