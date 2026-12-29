
# Third Party Stuff
from . import settings

from django.urls import include, path, re_path
from django.contrib import admin
from django.views.generic import TemplateView
from spoken.views import *
from workshop.views import *
from cdeep.views import *
from django.conf import settings
from django.conf.urls.static import static
from donate.views import ilw_payment_callback
from donate.payment import check_ilw_payment_status

app_name = 'spoken'
admin.autodiscover()

urlpatterns = [
    re_path(r'^robots\.txt', robots_txt, name='robots-txt'),
    #url(r'^sitemap\.xml$', TemplateView.as_view(template_name='sitemap.xml', content_type='text/xml')),
    path('sitemap.html', sitemap, name='sitemap'),
    # Examples:
    path('addu/', add_user, name='addu'),
    re_path(r'^logs/(?P<name>[\w-]+)/download/$', download_log, name='download_log'),
    # url(r'^NMEICT-Intro/$', nmeict_intro, name="nmeict_intro"),
    path('tutorial-search/', tutorial_search, name="tutorial-search"),
    path('tutorial-search/<str:foss>/', tutorial_search, name="tutorial-search-foss"),
    path('tutorial-search/<str:foss>/<str:language>/', tutorial_search, name="tutorial-search-foss-language"),
    path('series/', series_foss, name="series"),
    path('series_tutorial-search/',  series_tutorial_search, name="series-tutorial-search"),
    path('archived/', archived_foss, name="archived"),
    path('archived_tutorial-search/',  archived_tutorial_search, name="archived-tutorial-search"),
    re_path(r'^news/(?P<cslug>[\w-]+)/$',  news, name="news"),
    re_path(r'^news/(?P<cslug>[\w-]+)/(?P<slug>[\w-]+)/$',  news_view, name="news_view"),
    path('keyword-search/',  keyword_search, name="keyword-search"),
    re_path(r'^watch/([0-9a-zA-Z-+%\(\).,\' ]+)/([0-9a-zA-Z-+%\(\).,\' ]+)/([a-zA-Z-]+)/$',  watch_tutorial, name="watch_tutorial"),
    path('What_is_a_Spoken_Tutorial/',  what_is_spoken_tutorial, name="what_is_spoken_tutorial"),
    re_path(r'^swayam/?$', swayam, name="swayam"),
    re_path(r'^swayam-course/?$', swayam_course, name="swayam_course"),
    re_path(r'^get-language/(?P<tutorial_type>[\w-]+)/$',  get_language, name="get_language"),
    path('testimonials/new/',  testimonials_new, name="testimonials_new"),
    path('testimonials/',  testimonials, name="testimonials"),
    re_path(r'^testimonials/(?P<testimonial_type>[\w]+)/$',  testimonials, name="testimonials"),
    re_path(r'^testimonials/media/(?P<foss>[\w ]+)/$',  foss_testimonials, name="foss_testimonials"),

    path('admin/testimonials/',  admin_testimonials, name="admin_testimonials"),
    re_path(r'^admin/testimonials/(?P<rid>\d+)/edit/$',  admin_testimonials_edit, name="admin_testimonials_edit"),
    re_path(r'^testimonials/new/media/(?P<testimonial_type>[\w]+)/$',  testimonials_new_media, name="testimonials_new_media"),
    re_path(r'^admin/testimonials/(?P<rid>\d+)/delete/$',  admin_testimonials_delete, name="admin_testimonials_delete"),
    re_path(r'^admin/testimonials/media/(?P<rid>\d+)/delete/$',  admin_testimonials_media_delete,name="admin_testimonials_media_delete"),
    path('brochures/',  ViewBrochures, name="view_brochures"),
    path('',  home, name='home'),
    path('home/',  home, name='home'),
    path('site-feedback/',  site_feedback, name='site_feedback'),
    path('learn-Drupal/',  learndrupal, name='learndrupal'),
    # url(r'^learn-Drupal./$',  learndrupal', name='learndrupal'),
    # url(r'^induction_old/$',  induction_2017', name='induction_2017'),
    path('induction/',  induction_2017_new, name='induction_2017_new'),
    # url(r'^induction/expression_of_intrest/$',  expression_of_intrest', name='expression_of_intrest'),
    path('induction/expression_of_intrest/',  expression_of_intrest, name='expression_of_intrest'),
    path('induction/eoi/',  expression_of_intrest_new, name='expression_of_intrest_new'),
    re_path(r'^admin/testimonials/media/(?P<rid>\d+)/edit/$', admin_testimonials_media_edit, name="admin_testimonials_media_edit"),

        # url(r'^spoken/', include('spoken.foo.urls')),
    # Uncomment the admin/doc line below to enable admin documentation:
    # url(r'^admin/doc/', include('django.contrib.admindocs.urls')),

    # Uncomment the next line to enable the admin:
    path('admin/', admin.site.urls),

    #subscription urls
    path('payment/callback/',  payment_callback, name="payment_callback"),
    re_path(r'^payment/status/(?P<order_id>[\w-]+)/$', check_payment_status, name="check_payment_status"),
    path('payment/subscription/',  subscription, name="initiate_payment"),

    #ilw payment urls
    path('payment/ilw/callback/',  ilw_payment_callback, name="ilw_payment_callback"),
    re_path(r'^payment/status/ilw/(?P<order_id>[\w-]+)/$', check_ilw_payment_status, name="check_ilw_payment_status"),
    
    # evens old url
    re_path(r'^workshops/college/view_college/(\d+)/$',  view_college, name='view_college'),
    re_path(r'^workshops/resource_center_view_college/(\d+)/$',  view_college, name='view_college'),
    re_path(r'^resource_center_view_college_map_details/(\d+)/$',  view_college, name='view_college'),
    # url(r'^software-training/academic-center/(\d+)/([a-zA-Z-]+)/$',  view_college', name='view_college'),
    re_path(r'^completed_workshops_list/(?P<state_code>[\w-]+)/$',  training_list, name='training_list'),
    re_path(r'^view_completed_workshop/(\d+)/$',  view_training, name='view_training'),
    path('feedback_list/<path:code>/',  training_feedback, name='training_feedback'),
    path('feedback_view/<path:code>/<path:user_id>/',  view_training_feedback, name='view_training_feedback'),
    path('workshops/academic_details/',  academic_details, name='academic_details'),
    path('workshops/academic_details/<path:state>/',  academic_details_state, name='academic_details_state'),
    path('resource_center_map_details/<path:state>/',  academic_details_state, name='academic_details_state'),
    path('workshops/resource_center_details/',  view_college, name='view_college'),
    # url(r'^statistics/training/$',  statistics_training', name='statistics_training'),

    # events urls
    path('software-training/', include('events.urls', namespace='events')),
    path('software-training/', include('events.urlsv2', namespace='eventsv2')),

    path('participant/', include('mdldjango.urls', namespace='mdldjango')),
    path('cdcontent/', include('cdcontent.urls', namespace='cdcontent')),
    path('create_cd_content/', include('cdcontent.urls', namespace='cdcontent')),
    path('statistics/', include('statistics.urls', namespace='statistics')),
    path('list_videos/',  list_videos, name='list_videos'),
    # team
    path('team/', include('team.urls')),

    #api
    path('api/', include('api.urls', namespace='api')),

    #training
    path('training/', include('training.urls', namespace='training')),

    # certificate
    path('certificate/', include('certificate.urls', namespace='certificate')),

    path('creation/', include('creation.urls', namespace='creation')),
    path('nicedit/', include('nicedit.urls')),
    # url(r'^migration/creation/', include('creationmigrate.urls', namespace='creationmigrate')),
    # url(r'^migration/events/', include('eventsmigration.urls', namespace='eventsmigration')),
    #url(r'^media/(?P<path>.*)$', 'django.views.static.serve', {'document_root': settings.MEDIA_ROOT, 'show_indexes': False}),

    # Old url adjustments
    # url(r'^list_videos/$',  list_videos', name='list_videos'),
    path('show_video/',  show_video, name='show_video'),
    re_path(r'^search/node/([0-9a-zA-Z-+%\(\)]+)/$',  search_node, name='search_node'),
    path('saveVideoData/',  saveVideoData, name='saveVideoData'),
    # Masquerade user
    # url(r'^masquerade/', include('masquerade.urls', namespace='masquerade')),
    path('masquerade/', include('impersonate.urls', namespace='impersonate')),
    # Cron links
    path('cron/subtitle-files/create/',  create_subtitle_files, name='create_subtitle_files'),

    # reports
    path('report_builder/', include('report_builder.urls')),

    # Youtube API V3
    path('youtube/', include('youtube.urls', namespace='youtube')),

    # reports
    path('reports/', include('reports.urls', namespace='reports')),

    # events2
    # url(r'^events2/', include('events2.urls', namespace='events2')),
    path('cron/', include('cron.urls', namespace='cron')),

    #donation
    path('donate/', include('donate.urls', namespace='donate')),

     # swayam
        path(
        'swayam/',
        include('swayam.urls', namespace='swayam'),
        ),

    # cms
    path('', include('cms.urls', namespace='cms')),
    
    #nep book fiar
    re_path(r'wbf-book-fair-2023', bookfair,name="bookfair"),

   
    
] + static(settings.MEDIA_URL,document_root=settings.MEDIA_ROOT)
