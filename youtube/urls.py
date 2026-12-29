# Third Party Stuff
from django.urls import path
from youtube.views import *
from youtube.ajax import *
app_name = 'youtube'
urlpatterns = [ # noqa
    path('',  home, name="home"),
    path('add-video/',  add_youtube_video, name="add_youtube_video"),
    path('remove-youtube-video/',  remove_youtube_video, name="remove_youtube_video"),
    path('ajax-foss-based-language-tutorial/',  ajax_foss_based_language_tutorial,
        name="ajax_foss_based_language_tutorial"),
    path('ajax/get-uploadable-tutorials/',  get_uploadable_tutorials, name="get_uploadable_tutorials"),
    path('ajax/get-playlists/',  get_playlists, name="get_playlists"),
    path('oauth2callback/',  auth_return, name="auth_return"),
]
