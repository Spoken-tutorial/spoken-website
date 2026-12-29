# Third Party Stuff
from django.urls import path
app_name = 'cdcontent'
urlpatterns = [
    # Main pages dispatcher
    path('', 'cdcontent.views.home', name="cdcontenthome"),
    path('ajax-fill-languages/', 'cdcontent.views.ajax_fill_languages', name="ajax_fill_languages"),
    path('ajax-add-foss/', 'cdcontent.views.ajax_add_foss', name="ajax_add_foss"),
    path('ajax-show-added-foss/', 'cdcontent.views.ajax_show_added_foss', name="ajax_show_added_foss"),
]
