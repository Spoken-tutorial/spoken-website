# Third Party Stuff
from django.urls import path, re_path
from cdcontent.views import *
app_name = 'cdcontent'
urlpatterns = [
    # Main pages dispatcher
    path('',  home, name="cdcontenthome"),
    path('ajax-fill-languages/',  ajax_fill_languages, name="ajax_fill_languages"),
    path('ajax-add-foss/',  ajax_add_foss, name="ajax_add_foss"),
    path('ajax-show-added-foss/',  ajax_show_added_foss, name="ajax_show_added_foss"),
    re_path(r'^create_cd_download/(\w+)/', internal_computation, name="create_cd_download"),
    re_path(r'^download_ilw_course/(\d+)/', download_ilw_course, name="download_ilw_course"),
]
