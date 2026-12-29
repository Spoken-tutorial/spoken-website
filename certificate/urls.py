# Third Party Stuff
from django.urls import path, re_path
from django.contrib import admin
from certificate.views import * 

admin.autodiscover()
app_name = 'certificate'
urlpatterns = [
    path('', index, name='index'),
    path('verify/', verify, name='verify'),
    re_path(r'^verify/(?P<serial_key>.*)/$', verify, name='verify-directly'),
    path('drupal_feedback/', drupal_feedback, name='drupal_feedback'),
    path('drupal_download/', drupal_download, name='drupal_download'),
    path('drupal_workshop_download/', drupal_workshop_download,
        name='drupal_workshop_download'),

    path('koha_massive_workshop/', koha_massive_workshop_download,
        name='koha_massive_workshop_download'),

     path('koha_coordinators_workshop/', koha_coordinators_workshop_download, 
                name='koha_coordinators_workshop_download'),
    path('koha_rc_certificate/', koha_12octrc_certificate_download,
        name='koha_12octrc_certificate_download'),
    path('koha_coordinators_workshop/', koha_coordinators_workshop_download, 
        name='koha_coordinators_workshop_download'),
    path('moodle_coordinators_workshop/', moodle_coordinators_workshop_download, 
        name='moodle_coordinators_workshop_download'),
    path('moodle_massive_workshop/', moodle_massive_workshop_download,
        name='moodle_massive_workshop_download'),
    path('koha_main_workshop/', koha_main_workshop9march_download,
        name='koha_main_workshop9march_download'),
    path('fa_workshop_download/', fa_workshop_download, name='fa_workshop_download'),
    path('itp_workshop_certificate/', itp_workshop_download, name='itp_workshop_download'),
    path('koha_workshop_download/', koha_workshop_download, name='koha_workshop_download'),
    path('koha_9march_rc_certificate/', koha_9marchrc_certificate_download, name='koha_9marchrc_certificate_download'),
    path('moodle_15march_rc_certificate/', moodle_15marchrc_certificate_download, name='moodle_15marchrc_certificate_download'),
]

