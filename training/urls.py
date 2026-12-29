#training urls
from django.urls import path, re_path
from training.views import *
from training.swayam_participant_data import DownloadSwayamParticipantDataView

app_name = 'training'
urlpatterns = [
    path(
      '', 
      TrainingEventCreateView.as_view(template_name="create_event.html"), 
      name="create_event"
    ),
    re_path(
      r'^list_events/(?P<status>\w+)/$', 
      TrainingEventsListView.as_view(template_name="list_events.html"), 
      name="list_events"
    ),
    path(
      'ilw-events/',
      ILWEventListView.as_view(),
      name='ilw_events'
    ),
    path(
      'register_user/', register_user, name="register_user"),
    re_path(
      r'^reg_success/(?P<user_type>\w+)/$', reg_success, name="reg_success"),
    # url(
    #   r'^(?P<eventid>\d+)/participants$', 
    #   EventPraticipantsListView.as_view(template_name="list_event_participants.html"), 
    #   name="list_event_participants"
    # ),
    # url(
    #   r'^(?P<pk>\d+)/update$', 
    #   EventUpdateView.as_view(template_name="edit_event.html"), 
    #   name="edit_event"
    # ),
    re_path(r'^(?P<pk>\d+)/update$', 
      edit_training_event, 
      name="edit_event"
    ),
    
    re_path(
      r'^(?P<pk>\d+)/approve', approve_event_registration, name="approve_event_registration"),
    re_path(
      r'^(?P<pk>\d+)/close_event', close_event, name="close_event"),
    re_path(
      r'^event/(?P<role>\w+)/(?P<status>\w+)/$',
      listevents, 
      name='tr_event_list'
    ),
    re_path(r'^(?P<eventid>\d+)/upload_participants$', 
      ParticipantCreateView.as_view(template_name="upload_participants.html"), 
      name="upload_participants"
    ),
    re_path(r'^(?P<eventid>\d+)/participants$', 
      EventAttendanceListView.as_view(template_name="list_event_participants.html"), 
      name="event_attendance"
    ),
    re_path(r'^ajax_check_college/', ajax_check_college, name="ajax_check_college"),
    path('ajax-foss-levels/', ajax_get_foss_levels, name='ajax_foss_levels'),
    re_path(r'^upload_college_details/', upload_college_details, name="upload_college_details"),
    path('swayam-participant-data/', DownloadSwayamParticipantDataView.as_view(), name='download_swayam_participant_data'),
    path(
      'generate_training_certificate/', 
      EventTrainingCertificateView.as_view(), \
        name="generate_training_certificate"
        ),
    path(
      'batch_training_certificate/', 
      BatchTrainingCertificateView.as_view(), \
        name="batch_training_certificate"
        ),
    # url(r'^participant-transactions/$', participant_transactions,name="participant_transactions"),
    # url(
    #   r'^participant-transactions/$', 
    #   ParticipantTransactionsListView.as_view(template_name="participant_transaction_list.html"), 
    #   name="participant_transaction_list"
    # ),
    path('ajax-collage-event/',  ajax_collage_event, name='ajax_collage_event'),
    re_path(
      r'^participant-transactions/(?P<purpose>\w+)/$',
      participant_transactions, 
      name='participant_transactions'
    ),
    re_path(r'transaction_csv/(?P<purpose>\w+)/$', transaction_csv, name='transaction_csv'),
    re_path(r'reopen-event/(?P<eventid>\w+)/$', reopen_event, name='reopen_event'),
    re_path(r'^(?P<eventid>\d+)/eventparticipants$', 
      EventParticipantsListView.as_view(template_name="event_participants.html"), 
      name="event_participants"
    ),
    re_path(r'^ajax_add_teststatus/', ajax_add_teststatus, name="ajax_add_teststatus"),
    re_path(r'^ajax_refresh_payment_status/', ajax_refresh_payment_status, name="ajax_refresh_payment_status"),
    re_path(r'^generate_test_certificate/(?P<testfossid>\d+)/$', 
      EventTestCertificateView.as_view(), \
        name="generate_test_certificate"
        ),
    path(
      'batch_test_certificate/', 
      BatchTestCertificateView.as_view(), \
        name="batch_test_certificate"
        ),
    path('verify-ilwtest-certificate/', verify_ilwtest_certificate, name='verify_ilwtest_certificate'),
    path('companies/new/', add_company, name='add_company'),
    path('companies/', list_companies, name='list_companies'),
    re_path(r'^edit_company/(\d+)/$', edit_company, name='edit_company'),
    re_path(r'^proxy_health_api/', proxy_health_api, name='proxy_health_api'),
    ]
