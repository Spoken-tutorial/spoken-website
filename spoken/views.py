import datetime as dt
import json
import os
import re
from urllib.parse import quote, unquote_plus
from urllib.request import urlopen
from random import randint, sample

# Third Party Stuff
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
#change here .. no csrf 

from django.core.exceptions import PermissionDenied
from django.db.models import Q, Count, Max, Case, When, DateTimeField, IntegerField

from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse, Http404, FileResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.csrf import csrf_exempt
from django.template.context_processors import csrf
from django.core.urlresolvers import reverse

# Spoken Tutorial Stuff
from cms.forms import *
from cms.models import Event, News, NewsType, Notification, SiteFeedback
from creation.models import Language, TutorialDetail, TutorialResource, TutorialSummaryCache
from creation.subtitles import *
from creation.views import get_video_info
from events.views import get_page
from forums.models import Question, Answer
from config import FOSS_FOR_ANALYTICS, MONGO_PORT, MONGO_USER, MONGO_PASS,\
 MONGO_HOST, MONGO_DB, TUTORIAL_RESTRICTION_DATE, ALLOWED_LOGS, SWAYAM_VIDEO_URL, SWAYAM_REGISTRATION_URL,\
 SWAYAM_COURSE_VIDEO_PATH, SWAYAM_VIDEO_PATH, SWAYAM_INSTRUCTION_FILE, SPOKEN_SOCIAL_URL, WATCH_VIDEO_ROLE
from .filters import NewsStateFilter, MediaTestimonialsFossFilter
from .forms import *
from .search import search_for_results

import pymongo
from uuid import getnode as get_mac
import socket

from donate.models import *
from donate.forms import AcademicSubscriptionForm
from donate.helpers import *
from donate.subscription import *
import requests
import logging

logger = logging.getLogger("mail_logs.donate")

from .helpers import *

def is_resource_person(user):
    """Check if the user is having resource person  rights"""
    if user.groups.filter(name='Resource Person').count() == 1:
        return True


@csrf_exempt
def site_feedback(request):
    data = request.POST
    if data:
        try:
            SiteFeedback.objects.create(name=data['name'], email=data['email'], message=data['message'])
            data = True
        except Exception as e:
            print(e)
            data = False

    return HttpResponse(json.dumps(data), content_type='application/json')


def home(request):
    context = {
        "tr_rec": get_home_tr_rec(request),
        "media_url": settings.MEDIA_URL,
        "random_tutorials": get_home_random_tutorials(),
        "testimonials": get_home_testimonials(),
        "notifications": get_home_notifications(),
        "events": get_home_events(),

    }
    return render(request, 'spoken/templates/home.html',context= context)


def get_or_query(terms, search_fields):
    # terms = ['linux', ' operating system', ' computers', ' hardware platforms', ' oscad']
    # search_fields = ['keyword']
    query = None
    for term in terms:
        or_query = None  # Query to search for a given term in each field
        for field_name in search_fields:
            q = Q(**{"%s__icontains" % field_name: term})
            if or_query is None:
                or_query = q
            else:
                or_query = or_query | q
        if query is None:
            query = or_query
        else:
            query = query | or_query
    print(query)
    return query


def keyword_search(request):
    context = {}
    keyword = ''
    collection = None
    correction = None
    form = AllTutorialSearchForm()
    if request.method == 'GET' and 'q' in request.GET and request.GET['q'] != '':
        form = KeywordSearchForm(request.GET)
        if form.is_valid():
            keyword = request.GET['q'].lower()
            collection, correction = search_for_results(keyword)

    if collection:
        page = request.GET.get('page')
        collection = get_page(collection, page)
    

    context = {}
    context['form'] = KeywordSearchForm()
    context['collection'] = collection
    context['correction'] = correction
    context['keywords'] = keyword
    context.update(csrf(request))
    return render(request, 'spoken/templates/keyword_search.html', context)


@csrf_exempt
def tutorial_search(request, foss=None, language=None):
    context = {}
    collection = None
    form = TutorialSearchForm()
    foss_get = ''
    show_on_homepage = 1
    queryset = TutorialResource.objects.filter(Q(status=1) | Q(status=2), tutorial_detail__foss__show_on_homepage = show_on_homepage)

    if request.method == 'GET' and (request.GET or foss is not None):
        foss_get = request.GET.get('search_foss', '') or foss or ''
        language_get = request.GET.get('search_language', '') or language or ''

        if foss_get and str(foss_get).strip().isdigit():
            foss_obj = FossCategory.objects.filter(id=int(foss_get)).first()
            if foss_obj:
                foss_get = foss_obj.foss

        data = request.GET.copy()
        if foss_get:
            data['search_foss'] = foss_get
        if language_get:
            data['search_language'] = language_get

        form = TutorialSearchForm(data, foss=foss_get, lang=language_get)
        if form.is_valid():
            collection = get_tutorials_list(foss_get, language_get)
        elif foss_get:
            collection = get_tutorials_list(foss_get, language_get)
    else:
        foss = queryset.filter(language__name='English').values('tutorial_detail__foss__foss').annotate(Count('id')).values_list('tutorial_detail__foss__foss').distinct().order_by('?')[:1].first()
        collection = queryset.filter(tutorial_detail__foss__foss=foss[0], language__name='English')
        foss_get = foss[0]
        form = TutorialSearchForm(foss=foss_get)
    if collection is not None:
        page = request.GET.get('page')
        collection = get_page(collection, page)
    context['form'] = form
    context['collection'] = collection
    context['SCRIPT_URL'] = settings.SCRIPT_URL
    context['current_foss'] = foss_get
    return render(request, 'spoken/templates/tutorial_search.html', context)

def list_videos(request):
    form = TutorialSearchForm()
    context = {}
    context['form'] = form
    return render(request, 'spoken/templates/list_videos_form.html', context)

def series_foss(request):
    '''
    Get all the media testimonials which are set to not 
    show on home page and display along the form to display the tutorials.
    '''
    form = SeriesTutorialSearchForm()
    collection = None
    # Get all the video / audio testimonials in series
    foss_list = TutorialResource.objects.filter(Q(status=1) | Q(status=2), language__name='English', tutorial_detail__foss__show_on_homepage = 0).values_list('tutorial_detail__foss__id').annotate().distinct()
    collection =  MediaTestimonials.objects.filter(foss__id__in=foss_list).values("foss__foss", "content", "created", "foss", "foss_id", "id", "path", "user", "workshop_details").order_by('-created')
    
    if collection:
        page = request.GET.get('page')
        collection = get_page(collection, page, limit=6)
    
    add_button_show= False
    if request.user.has_perm('events.add_testimonials'):
        add_button_show= True
    context = {}
    context['form'] = form
    context['collection'] = collection
    context['media_url'] = settings.MEDIA_URL
    context['add_button_show'] = add_button_show
    return render(request, 'spoken/templates/series_foss_list.html', context)

@csrf_exempt
def series_tutorial_search(request):
    context = {}
    collection = None
    form = SeriesTutorialSearchForm()
    foss_get = ''
    show_on_homepage = 0
    queryset = TutorialResource.objects.filter(Q(status=1) | Q(status=2), tutorial_detail__foss__show_on_homepage = show_on_homepage)
    
    if request.method == 'GET' and request.GET:
        form = SeriesTutorialSearchForm(request.GET)
        if form.is_valid():
            foss_get = request.GET.get('search_otherfoss', '')
            language_get = request.GET.get('search_otherlanguage', '')
            if foss_get and language_get:
                collection = queryset.filter(tutorial_detail__foss__foss=foss_get, language__name=language_get).order_by('tutorial_detail__level', 'tutorial_detail__order')

            elif foss_get:
                collection = queryset.filter(tutorial_detail__foss__foss=foss_get).order_by('tutorial_detail__level', 'tutorial_detail__order', 'language__name')
            elif language_get:
                collection = queryset.filter(language__name=language_get).order_by('tutorial_detail__foss__foss', 'tutorial_detail__level', 'tutorial_detail__order')
            else:
                collection = queryset.order_by('tutorial_detail__foss__foss', 'language__name', 'tutorial_detail__level', 'tutorial_detail__order')
    else:
        foss = queryset.filter(language__name='English').values('tutorial_detail__foss__foss').annotate(Count('id')).values_list('tutorial_detail__foss__foss').distinct().order_by('?')[:1].first()
        collection = queryset.filter(tutorial_detail__foss__foss=foss[0], language__name='English')
        foss_get = foss[0]
    if collection is not None:
        page = request.GET.get('page')
        collection = get_page(collection, page)
    context['form'] = form
    context['collection'] = collection
    context['SCRIPT_URL'] = settings.SCRIPT_URL
    context['current_foss'] = foss_get
    return render(request, 'spoken/templates/series_tutorial_search.html', context)

def archived_foss(request):
    form = ArchivedTutorialSearchForm()
    collection = None    
    context = {}
    context['form'] = form
    return render(request, 'spoken/templates/archived_foss_list.html', context)

@csrf_exempt
def archived_tutorial_search(request):
    context = {}
    collection = None
    form = ArchivedTutorialSearchForm()
    foss_get = ''
    show_on_homepage = 2
    queryset = TutorialResource.objects.filter(Q(status=1) | Q(status=2), tutorial_detail__foss__show_on_homepage = show_on_homepage)
    
    if request.method == 'GET' and request.GET:
        form = ArchivedTutorialSearchForm(request.GET)
        if form.is_valid():
            foss_get = request.GET.get('search_archivedfoss', '')
            language_get = request.GET.get('search_archivedlanguage', '')
            if foss_get and language_get:
                collection = queryset.filter(tutorial_detail__foss__foss=foss_get, language__name=language_get).order_by('tutorial_detail__level', 'tutorial_detail__order')

            elif foss_get:
                collection = queryset.filter(tutorial_detail__foss__foss=foss_get).order_by('tutorial_detail__level', 'tutorial_detail__order', 'language__name')
            elif language_get:
                collection = queryset.filter(language__name=language_get).order_by('tutorial_detail__foss__foss', 'tutorial_detail__level', 'tutorial_detail__order')
            else:
                collection = queryset.order_by('tutorial_detail__foss__foss', 'language__name', 'tutorial_detail__level', 'tutorial_detail__order')
    else:
        foss = queryset.filter(language__name='English').values('tutorial_detail__foss__foss').annotate(Count('id')).values_list('tutorial_detail__foss__foss').distinct().order_by('?')[:1].first()
        collection = queryset.filter(tutorial_detail__foss__foss=foss[0], language__name='English')
        foss_get = foss[0]
    if collection is not None:
        page = request.GET.get('page')
        collection = get_page(collection, page)
    context['form'] = form
    context['collection'] = collection
    context['SCRIPT_URL'] = settings.SCRIPT_URL
    context['current_foss'] = foss_get
    return render(request, 'spoken/templates/archived_tutorial_search.html', context)

def is_valid_user(user, foss, lang, tr_rec):
    # Allow access to unrestricted tutorials
    if tr_rec.is_unrestricted:
        return True

    # Bypass restriction date check for swayam users
    try:
        from swayam.utils import is_swayam_user, is_swayam_foss
        if is_swayam_user(user) and is_swayam_foss(tr_rec.tutorial_detail.foss):
            return True
    except Exception:
        pass

    # Allow access to all tutorials published before a set restriction date
    if tr_rec.publish_at and tr_rec.publish_at.date() < TUTORIAL_RESTRICTION_DATE:
        return True # No restriction on tutorials published before restricted_date
    
    foss = FossCategory.objects.get(foss=foss)
    if not isinstance(user, User):
        return False
    
    if check_auth_internal_roles(user):
        return True
    
    # Check if the user belongs to paid college or has paid for cdcontent/ilw
    try:    
        return check_auth_external_roles(user, foss, lang)
    except:
        return False    


def watch_tutorial(request, foss, tutorial, lang):
    try:
        foss = unquote_plus(foss)
        tutorial = unquote_plus(tutorial)
        td_rec = TutorialDetail.objects.get(foss__foss=foss, tutorial=tutorial)
        tr_rec = TutorialResource.objects.select_related('tutorial_detail', 'tutorial_detail__foss', 'language').get(tutorial_detail=td_rec, language=Language.objects.get(name=lang))
        is_authorized_user = is_valid_user(request.user, foss, lang, tr_rec)
        resources_authorized = (request.user.is_authenticated and request.user.groups.filter(name__in=WATCH_VIDEO_ROLE).exists())
        tr_recs = get_tutorials_list(foss, lang)
    except Exception as e:
        messages.error(request, str(e))
        return HttpResponseRedirect('/')
    video_path = settings.MEDIA_ROOT + "videos/" + \
        str(tr_rec.tutorial_detail.foss_id) + "/" + str(tr_rec.tutorial_detail_id) + "/" + tr_rec.video
    video_info = get_video_info(video_path)
    analytics = 0
    if int(td_rec.foss.id) in FOSS_FOR_ANALYTICS:
        analytics = 1

    # filter questions based on category & tutorial
    ques = Question.objects.filter(category=td_rec.foss.foss.replace(
            ' ', '-'), tutorial=td_rec.tutorial.replace(' ', '-'), status=1)
    
    # annotate each question with its answers count
    ques = ques.annotate(
        answer_count=Count('answer'),
        latest_answer_date=Max('answer__date_modified'))
    
    # annotate with sorting_value such that it is question's date_created or answer's date_modified depending if answer_count > 0
    ques = ques.annotate(
        sorting_value=Case(
            When(answer_count=0, then='date_created'),
            When(answer_count__gt=0, then='latest_answer_date'),
            output_field=DateTimeField()
        ),
        flag=Case(
            When(answer_count=0, then=0),
            When(answer_count__gt=0, then=1),
            output_field=IntegerField()
        ) #flag will be useful to sort the unanswered question first
    )

    # final sorting. flag = 0 for unanswered ques & flag = 1 for answered question
    sorted_questions = ques.order_by(
        'flag',
        '-sorting_value',
        '-date_created'
    )

    is_swayam = False
    swayam_completed = False
    swayam_progress_percent = 0
    try:
        from swayam.utils import is_swayam_user, is_swayam_foss
        if is_swayam_user(request.user) and is_swayam_foss(td_rec.foss):
            is_swayam = True
            from swayam.models import SwayamTutorialProgress
            st_prog = SwayamTutorialProgress.objects.filter(user=request.user, tutorial_detail=td_rec).first()
            if st_prog:
                swayam_completed = st_prog.is_completed
                swayam_progress_percent = st_prog.progress_percent
    except Exception:
        pass

    context = {
        'tr_rec': tr_rec,
        'tr_recs': tr_recs,
        'video_info': video_info,
        'media_url': settings.MEDIA_URL,
        'media_path': settings.MEDIA_ROOT,
        'tutorial_path': str(tr_rec.tutorial_detail.foss_id) + '/' + str(tr_rec.tutorial_detail_id) + '/',
        'script_base': settings.SCRIPT_URL,
        'perform_analysis':analytics,
        # 'is_valid_user_for_tut':is_valid_user_for_tut,
        'video_play_time':getattr(settings, 'VIDEO_TIME', 15),
        'questions': sorted_questions,
        'user_authorized': is_authorized_user,
        'resources_authorized': resources_authorized,
        'restriction_date': TUTORIAL_RESTRICTION_DATE.strftime("%-d %b. %Y"),
        'is_swayam': is_swayam,
        'swayam_completed': swayam_completed,
        'swayam_progress_percent': swayam_progress_percent,
    }
    return render(request, 'spoken/templates/watch_tutorial.html', context)

# link to watch what is spoken tutorial video in english


def what_is_spoken_tutorial(request):
    try:
        foss = unquote_plus("Spoken+Tutorial+Technology")
        tutorial = unquote_plus('What+is+a+Spoken+Tutorial')
        td_rec = TutorialDetail.objects.get(foss__foss=foss, tutorial=tutorial)
        tr_rec = TutorialResource.objects.select_related().get(
            tutorial_detail=td_rec, language=Language.objects.get(name='English'))
        tr_recs = TutorialResource.objects.select_related('tutorial_detail').filter(Q(status=1) | Q(status=2), tutorial_detail__foss=tr_rec.tutorial_detail.foss, language=tr_rec.language).order_by(
            'tutorial_detail__foss__foss', 'tutorial_detail__level', 'tutorial_detail__order', 'language__name')
        questions = Question.objects.filter(category=td_rec.foss.foss.replace(
            ' ', '-'), tutorial=td_rec.tutorial.replace(' ', '-')).order_by('-date_created')
    except Exception as e:
        messages.error(request, str(e))
        return HttpResponseRedirect('/')
    video_path = settings.MEDIA_ROOT + "videos/" + \
        str(tr_rec.tutorial_detail.foss_id) + "/" + str(tr_rec.tutorial_detail_id) + "/" + tr_rec.video
    video_info = get_video_info(video_path)
    context = {
        'tr_rec': tr_rec,
        'tr_recs': tr_recs,
        'questions': questions,
        'video_info': video_info,
        'media_url': settings.MEDIA_URL,
        'media_path': settings.MEDIA_ROOT,
        'tutorial_path': str(tr_rec.tutorial_detail.foss_id) + '/' + str(tr_rec.tutorial_detail_id) + '/',
        'script_base': settings.SCRIPT_URL,
        'is_swayam': False
    }
    return render(request, 'spoken/templates/watch_tutorial.html', context)

def build_options(rows, selected=None):
    parts = []
    for value, label in rows:
        selected_attr = ' selected' if value == selected else ''
        parts.append(f'<option value="{value}"{selected_attr}> {label}</option>')
    return ''.join(parts)

@csrf_exempt
def get_language(request, tutorial_type):
    output = ''
    show_on_homepage = 1
    if tutorial_type== "series":
        show_on_homepage = 0
    if tutorial_type== "archived":
        show_on_homepage = 2

    if request.method == "POST":
        foss_selected = request.POST.get('foss', None)
        lang_selected = request.POST.get('lang', None)
        action_selected = request.POST.get('action', None)

        # Case 1: only foss selected
        if not lang_selected and foss_selected: 
            lang_list = get_lang_choice(show_on_homepage=show_on_homepage, foss=foss_selected)
            lang_html = build_options(lang_list)
            output = ['foss', lang_html]

            if action_selected == 'search_language': #reset the language options
                foss_list = get_foss_choice(show_on_homepage=show_on_homepage, lang=None)
                foss_html = build_options(foss_list, selected=foss_selected)
                output = ['foss', lang_html, foss_html]

        # Case 2: only lang selected  
        elif lang_selected and not foss_selected:
            foss_list = get_foss_choice(show_on_homepage=show_on_homepage, lang=lang_selected)
            foss_html = build_options(foss_list)
            output = ['lang', foss_html]
            
            if action_selected == 'search_foss': #reset the language options
                lang_list = get_lang_choice(show_on_homepage=show_on_homepage, foss=None)
                lang_html = build_options(lang_list, selected=lang_selected)
                output = ['lang', foss_html, lang_html]
        
        # Case 3: both selected or both empty → reset both lists
        else:
            lang_list = get_lang_choice(show_on_homepage=show_on_homepage, foss=foss_selected)
            lang_html = build_options(lang_list, selected=lang_selected)

            foss_list = get_foss_choice(show_on_homepage=show_on_homepage, lang=lang_selected)
            foss_html = build_options(foss_list, selected=foss_selected)
            output = ['reset', lang_html, foss_html]
    
    return HttpResponse(json.dumps(output), content_type='application/json')


def testimonials(request, testimonial_type="text"):
    '''
    Responds with `/testimonial` page to display all the 
    text / video / audio template.
    '''
    collection = None
    if testimonial_type == "text":
        collectionSet = Testimonials.objects.all().order_by('-created')
    else:
        collectionSet = MediaTestimonials.objects.all().order_by('-created')
    collection = MediaTestimonialsFossFilter(request.GET, queryset=collectionSet)
    
    if collection:
        page = request.GET.get('page')
        testimonials = get_page(collection.qs, page, limit=6)
        form = collection.form

    context = {}
    context['form'] = form
    context['collection'] = testimonials
    context['media_url'] = settings.MEDIA_URL
    context['testimonial_type'] = testimonial_type
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/testimonials.html', context)

def foss_testimonials(request, foss):
    '''
    Responds with `/testimonial` page to display all the 
    text / video / audio template.
    '''
    collection = None
    collection = MediaTestimonials.objects.filter(foss__foss=foss).values("foss__foss", "content", "created", "foss", "foss_id", "id", "path", "user").order_by('-created')
    if foss == "General":
        #excludng biogas, koha and health series from the list
        exclude_foss_list = [82,100,70]
        collection = MediaTestimonials.objects.all().exclude(foss__id__in=exclude_foss_list).values("foss__foss", "content", "created", "foss", "foss_id", "id", "path", "user").order_by('-created')
    
    if collection:
        page = request.GET.get('page')
        collection = get_page(collection, page, limit=6)

    context = {}
    context['collection'] = collection
    context['media_url'] = settings.MEDIA_URL
    context['foss'] = foss
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/mediatestimonials.html', context)


def testimonials_new_media(request, testimonial_type):
    '''
    Responds with form for video/audio testimonials 
    to be uploaded and POST request checks and stores 
    the response in file system and database.
    '''
    user = request.user
    if not user.has_perm('events.add_testimonials'):
        raise PermissionDenied()
    
    context = {}
    if testimonial_type == 'series':
        form = MediaTestimonialForm(on_home_page=0)
    else:
        form = MediaTestimonialForm(on_home_page=1)

    if request.method == 'POST':
        if testimonial_type == 'series':
            form = MediaTestimonialForm(request.POST, request.FILES, on_home_page=0)
        else:
            form = MediaTestimonialForm(request.POST, request.FILES, on_home_page=1)
        if form.is_valid():
            foss = FossCategory.objects.get(foss=request.POST.get('foss'))
            if not request.FILES:
                messages.error(request, 'Nothing uploaded. Choose a file for paste a link')
            else:
                file_container = request.FILES['media']
                # Put the uploaded file in the desired location.
                file_name = str(user) + '-' + dt.datetime.now().strftime("%Y-%m-%d-%H-%M-%S") + file_container.name[-4:]
                file_path = settings.MEDIA_ROOT + 'testimonials/' + str(foss.id) + '/' 
                from_media_path =  'testimonials/' + str(foss.id) + '/' + file_name
                os.system("mkdir -p %s" % file_path)
                full_path = file_path + file_name
                fout = open(full_path, 'wb+')
                # Iterate through the chunks.
                for chunk in file_container.chunks():
                    fout.write(chunk)
                fout.close()
                # Save in database
                data = MediaTestimonials(foss=foss, path=from_media_path, user=request.POST.get('name'),workshop_details=request.POST.get('workshop_details'), content= request.POST.get('content'))
                print(data)
                messages.success(request, 'Testimonial has posted successfully!')
                data.save()
            return HttpResponseRedirect('/')
    context['form'] = form
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/mediaform.html', context)


def admin_testimonials_media_edit(request, rid):
    user = request.user
    context = {}
    testimonial = get_object_or_404(MediaTestimonials, pk=rid)
    if request.method == 'POST':
        form = MediaTestimonialEditForm(request.POST, instance=testimonial)
        if form.is_valid():
            form.save()
            context['form'] = form
            messages.success(request, 'Testimonial updated successfully!')
            return HttpResponseRedirect('/admin/testimonials/')
        else:
            context['form'] = form
            context['instance'] = testimonial
            context.update(csrf(request))
            return render(request, 'spoken/templates/testimonial/mediaform.html', context)
        
    form = MediaTestimonialEditForm(instance=testimonial)
    context['form'] = form
    context['instance'] = testimonial
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/mediaform.html', context)


def testimonials_new(request):
    ''' 
    Responds with form for text testimonials 
    to be uploaded and POST request checks and stores 
    the response in the database.
    '''
    user = request.user
    context = {}
    if not user.has_perm('events.add_testimonials'):
        raise PermissionDenied()
    
    form = TestimonialsForm()
    if request.method == 'POST':
        form = TestimonialsForm(request.POST, request.FILES)
        if form.is_valid():
            form_data = form.save(commit=False)
            form_data.user_id = user.id
            form_data.save()
            rid = form_data.id
            file_type = ['application/pdf']
            if 'scan_copy' in request.FILES:
                if request.FILES['scan_copy'].content_type in file_type:
                    file_path = settings.MEDIA_ROOT + 'testimonial/'
                    try:
                        os.mkdir(file_path)
                    except Exception as e:
                        print(e)
                    file_path = settings.MEDIA_ROOT + 'testimonial/' + str(rid) + '/'
                    try:
                        os.mkdir(file_path)
                    except Exception as e:
                        print(e)
                    full_path = file_path + str(rid) + ".pdf"
                    fout = open(full_path, 'wb+')
                    f = request.FILES['scan_copy']
                    # Iterate through the chunks.
                    for chunk in f.chunks():
                        fout.write(chunk)
                    fout.close()

            messages.success(request, 'Testimonial has posted successfully!')
            return HttpResponseRedirect('/')
    context['form'] = form
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/form.html', context)


def admin_testimonials_edit(request, rid):
    user = request.user
    context = {}
    form = TestimonialsForm()
    instance = ''
    if not user.has_perm('events.change_testimonials'):
        raise PermissionDenied()
    try:
        instance = Testimonials.objects.get(pk=rid)
    except Exception as e:
        raise Http404('Page not found')
        print(e)

    if request.method == 'POST':
        form = TestimonialsForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form_data = form.save(commit=False)
            form_data.user_id = user.id
            form_data.save()
            file_type = ['application/pdf','image/jpeg','image/png']
            if 'scan_copy' in request.FILES:
                if request.FILES['scan_copy'].content_type in file_type:
                    file_path = settings.MEDIA_ROOT + 'testimonial/'
                    try:
                        os.mkdir(file_path)
                    except Exception as e:
                        print(e)
                    file_path = settings.MEDIA_ROOT + 'testimonial/' + str(rid) + '/'
                    try:
                        os.mkdir(file_path)
                    except Exception as e:
                        print(e)
                    f = request.FILES['scan_copy']
                    filename = str(f)
                    ext = os.path.splitext(filename)[1].lower()
                    full_path = file_path + str(rid) + ext
                    fout = open(full_path, 'wb+')

                    # Iterate through the chunks.
                    for chunk in f.chunks():
                        fout.write(chunk)
                    fout.close()

            messages.success(request, 'Testimonial updated successfully!')
            return HttpResponseRedirect('/')

    form = TestimonialsForm(instance=instance)
    context['form'] = form
    context['instance'] = instance
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/form.html', context)


def admin_testimonials_delete(request, rid):
    user = request.user
    context = {}
    instance = ''
    if not user.has_perm('events.delete_testimonials'):
        raise PermissionDenied()
    try:
        instance = Testimonials.objects.get(pk=rid)
    except Exception as e:
        raise Http404('Page not found')
        print(e)
    if request.method == 'POST':
        instance = Testimonials.objects.get(pk=rid)
        instance.delete()
        messages.success(request, 'Testimonial deleted successfully')
        return HttpResponseRedirect(reverse('admin_testimonials'))
    context['instance'] = instance
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/form.html', context)


def admin_testimonials_media_delete(request, rid):
    user = request.user
    context = {}
    instance = ''
    if not user.has_perm('events.delete_testimonials'):
        raise PermissionDenied()
    try:
        instance = MediaTestimonials.objects.get(pk=rid)
    except Exception as error:
        print(error)
        raise Http404('Page not found')
    if request.method == 'POST':
        instance = MediaTestimonials.objects.get(pk=rid)
        instance.delete()
        messages.success(request, 'Testimonial deleted successfully')
        return HttpResponseRedirect(reverse('admin_testimonials'))
    context['instance'] = instance
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/mediaform.html', context)


def admin_testimonials(request):
    ''' 
    admin testimonials:
        Page for administrators to view / add / edit / delete testimonials.
    '''
    user = request.user
    context = {}
    if not user.has_perm('events.add_testimonials') and not user.has_perm('events.change_testimonials'):
        raise PermissionDenied()
    collection = Testimonials.objects.all()
    mediacollection = MediaTestimonials.objects.all()
    context['collection'] = collection
    context['mediacollection'] = mediacollection
    context['media_url'] = settings.MEDIA_URL
    context.update(csrf(request))
    return render(request, 'spoken/templates/testimonial/index.html', context)


def news(request, cslug):
    try:
        newstype = NewsType.objects.get(slug=cslug)
        collection = None
        latest = None
        sortAllowedCategory = ['articles-on-university-tie-ups-workshops',
                               'articles-on-spoken-tutorial-project', 'events-from-iitb', 'events-across-india']
        if request.GET and 'latest' in request.GET and int(request.GET.get('latest')) == 1 and (cslug in sortAllowedCategory):
            collection = newstype.news_set.order_by('weight', '-created')
        else:
            collection = newstype.news_set.order_by('-created')
            latest = True
        collection = NewsStateFilter(request.GET, queryset=collection, news_type_slug=cslug)
        #print ("\n collection :",collection.qs.count())
        form = collection.form
        if collection:
            page = request.GET.get('page')

            print ("\n collection :",collection.qs.count())
            collection = get_page(collection.qs, page)
        context = {
            'form': form,
            'collection': collection,
            'category': cslug,
            'newstype': newstype,
            'latest': latest,
            'sortAllowedCategory': sortAllowedCategory
        }
        context.update(csrf(request))
        return render(request, 'spoken/templates/news/index.html', context)

    except Exception as e:
        print(e)
        return render(request, 'spoken/templates/news/index.html', {})

def news_view(request, cslug, slug):
    try:
        # 301 redirection. Enable this after categories all to new
        """
        if cslug == 'media-articles':
            news = News.objects.get(slug = slug)
            redirect_url = "/news/"+news.news_type.slug+"/"+news.slug
            return HttpResponsePermanentRedirect(redirect_url)
        """

        # newstype = NewsType.objects.get(slug=cslug)
        news = News.objects.get(slug=slug)
        image_or_doc = None
        if news.picture:
            supported_formats = ['.gif', '.png', '.bmp', '.jpg', '.jpeg']
            file_name, file_extension = os.path.splitext(settings.MEDIA_ROOT + str(news.picture))
            image_or_doc = 1
            if not (file_extension.lower() in supported_formats):
                image_or_doc = 2
        context = {
            'news': news,
            'image_or_doc': image_or_doc,
        }
        context.update(csrf(request))
        return render(request, 'spoken/templates/news/view-news.html', context)

    except Exception as e:
        print(e)
        raise Http404('You are not allowed to view this page')


def create_subtitle_files(request, overwrite=True):
    rows = TutorialResource.objects.filter(Q(status=1) | Q(status=2))
    for row in rows:
        code = 0
        if row.language.name == 'English':
            if row.timed_script and row.timed_script != 'pending':
                script_path = settings.SCRIPT_URL.strip('/') + '?title=' + quote(row.timed_script) + '&printable=yes'
            elif row.script and row.script != 'pending':
                script_path = settings.SCRIPT_URL.strip('/') + '?title=' + \
                    quote(row.script + '-timed') + '&printable=yes'
            else:
                continue
        else:
            if row.script and row.script != 'pending':
                script_path = settings.SCRIPT_URL.strip('/') + '?title=' + quote(row.script) + '&printable=yes'
            else:
                continue
        srt_file_path = settings.MEDIA_ROOT + 'videos/' + \
            str(row.tutorial_detail.foss_id) + '/' + str(row.tutorial_detail_id) + '/'
        srt_file_name = row.tutorial_detail.tutorial.replace(' ', '-') + '-' + row.language.name + '.srt'
        # print srt_file_name
        if not overwrite and os.path.isfile(srt_file_path + srt_file_name):
            continue
        try:
            code = urlopen(script_path).code
        except Exception as e:
            code = e.code
        if(int(code) == 200):
            if generate_subtitle(script_path, srt_file_path + srt_file_name):
                print(('Success: ', row.tutorial_detail.foss.foss + ',', srt_file_name))
            else:
                print(('Failed: ', row.tutorial_detail.foss.foss + ',', srt_file_name))
    return HttpResponse('Success!')


def sitemap(request):
    return render(request, 'sitemap.html', {})


def robots_txt(request):
    with open('robots.txt', 'r') as f:
        content = f.read()
    return HttpResponse(content, content_type="text/plain")

@login_required
@user_passes_test(can_view_logs)
def download_log(request, name):
    path = ALLOWED_LOGS.get(name)
    if not path or not os.path.exists(path):
        raise Http404
    response = FileResponse(open(path, 'rb'))
    response["Content-type"] = "text/plain"
    response["Content-Disposition"] = 'attachment; filename="{}"'.format(
        os.path.basename(path)
    )
    return response

def add_user(request):
    username = None
    password = None
    email = None
    count = 1
    f = open('/websites_dir/django_spoken/spoken/spoken/users', 'r')
    ulist = f.read().splitlines()
    f.close()
    for data in ulist:
        username = data
        password = data
        email = data
        try:
            user = User.objects.create_user(username, email, password)
            user.save()
            profile = Profile(user=user, confirmation_code='12345')
            profile.save()
            count += 1
        except Exception as e:
            print(e)
    return HttpResponse("success")


def ViewBrochures(request):
    template_name = 'spoken/templates/brochures.html'
    return render(request, template_name)


def learndrupal(request):
    return render(request, 'spoken/templates/learndrupal.html')

def induction_2017(request):
    EOI_count = InductionInterest.objects.all().count()
    context = {'EOI_count': EOI_count}
    context.update(csrf(request))
    return render(request, 'spoken/templates/induction_2017.html', context)


def induction_2017_new(request):
    return render(request, 'spoken/templates/induction_2017_new.html')

def expression_of_intrest(request):
    return render(request, 'spoken/templates/expression_of_intrest.html')


def expression_of_intrest_new(request):
    form = ExpressionForm()
    if request.method == 'POST':
        form = ExpressionForm(request.POST)
        if form.is_valid():
            try:
                form_data = form.save(commit=False)
                form_data.save()
                messages.success(request, "Your response has been recorded. Thanks for giving your inputs. In case there are more than 120 eligible applicants, we will get back to you about a selection criterion.")
                return HttpResponseRedirect('/induction')
            except Exception as e:
                print(e)
                messages.error(request, "Sorry, something went wrong, Please try again!")
                # return HttpResponseRedirect('/induction')
    context = {
        'form' : form,
    }
    context = {}
    context['form'] = form
    return render(request, 'spoken/templates/expression_of_intrest_old.html', context)

# def nmeict_intro(request):
#     return render(request, 'spoken/templates/nmeict_intro.html')

@csrf_exempt
def saveVideoData(request):
    myclient =  pymongo.MongoClient(
        "mongodb://"+MONGO_USER+':'+MONGO_PASS+'@'+MONGO_HOST+':'+MONGO_PORT+\
        '/?authSource='+MONGO_DB)
    mydb = myclient[MONGO_DB]
    if request.user.is_authenticated():
        d = request.POST
        name = request.user.username
        if not name:
            name = request.user.email
        mycol = mydb[str(request.user.username)]
        if d:
            data = dict(d.lists())
            data['id'] = request.user.email
            data['date'] = dt.datetime.now().date().strftime('%d-%m-%y')            
            x = mycol.insert_one(data)
        return HttpResponse("User Logs Added")
    # else:
    #     name = request.POST['addr']
    #     mycol = mydb[str(name)]
    #     d = request.POST
    #     if d:
    #         data = dict(d.lists())
    #         data['id'] = name
    #         data['date'] = dt.datetime.now().date().strftime('%d-%m-%y')
    #         x = mycol.insert_one(data)
    #     return HttpResponse("Unregistered User Logs Added")
    return HttpResponse("User not registered. No Logs Added")

def bookfair(request):
    context = {}
    return render(request, 'spoken/templates/nep_bookfair.html',context)


def subscription(request):
    user = request.user
    context = {}
    context["subscription_amount"] = settings.SUBSCRIPTION_AMOUNT
    context["SUBSCRIPTION_AMOUNT_COLLEGE"] = settings.SUBSCRIPTION_AMOUNT_COLLEGE
    context["SUBSCRIPTION_INSTITUTE_TYPES"] = settings.SUBSCRIPTION_INSTITUTE_TYPES

    template = 'spoken/templates/subscription.html'
    
    # Get user's past transactions
    if user.is_authenticated:        
        # Get subscriptions for this user - try multiple matching strategies
        # since existing data might not have user field properly set
        user_subscriptions = AcademicSubscription.objects.filter(
            Q(user=user) | Q(email=user.email)
        ).select_related('transaction').prefetch_related('academic_details__academic').order_by('-created')
        
        # Prepare transaction data for template
        transactions = []
        for subscription in user_subscriptions:
            # Get academic details for this subscription
            academic_details = subscription.academic_details.all()
            
            if academic_details.exists():
                for detail in academic_details:
                    transaction_data = {
                        'payment_date': subscription.created.date(),
                        'subscription_end_date': detail.subscription_end_date,
                        'institute_name': detail.academic.institution_name,
                        'gst_number': detail.gst_number or 'N/A',
                    }
                    
                    # Add transaction details if available
                    if subscription.transaction:
                        transaction_data.update({
                            'transaction_id': subscription.transaction.transaction_id or subscription.transaction.order_id,
                            'order_status': subscription.transaction.order_status or 'PENDING'
                        })
                    else:
                        transaction_data.update({
                            'transaction_id': 'N/A',
                            'order_status': 'NO_TRANSACTION'
                        })
                    
                    transactions.append(transaction_data)
        
        context['user_transactions'] = transactions
    
    if request.method == 'GET':
        form = AcademicSubscriptionForm(user=user)
        context['form'] = form
        
        return render(request, template, context=context)
    if request.method == 'POST':
        form = AcademicSubscriptionForm(request.POST, user=user)
        context['form'] = form
        if form.is_valid():
            academic = form.cleaned_data.get('institute')
            expiry_date = date.today() + timedelta(days=365)
            state = form.cleaned_data.get('state')
            subscription_amount = 0

            total_academic_centers = len(academic)

            for ac in academic:
                if ac.institution_type_id in settings.SUBSCRIPTION_INSTITUTE_TYPES:
                    subscription_amount += settings.SUBSCRIPTION_AMOUNT_COLLEGE
                else:
                    subscription_amount += settings.SUBSCRIPTION_AMOUNT
            email = form.cleaned_data.get('email')
            data = {
                'user': user,  # Add the user to link subscription to logged-in user
                'name': form.cleaned_data.get('name'),
                'email': form.cleaned_data.get('email'),
                'phone': form.cleaned_data.get('phone'),
                'state_id': state.id,
                'subscription_amount': subscription_amount,
                'subscription_days': 365,
                'expiry_date': expiry_date,
                'subscription_start_date': date.today(),
                'num_academic_center': total_academic_centers
            }
            subscription = AcademicSubscription.objects.create(**data)

            for ac in academic:
                gst_no = request.POST.get(f"gst_no_{ac.id}")
                gst_name = request.POST.get(f"gst_name_{ac.id}")
                if ac.institution_type_id in settings.SUBSCRIPTION_INSTITUTE_TYPES:
                    amount = settings.SUBSCRIPTION_AMOUNT_COLLEGE
                else:
                    amount = settings.SUBSCRIPTION_AMOUNT

                AcademicSubscriptionDetail.objects.create(
                    subscription=subscription,
                    academic=ac,
                    subscription_end_date=expiry_date,
                    gst_number=gst_no.strip() if gst_no else None,
                    gst_name=gst_name.strip() if gst_name else None,
                )

        else:
            messages.add_message(request, messages.ERROR, "Please see below errors.")
            return render(request, template, context=context)
        # Initiate hdfc session api
        headers = get_request_headers(email)
        data['state'] = state.name
        payload = get_session_payload(request, email, data, academic)
        try:
            response = requests.post(settings.HDFC_API_URL, json=payload, headers=headers)
            response_data = response.json()
        except requests.exceptions.RequestException as e:
            messages.add_message(request, messages.ERROR, "An error occurred. Please try later")
            return render(request, template, context=context)
        if response.status_code == 200:
            payment_links = response_data.get("payment_links", {})
            payment_link = payment_links.get("web")
            if not payment_link:
                messages.error(request, "Payment link is missing. Please contact support.")
                return render(request, template, context=context)
            transaction = save_hdfc_session_data(response_data)
            subscription.transaction = transaction
            subscription.save()
            return redirect(payment_link)
        else:
            transaction = save_hdfc_session_error(response_data, subscription_amount)
            subscription.transaction = transaction
            subscription.save()
            messages.add_message(request, messages.ERROR, "An error occurred. Please try later") 
        return render(request, template, context=context)
    

@csrf_exempt
def payment_callback(request):
    logger.warning("payment_callback triggered: Method=%s, POST=%s", request.method, request.POST)
    context = {}
    status_template = 'spoken/templates/payment_status.html'
    order_id = request.POST.get('order_id')
    if not order_id:
        logger.error("payment_callback: Missing order_id in POST data")
        raise Http404
    
    try:
        ac_sub = AcademicSubscription.objects.get(transaction__order_id=order_id)
        logger.warning("payment_callback: Found AcademicSubscription (id=%s, email=%s, subscription_amount=%s) for order_id=%s", ac_sub.id, ac_sub.email, ac_sub.subscription_amount, order_id)
    except AcademicSubscription.DoesNotExist:
        logger.error("payment_callback: No AcademicSubscription found for order_id=%s", order_id)
        context['status'] = 'FAILED'
        return render(request, status_template, context=context)
    except AcademicSubscription.MultipleObjectsReturned:
        logger.error("payment_callback: Multiple AcademicSubscriptions found for order_id=%s", order_id)
        context['status'] = 'FAILED'
        return render(request, status_template, context=context)

    context['order_id'] = order_id
    try:
        order_status_url = f"{settings.ORDER_STATUS_URL}{order_id}"
        # order status api
        headers = get_request_headers(ac_sub.email)
        logger.warning("payment_callback: Fetching order status from %s, headers=%s", order_status_url, headers)
        try:
            response = requests.get(order_status_url, headers=headers)
            response_data = response.json()
            logger.warning("payment_callback: Response status_code=%s, response_data=%s", response.status_code, response_data)
        except requests.exceptions.RequestException as e:
            logger.exception("payment_callback: RequestException during order status API call")
            context['status'] = 'FAILED'
            return render(request, status_template, context=context)
        except Exception as e:
            logger.exception("payment_callback: Exception parsing JSON response from order status API")
            context['status'] = 'FAILED'
            return render(request, status_template, context=context)

        if response.status_code == 200:
            verified = verify_hmac_signature(request.POST)
            logger.warning("payment_callback: HMAC signature verified=%s", verified)
            if not verified:
                logger.error("payment_callback: HMAC signature verification failed")
                context['status'] = 'FAILED'
                return render(request, status_template, context=context)
            
            logger.warning("payment_callback: calling save_hdfc_success_data")
            save_hdfc_success_data(order_id, response_data)
            
            context['data'] = get_display_transaction_details(response_data)
            order_status = response_data.get('status', '')
            amount = response_data.get('amount', '')
            logger.warning("payment_callback: status=%s, amount=%s, expected_amount=%s", order_status, amount, ac_sub.subscription_amount)
            
            if order_status == 'CHARGED':
                try:
                    amount_decimal = Decimal(str(amount))
                except InvalidOperation:
                    logger.exception("payment_callback: InvalidOperation converting amount '%s' to Decimal", amount)
                    context['status'] = 'FAILED'
                    return render(request, status_template, context=context)
                if amount_decimal == ac_sub.subscription_amount:
                    logger.warning("payment_callback: status updated to CHARGED successfully")
                    context['status'] = 'CHARGED'
                else:
                    logger.error("payment_callback: Amount mismatch. Expected=%s, Got=%s", ac_sub.subscription_amount, amount_decimal)
                    context['status'] = 'FAILED'
            elif order_status == 'PENDING_VBV' or order_status == 'AUTHORIZING': #This is a non-terminal transaction status. Show pending screen/polling
                logger.warning("payment_callback: Status is pending/authorizing (%s)", order_status)
                context['status'] = 'PENDING'
            else:
                logger.warning("payment_callback: Status is failed/other (%s)", order_status)
                context['status'] = 'FAILED'
            return render(request, status_template, context=context)
        else:
            logger.error("payment_callback: Order status API returned status_code=%s, calling save_hdfc_error_data", response.status_code)
            save_hdfc_error_data(order_id, response_data)  
            context['status'] = 'FAILED'
    except Exception as e:
        logger.exception("payment_callback: Unexpected exception in callback")
        context['status'] = 'FAILED'
    return render(request, status_template, context=context) # return to payment page site # return to payment page site


@csrf_exempt
def check_payment_status(request, order_id):
    """
    API endpoint for frontend to check payment status.
    This triggers backend polling.
    """
    sub = AcademicSubscription.objects.get(transaction__order_id=order_id)
    amount = sub.subscription_amount
    email = sub.email
    result = poll_payment_status(order_id, email, amount)
    return JsonResponse(result)


def swayam(request):
    # swayam plus page view
    if request.method == 'POST':
        from swayam.models import SwayamTracking
        option = request.POST.get('swayam_source_text') or request.POST.get('swayam_source') or ''
        is_logged_in = False
        user = None
        if hasattr(request, 'user') and request.user:
            is_logged_in = request.user.is_authenticated() if callable(request.user.is_authenticated) else bool(request.user.is_authenticated)
            if is_logged_in:
                user = request.user

        roles = []
        academic_center = None
        if user:
            if is_organiser_insti_subscribed(user):
                roles.append('organizer')
            if is_student_insti_subscribed(user):
                roles.append('student')

            try:
                from events.models import Organiser
                org = Organiser.objects.filter(user=user).select_related('academic').first()
                if org and org.academic:
                    academic_center = org.academic
            except Exception:
                pass

            if not academic_center:
                try:
                    from events.models import StudentMaster
                    sm = StudentMaster.objects.filter(student__user=user).select_related('batch__academic').first()
                    if sm and sm.batch and sm.batch.academic:
                        academic_center = sm.batch.academic
                except Exception:
                    pass

        SwayamTracking.objects.create(
            user=user,
            academic_center=academic_center,
            dropdown_option=option,
            is_logged_in=is_logged_in,
            is_subscribed_institution=bool(roles),
            roles=", ".join(roles)
        )
        return JsonResponse({'status': 'success'})

    context = {
        'video_url': SWAYAM_VIDEO_URL,
        'registration_url': SWAYAM_REGISTRATION_URL,
    }
    return render(request, 'spoken/templates/swayam.html', context)


def swayam_course(request):
    foss_param = request.GET.get('id') or request.GET.get('foss_id') or request.GET.get('foss') or request.GET.get('search_foss') or ''
    foss_obj = None
    foss_id = None

    if foss_param:
        foss_param_str = str(foss_param).strip()
        if foss_param_str.isdigit():
            foss_obj = FossCategory.objects.filter(id=int(foss_param_str)).first()
            if foss_obj:
                foss_id = foss_obj.id
            else:
                foss_id = int(foss_param_str)
        else:
            foss_obj = FossCategory.objects.filter(foss__iexact=foss_param_str).first()
            if not foss_obj:
                foss_obj = FossCategory.objects.filter(foss__icontains=foss_param_str).first()
            if foss_obj:
                foss_id = foss_obj.id

    from swayam.utils import is_swayam_foss
    swayam_foss_flag = False
    if foss_obj:
        swayam_foss_flag = is_swayam_foss(foss_obj)
    elif foss_id:
        swayam_foss_flag = is_swayam_foss(foss_id)

    # tutorial search link using foss id
    tutorial_url = ''
    if foss_id:
        tutorial_url = f"/tutorial-search/?search_foss={foss_id}&search_language=English"

    raw_video_path = SWAYAM_COURSE_VIDEO_PATH or SWAYAM_VIDEO_PATH
    if str(raw_video_path).startswith(('http://', 'https://', '/')):
        video_url = str(raw_video_path)
    else:
        media_url = getattr(settings, 'MEDIA_URL', '/media/')
        if not media_url.endswith('/'):
            media_url += '/'
        video_url = media_url + str(raw_video_path).lstrip('/')

    is_video_file = bool(re.search(r'\.(mp4|webm|ogg)($|\?)', video_url, re.I))

    # spoken social url
    social_url = SPOKEN_SOCIAL_URL

    # instruction sheet file 
    instruction_content = ''
    instruction_file_url = ''
    if SWAYAM_INSTRUCTION_FILE:
        file_path = os.path.join(settings.MEDIA_ROOT, SWAYAM_INSTRUCTION_FILE)
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    instruction_content = f.read()
            except Exception:
                pass
        media_url = getattr(settings, 'MEDIA_URL', '/media/')
        if not media_url.endswith('/'):
            media_url += '/'
        instruction_file_url = media_url + SWAYAM_INSTRUCTION_FILE.lstrip('/')

    context = {
        'video_url': video_url,
        'video_path': raw_video_path,
        'is_video_file': is_video_file,
        'tutorial_url': tutorial_url,
        'social_url': social_url,
        'foss': foss_obj,
        'foss_id': foss_id,
        'foss_name': foss_obj.foss if foss_obj else '',
        'is_swayam_foss': swayam_foss_flag,
        'is_swayam': swayam_foss_flag,
        'instruction_content': instruction_content,
        'instruction_file_url': instruction_file_url,
    }
    return render(request, 'spoken/templates/swayam_course.html', context)