# Third Party Stuff
from django.urls import path, re_path
from django.conf.urls import patterns

urlpatterns = patterns('',  # noqa
    path('', 'youtube.views.home', name="home"),
    path('delete-videos/', 'youtube.views.delete_all_videos', name="delete_all_videos"),
    path('remove-youtube-video/', 'youtube.views.remove_youtube_video', name="remove_youtube_video"),
    re_path(r'^remove-video-entry/(\d+)/(\d+)/$', 'youtube.views.remove_video_entry', name="remove_video_entry"),
    path('ajax-foss-based-language-tutorial/', 'youtube.views.ajax_foss_based_language_tutorial',
        name="ajax_foss_based_language_tutorial"),
    re_path(r'^oauth2callback/(\w+)/$', 'youtube.views.auth_return', name="auth_return"),
)
