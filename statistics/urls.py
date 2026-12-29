# Third Party Stuff
from django.urls import path, re_path
from statistics.views import *
app_name = 'statistics'
urlpatterns =  [ # noqa
    path('',  maphome, name="maphome"),
    path('india-map/',  maphome, name="maphome"),
    path('motion-chart/',  motion_chart, name="motion_chart"),
    re_path(r'^get-state-info/(\w+)/$',  get_state_info, name="get_state_info"),
    path('training-onlinetest/',  training, name="statistics_training"),
    path('training/',  training, name="statistic_training"),
    path('tutorial-content/',  tutorial_content, name="statistics_content"),
    re_path(r'^training/(?P<rid>\d+)/participants/$',  training_participant,
        name="statistics_training_participants"),
    re_path(r'^training/(?P<rid>\d+)/participant/students/$',  studentmaster_ongoing,
        name="statistics_studentmaster_ongoing"),
    
    path('online-test/',  online_test, name="statistics_online_test"),
    re_path(r'^onlinetest/(?P<rid>\d+)/participants/$',  test_participant,
        name="statistics_test_participants"),
    path('academic-center/',  academic_center, name="acdemic_center"),
    re_path(r'^academic-center/(?P<academic_id>\d+)/$',  academic_center_view,
        name="academic_center_view"),
    re_path(r'^academic-center/(?P<academic_id>\d+)/(?P<slug>[\w-]+)/$',  academic_center_view,
        name="academic_center_view"),
    path('learners/',  learners, name="learners"),
    path('pmmmnmtt/fdp/',  fdp_training, name="fdp_training"),
    path('ilw/',  ilw_stats, name="ilw_stats"),

]