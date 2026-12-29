from django.urls import path, re_path
from api.views import *

app_name = 'api'

urlpatterns = [
    path('videos/', video_list, name='api_video'),
    re_path(r'^get_tutorials/(?P<fossid>\d+)/(?P<langid>\d+)/$', get_tutorial_list, name='get_tutorial_list'),
    path('show_categories/', show_categories, name='show_categories'),
    path('get_fosslist/', get_fosslist, name='get_fosslist'),
    path('get_schoolfosslist/', get_schoolfosslist, name='get_schoolfosslist'),
    re_path(r'^get_fosslanguage/(?P<fossid>\d+)/$', get_fosslanguage, name='get_fosslanguage'),
    re_path(r'^get_tutorialdetails/(?P<tutid>\d+)/$', get_tutorialdetails, name='get_tutorialdetails'),
    path('spoken_tutorial_videos/', RelianceJioAPI.as_view(), name ='reliancejioapi'),
    path('st_video_resource/', TutorialResourceAPI.as_view(), name ='st_video_resource'),
    path('script/foss_lang/', get_all_foss_langauges, name='script_foss_lang'),
    re_path(r'^script/tutorials/(?P<fid>\d+)/(?P<lid>\d+)/$', get_all_tutorials, name='script_foss_lang'),
    re_path(r'^script/roles/(?P<fid>[0-9]+)/(?P<lid>[0-9]+)/(?P<username>[\w\-]+)/$', get_foss_roles, name='script_foss_roles'),
    re_path(r'^script/tutorial_detail/(?P<fid>\d+)/(?P<lid>\d+)/(?P<tid>\d+)/$', get_tutorial_detail, name='script_tutorial_detail'),
    path('get_users_progress/', get_users_progress, name='get_users_progress'),
    path('get_top_tuts_foss/', get_top_tuts_foss, name='get_top_tuts_foss'),
    path('spoken-social/verify-user/', verify_spoken_social_user, name='verify_spoken_social_user'),
]
