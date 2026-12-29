# Third Party Stuff
from django.urls import path, re_path
from masquerade.views import *
app_name = 'masquerade'
urlpatterns = [
    path('',  masquerade_home, name="masquerade_home"),
    re_path(r'^mask/(\d+)/$',  mask, name="mask"),
    path('unmask/',  unmask),
]
