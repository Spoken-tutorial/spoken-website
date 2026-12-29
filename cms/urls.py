# Third Party Stuff
from django.urls import path, re_path
from cms.views import *
# Spoken Tutorial Stuff
from mdldjango.urls import *
from django.contrib.sitemaps.views import sitemap
from spoken.sitemaps import SpokenStaticViewSitemap
from donate.views import *
from django.http import HttpResponseRedirect
from spoken.config import EDUPYRAMIDS_URL

app_name = 'cms'

spoken_sitemaps = {
    'static': SpokenStaticViewSitemap,
}

urlpatterns = [
	# url(r'^accounts/login/$',lambda request: HttpResponseRedirect(EDUPYRAMIDS_URL + '/accounts/login/'),name='login'),
    # url(r'^accounts/register/$',lambda request: HttpResponseRedirect(EDUPYRAMIDS_URL + '/accounts/register/'),name='register'),
	path('accounts/login/', account_login, name='login'),
	path('accounts/register/', account_register, name='register'),
	path('accounts/logout/',  account_logout, name='logout'),
	re_path(r"^accounts/confirm/(?P<confirmation_code>\w+)/(?P<username>[\w. @-]+)/$",  confirm, name='confirm'),
	path("accounts/forgot-password/",  password_reset, name='password_reset'),
	path("accounts/change-password/",  change_password, name='change_password'),
	re_path(r"^accounts/profile/(?P<username>[\w. @-]+)/$",  account_profile, name='profile'),
	re_path(r"^accounts/view-profile/(?P<username>[\w. @-]+)/$",  account_view_profile, name='view_profile'),
	path('accounts/verify/',  verify_email, name='verify_email'),
	re_path(r'^accounts/confirm_student/(?P<token>\w+)/$',  confirm_student, name='confirm_student'),
	re_path(r'^purchase',  purchase, name='purchase'),
	path('manage-cache/',  manage_cache, name='manage_cache'),
	

	#sitemaps
    path('sitemap.xml/', sitemap, {'sitemaps' : spoken_sitemaps } , name='spoken_sitemap'),
	
	path('<path:permalink>/',  dispatcher, name="dispatcher"),


]