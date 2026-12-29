from builtins import str
from builtins import range
from builtins import object
from django.shortcuts import render
import time
from datetime import datetime
from datetime import date 
from datetime import timedelta
import re
from django.conf import settings
from rq import Queue
import os

from config import TARGET, CHANNEL_ID, CHANNEL_KEY, EXCLUDE_FROM_STP
# Create your views here.
from django.views.generic import View, ListView, DetailView
from django.views.generic.edit import CreateView, UpdateView, DeleteView
from events.models import *
from donate.models import *
from training.models import *
from events.filters import TrainingRequestFilter, PaymentVerificationFilter
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError
from django.utils.decorators import method_decorator
from events.decorators import group_required
from django.utils import timezone
from training.views import add_Academic_key
from events.events_email import send_email
from events.receipt_service import (
    generate_payment_receipt_pdf,
    generate_letter_of_association_pdf,
    generate_letter_of_completion_pdf,
    generate_letter_of_appreciation_pdf
)
from events import display
from events.forms import StudentBatchForm, TrainingRequestForm, \
    TrainingRequestEditForm, CourseMapForm, SingleTrainingForm, \
    OrganiserFeedbackForm,STWorkshopFeedbackForm,STWorkshopFeedbackFormPre,STWorkshopFeedbackFormPost,LearnDrupalFeedbackForm, LatexWorkshopFileUploadForm, UserForm, \
    SingleTrainingEditForm,TrainingManagerForm, MoodleMappingForm

from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render, redirect
from django.core.validators import validate_email
from django.contrib.auth.models import Group, User
from django.template import RequestContext
from django.views.decorators.csrf import csrf_exempt
from django.middleware import csrf
from django.views.decorators.csrf import csrf_protect
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied
from creation.models import FossAvailableForWorkshop
import csv
from cms.sortable import *
from django.contrib import messages
from django.template import RequestContext, loader
from mdldjango.get_or_create_participant import get_or_create_participant
from django.contrib.auth.decorators import login_required
from mdldjango.models import MdlUser, MdlQuizGrades
from django.contrib.auth.mixins import UserPassesTestMixin
from events.formsv2 import StudentGradeFilterForm, AcademicPaymentStatusForm, OrganiserAcademicPaymentStatusForm
from django.views.generic import FormView
from django.shortcuts import get_object_or_404


#pdf generate
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, landscape, A4
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_CENTER
from pypdf import PdfWriter, PdfReader
from events.certificates import add_text, read_pdf
from events.views import get_page, is_organiser
from io import BytesIO
from django.db.models import Q, Prefetch, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce
from cron import TOPPER_QUEUE, REDIS_CLIENT, DEFAULT_QUEUE
import uuid 
from django.core.cache import caches
from rq.job import Job
from rq import Worker
# import helpers
from events.views import is_organiser, is_invigilator, is_resource_person, is_administrator, is_accountexecutive
from events.helpers import get_prev_semester_duration, get_updated_form
from cron.tasks import async_filter_student_grades, filter_student_grades, topper_job_id
from spoken.config import TOPPER_WORKER_STATUS
from django.db import connection, connections
from donate.utils import send_transaction_email
from .certificates import *
from training.views import SortableHeader
from cms.management.commands.populate_subscription_data import update_subscription, get_users_from_acad

from spoken.config import BASIC_LEVEL_INSTITUTIONS
from spoken.config import WGF_INSTITUTIONS
import logging
import traceback

logger = logging.getLogger(__name__)

class JSONResponseMixin(object):
  """
  A mixin that can be used to render a JSON response.
  """
  def render_to_json_response(self, context, **response_kwargs):
    """
    Returns a JSON response, transforming 'context' to make the payload.
    """
    return JsonResponse(
        self.get_data(context),
        **response_kwargs
    )

  def get_data(self, context):
    """
    Returns an object that will be serialized as JSON by json.dumps().
    """
    # Note: This is *EXTREMELY* naive; in reality, you'll need
    # to do much more complex handling to ensure that arbitrary
    # objects -- such as Django model instances or querysets
    # -- can be serialized as JSON.
    return context


class MoodleDataListView(ListView):
  paginate_by = 50
  context_object_name = 'collection'
  template_name = None
  page_title = None
  page_heading = None

  def dispatch(self, *args, **kwargs):
    return super(MoodleDataListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(MoodleDataListView, self).get_context_data(**kwargs)
    context['page_title'] = self.page_title
    context['page_heading'] = self.page_heading
    return context


class ILWMoodleDataListView(MoodleDataListView):
  model = ILWFossMdlCourses
  template_name = 'moodle_data_list.html'
  page_title = 'ILW Moodle Data'
  page_heading = 'ILW Moodle Data'

  def get_queryset(self):
    return ILWFossMdlCourses.objects.select_related('foss', 'testfoss').order_by('foss__foss')

  def get_context_data(self, **kwargs):
    context = super(ILWMoodleDataListView, self).get_context_data(**kwargs)
    context['show_testfoss'] = True
    context['show_language_level'] = False
    return context


class EventMoodleDataListView(MoodleDataListView):
  model = FossMdlCourses
  template_name = 'moodle_data_list.html'
  page_title = 'STP Moodle Data'
  page_heading = 'STP Moodle Data'

  def get_queryset(self):
    return FossMdlCourses.objects.select_related('foss', 'language', 'level').order_by('foss__foss')

  def get_context_data(self, **kwargs):
    context = super(EventMoodleDataListView, self).get_context_data(**kwargs)
    context['show_testfoss'] = False
    context['show_language_level'] = True
    return context

# This class is to display the taining planner details of that organiser on main page of STP.
def count_rows(queryset, field):
  """Count related rows in a subquery: joining two lists in one query multiplies the rows and is very slow."""
  counted = queryset.order_by().values(field).annotate(n=Count('pk')).values('n')
  return Coalesce(Subquery(counted, output_field=IntegerField()), 0)

class TrainingPlannerListView(ListView):
  queryset = None
  paginate_by = 20
  user = None
  template_name = None

  def get_queryset(self):
    organiser = self.request.user.organiser
    training_qs = (
      TrainingRequest.objects.exclude(Q(participants=0) & Q(status=1)).annotate(
        attend_count=count_rows(TrainingAttend.objects.filter(training=OuterRef('pk')), 'training'),
        student_master_count=count_rows(StudentMaster.objects.filter(batch=OuterRef('batch')), 'batch')
      ).select_related('department', 'batch','course__course', 'course__foss','course')
    )
    training_no_attend_qs = (
      TrainingRequest.objects.filter(participants=0, status__in=[0,1]).annotate(
        attend_count=count_rows(TrainingAttend.objects.filter(training=OuterRef('pk')), 'training')
      ).select_related('department', 'batch','course__course', 'course__foss','course')
    )
    qs = TrainingPlanner.objects.filter(
        organiser_id = organiser.id,
        academic_id = organiser.academic.id,
      ).order_by('-year').prefetch_related(
        Prefetch(
          'requests',
          queryset=training_qs,
          to_attr='prefetched_requests'
        ),
         Prefetch(
          'requests',
          queryset=training_no_attend_qs,
          to_attr='prefetched_requests_no_attend'
        )
      ).select_related('semester')
    return qs
  
  @method_decorator(group_required("Organiser"))
  # following function is only applicable to organiser login
  def dispatch(self, *args, **kwargs):
    self.user = self.request.user
    self.get_current_planner()
    
    return super(TrainingPlannerListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    # Call the base implementation first to get a context
    context = super(TrainingPlannerListView, self).get_context_data(**kwargs)
    # Add in a QuerySet of all the books
    context['current_planner'] = self.get_current_planner()
    context['next_planner'] = self.get_next_planner(context['current_planner'])
    return context

  #def get(self, request):
  #  return render(request, self.template_name)

  def post(self, request):
    return HttpResponse('Post')

  def is_even_sem(self, month):
    # 0 => odd sem, 1 => even sem
    if month > 6 and month < 13:
      return 0
    return 1

  def get_year(self, sem, year):
    if sem:
      return year - 1
    return year

  def get_semester(self, sem):
    return Semester.objects.get(even=sem)

  def get_current_planner(self):
    now = datetime.datetime.now()
    sem = self.is_even_sem(now.month)
    year = self.get_year(sem, now.year)
    try:
      return TrainingPlanner.objects.get(year=year, semester__even=sem, \
        academic=self.user.organiser.academic, organiser=self.user.organiser)
    except ObjectDoesNotExist:
      return TrainingPlanner.objects.create(year=year, \
        semester=self.get_semester(sem), academic=self.user.organiser.academic,\
          organiser=self.user.organiser)
    except Exception as e:
      print(e)
    return False
  def get_next_planner(self, current_planner):
    year = int(current_planner.year)
    even = True
    if current_planner.semester.even:
      year = year + 1
      even = False
    sem = self.get_semester(even)
    try:
      next_planner = TrainingPlanner.objects.get(year=year, semester=sem, \
        academic=self.user.organiser.academic, organiser=self.user.organiser)
      return next_planner
    except ObjectDoesNotExist:
      return TrainingPlanner.objects.create(year=year, \
        semester=sem, academic=self.user.organiser.academic, \
        organiser=self.user.organiser)
    except Exception as e:
      print(e)
    return False
  

@csrf_exempt
def get_language_level_option(request):
    """
    AJAX endpoint that returns HTML for language and level <option> tags.
    - For School, NGO, Eka Vidyalaya → include Basic + other levels.
    - For all others → exclude Basic.
    """
    data = {'fossmdl': ''}
    try:
        foss_category = request.POST.get('foss_category', '').strip()
        course_id = request.POST.get('course_id', '').strip()
        batch_id = request.POST.get('batch_id', '').strip()
        if foss_category != '1':
            return JsonResponse(data)
        fmdl_options = ''
        include_basic = False
        if batch_id:
            try:
                batch = StudentBatch.objects.get(id=batch_id)
                inst_type_id = batch.academic.institution_type.id
                if inst_type_id in BASIC_LEVEL_INSTITUTIONS:
                    include_basic = True
            except StudentBatch.DoesNotExist:
                pass
        if course_id:
            cm = CourseMap.objects.get(id=course_id)
            fmdl = FossMdlCourses.objects.filter(foss_id=cm.foss_id)
            for item in fmdl:
                item_name = str(item).strip().lower()
                if not include_basic and "basic" in item_name:
                    continue
                fmdl_options += f'<option value="{item.id}">{item}</option>'

        data['fossmdl'] = fmdl_options
        return JsonResponse(data)

    except Exception as e:
        print(f"\033[91m Exception in get_language_level_option: {e} \033[0m")
        return JsonResponse(data)
    
class StudentBatchCreateView(CreateView):
  form_class = None
  template_name = None
  user = None
  batch = None
  organiser = None

  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    if 'bid' in kwargs:
      sb = StudentBatch.objects.filter(pk=kwargs['bid'])
      if sb.exists():
        self.batch = sb.first()
    return super(StudentBatchCreateView, self).dispatch(*args, **kwargs)

  #def get_form_kwargs(self):
  #  kwargs = super(StudentBatchCreateView, self).get_form_kwargs()
  #  kwargs.update({'user' : self.request.user})
  #  return kwargs

  def get_context_data(self, **kwargs):
    context = super(StudentBatchCreateView, self).get_context_data(**kwargs)
    if self.batch:
      existing_student = Student.objects.filter(
        id__in=StudentMaster.objects.filter(
          batch_id=self.batch.id,
          moved=False
        ).values_list(
          'student_id'
        )
      ).select_related('user')
      context['batch'] = self.batch
      context['existing_student'] = existing_student
    return context

  def post(self, request, *args, **kwargs):
    self.object = None
    self.user = request.user
    form_class = self.get_form_class()
    form = self.get_form(form_class)
    if form.is_valid():
      return self.form_valid(form)
    else:
      return self.form_invalid(form)

  def form_valid(self, form, **kwargs):
    form_data = form.save(commit=False)
    form_data.academic = self.user.organiser.academic
    self.organiser = self.user.organiser
    form_data.organiser = self.user.organiser
    studentcount = 0
    logger.info( "[MASTER_BATCH] Upload started | user_id=%s | organiser_id=%s",self.request.user.id,self.organiser.id)

    if 'bid' in self.kwargs:
      try:
        form_data = StudentBatch.objects.get(pk=self.kwargs['bid'])
      except StudentBatch.DoesNotExist:
        logger.error("[MASTER_BATCH] Invalid batch ID: %s", self.kwargs['bid'])
        messages.error(self.request, 'Invalid Batch Id')
        return self.form_invalid(form)
      studentcount = form_data.stcount
      if studentcount >= 500 :
        logger.warning("[MASTER_BATCH] Batch limit reached | batch_id=%s", form_data.id)
        messages.error(self.request, 'Can not add more than 500 students in one batch.')
        return self.form_invalid(form)
    else:
      # new MB
      # one organiser for one department
      # It will check only the new department batch upload
      # Will allow to upload if organiser already having batch for that department

      department = StudentBatch.objects.filter(department=form.cleaned_data['department'],year=form.cleaned_data['year'], academic=self.user.organiser.academic )
      this_organiser_dept = department.filter(organiser=self.request.user.organiser);

      if not this_organiser_dept.exists() and department.exists():
        logger.warning("[MASTER_BATCH] Department already assigned to another organiser")
        messages.error(self.request, "%s department is already assigened to organiser %s in your College." % (form.cleaned_data['department'], department.first().organiser))
        return self.form_invalid(form)
      form_data.save()
      batch_name = StudentBatch.objects.get(pk=form_data.id).create_batch_name()
    logger.info("[MASTER_BATCH] Processing CSV | batch_id=%s | existing_count=%s",form_data.id,studentcount)

    # StudentBatch.objects.get(pk=batch_id).update_student_count()
      
    try:
          skipped, error, warning, write_flag = self.csv_email_validate(form.cleaned_data['csv_file'],form_data.id,studentcount)
          logger.info("[MASTER_BATCH] Upload processing completed | batch_id=%s | skipped=%s | errors=%s | warnings=%s | write_flag=%s",form_data.id,len(skipped),len(error),len(warning),write_flag)
    except Exception:
          logger.exception("[MASTER_BATCH] CSV processing failed | batch_id=%s", form_data.id)
          raise
    context = {'error': error, 'warning': warning, 'batch': form_data}
    if error or warning:
      return render(self.request, self.template_name, context)
    logger.info("[MASTER_BATCH] Upload finished successfully | batch_id=%s", form_data.id)
    return HttpResponseRedirect('/software-training/student-batch/%s/new/' % str(form_data.id))

  def email_validator(self, email):
    if email and email.strip():
      email = email.strip().lower()
      try:
        validate_email(email)
        return True
      except:
        pass
    return False

  def get_student(self, email):
    if email and email.strip():
      email = email.strip().lower()
      try:
        student = Student.objects.get(user__email=email)
        return student
      except ObjectDoesNotExist:
        pass
    return False

  def create_student(self, fname, lname, email, gender):
    # check params for empty/None
    if not fname or not lname or not email or not gender:
      logger.warning("[MASTER_BATCH] Missing student details | email=%s", email)
      return False
    user = None
    fname = fname.strip().upper()
    lname = lname.strip().upper()
    email = email.strip().lower()
    gender = gender.strip().lower()
    # check stripped params for non-empty
    if fname and lname and email and gender:
      if gender == 'male' or gender == 'm':
        gender = 'Male'
      else:
        gender = 'Female'
      try:
        user = User.objects.get(email = email)
        logger.info("[MASTER_BATCH] Existing Django user found | email=%s | user_id=%s | is_active=%s",email, user.id, user.is_active)
      except ObjectDoesNotExist:
        user = User.objects.create_user(username=email,email=email,password=None)
        user.is_active = False
        logger.info("[MASTER_BATCH] New Django user created | email=%s | user_id=%s", email, user.id)
      if user:
        user.first_name = fname
        user.last_name = lname
        user.save()
        try:
          student_group = Group.objects.get(name = 'Student')
          user.groups.add(student_group)
        except:
          logger.exception("[MASTER_BATCH] Failed to assign Student group | email=%s", email)

        student = Student.objects.create(user = user, gender = gender)
        logger.info("[MASTER_BATCH] Student record created | email=%s | student_id=%s | user_active=%s",email, student.id, user.is_active)
        try:
            logger.info("[MASTER_BATCH] Calling get_or_create_participant | email=%s | category=0", email)
            result = get_or_create_participant(self.organiser, fname, lname, gender, email, 0)
            logger.info("[MASTER_BATCH] get_or_create_participant returned | email=%s | result=%s",email, result)

        except Exception:
            logger.exception("[MASTER_BATCH] get_or_create_participant failed | email=%s",email)
            raise
        return student
    return False

  def csv_email_validate(self, file_data, batch_id , studentcount):
    skipped = []
    error = []
    warning = []
    write_flag = False
    stu_row_count = 0
    try:
      rowcsv = csv.reader(file_data, delimiter=',', quotechar='|')
      rowcount = len(list(rowcsv))
      gencount = studentcount + rowcount
      if rowcount > 500:
        messages.warning(self.request, "MB will accept only 500 students, if number is more than 500, divide the batch and upload under different departments eg. Chemistry1 & Chemistry2")
      if gencount > 500:
        messages.warning(self.request, "Total number of students per Master Batch exceeding. Masterbatch can accept maximum 500 students.")
      else :
        csvdata = csv.reader(file_data, delimiter=',', quotechar='|')
        for row in csvdata:
          stu_row_count = stu_row_count+1
          logger.info("[MASTER_BATCH] Processing CSV row | row=%s | email=%s",stu_row_count,row[2].strip().lower() if len(row) > 2 else "MISSING")
          if len(row) < 4:
            skipped.append(row)
            continue
          if not self.email_validator(row[2]):
            error.append(row)
            continue
          student = self.get_student(row[2])
          logger.info("[MASTER_BATCH] Student lookup | row=%s | email=%s | student_exists=%s",stu_row_count,row[2].strip().lower(),bool(student))
          if not student:
            student = self.create_student(row[0], row[1], row[2], row[3])
            logger.info("[MASTER_BATCH] Student processing result | row=%s | email=%s | student_found_or_created=%s",stu_row_count,row[2].strip().lower(),bool(student))
          if student:
            try:
              smrec = StudentMaster.objects.get(student=student, moved=False)
              if int(batch_id) == int(smrec.batch_id):
                row.append('Already exists in this batch.')
              else:
                row.append('Already exists in %s, %s' % (smrec.batch, smrec.batch.academic))
              warning.append(row)
              continue
            except ObjectDoesNotExist:
              StudentMaster.objects.create(student=student, batch_id=batch_id)
              write_flag = True

        StudentBatch.objects.get(pk=batch_id).update_student_count()
    except Exception:
        logger.exception("[MASTER_BATCH] CSV validation exception | batch_id=%s", batch_id)
        messages.warning(self.request,"The file you uploaded is not a valid CSV file, please add a valid CSV file")
    return skipped, error, warning, write_flag

class StudentBatchUpdateView(UpdateView):
    model = StudentBatch
    success_url = "/software-training/student-batch/"
    sb = None
    @method_decorator(group_required("Organiser"))
    def dispatch(self, *args, **kwargs):
      self.sb = StudentBatch.objects.get(pk=kwargs['pk'])
      return super(StudentBatchUpdateView, self).dispatch(*args, **kwargs)

    def get_context_data(self, **kwargs):
      context = super(StudentBatchUpdateView, self).get_context_data(**kwargs)
      context['sb'] = self.sb
      return context

    def form_valid(self, form, **kwargs):
      try:
        if str(self.sb.year) == str(form.cleaned_data['year']) and str(self.sb.department) == str(form.cleaned_data['department']):
          return HttpResponseRedirect(self.success_url)
        print('****************',form.cleaned_data['year'], self.request.user.organiser.academic.id)
        print('****************',str(form.cleaned_data['department']))

        sb = StudentBatch.objects.filter(~Q(organiser_id=self.request.user.organiser.id),
          department=form.cleaned_data['department'],
          year = form.cleaned_data['year'],          
          academic_id=self.request.user.organiser.academic.id
        )
        print(sb)
        if sb:
          messages.warning(self.request, "%s - %s Batch is already chosen by another Organiser in your College." % (sb.department, sb.year))
          return self.form_invalid(form)
        form.save()
        batch_name = StudentBatch.objects.get(pk=self.sb.id).create_batch_name()


      except:
        pass
      return HttpResponseRedirect(self.success_url)

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class StudentBatchYearUpdateView(UpdateView):
    model = StudentBatch
    success_url = "/software-training/student-batch/"

class StudentBatchListView(ListView):
  queryset = StudentBatch.objects.none()
  paginate_by = 20
  template_name = ""
  header = None
  raw_get_data = None
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    self.queryset = StudentBatch.objects.filter(academic_id=self.request.user.organiser.academic_id).select_related(
      'academic', 'department', 'organiser', 'organiser__user').annotate(
        batch_count = Count('studentmasters')
      )
    self.header = {
      1: SortableHeader('#', False),
      2: SortableHeader('batch_name', True, 'Batch Name'),
      3: SortableHeader('academic', True, 'Institution'),
      4: SortableHeader('department', True, 'Department'),
      5: SortableHeader('year', True, 'Year'),
      6: SortableHeader('stcount', True, 'Student Count'),
      7: SortableHeader('', False, ''),
    }
    self.raw_get_data = self.request.GET.get('o', None)
    self.queryset = get_sorted_list(self.request, self.queryset, self.header, self.raw_get_data)
    return super(StudentBatchListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(StudentBatchListView, self).get_context_data(**kwargs)
    context['header'] = self.header
    context['ordering'] = get_field_index(self.raw_get_data)
    return context

class StudentListView(ListView):
  queryset = Student.objects.none()
  paginate_by = 30
  template_name = None
  batch = None
  header = None
  raw_get_data = None
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    self.batch = StudentBatch.objects.filter(pk=kwargs['bid'])
    if not self.batch.exists():
      return HttpResponseRedirect('/student-batch')
    self.batch = self.batch.first()
    self.header = {
        1: SortableHeader('#', False),
        2: SortableHeader('Edit', False),
        3: SortableHeader('', False, 'Department'),
        4: SortableHeader('', False, 'Year'),
        5: SortableHeader('user__first_name', True, 'First Name'),
        6: SortableHeader('user__last_name', True, 'Last Name'),
        7: SortableHeader('user__email', True, 'Email'),
        8: SortableHeader('gender', True, 'Gender'),
        9: SortableHeader('', False, 'Status'),
        10: SortableHeader('', False, ''),
    }
    self.queryset = Student.objects.filter(
      id__in = StudentMaster.objects.filter(
        batch_id=self.batch.id,
        moved=False
      ).values_list(
        'student'
      )
    ).select_related('user')
    self.raw_get_data = self.request.GET.get('o', None)
    self.queryset = get_sorted_list(self.request, self.queryset, self.header, self.raw_get_data)
    return super(StudentListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(StudentListView, self).get_context_data(**kwargs)
    context['header'] = self.header
    context['ordering'] = get_field_index(self.raw_get_data)
    context['batch'] = self.batch
    return context

class TrainingRequestCreateView(CreateView):
  form_class = TrainingRequestForm
  template_name = None
  user = None
  tpid = None

  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    if not StudentBatch.objects.filter(academic=self.request.user.organiser.academic).exists():
        messages.warning(self.request, 'Please upload the master batch.')
        return HttpResponseRedirect("/software-training/training-planner")

    if 'tpid' in self.kwargs:
      self.tpid = self.kwargs['tpid']
      training_planner = TrainingPlanner.objects.filter(pk=self.tpid, organiser_id = self.request.user.organiser.id)
      if not training_planner.exists():
        # message say Not found
        messages.warning(self.request, 'Invalid Training Planner ID passed')
        return HttpResponseRedirect("/software-training/training-planner")
      else:
        training_planner = training_planner.first()
        if not training_planner.is_current_planner() and not training_planner.is_next_planner():
          messages.warning(self.request, 'Selected Training Planner is already expired')
          return HttpResponseRedirect("/software-training/training-planner")
    return super(TrainingRequestCreateView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(TrainingRequestCreateView, self).get_context_data(**kwargs)
    context['training_planner_id'] = self.tpid
    context['tp'] = TrainingPlanner.objects.filter(pk=self.tpid, organiser_id = self.request.user.organiser.id)[0]
    context['is_technical_team'] = self.request.user.groups.filter(name="Technical-Team").exists()
    return context

  def get_form_kwargs(self):
    kwargs = super(TrainingRequestCreateView, self).get_form_kwargs()
    kwargs.update({'user' : self.request.user})
    username = self.request.user
    if username.organiser.academic.institution_type.id == 5 or username.organiser.academic.institution_type.id == 13 or username.organiser.academic.institution_type.id == 15:
        kwargs.update({'course_type' :(('', '---------'), (0, 'Software Course outside lab hours'), (1, 'Software Course mapped in lab hours'), (2, ' Software Course unmapped in lab hours'), (3, ' EduEasy Software')) })
    else:
        kwargs.update({'course_type' :(('', '---------'), (0, 'Software Course outside lab hours'), (1, 'Software Course mapped in lab hours'), (2, ' Software Course unmapped in lab hours')) })

    return kwargs

  def post(self, request, *args, **kwargs):
    self.object = None
    self.user = request.user
    form_class = self.get_form_class()
    form = self.get_form(form_class)
    if form.is_valid():
      return self.form_valid(form)
    else:
      return self.form_invalid(form)

  def form_valid(self, form, **kwargs):
    # Check if all student participate in selected foss
    try:
      form_data = form.save(commit=False)
      sb = StudentBatch.objects.get(pk=form_data.batch.id)
      if sb.student_count():
        training_planner = TrainingPlanner.objects.get(pk=self.tpid)
        # checking if requested batch already have training request in requsted course
        is_batch_has_course = TrainingRequest.objects.filter(
          batch_id = form_data.batch.id,
          course_id = form_data.course.id,
          training_planner_id = training_planner.id
        ).count()
        if is_batch_has_course:
          messages.error(self.request, 'This "%s" already taken/requested the selected "%s" course in current semester.' % (form_data.batch, form_data.course))
          return self.form_invalid(form)
        # Check if course is full for this semester
        if form_data.department.id == 24:
          if training_planner.is_school_full(form_data.department.id, form_data.batch.id):
            messages.error(self.request, 'No. of training requests exceeded for this semester.')
            return self.form_invalid(form)
        else:
          if training_planner.is_full(form_data.department.id, form_data.batch.id):
            messages.error(self.request, 'No. of training requests exceeded for this semester.')
            return self.form_invalid(form)

        form_data.training_planner_id = self.kwargs['tpid']
        form_data.save()

      else:
        sb.update_student_count()
        messages.error(self.request, 'There is no student present in this batch.')
        return self.form_invalid(form)
    except:
      messages.error(self.request, 'Something went wrong, Contact site administrator.')
      return self.form_invalid(form)
    context = {}
    messages.success(self.request,'STP has been added successfully. Now continue with step 3 "Select Participants " on STPS page. Select the participants from the Master Batch Student List for any one course that you are starting with. This is necessary for receiving certificates.')
    return HttpResponseRedirect('/software-training/{0}/training-request/'.format(self.tpid))

class TrainingRequestEditView(CreateView):
  form_class = TrainingRequestEditForm
  user = None
  training = None
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    if 'pk' in self.kwargs:
      self.training = TrainingRequest.objects.get(pk=self.kwargs['pk'])
    if not self.training.can_edit():
      messages.error(self.request, "Training has attendance, edit is not permitted for training.")
      return HttpResponseRedirect('/software-training/training-planner/')
    return super(TrainingRequestEditView, self).dispatch(*args, **kwargs)

  def get_form_kwargs(self):
    kwargs = super(TrainingRequestEditView, self).get_form_kwargs()
    kwargs.update({'training' : self.training})
    kwargs.update({'user' : self.request.user})
    return kwargs

  def get_context_data(self, **kwargs):
    context = super(TrainingRequestEditView, self).get_context_data(**kwargs)
    context['training'] = self.training
    return context

  def form_valid(self, form, **kwargs):
    # Check if all student participate in selected foss
    try:
      # Check if batch has student?
      sb = StudentBatch.objects.get(pk=form.cleaned_data['batch'].id)
      selectedBatch = form.cleaned_data['batch']
      selectedDept = form.cleaned_data['department']
      selectedCourse = form.cleaned_data['course']
      if not sb.student_count():
        messages.error(self.request, 'There is no student present in this batch.')
        return self.form_invalid(form)
      training_planner = self.training.training_planner

      # Check if batch has already has same foss course?
      if not ( (selectedBatch == self.training.batch) and (selectedCourse == self.training.course)):
        is_batch_has_course = TrainingRequest.objects.filter(
          batch = selectedBatch,
          course = selectedCourse,
          training_planner_id = training_planner.id
        ).count()
        if is_batch_has_course:
          messages.error(self.request, 'This "%s" already taken/requested the selected "%s" course in current semester.' % (selectedBatch, selectedCourse))
          return self.form_invalid(form)
      # Check if course is full for this semester
      if not ( (selectedBatch == self.training.batch) and (selectedDept == self.training.department)):
        if training_planner.is_full(selectedDept.id, selectedBatch.id):
          messages.error(self.request, 'No. of training requests exceeded for this semester.')
          return self.form_invalid(form)

      # Assigning values
      self.training.department = selectedDept
      self.training.batch = selectedBatch
      self.training.course_type = form.cleaned_data['course_type']
      self.training.fossmdlmap = form.cleaned_data.get('fossmdlmap')

      if self.training.batch.is_foss_batch_acceptable(selectedCourse):
        self.training.sem_start_date = form.cleaned_data['sem_start_date']
        self.training.training_start_date = form.cleaned_data['training_start_date']
        self.training.training_end_date = form.cleaned_data['training_end_date']
        self.training.course_id = selectedCourse
      else:
        messages.error(self.request, 'This student batch already taken the selected course.')
        return self.form_invalid(form)
      # save form
      self.training.save()

    except:
      return self.form_invalid(form)
    context = {}
    return HttpResponseRedirect('/software-training/select-participants/')

  def post(self, request, *args, **kwargs):
    self.object = None
    self.user = request.user
    form_class = self.get_form_class()
    form = self.get_form(form_class)

    if form.is_valid():
      return self.form_valid(form)
    else:
      return self.form_invalid(form)
    return HttpResponseRedirect('/software-training/select-participants/')


def may_mark_attendance(user, training):
  """The list shows names and e-mail addresses of students: only for organisers of the college, resource persons and administrators."""
  if user.is_superuser or user.groups.filter(name__in=('Resource Person', 'Administrator')).exists():
    return True
  planner = training.training_planner
  return is_organiser(user) and (planner.organiser_id == user.organiser.id or planner.academic_id == user.organiser.academic_id)

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class TrainingAttendanceListView(ListView):
  queryset = StudentMaster.objects.none()
  paginate_by = 500
  template_name = ""
  training_request = None

  def dispatch(self, *args, **kwargs):
    self.training_request = get_object_or_404(TrainingRequest.objects.select_related('training_planner'), pk=kwargs['tid'])
    if not may_mark_attendance(self.request.user, self.training_request):
      raise PermissionDenied()
    if self.training_request.status == 1 and not self.training_request.participants == 0:
      self.queryset = self.training_request.attendances.all()
    else:
      self.queryset = StudentMaster.objects.filter(batch_id=self.training_request.batch_id,student__verified__lte=3,student__error=0, moved=False)
    return super(TrainingAttendanceListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(TrainingAttendanceListView, self).get_context_data(**kwargs)
    context['training'] = self.training_request
    context['department'] = self.training_request.department
    languages = Language.objects.filter(
        id__in = FossAvailableForWorkshop.objects.filter(
          foss_id = self.training_request.course.foss_id
        ).values_list('language_id')
      )
    context['languages'] = languages
    return context

  def post(self, request, *args, **kwargs):
    self.object = None
    self.user = request.user
    training_id = kwargs['tid']
    if request.POST and 'user' in request.POST:
      # commented out as Django 1.11 + creates new csrf token for every POST request
      #if csrf.get_token(request) == request.POST['csrfmiddlewaretoken']:
      marked_student = request.POST.getlist('user', None)
      # delete un marked record if exits
      TrainingAttend.objects.filter(training_id =training_id).exclude(student_id__in = marked_student).delete()
      # insert new record if not exits
      for record in marked_student:
        language_id = request.POST.get(record)
        training_attend = TrainingAttend.objects.filter(training_id =training_id, student_id = record)
        if not training_attend.exists():
          TrainingAttend.objects.create(training_id =training_id, student_id = record, language_id=language_id)
        else:
          training_attend = training_attend.first()
          training_attend.language_id = language_id
          training_attend.save()
      #print marked_student
    else:
      TrainingAttend.objects.filter(training_id =training_id).delete()
    self.training_request.update_participants_count()
    return HttpResponseRedirect('/software-training/training-planner')

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class TrainingCertificateListView(ListView):
  queryset = StudentMaster.objects.none()
  paginate_by = 500
  template_name = ""
  training_request = None

  def dispatch(self, *args, **kwargs):
    self.training_request = get_object_or_404(TrainingRequest, pk=kwargs['tid'])
    if self.training_request.status: # if status = 1, display students who attended the training
      self.queryset = self.training_request.attendances.all().select_related('student', 'student__user')
    else: # if training not completed show batch students
      self.queryset = StudentMaster.objects.filter(
        batch_id=self.training_request.batch_id, moved=False).select_related(
          'student', 'student__user'
        )
    return super(TrainingCertificateListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(TrainingCertificateListView, self).get_context_data(**kwargs)
    training = self.training_request
    context['training'] = training
    languages = Language.objects.filter(
        id__in = FossAvailableForWorkshop.objects.filter(
          foss_id = self.training_request.course.foss_id
        ).values_list('language_id')
      )
    #language
    #for lang in languages:
    context['languages'] = languages
    context['allow_download'] = (training.is_learners_allowed) and (training.cert_status == 1) and (training.status == 1)
    return context


"""
Delete Student
"""
class StudentDeleteView(DeleteView):
  model=Student
  def dispatch(self, *args, **kwargs):
    self.success_url="/software-training/student-batch/"+str(kwargs['bid'])+"/view"
    student = super(StudentDeleteView, self).get_object()
    if student.is_student_has_attendance():
      messages.error(self.request,
    "You do not have permission to delete {0}\
     because you have marked the attendance".format(student.student_fullname()))
      return HttpResponseRedirect(self.success_url)
    try:
      sm = StudentMaster.objects.get(student=student, moved=False)
      if not sm.batch.organiser.academic_id == self.request.user.organiser.academic_id:
        messages.error(self.request, "You do not have permission to delete " + student.student_fullname())
        return HttpResponseRedirect(self.success_url)
    except:
      pass
    return super(StudentDeleteView, self).dispatch(*args, **kwargs)


"""
Delete StudentMaster if student not having attendance
args['pk'] - student id
args['bid'] - batch id
"""
@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class StudentMasterDeleteView(DeleteView):
  model=StudentMaster

  def dispatch(self, *args, **kwargs):
    self.success_url="/software-training/student-batch/"+str(kwargs['bid'])+"/view"
    sm = super(StudentMasterDeleteView, self).get_object()
    student = sm.student
    if sm.is_student_has_attendance():
      messages.error(self.request,
    "You do not have permission to delete {0}\
     because you have marked the attendance".format(student.student_fullname()))
      return HttpResponseRedirect(self.success_url)
    try:
      sm = StudentMaster.objects.get(student=student, moved=False)
      if not sm.batch.organiser.academic_id == self.request.user.organiser.academic_id:
        messages.error(self.request, "You do not have permission to delete " + student.student_fullname())
        return HttpResponseRedirect(self.success_url)
    except:
      pass
    return super(StudentMasterDeleteView, self).dispatch(*args, **kwargs)


class TrainingCertificate(object):
  def custom_strftime(self, format, t):
    return t.strftime(format)

  def suffix(self, d):
    return 'th' if 11<=d<=13 else {1:'st',2:'nd',3:'rd'}.get(d%10, 'th')

  def training_certificate(self, ta):
    training_end = ta.training.sem_start_date+timedelta(days=60)

    response = HttpResponse(content_type='application/pdf')
    filename = (ta.student.user.first_name+'-'+ta.training.course.foss.foss+"-Participant-Certificate").replace(" ", "-");

    response['Content-Disposition'] = 'attachment; filename='+filename+'.pdf'
    imgTemp = BytesIO ()
    imgDoc = canvas.Canvas(imgTemp)

    # Title
    imgDoc.setFont('Helvetica', 35, leading=None)

    academic_code = ta.training.training_planner.academic.academic_code

    certificate_title, title_y = get_participation_certificate_title(
        academic_code=academic_code,
        normal_title_y=470,
        wgf_title_y=400
    )

    imgDoc.drawCentredString(420, title_y, certificate_title)

    #date
    if ta.training.department.id != 169:
      imgDoc.setFont('Helvetica', 18, leading=None)
      imgDoc.drawCentredString(211, 115, self.custom_strftime('%d %B %Y', training_end))

    # Draw image on Canvas and save PDF in buffer
    imgPath = get_signature(ta.training.training_start_date)

    signature_width = 160
    signature_height = get_aspect_height(imgPath, signature_width)

    right_margin = 10
    # signature_x = imgDoc._pagesize[0] - right_margin - signature_width
    signature_x = imgDoc._pagesize[0] - right_margin
    signature_y = 110
    imgDoc.drawImage(
      imgPath,
      signature_x,
      signature_y,
      signature_width,
      signature_height,
      mask='auto'
    )
    # imgDoc.drawImage(imgPath, 600, 100, 160, height)

    #paragraphe
    text = get_training_cert_text(ta)
    name = f"{ta.student.user.first_name} {ta.student.user.last_name}"
    foss = ta.training.course.foss.foss

    centered = ParagraphStyle(name = 'centered',
      fontSize = 16,
      leading = 30,
      alignment = 0,
      # alignment = 1,
      spaceAfter = 20
    )


    page_width, page_height = imgDoc._pagesize
    text_width = 630

    p = Paragraph(text, centered)
    # p.wrap(text_width, 250)
    # p.wrap(text_width, 200)
    paragraph_width, paragraph_height = p.wrap(text_width, 200)
    x_start = (page_width + 250 - text_width) / 2

    content_y = get_adjusted_content_y(name, foss, 7 * cm)
    p.drawOn(imgDoc, x_start, content_y)

    # p.drawOn(imgDoc, x_start, 7 * cm)

#     paragraph_top = title_y - 45
#     paragraph_y = paragraph_top - paragraph_height

#     p.drawOn(imgDoc, x_start, paragraph_y)
    # p.drawOn(imgDoc, x_start, 8 * cm)

    # p.wrap(630, 200)
    # p.drawOn(imgDoc, 4.2 * cm, 7 * cm)
    imgDoc.save()
    # Use PyPDF to merge the image-PDF into the template
    template_path = get_training_certificate(ta)
    page = read_pdf(template_path).pages[0]

    #Save the result
    output = PdfWriter()
    add_text(output, page, imgTemp)

    #stream to browser
    outputStream = response
    output.write(response)
    outputStream.close()

    return response

class SingleTrainingCertificate(object):
  def custom_strftime(self, format, t):
    return t.strftime(format).replace('{S}', str(t.day) + self.suffix(t.day))

  def suffix(self, d):
    return 'th' if 11<=d<=13 else {1:'st',2:'nd',3:'rd'}.get(d%10, 'th')

  def single_training_certificate(self, ta):
    response = HttpResponse(content_type='application/pdf')
    filename = (ta.firstname+'-'+ta.training.course.foss.foss+"-Participant-Certificate").replace(" ", "-");

    response['Content-Disposition'] = 'attachment; filename='+filename+'.pdf'
    imgTemp = BytesIO()
    imgDoc = canvas.Canvas(imgTemp)

    # Title
    imgDoc.setFont('Helvetica', 40, leading=None)
    imgDoc.drawCentredString(415, 480, "Certificate of Learning")

    #date
    imgDoc.setFont('Helvetica', 18, leading=None)
    imgDoc.drawCentredString(211, 115, self.custom_strftime('%B {S} %Y', ta.training.tdate))

    #password
    certificate_pass = ''
    imgDoc.setFillColorRGB(211, 211, 211)
    imgDoc.setFont('Helvetica', 10, leading=None)
    imgDoc.drawString(10, 6, certificate_pass)

    # Draw image on Canvas and save PDF in buffer
    imgPath = settings.MEDIA_ROOT +"sign.jpg"
    imgDoc.drawImage(imgPath, 600, 100, 150, 76)

    #paragraphe
    text = "This is to certify that <b>"+ta.firstname +" "+ta.lastname+"</b> participated in the <b>"+ta.training.course.foss.foss+"</b> training organized at <b>"+ ta.training.academic.institution_name+"</b> by  <b>"+ta.training.organiser.user.first_name + " "+ta.training.organiser.user.last_name+"</b> on <b>"+self.custom_strftime('%B {S} %Y', ta.training.tdate)+"</b> with course material provided by the Spoken Tutorial Project, IIT Bombay.<br /><br />A comprehensive set of topics pertaining to <b>"+ta.training.course.foss.foss+"</b> were covered in the workshop. This training is offered by the Spoken Tutorial Project, IIT Bombay, funded by National Mission on Education through ICT, MHRD, Govt. of India."

    centered = ParagraphStyle(name = 'centered',
      fontSize = 16,
      leading = 30,
      alignment = 0,
      spaceAfter = 20
    )

    p = Paragraph(text, centered)
    p.wrap(650, 200)
    p.drawOn(imgDoc, 4.2 * cm, 7 * cm)

    imgDoc.save()

    # Use PyPDF to merge the image-PDF into the template
    page = read_pdf(settings.MEDIA_ROOT +"Blank-Certificate.pdf").pages[0]

    #Save the result
    output = PdfWriter()
    add_text(output, page, imgTemp)

    #stream to browser
    outputStream = response
    output.write(response)
    outputStream.close()

    return response


class OrganiserTrainingCertificateView(TrainingCertificate, View):
  template_name = ""
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    return super(OrganiserTrainingCertificateView, self).dispatch(*args, **kwargs)

  def get(self, request, *args, **kwargs):
    ta = None
    try:
      ta = TrainingAttend.objects.get(pk=kwargs['taid'])
    except ObjectDoesNotExist:
      messages.error(self.request, "Record not found")
      pass

    if ta and ta.training.training_planner.organiser == self.request.user.organiser:
      return self.training_certificate(ta)
    else:
      messages.error(self.request, "Permission Denied!")
    return HttpResponseRedirect("/")

class OrganiserSingleTrainingCertificateView(SingleTrainingCertificate, View):
  template_name = ""
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    return super(OrganiserSingleTrainingCertificateView, self).dispatch(*args, **kwargs)

  def get(self, request, *args, **kwargs):
    ta = None
    try:
      ta = SingleTrainingAttendance.objects.get(pk=kwargs['taid'])
    except ObjectDoesNotExist:
      messages.error(self.request, "Record not found")
      pass

    if ta:
      return self.single_training_certificate(ta)
    else:
      messages.error(self.request, "PermissionDenied!")
    return HttpResponseRedirect("/")

class StudentTrainingCertificateView(TrainingCertificate, View):
  template_name = ""
  @method_decorator(group_required("Student"))
  def dispatch(self, *args, **kwargs):
    return super(StudentTrainingCertificateView, self).dispatch(*args, **kwargs)

  def get(self, request, *args, **kwargs):
    ta = None
    try:
      ta = TrainingAttend.objects.get(pk=kwargs['taid'])
    except ObjectDoesNotExist:
      messages.error(self.request, "Record not found")
      pass

    try:
        mdluserid = request.session.get('mdluserid', None)
        mdluser = MdlUser.objects.get(id=mdluserid)
        if ta and ta.student.user.email == mdluser.email:
            return self.training_certificate(ta)
    except Exception as e:
      messages.error(self.request, "PermissionDenied!")
    return HttpResponseRedirect("/")

class CourseMapCreateView(CreateView):
  form_class = CourseMapForm
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    return super(CourseMapCreateView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(CourseMapCreateView, self).get_context_data(**kwargs)
    return context

  def form_valid(self, form, **kwargs):
    # Check if all student participate in selected foss
    try:
      form_data = form.save(commit=False)
      if FossAvailableForTest.objects.filter(foss_id=form_data.foss).exists():
        form_data.test = 1
      form_data.save()
    except IntegrityError:
      messages.error(self.request, 'Course with this Foss and Category already exists.')
      return self.form_invalid(form)
    return HttpResponseRedirect('/software-training/course-map/')

class CourseMapListView(ListView):
  queryset = CourseMap.objects.none()
  paginate_by = 50
  header = None
  raw_get_data = None
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    self.header = {
        1: SortableHeader('#', False),
        2: SortableHeader('course', True, 'Course'),
        3: SortableHeader('test', True, 'Test'),
        4: SortableHeader('category', True, 'Category'),
        5: SortableHeader('', False, ''),
    }
    self.queryset = CourseMap.objects.exclude(category=0)
    self.raw_get_data = self.request.GET.get('o', None)
    collection = get_sorted_list(self.request, self.queryset, self.header, self.raw_get_data)
    return super(CourseMapListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(CourseMapListView, self).get_context_data(**kwargs)
    context['header'] = self.header
    context['ordering'] = get_field_index(self.raw_get_data)
    return context

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class CourseMapUpdateView(UpdateView):
    model = CourseMap
    form_class = CourseMapForm
    success_url = "/software-training/course-map-list/"


### Ajax
class SaveStudentView(JSONResponseMixin, View):
  @method_decorator(csrf_exempt)
  def dispatch(self, *args, **kwargs):
    return super(SaveStudentView, self).dispatch(*args, **kwargs)

  def post(self, request, *args, **kwargs):
    if not request.user.is_authenticated:
      return self.render_to_json_response({'code': 2, 'message': 'Please log in first.'})
    sb = StudentBatchCreateView()
    email = self.request.POST.get('email').strip().lower()
    message = ''
    code = 0 # 0 => None, 1 => Warning, 2 => Error
    if sb.email_validator(email):
      student = sb.get_student(email)
      batch = self.request.POST.get('batch')

      if not student:
        sdetails = self.request.POST.get('student_details').split(',')
        student = sb.create_student(sdetails[0], sdetails[1], email, sdetails[2])
      if student:
        try:
          smrec = StudentMaster.objects.get(student=student)
          message = "Student with this email already exists in some other batch."
          code = 2
          # check student in different batch
          if int(batch) == int(smrec.batch_id):
            code = 1
            message = "Student with this email already exists in this batch."
        except ObjectDoesNotExist:
          StudentMaster.objects.create(student=student, batch_id=batch)
          StudentBatch.objects.get(pk=batch).update_student_count()
      else:
        code = 2
        message = "Something went wrong. Please contact site administrator."
    else:
      code = 4
      message = "Invalid email address"

    context = {
      'code' : code,
      'message' : message
    }
    return self.render_to_json_response(context)

class GetBatchOptionView(JSONResponseMixin, View):
  @method_decorator(csrf_exempt)
  def dispatch(self, *args, **kwargs):
    return super(GetBatchOptionView, self).dispatch(*args, **kwargs)

  def post(self, request, *args, **kwargs):
    department_id = self.request.POST.get('department')
    context = {}

    batches = StudentBatch.objects.filter(
      academic_id=request.user.organiser.academic.id,
      stcount__gt=0,
      department_id=department_id
    )
    batch_option = "<option value=''>---------</option>"
    for batch in batches:
      if batch.batch_name:
        batch_option += "<option value=" + str(batch.id) + ">" + str(batch.batch_name) + " Batch</option>"
      else:
        batch_option += "<option value=" + str(batch.id) + ">" + str(batch) + "</option>"
    context = {
      'batch_option' : batch_option,
    }
    return self.render_to_json_response(context)

class GetCourseOptionView(JSONResponseMixin, View):
  @method_decorator(csrf_exempt)
  def dispatch(self, *args, **kwargs):
    return super(GetCourseOptionView, self).dispatch(*args, **kwargs)

  def post(self, request, *args, **kwargs):
    foss_category = self.request.POST.get('foss_category')
    context = {}

    course_option = "<option value=''>---------</option>"
    courses = CourseMap.objects.filter(category=0, test=foss_category).exclude(foss_id__in=EXCLUDE_FROM_STP)

    for course in courses:
      course_option += "<option value=" + str(course.id) + ">" + str(course) + "</option>"
    context = {
      'course_option' : course_option,
    }
    return self.render_to_json_response(context)

class GetBatchStatusView(JSONResponseMixin, View):
  department_id = None
  @method_decorator(csrf_exempt)
  def dispatch(self, *args, **kwargs):
    return super(GetBatchStatusView, self).dispatch(*args, **kwargs)

  def post(self, request, *args, **kwargs):
    department_id = self.request.POST.get('department')
    batch_id = self.request.POST.get('batch')
    tp = TrainingPlanner.objects.get(pk=self.request.POST.get('training_planner'))
    context = {}

    batch_status = True

    if department_id == '24':
      if tp.is_school_full(department_id, batch_id):
        batch_status = False
    else:
      if tp.is_full(department_id, batch_id):
        batch_status = False

    context = {
      'batch_status' : batch_status,
    }
    return self.render_to_json_response(context)


class GetDepartmentOrganiserStatusView(JSONResponseMixin, View):
  department_id = None
  year = None
  @method_decorator(csrf_exempt)
  def dispatch(self, *args, **kwargs):
    return super(GetDepartmentOrganiserStatusView, self).dispatch(*args, **kwargs)

  def post(self, request, *args, **kwargs):
    department_id = self.request.POST.get('department')
    year = self.request.POST.get('year')
    context = {}
    dept_status = True
    msg = ""

    try:
      resultdata = StudentBatch.objects.filter(
        ~Q(organiser_id = request.user.organiser.id),
        academic_id=request.user.organiser.academic.id,
        department_id=department_id,
        year = year
      )
      if resultdata:
        dept_status = False
        msg = "This department with selected year is already chosen by another Organiser in your College."
    except ObjectDoesNotExist:
      pass

    context = {
      'dept_status' : dept_status,
      'msg' : msg
    }
    return self.render_to_json_response(context)

class TrainingRequestListView(ListView):
  queryset = None
  paginate_by = 20
  user = None
  template_name = None
  header = None
  raw_get_data = None
  role = None
  status = None
  now= datetime.datetime.now()
  year = now.year
  month =now.month

  current_sem_type_even = 0 #odd
  if month < 6:
    current_sem_type_even = 1 #even

  prev_sem_type = 'even'
  prev_sem_year = year
  if current_sem_type_even:
    prev_sem_type = 'odd'
    prev_sem_year = (year - 1)
  prev_sem_start_date, prev_sem_end_date = get_prev_semester_duration(prev_sem_type, prev_sem_year)

  @method_decorator(group_required("Resource Person","Administrator"))
  def dispatch(self, *args, **kwargs):
    if (not 'role' in kwargs) or (not 'status' in kwargs):
      raise PermissionDenied()
    self.role = kwargs['role']
    self.status = kwargs['status']
    status_list = {'pending': 0, 'completed': 1, 'markcomplete':2, 'pendingattendance':3}
    roles = ['rp', 'em']
    self.user = self.request.user
    if self.role in roles and self.status in status_list:
      if self.status == 'completed':
        self.queryset = TrainingRequest.objects.filter(
          training_planner__academic_id__in=AcademicCenter.objects.filter(
            state__in = State.objects.filter(
              resourceperson__user_id=self.user,
              resourceperson__status=1
            )
          ).values_list('id'),
          status=1,
          participants__gt=0
        ).order_by('-updated')
      elif self.status == 'pending':
        self.queryset = TrainingRequest.objects.filter(
          training_planner__academic_id__in=AcademicCenter.objects.filter(
            state__in = State.objects.filter(
              resourceperson__user_id=self.user,
              resourceperson__status=1
            )
          ).values_list('id'),
          status=0
        ).order_by('-updated')
      elif self.status == 'markcomplete':
        if is_administrator(self.user):
          self.queryset = TrainingRequest.objects.filter(status=2).order_by('-updated')
        else:
          self.queryset = TrainingRequest.objects.filter(
            training_planner__academic_id__in=AcademicCenter.objects.filter(
              state__in = State.objects.filter(
                resourceperson__user_id=self.user,
                resourceperson__status=1
              )
            ).values_list('id'),
            status=2
          ).order_by('-updated')
      elif self.status == 'pendingattendance':
        self.queryset = TrainingRequest.objects.filter(
          training_planner__academic_id__in=AcademicCenter.objects.filter(
            state__in = State.objects.filter(
              resourceperson__user_id=self.user,
              resourceperson__status=1,
            )
          ).values_list('id'),
          status = 1, participants = 0, training_planner__semester__name = self.prev_sem_type , sem_start_date__gte = self.prev_sem_start_date
        )

      self.header = {
        1: SortableHeader('#', False),
        2: SortableHeader(
          'training_planner__academic__state__name',
          True,
          'State'
        ),
        3: SortableHeader(
          'training_planner__academic__academic_code',
          True,
          'Code'
        ),
        4: SortableHeader(
          'training_planner__academic__institution_name',
          True,
          'Institution'
        ),
        5: SortableHeader('batch__department__name', True, 'Department / Batch'),
        6: SortableHeader('course__foss__foss', True, 'Course Name'),
        7: SortableHeader('course_type', True, 'Course Type'),
        8: SortableHeader(
          'training_planner__organiser__user__first_name',
          True,
          'Organiser'
        ),
        9: SortableHeader(
          'sem_start_date',
          True,
          'Sem Start Date / Training Date'
        ),
        10: SortableHeader('participants', True, 'Participants'),
        #11: SortableHeader('Action', False)
      }
      self.raw_get_data = self.request.GET.get('o', None)
      self.queryset = get_sorted_list(
        self.request,
        self.queryset,
        self.header,
        self.raw_get_data
      )
      if self.status == 'completed':
        self.queryset.qs = TrainingRequestFilter(self.request.GET, queryset=self.queryset, user=self.user, rp_completed=True)
      elif self.status == 'pending':
        self.queryset.qs = TrainingRequestFilter(self.request.GET, queryset=self.queryset, user=self.user, rp_ongoing=True)
      elif self.status == 'markcomplete':
        self.queryset.qs = TrainingRequestFilter(self.request.GET, queryset=self.queryset, user=self.user, rp_markcomplete=True)
      elif self.status == 'pendingattendance':
        self.queryset.qs = TrainingRequestFilter(self.request.GET, queryset=self.queryset, user=self.user, rp_pendingattendance=True)
    else:
      raise PermissionDenied()
    return super(TrainingRequestListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(TrainingRequestListView, self).get_context_data(**kwargs)
    context['form'] = self.queryset.qs.form
    context['role'] = self.role
    context['status'] = self.status
    context['header'] = self.header
    context['ordering'] = get_field_index(self.raw_get_data)
    return context


##############################  Single Training one day workshop #############################################################################

"""
'''
SingleTrainingNewListView will list all the new/pending training requests in the single-training page pertaining to a specific user, i.e, Organiser or Resource Person.

'''
class SingleTrainingNewListView(ListView):
  queryset = None
  paginate_by = 10

  def get_context_data(self, **kwargs):
    context = super(SingleTrainingNewListView, self).get_context_data(**kwargs)
    temp = self.request.user.groups.all()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['group'] = grup
    return context

  def dispatch(self, *args, **kwargs):
    user_groups_object = self.request.user.groups.all()
    user_group = []
    for i in user_groups_object:
      user_group.append(i.name)
    if 'Administrator' in user_group:
      self.queryset = SingleTraining.objects.filter(Q(status=0)).order_by('-tdate')
      return super(SingleTrainingNewListView, self).dispatch(*args, **kwargs)
    if 'Resource Person' in user_group and 'Organiser' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(Q(status=0), academic__state__id__in = state_list).order_by('-tdate')
      return super(SingleTrainingNewListView, self).dispatch(*args, **kwargs)
    elif 'Organiser' in user_group:
      rp_state = self.request.user.organiser.academic_id
      self.queryset = SingleTraining.objects.filter(Q(status=0), academic__id = rp_state).order_by('-tdate')
      return super(SingleTrainingNewListView, self).dispatch(*args, **kwargs)
    elif 'Resource Person' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(Q(status=0), academic__state__id__in = state_list).order_by('-tdate')
      return super(SingleTrainingNewListView, self).dispatch(*args, **kwargs)


'''
SingletrainingApprovedListView will list all the approved training requests in the single-training page.

'''
class SingletrainingApprovedListView(ListView):
  queryset = None
  paginate_by = 10

  def get_context_data(self, **kwargs):
    context = super(SingletrainingApprovedListView, self).get_context_data(**kwargs)
    temp = self.request.user.groups.all()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['group'] = grup
    return context

  def dispatch(self, *args, **kwargs):
    user_groups_object = self.request.user.groups.all()
    user_group = []
    for i in user_groups_object:
      user_group.append(i.name)
    if 'Administrator' in user_group:
      self.queryset = SingleTraining.objects.filter(tdate__gt=datetime.today().date().isoformat(), status=2).order_by('-tdate')
      return super(SingletrainingApprovedListView, self).dispatch(*args, **kwargs)
    if 'Resource Person' in user_group and 'Organiser' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__gt=datetime.today().date().isoformat(),status=2, academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingApprovedListView, self).dispatch(*args, **kwargs)
    elif 'Organiser' in user_group:
      rp_state = self.request.user.organiser.academic_id
      self.queryset = SingleTraining.objects.filter(status=2, academic__id = rp_state,tdate__gt=datetime.today().date().isoformat()).order_by('-tdate')
      return super(SingletrainingApprovedListView, self).dispatch(*args, **kwargs)
    elif 'Resource Person' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__gt=datetime.today().date().isoformat(),status=2, academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingApprovedListView, self).dispatch(*args, **kwargs)

'''
 SingletrainingRejectedListView displays the workshop requests which have been rejected
'''
class SingletrainingRejectedListView(ListView):
  queryset = None
  paginate_by = 10

  def get_context_data(self, **kwargs):
    context = super(SingletrainingRejectedListView, self).get_context_data(**kwargs)
    temp = self.request.user.groups.all()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['group'] = grup
    return context

  def dispatch(self, *args, **kwargs):
    user_groups_object = self.request.user.groups.all()
    user_group = []
    for i in user_groups_object:
      user_group.append(i.name)
    if 'Administrator' in user_group:
      self.queryset = SingleTraining.objects.filter(tdate__gt=datetime.today().date().isoformat(), status=5).order_by('-tdate')
      return super(SingletrainingRejectedListView, self).dispatch(*args, **kwargs)
    if 'Resource Person' in user_group and 'Organiser' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__gt=datetime.today().date().isoformat(),status=5, academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingRejectedListView, self).dispatch(*args, **kwargs)
    elif 'Organiser' in user_group:
      rp_state = self.request.user.organiser.academic_id
      self.queryset = SingleTraining.objects.filter(status=5, academic__id = rp_state,tdate__gt=datetime.today().date().isoformat()).order_by('-tdate')
      return super(SingletrainingRejectedListView, self).dispatch(*args, **kwargs)
    elif 'Resource Person' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__gt=datetime.today().date().isoformat(),status=5, academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingRejectedListView, self).dispatch(*args, **kwargs)

''' SingletrainingOngoingListView displays the workshops going on that particular day '''
class SingletrainingOngoingListView(ListView):
  queryset = None
  paginate_by = 10

  def get_context_data(self, **kwargs):
    context = super(SingletrainingOngoingListView, self).get_context_data(**kwargs)
    temp = self.request.user.groups.all()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['group'] = grup
    return context

  def dispatch(self, *args, **kwargs):
    user_groups_object = self.request.user.groups.all()
    user_group = []
    for i in user_groups_object:
      user_group.append(i.name)
    if 'Administrator' in user_group:
      self.queryset = SingleTraining.objects.filter(tdate=datetime.today().date().isoformat(), status=2).order_by('-tdate')
      return super(SingletrainingOngoingListView, self).dispatch(*args, **kwargs)
    if 'Resource Person' in user_group and 'Organiser' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate=datetime.today().date().isoformat(), status=2, academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingOngoingListView, self).dispatch(*args, **kwargs)
    elif 'Organiser' in user_group:
      rp_state = self.request.user.organiser.academic_id
      self.queryset = SingleTraining.objects.filter(tdate=datetime.today().date().isoformat(), status=2, academic__id = rp_state).order_by('-tdate')
      return super(SingletrainingOngoingListView, self).dispatch(*args, **kwargs)
    elif 'Resource Person' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate=datetime.today().date().isoformat(), status=2, academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingOngoingListView, self).dispatch(*args, **kwargs)

'''
SingleTrainingCompletedListView will list all the completed training requests in the single-training page.

'''
class SingletrainingCompletedListView(ListView):
  queryset = None
  paginate_by = 10


  def dispatch(self, *args, **kwargs):
    user_groups_object = self.request.user.groups.all()
    user_group = []
    for i in user_groups_object:
      user_group.append(i.name)
    if 'Administrator' in user_group:
      self.queryset = SingleTraining.objects.filter(Q(status=4)).order_by('-tdate')
      return super(SingletrainingCompletedListView, self).dispatch(*args, **kwargs)
    if 'Resource Person' in user_group and 'Organiser' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(Q(status=4), academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingCompletedListView, self).dispatch(*args, **kwargs)
    elif 'Organiser' in user_group:
      rp_state = self.request.user.organiser.academic_id
      self.queryset = SingleTraining.objects.filter(Q(status=4), academic__id = rp_state).order_by('-tdate')
      return super(SingletrainingCompletedListView, self).dispatch(*args, **kwargs)
    elif 'Resource Person' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(Q(status=4), academic__state__id__in = state_list).order_by('-tdate')
      return super(SingletrainingCompletedListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(SingletrainingCompletedListView, self).get_context_data(**kwargs)
    temp = self.request.user.groups.all()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['group'] = grup
    return context
"""
#$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$4444
@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class SingleTrainingCertificateListView(ListView):
  queryset = SingleTrainingAttendance.objects.none()
  paginate_by = 500
  template_name = ""
  training_request = None

  def dispatch(self, *args, **kwargs):
    self.training_request = SingleTraining.objects.get(pk=kwargs['tid'])
    print((self.training_request.id))
    self.queryset = SingleTrainingAttendance.objects.filter(training_id=self.training_request.id, status=1)
    return super(SingleTrainingCertificateListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(SingleTrainingCertificateListView, self).get_context_data(**kwargs)
    context['training'] = self.training_request
    languages = Language.objects.filter(
        id__in = FossAvailableForWorkshop.objects.filter(
          foss_id = self.training_request.course.foss_id
        ).values_list('language_id')
      )
    #language
    #for lang in languages:
    context['languages'] = languages
    return context

"""
''' Pending Attendance '''
class SingletrainingPendingAttendanceListView(ListView):
  queryset = None
  paginate_by = 10

  def dispatch(self, *args, **kwargs):
    user_groups_object = self.request.user.groups.all()
    user_group = []
    for i in user_groups_object:
      user_group.append(i.name)
    if 'Administrator' in user_group:
     # self.queryset = SingleTraining.objects.filter(tdate__lt=datetime.today().date().isoformat(), status=2).order_by('-tdate')
     # return super(SingletrainingPendingAttendanceListView, self).dispatch(*args, **kwargs)
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__lt=datetime.today().date().isoformat(), status=2,).order_by('-tdate')
      return super(SingletrainingPendingAttendanceListView, self).dispatch(*args, **kwargs)
    if 'Resource Person' in user_group and 'Organiser' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__lt=datetime.today().date().isoformat(), status=6, academic__state_id__in=state_list).order_by('-tdate')
      return super(SingletrainingPendingAttendanceListView, self).dispatch(*args, **kwargs)
    elif 'Organiser' in user_group:
      org_inst = self.request.user.organiser.academic_id
      self.queryset = SingleTraining.objects.filter(tdate__lt=datetime.today().date().isoformat(), status=2, academic__id=org_inst).order_by('-tdate')
      return super(SingletrainingPendingAttendanceListView, self).dispatch(*args, **kwargs)
    elif 'Resource Person' in user_group:
      state_list = []
      rp_state = self.request.user.id
      a = ResourcePerson.objects.filter(user__id=rp_state)
      for i in a:
        state_list.append(i.state_id)
      self.queryset = SingleTraining.objects.filter(tdate__lt=datetime.today().date().isoformat(), status=6, academic__state_id__in=state_list).order_by('-tdate')
      return super(SingletrainingPendingAttendanceListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(SingletrainingPendingAttendanceListView, self).get_context_data(**kwargs)
    temp = self.request.user.groups.all()
    date_today = datetime.today().date().isoformat()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['group'] = grup
    context['date'] = date_today
    return context
"""

'''
SingleTrainingCreateView will create a request for a new One day workshop.

'''

# class SingletrainingCreateView(CreateView):
#   form_class = SingleTrainingForm
#   template_name = ""
#   success_url = "/software-training/single-training/pending/"

#   def form_valid(self, form, **kwargs):
#     form_data = form.save(commit=False)
#     if 'academic' not in self.request.POST:
#         form_data.academic = self.request.user.organiser.academic
#     elif not self.request.POST.get('academic'):
#         form_data.academic = self.request.user.organiser.academic

#     form_data.organiser = self.request.user.organiser
#     student = None
#     skipped, error, warning, write_flag = self.csv_email_validate(self.request.FILES['csv_file'], str(self.request.POST.get('training_type')))
#     context = {'error': error, 'warning': warning, 'batch': form_data}
#     csv_error_line_num = ''

#     if error or skipped:
#       messages.error(self.request, "Batch not added: Error in CSV file")
#       for i in error:
#         csv_error_line_num = (csv_error_line_num+'%d, ')%(i+1)
#       messages.error(self.request, "You have error(s) in your CSV file on line numbers %s"%(csv_error_line_num))

#     else:
#       form_data.save()
#       student_exists, student_count, csv_data_list = self.create_singletraining_db(self.request.FILES['csv_file'], form_data.id, form_data.course.id)
#       if len(student_exists) == len(csv_data_list):
#         messages.error(self.request, "Batch not added: Batch already exists for the same course")
#       elif student_exists:
#         messages.error(self.request, "Batch added but Duplicate entries exist in CSV file")
#       else:
#         messages.success(self.request, "Student Batch added successfully.")
#         #SingleTraining.objects.get(id=form_data.id).update(total_participant_count=student_count)
#       form_data.participant_count = student_count
#       form_data.total_participant_count = student_count
#       form_data.save()
#       if not student_count:
#         form_data.delete()
#     return HttpResponseRedirect(self.success_url)

#   def email_validator(self, email):
#     if email and email.strip():
#       email = email.strip().lower()
#       try:
#         validate_email(email)
#         return True
#       except:
#         pass
#     return False

#   '''
#   get_student_vocational() will fetch the student object having the email id passed to it as an argument.

#   '''
#   def get_student_vocational(self, batch_id, email):
#     if email and email.strip():
#       email = email.strip().lower()
#       try:
#         student = SingleTrainingAttendance.objects.get(email=email, foss=batch_id)
#         return student
#       except ObjectDoesNotExist:
#         pass
#     return False

#   '''
#   create_student_vocational() will add the database entry for the student

#   '''
#   def create_student_vocational(self, training_id, fossid, fname, lname, email, gender):
#     if not fname or not lname or not email or not gender:
#       return False
#     user = None
#     fname = fname.strip().upper()
#     lname = lname.strip().upper()
#     email = email.strip().lower()
#     gender = gender.strip().lower()

#     if fname and lname and email and gender:
#       if gender == 'male' or gender == 'm':
#         gender = 'Male'
#       else:
#         gender = 'Female'
#       student = SingleTrainingAttendance.objects.create(training_id = training_id, foss = fossid, firstname = fname, lastname = lname, email = email, gender = gender)
#       return student
#     return False

#   '''
#   csv_email_validate() will validate the email field, from the CSV file, for the School and Vocational training type.

#   '''
#   def csv_email_validate(self, file_path, ttype):
#     skipped = []
#     error = []
#     warning = []
#     write_flag = False
#     csv_data = []
#     csvdata = csv.reader(file_path, delimiter=',', quotechar='|')

#     # School

#     if ttype == '0':

#       for i in csvdata:
#         csv_data.append(i)
#       for j in range(len(csv_data)):
#         if len(csv_data[j]) < 3:
#           skipped.append(j)
#           continue
#         if csv_data[j][0] == '':
#           error.append(j)
#           continue
#         if csv_data[j][1] == '':
#           error.append(j)
#           continue
#         if csv_data[j][3] == '':
#           error.append(j)
#           continue

#     #Vocational
#     else:
#       for i in csvdata:
#         csv_data.append(i)
#       for j in range(len(csv_data)):
#         if len(csv_data[j]) < 4:
#           skipped.append(j)
#           continue
#         if csv_data[j][0]=='':
#           error.append(j)
#           continue
#         if csv_data[j][1]=='':
#           error.append(j)
#           continue
#         if not self.email_validator(csv_data[j][2]):
#           error.append(j)
#           continue
#         if csv_data[j][3]=='':
#           error .append(j)
#           continue

#     return (skipped, error, warning, write_flag)

#   '''
#   This will call the create_student_vocational() method to create the student entry, from the  CSV file, in the SingleTraining database.

#   '''
#   def create_singletraining_db(self, file_path, tr_id, batch_id):
#     csv_data_list = []
#     student_exists = []
#     count = 0
#     csvdata = csv.reader(file_path, delimiter=',', quotechar='|')
#     for i in csvdata:
#       csv_data_list.append(i)
#     for j in range(len(csv_data_list)):
#       student = self.get_student_vocational(batch_id, csv_data_list[j][2])
#       if student:
#         student_exists.append(student)
#       else:
#          self.create_student_vocational(tr_id, batch_id, csv_data_list[j][0], csv_data_list[j][1], csv_data_list[j][2], csv_data_list[j][3])
#       student_count = SingleTrainingAttendance.objects.filter(training_id=tr_id).count()
#     return student_exists, student_count, csv_data_list

'''
SingleTrainingUpdateView will update a request for a existing One day workshop.

'''

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class SingletrainingUpdateView(UpdateView):
  model = SingleTraining
  form_class = SingleTrainingEditForm
  success_url = "/software-training/single-training/pending/"

  def form_valid(self, form, **kwargs):
    form_data = form.save(commit=False)
    if 'csv_file' in self.request.FILES and self.request.FILES['csv_file']:
      stcv = SingletrainingCreateView()
      skipped, error, warning, write_flag = stcv.csv_email_validate(self.request.FILES['csv_file'], str(self.request.POST.get('training_type')))
      context = {'error': error, 'warning': warning, 'batch': form_data}
      csv_error_line_num = ''
      if error or skipped:
        for i in error:
          csv_error_line_num = (csv_error_line_num+'%d, ')%(i+1)
        messages.error(self.request, "You have error(s) in your CSV file on line numbers %s"%(csv_error_line_num))

      else:
        form_data.save()
        student_exists, student_count, csv_data_list = stcv.create_singletraining_db(self.request.FILES['csv_file'], form_data.id, form_data.course.id)

        form_data.participant_count = student_count
        form_data.total_participant_count = student_count
    form_data.save()
    messages.success(self.request, "Student Batch updated successfully.")
    return HttpResponseRedirect(self.success_url)

'''
SingleTrainingListView will list all the new/pending training requests in the single-training page pertaining to a specific user, i.e, Organiser or Resource Person.

'''

class SingleTrainingListView(ListView):
  queryset = None
  paginate_by = 10
  user = None
  status = None

  @method_decorator(group_required("Organiser", "Resource Person", "Administrator"))
  def dispatch(self, *args, **kwargs):
    user = self.request.user
    status_list = {
      'pending' : 0,
      'approved' : 2,
      'ongoing' : 3,
      'completed' : 4,
      'rejected' : 5,
      'pendingattendance' : 6,
    }
    self.status = kwargs['status']
    if not self.status in status_list :
      raise PermissionDenied()

    if is_administrator(user):
      self.queryset = SingleTraining.objects.filter(Q(status=status_list[self.status])).order_by('-tdate')
      return super(SingleTrainingListView, self).dispatch(*args, **kwargs)

    if is_resource_person(user) and is_organiser(user):
      self.queryset = SingleTraining.objects.filter(Q(status=status_list[self.status]), academic__state__in = user.resource_person.filter(resourceperson__status=1)).order_by('-tdate')

    elif is_organiser(user):
      self.queryset = SingleTraining.objects.filter(Q(status=status_list[self.status]), academic__id = self.request.user.organiser.academic_id).order_by('-tdate')

    elif is_resource_person(user):
      self.queryset = SingleTraining.objects.filter(Q(status=status_list[self.status]), academic__state__in=user.resource_person.filter(resourceperson__status=1)).order_by('-tdate')
    return super(SingleTrainingListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(SingleTrainingListView, self).get_context_data(**kwargs)
    context['status'] = self.status
    return context


'''
SingletrainingMarkCompleteUpdateView will update ongoing to completed.
'''
#@method_decorator(group_required("Organiser", "Resource Person", "Administrator"))
class SingletrainingMarkCompleteUpdateView(UpdateView):
  model = SingleTraining
  form_class = SingleTrainingEditForm
  success_url = "/software-training/single-training/completed/"

  def dispatch(self, *args, **kwargs):
    st = SingleTraining.objects.get(pk=kwargs['pk'])
    if not self.request.user.id == st.organiser.user_id:
      return HttpResponseRedirect('/software-training/single-training/ongoing/')

    if st.training_type in [1,2] and st.tdate <= datetime.today().date() and st.status == 3:
      st.status = 4
      st.save()
      return HttpResponseRedirect(self.success_url)

    date_extn = datetime.today().date() + timedelta(days=15)
    if date_extn >= st.tdate or st.status != 3:
      return HttpResponseRedirect('/software-training/single-training/ongoing/')

    st.status = 4
    st.save()
    return HttpResponseRedirect(self.success_url)
    return super(SingletrainingMarkCompleteUpdateView, self).dispatch(*args, **kwargs)


''' SingleTrainingAttendance is used to (1) List the attendance view, (2) Mark the attendance '''

class SingleTrainingAttendanceListView(ListView):
  queryset = SingleTrainingAttendance.objects.none()
  paginate_by = 500
  template_name = ""
  single_training = None
  @method_decorator(group_required("Organiser", "Resource Person", "Administrator"))
  def dispatch(self, *args, **kwargs):
    self.single_training = SingleTraining.objects.get(pk=kwargs['tid'])
    # if status 4 redirect to download certificate page
    if self.single_training.status == 4:
      return HttpResponseRedirect('/software-training/single-training/completed/')

    if self.single_training.status == 2 or self.single_training.status == 3:
#     self.queryset = self.training_request.trainingattend_set.all()
      self.queryset = SingleTrainingAttendance.objects.filter(training_id=self.single_training.id)
    elif self.single_training.status == 4:
      self.queryset = SingleTrainingAttendance.objects.filter(training_id=self.single_training.id, status=1)
    else:
      self.queryset = SingleTrainingAttendance.objects.filter(training_id=self.single_training.id)
    return super(SingleTrainingAttendanceListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(SingleTrainingAttendanceListView, self).get_context_data(**kwargs)
    """date_today = datetime.today().date().isoformat()
    participant_count = self.queryset[0].training.participant_count
    tr_date = self.queryset[0].training.tdate
    training_date = self.queryset[0].training.tdate.isoformat()
    training_status = self.queryset[0].training.status
    institute_id = self.queryset[0].training.academic_id
    institute = AcademicCenter.objects.get(id=institute_id)
    foss_id = self.queryset[0].training.course_id
    foss_list = CourseMap.objects.get(id=foss_id)
    foss_name_list = foss_list.foss
    organiser_id = self.queryset[0].training.organiser_id
    organiser_object = Organiser.objects.get(id=organiser_id).user_id
    organiser_firstname = User.objects.get(id=organiser_object).first_name
    organiser_lastname = User.objects.get(id=organiser_object).last_name
    organiser_name = organiser_firstname + " " + organiser_lastname
    date_extn = tr_date + timedelta(days=15)
    date_extn = date_extn.isoformat()
    total_participant_count = SingleTrainingAttendance.objects.filter(training_id=self.single_training_request.id)
    temp = self.request.user.groups.all()
    grup = []
    for i in temp:
      grup.append(i.name)
    context['total_participant_count'] = total_participant_count
    context['organiser_name'] = organiser_name
    context['pr_count'] = participant_count
    context['tdate'] = tr_date
    context['extn_date'] = date_extn
    context['foss'] = foss_name_list
    context['institute'] = institute
    context['group'] = grup
    context['date'] = date_today
    context['training_date'] = training_date
    context['training_status'] = training_status"""
    attendance = self.single_training.singletrainingattendance_set.filter(status=True).count()
    canComplete = False
    if self.single_training.training_type in [1,2] and self.single_training.tdate <= datetime.today().date() and self.single_training.status == 3 and attendance:
      canComplete = True

    date_extn = datetime.today().date() - timedelta(days=15)
    if date_extn <= self.single_training.tdate and self.single_training.status == 3 and is_resource_person(self.request.user) and attendance:
      canComplete = True

    context['single_training'] = self.single_training
    context['canComplete'] = canComplete
    return context

  def post(self, request, *args, **kwargs):
    training_id = kwargs['tid']
    if request.POST:
      if csrf.get_token(request) == request.POST['csrfmiddlewaretoken']:
        marked_student = request.POST.getlist('user',None)
        if marked_student:
          SingleTrainingAttendance.objects.filter(training_id=training_id).update(status=0)
        for record in marked_student:
          student = SingleTrainingAttendance.objects.get(id=record)
          student.status = 1
          training_id = student.training_id
          student.save()
        training_status = SingleTraining.objects.get(id=training_id)
        training_status.status = 3
        training_status.participant_count = len(marked_student)
        training_status.save()
    return HttpResponseRedirect('/software-training/single-training/'+str(self.
    single_training.id)+'/attendance')

  '''
  def post(self, request, *args, **kwargs):
    self.object = None
    self.user = request.user
    training_id = kwargs['tid']
    if request.POST and 'user' in request.POST:
      if csrf.get_token(request) == request.POST['csrfmiddlewaretoken']:
        marked_student = request.POST.getlist('user', None)
        # delete un marked record if exits
        TrainingAttend.objects.filter(training_id =training_id).exclude(student_id__in = marked_student).delete()
        # insert new record if not exits
        for record in marked_student:
          language_id = request.POST.get(record)
          training_attend = TrainingAttend.objects.filter(training_id =training_id, student_id = record)
          if not training_attend.exists():
            TrainingAttend.objects.create(training_id =training_id, student_id = record, language_id=language_id)
          else:
            training_attend = training_attend.first()
            training_attend.language_id = language_id
            training_attend.save()
      #print marked_student
    else:
      TrainingAttend.objects.filter(training_id =training_id).delete()
    self.training_request.update_participants_count()
    return HttpResponseRedirect('/software-training/training-planner')
  '''


''' SingleTrainingApprove will take an argument(primary key of a training batch) and change the status of the SingleTraining batch, in the SingleTraining database, from pending to approved.

Status code:
------------
0 - new/pending
2 - approved
3 - ongoing
4 - completed
5 - Rejected
6 - PendingAttendanceMark

'''
@login_required
def SingleTrainingApprove(request, pk):
  st = SingleTraining.objects.get(pk=pk)
  if st:
    st.status = 2
    st.save()
    #Send Emails from here
  else:
    print("Error")
  return HttpResponseRedirect('/software-training/single-training/approved/')

''' SingleTrainingReject will take an argument(primary key of a training batch) and change the status of the SingleTraining batch, in the database, from pending to rejected
'''

@login_required
def SingleTrainingReject(request, pk):
  st = SingleTraining.objects.get(pk=pk)
  if st:
    st.status = 5
    st.save()
  else:
    print("Error")
  return HttpResponseRedirect("/software-training/single-training/approved/")

#using in stp mark attendance also
@login_required
def SingleTrainingPendingAttendance(request, pk):
  st = SingleTraining.objects.get(pk=pk)
  if st:
    st.status = 6
    st.save()
  else:
    print("Error")
  return HttpResponseRedirect("/software-training/single-training/pending/")

@login_required
def MarkAsComplete(request, pk):
  #pk =0
  st = TrainingRequest.objects.get(pk=pk)
  if st:
    st.status = 2 #request mark to complete
    st.save()
    messages.success(request, 'Request to mark training complete successfully sent')
  else:
    print("Error")
    messages.error(request, 'Request not sent.Please try again.')
  return HttpResponseRedirect("/software-training/training-planner/")

@login_required
def MarkComplete(request, pk):
  #pk =0
  st = TrainingRequest.objects.get(pk=pk)
  if st and st.status == 2:
    st.status = 1 #mark to complete
    st.cert_status = 1 #allow certificate
    st.save()
    messages.success(request, 'Training Marked as complete.')
  else:
    messages.error(request, 'Something went wrong Please try again')
  return HttpResponseRedirect("/software-training/training-request/rp/markcomplete/")

class OldTrainingListView(ListView):
  queryset = Training.objects.none()
  paginate_by = 50
  template_name = ""
  header = None
  raw_get_data = None
  @method_decorator(group_required("Resource Person"))
  def dispatch(self, *args, **kwargs):
    self.queryset = Training.objects.exclude(id__in=TrainingRequest.objects.filter(participants__gt=0).values_list('id'), ).filter(Q(status__gte=1) & Q(status__lte=3), id__in=TrainingAttendance.objects.all().values_list('training_id').distinct(), academic__state_id__in=self.request.user.resourceperson_set.all().values_list('state_id').distinct())
    self.header = {
      1: SortableHeader('#', False),
      2: SortableHeader('academic', True, 'Institution'),
      3: SortableHeader('academic__state', True, 'State'),
      4: SortableHeader('foss_foss', True, 'Foss'),
      5: SortableHeader('tdate', True, 'Date'),
      6: SortableHeader('id', True, 'Workshop Code'),
      7: SortableHeader('Action', False, ''),
    }
    self.raw_get_data = self.request.GET.get('o', None)
    self.queryset = get_sorted_list(self.request, self.queryset, self.header, self.raw_get_data)
    return super(OldTrainingListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(OldTrainingListView, self).get_context_data(**kwargs)
    context['header'] = self.header
    context['ordering'] = get_field_index(self.raw_get_data)
    return context


class OldStudentListView(ListView):
  queryset = TrainingAttendance.objects.none()
  paginate_by = 0
  template_name = None
  header = None
  raw_get_data = None
  @method_decorator(group_required("Resource Person"))
  def dispatch(self, *args, **kwargs):
    self.queryset = TrainingAttendance.objects.filter(training_id=kwargs['tid'])
    self.header = {
        1: SortableHeader('#', False),
        2: SortableHeader('firstname', True, 'First Name'),
        3: SortableHeader('lastname', True, 'Last Name'),
        4: SortableHeader('email', True, 'Email'),
        5: SortableHeader('gender', True, 'Gender'),
        6: SortableHeader('', False, ''),
    }
    self.raw_get_data = self.request.GET.get('o', None)
    self.queryset = get_sorted_list(self.request, self.queryset, self.header, self.raw_get_data)
    return super(OldStudentListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(OldStudentListView, self).get_context_data(**kwargs)
    context['header'] = self.header
    context['ordering'] = get_field_index(self.raw_get_data)
    return context


class OldTrainingCloseView(CreateView):
  def _find_course(self, foss, category):
    return CourseMap.objects.get(foss= foss, category = category)

  def _create_training_planner(self, year, academic_id, organiser_id, created, even=False):
    tp = None
    semester = 2
    if even:
      year = int(year) -1
      semester = 1
    try:
      tp = TrainingPlanner.objects.get(year=year, academic_id=academic_id, organiser_id=organiser_id, semester__even=even)
    except:
      try:
        tp = TrainingPlanner()
        tp.semester_id = semester
        tp.year = year
        tp.academic_id = academic_id
        tp.organiser_id = organiser_id
        tp.created = created
        tp.updated = created
        tp.save()
      except Exception as e:
        print(e)
    return tp

  def _get_student(self, ta):
    mail = ta.email.strip().lower()
    firstname = ta.firstname.strip()
    lastname = ta.lastname.strip()
    student = None
    if firstname:
      firstname = firstname.upper()
    if lastname:
      lastname = lastname.upper()
    gender = 'Female'
    if ta.gender == 'Male' or ta.gender == 'M':
      gender = 'Male'
    user = None
    try:
      user = User.objects.get(email = mail)
    except:
      user = User.objects.create_user(mail, mail, firstname)
    if user:
      try:
        user.groups.add(student)
      except:
        pass
      try:
        student = Student.objects.get(user = user)
      except:
        student = Student.objects.create(user = user, gender = gender)
    return student

  def _fill_participants_attendance(self, tr, otr, language):
    st_count = 0
    tas = TrainingAttendance.objects.exclude(email=None).filter(training=otr)
    for ta in tas:
      student = self._get_student(ta)
      if not student:
        continue
      if not TrainingAttend.objects.filter(training=tr, student=student).count():
        TrainingAttend.objects.create(training=tr, student=student, language=language)
      st_count += 1
    return st_count

  def dispatch(self, *args, **kwargs):
    if 'tid' in kwargs:
      training = Training.objects.filter(pk=kwargs['tid'])
      others = Department.objects.get(name="Others")
      if training.exists():
        training = training.first()
        try:
          new_training = TrainingRequest.objects.get(pk=training.id)
          new_training = self._fill_participants_attendance(tr, training, training.language)
          new_training.save()
          messages.error(self.request, 'The selected training is already added to Semester-Planner')
        except:
          year = str(datetime.datetime.now().year)
          tdate = datetime.strptime(training.tdate.strftime('%Y-%m-%d'), '%Y-%m-%d')
          even_start = datetime.strptime(year + '-01-01', '%Y-%m-%d')
          even_end = datetime.strptime(year + '-06-30', '%Y-%m-%d')
          if tdate >= even_start and tdate <= even_end:
            tp = self._create_training_planner(year, training.academic_id, training.organiser_id, training.tdate, even=True)
          else:
            tp = self._create_training_planner(year, training.academic_id, training.organiser_id, training.tdate)
          if tp:
            tr = TrainingRequest()
            tr.id = training.id
            tr.sem_start_date = training.tdate
            tr.created = training.created
            tr.updated = training.updated
            tr.batch_id = None
            tr.course = self._find_course(training.foss, 0)
            if not training.department.first():
                training.department.add(others.id)
            tr.department = training.department.first() # what to do if multiple dept
            tr.language = training.language
            tr.training_planner = tp
            tr.status = 1
            tr.save()
            tr_count = self._fill_participants_attendance(tr, training, training.language)
            tr.participants = tr_count
            tr.save()
            messages.success(self.request, 'Training status updated successfully')
        return HttpResponseRedirect('/software-training/old-training/')
      else:
        return PermissionDenied()
    return super(OldTrainingCloseView, self).dispatch(*args, **kwargs)

class OrganiserFeedbackCreateView(CreateView):
    form_class = OrganiserFeedbackForm
    template_name = "organiser_feedback.html"
    success_url = "/home"

    @method_decorator(group_required("Organiser"))
    def get(self, request, *args, **kwargs):
        return render(self.request, self.template_name, {'form': self.form_class()})

    def post(self,  request, *args, **kwargs):
      self.object = None
      form = self.get_form(self.get_form_class())
      if form.is_valid():
        form.save()
        messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
        return HttpResponseRedirect(self.success_url)
      else:
        return self.form_invalid(form)

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class OrganiserFeedbackListView(ListView):
  queryset = None
  paginate_by = 10

  def dispatch(self, *args, **kwargs):
    self.queryset = OrganiserFeedback.objects.all()
    return super(OrganiserFeedbackListView, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(OrganiserFeedbackListView, self).get_context_data(**kwargs)
    context['count'] = OrganiserFeedback.objects.all().count()
    return context

def LatexWorkshopFileUpload(request):
  template_name = 'latex_workshop_file_upload.html'
  if request.method == 'POST':
    form = LatexWorkshopFileUploadForm(request.POST, request.FILES)
    if form.is_valid():
      uploaded_file = request.FILES['file_upload']
      '''
      email = request.POST['email']
      email = email.replace('.', '_')
      email = email.replace('@', '_')
      print(e)mail
      f = open('media/latex/{0}/{1}'.format(email, uploaded_file), 'wb+')
      for data in uploaded_file.chunks():
          f.write(data)
      f.close()
      '''
      form.save()
      form = LatexWorkshopFileUploadForm()
      context={'form': form, 'success': True}
      return render(request, template_name, context)
    else:
      context={'form': form}
      return render(request, template_name, context)
  else:
    form = LatexWorkshopFileUploadForm()
    context={'form':form}
  return render(request, template_name, context)

def may_change_batch(user, batch):
  """Batches and their students: for the organisers of the college (they see all its batches) and administrators."""
  if user.is_superuser or is_administrator(user):
    return True
  return is_organiser(user) and (batch.academic_id == user.organiser.academic_id or batch.organiser_id == user.organiser.id)

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class UpdateStudentName(UpdateView):
  model = User
  form_class = UserForm
  user = None
  def dispatch(self, *args, **kwargs):
    batch = get_object_or_404(StudentBatch, pk=kwargs['bid'])
    if not may_change_batch(self.request.user, batch):
      raise PermissionDenied()
    self.user = get_object_or_404(User, pk=kwargs['pk'], student__studentmaster__batch=batch)      # only a student of this batch
    self.success_url="/software-training/student-batch/"+str(kwargs['bid'])+"/view"
    return super(UpdateStudentName, self).dispatch(*args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super(UpdateStudentName, self).get_context_data(**kwargs)
    context['user'] = self.user
    return context

  def form_valid(self, form, **kwargs):
    try:
      email = form.cleaned_data['email']
      old_email = self.user.email
      self.user.student.gender = form.cleaned_data['gender']
      self.user.student.save()
      self.user.first_name = form.cleaned_data['first_name']
      self.user.last_name = form.cleaned_data['last_name']
      if self.user.email != email:
        try:
          user = User.objects.get(email = email)
          messages.error(self.request, "%s  already exists." % (email))
          return self.form_invalid(form)
        except User.DoesNotExist:
          pass
        # Set verify as false
        self.user.is_active = 0
        self.user.student.verified = 0
        self.user.student.error = 0
        # Save student
        self.user.student.save()
        self.user.email = email
        self.user.username = email
      self.user.save()
      mdluser = MdlUser.objects.get(email=old_email)
      mdluser.email = email
      mdluser.username = email
      mdluser.firstname = form.cleaned_data['first_name']
      mdluser.lastname = form.cleaned_data['last_name']
      mdluser.save()
       #save testattendance table
      test_attendance = TestAttendance.objects.filter(student_id = self.user.student.id)
      if not test_attendance:
        # mdluser = MdlUser.objects.get(email=old_email)
        test_attendance = TestAttendance.objects.filter(mdluser_id=mdluser.id)
        if not test_attendance:
          return HttpResponseRedirect(self.success_url)
        for test in test_attendance:
          test.mdluser_firstname = form.cleaned_data['first_name']
          test.mdluser_lastname = form.cleaned_data['last_name']
          test.save()
      else:
        for test in test_attendance:
            test.mdluser_firstname = form.cleaned_data['first_name']
            test.mdluser_lastname = form.cleaned_data['last_name']
            test.save()
    except Exception:
      pass
    return HttpResponseRedirect(self.success_url)

class STWorkshopFeedbackCreateView(CreateView):
    form_class = STWorkshopFeedbackForm
    template_name = "stworkshop_feedback.html"
    success_url = "/home"

    def get(self, request, *args, **kwargs):
        return render(self.request, self.template_name, {'form': self.form_class()})

    def post(self,  request, *args, **kwargs):
      self.object = None
      form = self.get_form(self.get_form_class())
      if form.is_valid():
        form.save()
        messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
        return HttpResponseRedirect(self.success_url)
      else:
        return self.form_invalid(form)

class STWorkshopFeedbackPreCreateView(CreateView):
    form_class = STWorkshopFeedbackFormPre
    template_name = "stworkshop_feedback_pre.html"
    success_url = "/home"
    user= None

    @method_decorator(login_required)
    def get(self, request, *args, **kwargs):
        return render(self.request, self.template_name, {'form': self.form_class()})

    def post(self,  request, *args, **kwargs):
      self.object = None
      self.user = self.request.user.id
      print((self.user))
      form = self.get_form(self.get_form_class())
      if form.is_valid():
        #form.save()
        return self.form_valid(form)
        #messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
        #return HttpResponseRedirect(self.success_url)
      else:
        print((form.errors))
        return self.form_invalid(form)

    def form_valid(self, form, **kwargs):
      form_data = form.save(commit=False)
      form_data.user = self.request.user
      form_data.save()
      print("saved")
      messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
      return HttpResponseRedirect(self.success_url)





class STWorkshopFeedbackPostCreateView(CreateView):
    form_class = STWorkshopFeedbackFormPost
    template_name = "stworkshop_feedback_post.html"
    success_url = "/home"

    @method_decorator(login_required)
    def get(self, request, *args, **kwargs):
        return render(self.request, self.template_name, {'form': self.form_class()})

    def post(self,  request, *args, **kwargs):
      self.object = None
      form = self.get_form(self.get_form_class())
      if form.is_valid():
        return self.form_valid(form)
        #form.save()
        #messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
        return HttpResponseRedirect(self.success_url)
      else:
        print((form.errors))
        return self.form_invalid(form)

    def form_valid(self, form, **kwargs):
      form_data = form.save(commit=False)
      form_data.user = self.request.user
      form_data.save()
      messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
      return HttpResponseRedirect(self.success_url)

class LearnDrupalFeedbackCreateView(CreateView):
  form_class = LearnDrupalFeedbackForm
  template_name = "learndrupalfeedback.html"
  success_url = "/home"

  def get(self, request, *args, **kwargs):
    # import ipdb; ipdb.set_trace()
    return render(self.request, self.template_name, {'form': self.form_class()})

  def post(self,  request, *args, **kwargs):
      self.object = None
      form = self.get_form(self.get_form_class())
      if form.is_valid():
        return self.form_valid(form)
      else:
        print((form.errors))
        return self.form_invalid(form)

  def form_valid(self, form, **kwargs):
      form_data = form.save(commit=False)
      form_data.save()
      messages.success(self.request, "Thank you for completing this feedback form. We appreciate your input and valuable suggestions.")
      return HttpResponseRedirect(self.success_url)

@login_required
def ReOpenTraining(request, pk):
  st = TrainingRequest.objects.get(pk=pk)
  if st:
    st.status = 0
    st.save()
    messages.success(request, 'Training is now open to mark further attendance.')
  else:
    messages.error(request, 'Request to re-open training is not sent.Please try again.')
  return HttpResponseRedirect("/software-training/select-participants/")


@login_required
def payment_home(request):
  #to get - College name & College Type based on login user
  user = User.objects.get(id = request.user.id)
  try:
    accountexecutive = Accountexecutive.objects.get(user_id = user,status=1)
  except:
    messages.error(request, 'Permission denied. You are not an Account Executive.')
    return HttpResponseRedirect('/software-training')

  amount = "0"
  if accountexecutive.academic.institution_type_id == 5:
      amount = "5000"
  else:
      amount = "25000"

  context ={}
  context['accountexecutive'] = accountexecutive
  context['amount'] = amount
  context['user_id'] = user.id
  context['user'] = user
  context['username'] = user.username
  return render(request, 'payment_home.html', context)

@csrf_exempt
@login_required
def payment_status(request):
  context ={}
  academic_year =  datetime.datetime.today().year

  if request.method == 'POST':
    user = User.objects.get(id = request.user.id)
    try:
      accountexecutive = Accountexecutive.objects.get(user_id = user,status=1)
    except:
      messages.error(request, 'Permission denied. You are not an Account Executive.')
      return HttpResponseRedirect('/software-training')
    amount = "0"

    if accountexecutive.academic.institution_type_id == 5:
        amount = "5000"
    else:
        amount = "25000"

    reqId = 0
    try:
        paymentdetails = PaymentDetails()
        paymentdetails.user = user
        paymentdetails.amount = amount
        paymentdetails.purpose = "Subscription"
        paymentdetails.status = 0
        paymentdetails.description = "Payment Initiated"
        paymentdetails.academic_id = accountexecutive.academic
        paymentdetails.academic_year = academic_year
        paymentdetails.gstno = request.POST['id_gstin']
        paymentdetails.save()
        reqId = paymentdetails.id

    except Exception as e:
        try:
          paymentdetails = PaymentDetails.objects.get(academic_id = accountexecutive.academic.id, academic_year = academic_year)
          reqId = paymentdetail.id
        except:
          return HttpResponseRedirect('/software-training/payment-home')

        if paymentdetails.status == 2:
          return render(request,'payment_status.html',data)
        if paymentdetails.status == 1:
          messages.error(request, 'This college has aready completed the payment.')
          return HttpResponseRedirect('/software-training/payment-home')

        messages.error(request, 'This college has aready initiated the payment.')
        return HttpResponseRedirect('/software-training/payment-home')


    STdata = ''
    user_name = user.first_name+' '+user.last_name
    STdata = CHANNEL_IDstr(reqId)+str(user.id)+str(user_name)+str(amount)+"Subscription"+CHANNEL_ID+CHANNEL_KEY
    print(STdata)
    s = display.value(str(STdata))

    data = {
    'reqId' : CHANNEL_ID+str(reqId),
    'userId':user.id,
    'name':user_name,
    'amount':amount,
    'purpose':'Subscription',
    'channelId':CHANNEL_ID,
    'target':TARGET,
    'random':s
    }
    return render(request,'payment_status.html',data)
  #not post
  else:
    return HttpResponseRedirect('/software-training')

@csrf_exempt
def payment_success(request):
  context = {}
  default_response = '/'
  if request.method == 'POST':
    # requestType    // I/R/J  (I - Immediate response,R- Reconciled & J - Transaction rejected)
    # userId;        // Id of the user
    # amount;        // amount which is to be paid
    # reqId;         // Unique request id of the transaction
    # transId;       // Unique transaction id of IITB Payment gateway
    # refNo;         // Bank transaction reference number
    # provId;        // Payment method like Credit Card/Net Banking etc..
    # status;        // S/F (Status of the transaction)
    # msg;           // Detailed transaction message
    # purpose        // Short Description 
    # random;        // Hash string

    requestType = request.POST.get('requestType')
    userId = request.POST.get('userId')
    amount = request.POST.get('amount')
    reqId = request.POST.get('reqId')
    transId = request.POST.get('transId')
    refNo = request.POST.get('refNo')
    provId = request.POST.get('provId')
    status = request.POST.get('status')
    msg = request.POST.get('msg')
    purpose = request.POST.get('purpose')
    random = request.POST.get('random')

    # Update Context
    context['transId'] = transId
    context['refNo'] = refNo
    context['msg'] = msg
    context['status'] = status
    context['amount'] = amount

    STresponsedata = ''
    STresponsedata = reqId+str(userId)+transId+refNo+amount+status+msg+purpose+CHANNEL_KEY
    STresponsedata_hexa = display.value(str(STresponsedata))
    template_name = 'payment_success.html'
    
    if STresponsedata_hexa == random:
      #School Donation Response
      if 'school_donation' in purpose :
        template = 'donate/school_donation_status.html'
        try:
          sd = SchoolDonation.objects.get(reqId=reqId)
          context['email'] = sd.email
          context['reqId'] = sd.reqId
          context['name'] = sd.name
          context['date'] = sd.created
          transaction = add_transaction(purpose, sd.id, requestType, userId, amount, reqId, transId, refNo, provId, status, msg)
          #send email
          email_status, status_msg = send_transaction_email(sd.email, context)
          sd.mail_status = email_status
          sd.mail_response = status_msg
          sd.save()
        except Exception as e:
          messages.error(request, 'Transaction failed')
        return render(request, template, context)
      #Subscription Responses
      if purpose == 'Subscription':
        try:
          accountexecutive = Accountexecutive.objects.get(user_id = user,status=1)
        except:
          messages.error(request, 'Permission denied. You are not an Account Executive.')
          return HttpResponseRedirect('/software-training')
        
        try:
          pd = PaymentDetails.objects.get(user = user.id, academic_id = accountexecutive.academic.id)
          transaction = add_transaction(purpose, pd.id, requestType, userId, amount, reqId, transId, refNo, provId, status, msg)
          default_response = '/software-training'
        except Exception as e:
          print(e)
          messages.error(request, 'Something went wrong. Can not collect your transaction details. Kindly contact your state resource person.')
          return HttpResponseRedirect('/software-training')

      # Donation Responses
      elif 'Donate' in purpose :
        try:
          pd = DonationPayee.objects.get(id = purpose.split('DonateNEW')[1])
          transaction = add_transaction(purpose, pd.id, requestType, userId, amount, reqId, transId, refNo, provId, status, msg)
          context['form'] = get_updated_form(transaction, 'Donate')
          #template_name = ''
        except:
          messages.error(request, 'Validation of Donation transaction failed')
          return render(request,template_name,context)
        
      # Spoken Goodie Payment Responses
      elif 'Goodie' in purpose:
        try:
          pd = Goodies.objects.get(id = purpose.split('GoodieNEW')[1])
          transaction = add_transaction(purpose, pd.id, requestType, userId, amount, reqId, transId, refNo, provId, status, msg)
          context['form'] = get_updated_form(transaction, 'Goodie')
          #template_name = ''
        except:
          messages.error(request, 'Validation of Goodie Transaction failed')
          return render(request,template_name,context)

      else:
        template_name = 'donate/templates/payment_response.html'
        # Participant of events
        if 'cdcontent' not in purpose:
          try:
            # Getting the participant
            # <event_id>NEW<pid>
            training_participant = Participant.objects.get(
                event=int(purpose.split("NEW")[0]), user=int(userId),
                payment_status_id = int(purpose.split("NEW")[1]))
            default_response = '/training/list_events/ongoing/'
            template_name = 'reg_success.html'
            context['user'] = User.objects.get(id=int(request.POST.get('userId')))
            if status != 'S':
             training_participant.delete()
            else:
              context['participant_obj'] = training_participant
          except:
            messages.error(request, 'Validation of Participant data failed')

        # This part is common for CD Content Payments and Participant payment of events
        try:
          pd = get_payee_id(purpose)
          if pd == 'incorrect_data':
            messages.error(request, 'Incorrect Data')
            return HttpResponseRedirect('/training/list_events/ongoing/')
          transaction = add_transaction(purpose, pd.id, requestType, userId, amount, reqId, transId, refNo, provId, status, msg)
          context['form'] = get_updated_form(transaction , 'CD-Events')
        except :
          messages.error(request, 'Something went wrong. Can not collect your transaction details. Kindly try again in some time.')
          return render(request,template_name,context)
      update_status(pd, status)
      return render(request,template_name,context)
    else:
      messages.error(request, 'Invalid Transaction')
      return HttpResponseRedirect(default_response)
  else:
    messages.error(request, 'Invalid Request')
    return HttpResponseRedirect(default_response)

def add_transaction(purpose, pid, requestType, userId, amount, reqId, transId, refNo, provId, status, msg):
  if purpose == 'Subscription':
    transaction = PaymentTransactionDetails()
  elif 'Donate' in purpose :
    transaction = DonationTransaction()
  elif 'Goodie' in purpose:
    transaction = GoodiesTransaction()
  elif 'school_donation' in purpose:
    transaction = SchoolDonationTransactions()
  else:  
    transaction = PaymentTransaction()

  transaction.paymentdetail_id  =  pid
  transaction.requestType  =  requestType
  transaction.userId_id  =  userId
  transaction.amount  =  amount
  transaction.reqId  = reqId
  transaction.transId  = transId
  transaction.refNo  =  refNo
  transaction.provId  =  provId
  transaction.status  =  status
  transaction.msg  =  msg
  transaction.save()
  return transaction

def get_payee_id(purpose):
  try:
    payee_id = purpose.split('NEW')[1]
    pd = Payee.objects.get(id=int(payee_id))
    return pd  
  except :
    return 'incorrect_data'

def update_status(pd, status):
  if status == 'S':
      pd.status = 1
      pd.description = 'Payment successfull'
  elif status == 'F':
      pd.status = 2
      pd.description = 'Payment fail'
  pd.save()

@login_required
def payment_details(request,choice):
  academic_id = Accountexecutive.objects.filter(user = request.user).values('academic_id','academic_id__institution_name')
  paymentdetails = PaymentDetails.objects.filter(academic_id=academic_id[0]['academic_id'])
  paymenttransactionetails = PaymentTransactionDetails.objects.filter(paymentdetail__in = paymentdetails)
  user = User.objects.get(id = request.user.id)

  context ={}
  context['user'] = user
  context['completed'] = paymenttransactionetails.filter(status='S').count()
  context['failed'] = paymenttransactionetails.filter(status='F').count()
  context['ongoing'] = paymentdetails.filter(status=0).count()
  context['paymentdetails'] = paymenttransactionetails.values('msg','refNo','transId','provId','status',
    'created','paymentdetail_id__amount','paymentdetail_id__academic_year','paymentdetail_id__description')
  context['ongoing_details'] = paymentdetails
  context['tabid'] = choice
  context['college'] = academic_id[0]['academic_id__institution_name']
  return render(request,'payment_details.html',context)

@csrf_exempt
def payment_reconciliation_update(request):
  requestType = request.GET.get('requestType')
  userId = request.GET.get('userId')
  amount = request.GET.get('amount')
  reqId = request.GET.get('reqId')
  transId = request.GET.get('transId')
  refNo = request.GET.get('refNo')
  provId = request.GET.get('provId')
  status = request.GET.get('status')
  msg = request.GET.get('msg')
  purpose = request.GET.get('purpose')
  random = request.GET.get('random')

  STresponsedata = ''
  STresponsedata = str(reqId)+str(userId)+transId+refNo+amount+status+msg+purpose+CHANNEL_KEY
  STresponsedata_hexa = display.value(str(STresponsedata))

  if STresponsedata_hexa == random:
    if purpose == 'Subscription':
      try:
        accountexecutive = Accountexecutive.objects.get(user_id = userId,status__gt=0)
      except:
        print("no ac")
        pass
      try:
        pd = PaymentDetails.objects.get(user_id = userId, academic_id_id = accountexecutive.academic_id)
      except:
        return HttpResponseRedirect("Failed1")
    else:
      pd = get_payee_id(purpose)
      if pd == 'incorrect_data':
        messages.error(request, 'Incorrect Data')
        return HttpResponseRedirect('/training/list_events/ongoing/')
    try:
      transaction = add_transaction(purpose, pd.id, requestType, userId, amount, reqId, transId, refNo, provId, status, msg)
      print("saved")
    except:
      return HttpResponseRedirect("Failed2")
    update_status(pd, status)
  else:
    return HttpResponseRedirect("Invalid")
  return HttpResponse("OK")

@csrf_protect
@login_required
def academic_transactions(request):    
    user = User.objects.get(id=request.user.id)
    rp_states = ResourcePerson.objects.filter(status=1,user=user)
    state = State.objects.filter(id__in=rp_states.values('state'))
    academic_center = request.POST.get('college')
    paymenttransactiondetails = ''
    context = {}
    context['user'] = user
    if request.method == 'POST':
      form = TrainingManagerForm(user,request.POST)

      # if form.is_valid():
      #   form_data = form.cleaned_data
      get_state = request.POST.get('state')
      status = request.POST.get('choices')
      if academic_center in ('None','0',0):
        academic_center = False
      else:
        academic_center = request.POST.get('college')

      if get_state:
        academic_centers = AcademicCenter.objects.filter(state=get_state)
        if academic_center :
          paymentdetails = PaymentDetails.objects.filter(academic_id=academic_center)
        else:
          paymentdetails = PaymentDetails.objects.filter(academic_id__in=academic_centers)
      else:
        academic_centers = AcademicCenter.objects.filter(state__in=state)
        paymentdetails = PaymentDetails.objects.filter(academic_id__in=academic_centers)

      if status == 'O':
        paymentdetails = paymentdetails.filter(status=0)
        if request.POST.get('fdate'):
          if request.POST.get('tdate'):
            paymentdetails = paymentdetails.filter(Q(created__gt=request.POST.get('fdate')) & Q(created__lt= request.POST.get('tdate')))
          else:
            paymentdetails = paymentdetails.filter(created__gt=request.POST.get('fdate'))
        context['ongoing_details'] = paymentdetails.order_by('created')
      else:
        if status in ('S','F'):
          paymenttransactiondetails = PaymentTransactionDetails.objects.filter(paymentdetail_id__in = paymentdetails, status=str(status)).exclude(requestType='R')
        if status == 'R':
          paymenttransactiondetails = PaymentTransactionDetails.objects.filter(paymentdetail_id__in = paymentdetails, requestType='R')

        if request.POST.get('fdate'):
          if request.POST.get('tdate'):
            paymenttransactiondetails = paymenttransactiondetails.filter(Q(created__gt=request.POST.get('fdate')) & Q(created__lt= request.POST.get('tdate')))
          else:
            paymenttransactiondetails = paymenttransactiondetails.filter(created__gt=request.POST.get('fdate'))

        context['transactiondetails'] = paymenttransactiondetails
        if status == 'R':
          context['total'] = paymenttransactiondetails.aggregate(Sum('amount'))

    else:
      form = TrainingManagerForm(user=request.user)
    context['form'] = form
    return render(request, 'payment.html', context)

def trainingrequest(request, role, status):
  context = {}
  user = request.user
  template_name = None
  header = None
  raw_get_data = None
  now= datetime.datetime.now()
  year = now.year
  month =now.month

  current_sem_type_even = 0 #odd
  if month < 6:
    current_sem_type_even = 1 #even

  prev_sem_type = 'even'
  prev_sem_year = year
  if current_sem_type_even:
    prev_sem_type = 'odd'
    prev_sem_year = (year - 1)
  prev_sem_start_date, prev_sem_end_date = get_prev_semester_duration(prev_sem_type, prev_sem_year)
  
  if not (user.is_authenticated and (is_resource_person(user) or is_administrator(user))):
    raise PermissionDenied()

  if (not role ) or (not status):
    raise PermissionDenied()
  else:
    status_list = {'pending': 0, 'completed': 1, 'markcomplete':2, 'pendingattendance':3}
    roles = ['rp', 'em']
    user = request.user
    if role in roles and status in status_list:
      if status == 'completed':
        queryset = TrainingRequest.objects.filter(
          training_planner__academic_id__in=AcademicCenter.objects.filter(
            state__in = State.objects.filter(
              resourceperson__user_id=user,
              resourceperson__status=1
            )
          ).values_list('id'),
          status=1,
          participants__gt=0
        ).order_by('-updated')
      elif status == 'pending':
        queryset = TrainingRequest.objects.filter(
          training_planner__academic_id__in=AcademicCenter.objects.filter(
            state__in = State.objects.filter(
              resourceperson__user_id=user,
              resourceperson__status=1
            )
          ).values_list('id'),
          status=0
        ).order_by('-updated')
      elif status == 'markcomplete':
        if is_administrator(user):
          queryset = TrainingRequest.objects.filter(status=2).order_by('-updated')
        else:
          queryset = TrainingRequest.objects.filter(
            training_planner__academic_id__in=AcademicCenter.objects.filter(
              state__in = State.objects.filter(
                resourceperson__user_id=user,
                resourceperson__status=1
              )
            ).values_list('id'),
            status=2
          ).order_by('-updated')
      elif status == 'pendingattendance':
        queryset = TrainingRequest.objects.filter(
          training_planner__academic_id__in=AcademicCenter.objects.filter(
            state__in = State.objects.filter(
              resourceperson__user_id=user,
              resourceperson__status=1,
            )
          ).values_list('id'),
          status = 1, participants = 0, training_planner__semester__name = prev_sem_type , sem_start_date__gte = prev_sem_start_date
        )

      header = {
        1: SortableHeader('#', False),
        2: SortableHeader(
          'training_planner__academic__state__name',
          True,
          'State'
        ),
        3: SortableHeader(
          'training_planner__academic__academic_code',
          True,
          'Code'
        ),
        4: SortableHeader(
          'training_planner__academic__institution_name',
          True,
          'Institution'
        ),
        5: SortableHeader('batch__department__name', True, 'Department / Batch'),
        6: SortableHeader('course__foss__foss', True, 'Course Name'),
        7: SortableHeader('course_type', True, 'Course Type'),
        8: SortableHeader(
          'training_planner__organiser__user__first_name',
          True,
          'Organiser'
        ),
        9: SortableHeader(
          'sem_start_date',
          True,
          'Sem Start Date / Training Date'
        ),
        10: SortableHeader('participants', True, 'Participants'),
        #11: SortableHeader('Action', False)
      }
      raw_get_data = request.GET.get('o', None)
      queryset = get_sorted_list(
        request,
        queryset,
        header,
        raw_get_data
      )
      if status == 'completed':
        collection= TrainingRequestFilter(request.GET, queryset=queryset, user=user, rp_completed=True)
      elif status == 'pending':
        collection= TrainingRequestFilter(request.GET, queryset=queryset, user=user, rp_ongoing=True)
      elif status == 'markcomplete':
        collection= TrainingRequestFilter(request.GET, queryset=queryset, user=user, rp_markcomplete=True)
      elif status == 'pendingattendance':
        collection= TrainingRequestFilter(request.GET, queryset=queryset, user=user, rp_pendingattendance=True)
    else:
      raise PermissionDenied()

    context['form'] = collection.form
    page = request.GET.get('page')
    collection = get_page(collection.qs, page)
    context['collection'] =  collection
    context['role'] = role
    context['status'] = status
    context['header'] = header
    context['ordering'] = get_field_index(raw_get_data)

  return render(request,'training_list.html',context)


def CertificateRequest(request, role, choice):
  queryset = None
  user = request.user
  header = None
  raw_get_data = None
  now= datetime.datetime.now()
  year = now.year
  month =now.month
  roles = ['rp', 'em']
  context = {}

  if not (user.is_authenticated and (is_resource_person(user) or is_administrator(user))):
        raise PermissionDenied()

  if (not 'role') or (not 'choice'):
      raise PermissionDenied()

  if role in roles and choice == 'training':
    if is_administrator(user):
      queryset = TrainingRequest.objects.filter(status=1, cert_status=2).order_by('-updated')
    else:
      queryset = TrainingRequest.objects.filter(
        training_planner__academic_id__in=AcademicCenter.objects.filter(
          state__in = State.objects.filter(
            resourceperson__user_id=user,
            resourceperson__status=1
          )
        ).values_list('id'),
        status=1,
        cert_status=2
      ).order_by('-updated')
    header = {
      1: SortableHeader('#', False),
      2: SortableHeader(
        'training_planner__academic__state__name',
        True,
        'State'
      ),
      3: SortableHeader(
        'training_planner__academic__academic_code',
        True,
        'Code'
      ),
      4: SortableHeader(
        'training_planner__academic__institution_name',
        True,
        'Institution'
      ),
      5: SortableHeader('batch__department__name', True, 'Department / Batch'),
      6: SortableHeader('course__foss__foss', True, 'Course Name'),
      7: SortableHeader('course_type', True, 'Course Type'),
      8: SortableHeader(
        'training_planner__organiser__user__first_name',
        True,
        'Organiser'
      ),
      9: SortableHeader(
        'sem_start_date',
        True,
        'Sem Start Date / Training Date'
      ),
      10: SortableHeader('participants', True, 'Participants'),
      11: SortableHeader('Action', False)
    }
    raw_get_data = request.GET.get('o', None)
    queryset = get_sorted_list(
      request,
      queryset,
      header,
      raw_get_data
    )
    collection = TrainingRequestFilter(request.GET, queryset=queryset, user=user, rp_completed=True)
  else:
    raise PermissionDenied()

  context['form'] = collection.form
  page = request.GET.get('page')
  collection = get_page(collection.qs, page)
  context['collection'] =  collection
  context['role'] = role
  context['choice'] = choice
  context['header'] = header
  context['ordering'] = get_field_index(raw_get_data)
  return render(request,'certificate_request_list.html',context)

@login_required
def RequestCertificate(request, trid):
  training = TrainingRequest.objects.get(pk=trid)
  if training:
    training.cert_status = 2 #request to generate
    training.save()
    messages.success(request, 'Request to generate participation certificate has successfully sent')
  else:
    print("Error")
    messages.error(request, 'Request not sent.Please try again.')
  return HttpResponseRedirect("/software-training/training-planner/")

@login_required
def GenerateCertificate(request, trid):
  training = TrainingRequest.objects.get(pk=trid)
  if training and training.status == 1 and training.cert_status == 2:
    training.cert_status = 1 #mark to generate
    training.save()
    messages.success(request, 'Certificates generated.')
  else:
    messages.error(request, 'Something went wrong Please try again')
  return HttpResponseRedirect("/software-training/certificate-request/rp/training/") 


class AllTrainingCertificateView(TrainingCertificate, View):  
  @method_decorator(group_required("Organiser"))
  def dispatch(self, *args, **kwargs):
    return super(AllTrainingCertificateView, self).dispatch(*args, **kwargs)
  def get(self, request, *args, **kwargs):
    ta_list = None
    try:
      ta_list = TrainingAttend.objects.filter(training_id=kwargs['trid'])
    except ObjectDoesNotExist:
      messages.error(self.request, "Record not found")
      pass    

    output = PdfWriter()

    for ta in ta_list:
      semsplit = re.split('-|, ',ta.training.training_planner.get_semester())
      sem_start = semsplit[0]+semsplit[2]

      training_end = ta.training.sem_start_date+timedelta(days=60)

      response = HttpResponse(content_type='application/pdf')
      filename = (ta.training.course.foss.foss+"-Participant-Certificate").replace(" ", "-");

      response['Content-Disposition'] = 'attachment; filename='+filename+'.pdf'
      imgTemp = BytesIO ()
      imgDoc = canvas.Canvas(imgTemp)

      # Title
      imgDoc.setFont('Helvetica', 35, leading=None)

      academic_code = ta.training.training_planner.academic.academic_code

      certificate_title, title_y = get_participation_certificate_title(
          academic_code=academic_code,
          normal_title_y=470,
          wgf_title_y=400
      )

      imgDoc.drawCentredString(420, title_y, certificate_title)

      #date
      if ta.training.department.id != 169:
        imgDoc.setFont('Helvetica', 18, leading=None)
        imgDoc.drawCentredString(211, 115, self.custom_strftime('%d %B %Y', training_end))

      #password
      certificate_pass = ''
      imgDoc.setFillColorRGB(211, 211, 211)
      imgDoc.setFont('Helvetica', 10, leading=None)
      imgDoc.drawString(10, 6, certificate_pass)

      # Draw image on Canvas and save PDF in buffer
      imgPath = get_signature(ta.training.training_start_date)
      signature_width = 160
      signature_height = get_aspect_height(imgPath, signature_width)
      right_margin = 10
      signature_x = imgDoc._pagesize[0] - right_margin
      signature_y = 110
      imgDoc.drawImage(imgPath,signature_x,signature_y,signature_width,signature_height,mask='auto')
      #paragraphe
      text = get_training_cert_text(ta)
      name = f"{ta.student.user.first_name} {ta.student.user.last_name}"
      foss = ta.training.course.foss.foss

      centered = ParagraphStyle(name = 'centered',
        fontSize = 16,
        leading = 30,
        alignment = 0,
        spaceAfter = 20
      )

      page_width, page_height = imgDoc._pagesize
      text_width = 630

      p = Paragraph(text, centered)
      paragraph_width, paragraph_height = p.wrap(text_width, 200)
      x_start = (page_width + 250 - text_width) / 2

      content_y = get_adjusted_content_y(name, foss, 7 * cm)
      p.drawOn(imgDoc, x_start, content_y)
      imgDoc.save()
      # Use PyPDF to merge the image-PDF into the template
      template_path = get_training_certificate(ta)
      page = read_pdf(template_path).pages[0]

      #Save the result
      add_text(output, page, imgTemp)

    #stream to browser
    outputStream = response
    output.write(response)
    outputStream.close()

    return response


class StudentGradeFilter(UserPassesTestMixin, FormView):
  template_name = 'events/templates/student_grade_filter.html'
  form_class = StudentGradeFilterForm
  success_url = '/software-training/student-grade-filter/' 

  #get current job(Job) & pending jobs(List of Jobs)
  def get_redis_data(self):
    redis_data = {}
    try:
      workers = Worker.all(queue=TOPPER_QUEUE)
      if workers:
        worker = workers[0]
        worker_status = worker.get_state()
        current_job = worker.get_current_job()
        redis_data['current_job'] = current_job
        redis_data['worker_status']=worker_status
      pending_jobs = TOPPER_QUEUE.get_jobs()
      redis_data['pending_jobs']=pending_jobs
    except:
      print("error in getting worker ")
    return redis_data

  def get_topper_cache_keys(self):
    cache_keys = ()
    with connection.cursor() as cursor:
      cursor.execute("SELECT *  FROM topper_cache_table")
      cache_keys=cursor.fetchall()
    keys = [item[0][3:] for item in cache_keys]
    
    return keys

  def get_dict_val(self):
    fosses = FossCategory.objects.values('id','foss')
    dict_id_foss = {}
    for item in fosses:
      dict_id_foss[item['id']] = item['foss']

    states = State.objects.values('id','name')
    dict_id_state = {}
    for item in states:
      dict_id_state[item['id']] = item['name']

    cities = City.objects.values('id','name')
    dict_id_city = {}
    for item in cities:
      dict_id_city[item['id']] = item['name']

    institutes = InstituteType.objects.values('id','name')
    dict_id_insti = {}
    for item in institutes:
      dict_id_insti[item['id']] = item['name']
    return dict_id_foss, dict_id_state, dict_id_city, dict_id_insti

  def get_formatted_query(self,keys):
    dict_id_foss, dict_id_state, dict_id_city, dict_id_insti = self.get_dict_val()
    formatted_queries = [] # list of dictionaries, id = filter field & value = selected value
    foss_str,state_str,city_str,institutes_str='','','',''
    for key in keys:
      d = {}
      if isinstance(key,str):
        fields = key.split(':')
      elif isinstance(key,Job):
        fields = key.args[0].split(':')
        d['enqueued_at'] = key.enqueued_at
      else :
        return formatted_queries
      foss_ids, state, city, grade, insti, active_status, from_date, to_date = fields
      if foss_ids : foss_str = ','.join(dict_id_foss.get(int(id)) for id in foss_ids.split(';'))
      if state : state_str = ','.join(dict_id_state.get(int(id)) for id in state.split(';'))
      if city : city_str = ','.join(dict_id_city.get(int(id)) for id in city.split(';'))
      if insti : institutes_str = ','.join(dict_id_insti.get(int(id)) for id in insti.split(';'))
      
      d['foss'] = foss_str
      d['grade'] = grade
      d['state'] = state_str
      d['city'] = city_str
      d['insti'] = institutes_str
      d['from_date'] = from_date
      d['to_date'] = to_date
      formatted_queries.append(d)
    return formatted_queries

  def get_query_data(self):
    redis_data=self.get_redis_data()
    topper_cache_keys=self.get_topper_cache_keys()
    completed = self.get_formatted_query(topper_cache_keys)
    pending = self.get_formatted_query(redis_data.get('pending_jobs'))
    current = self.get_formatted_query([redis_data.get('current_job')])

    return redis_data,topper_cache_keys,completed,pending,current

  def get(self, request, *args, **kwargs):
    redis_data,topper_cache_keys,completed,pending,current=self.get_query_data()
    form = StudentGradeFilterForm()
    return self.render_to_response(self.get_context_data(form=form,redis_data=redis_data,topper_cache_keys=topper_cache_keys,completed=completed,pending=pending,current=current))

  def test_func(self):
        return self.request.user.is_superuser or self.request.user.groups.filter(name='HR-Manager').exists()
  
  def form_valid(self, form):
    """
    If the form is valid, redirect to the supplied URL.
    """
    result=[]
    if form.is_valid:
      foss = [x for x in form.cleaned_data['foss']]
      state = [s for s in form.cleaned_data['state']]
      city = [c for c in form.cleaned_data['city']]
      grade = form.cleaned_data['grade']
      activation_status = form.cleaned_data['activation_status']
      institution_type = [t for t in form.cleaned_data['institution_type']]
      from_date = form.cleaned_data['from_date']
      to_date = form.cleaned_data['to_date']
      foss_ids=[f.pk for f in foss]
      foss_ids.sort()
      state_ids=[s.pk for s in state]
      state_ids.sort()
      city_ids=[c.pk for c in city]
      city_ids.sort()
      institution_type_ids=[t.pk for t in institution_type]
      institution_type_ids.sort()
      key=';'.join([str(f) for f in foss_ids])+':'+';'.join([str(s) for s in state_ids])+':'+';'.join([str(c) for c in city_ids])+':'+str(grade)+':'+';'.join([str(t) for t in institution_type_ids])+':'+str(activation_status)+':'+str(from_date).replace(" ", "")+':'+str(to_date).replace(" ", "")
      result=caches['file_cache'].get(key)
      if not result:
        if TOPPER_WORKER_STATUS:
          try:
            Job.fetch(topper_job_id(key), connection=REDIS_CLIENT)
            messages.success(self.request, "We are working on filtering the results for you. Please refresh after some time.")
          except:
            async_filter_student_grades(key)
            messages.success(self.request, "We are working on filtering the results for you. Please refresh after some time.")
        else:
          result=filter_student_grades(key)

    redis_data,topper_cache_keys,completed,pending,current=self.get_query_data()
    return self.render_to_response(self.get_context_data(form=form, result=result,redis_data=redis_data,topper_cache_keys=topper_cache_keys,completed=completed,pending=pending,current=current))


class AcademicKeyCreateView(CreateView):
    form_class = AcademicPaymentStatusForm
    model = AcademicPaymentStatus
    template_name = "academic_payment_details_form.html"
    success_url = "/software-training/academic_payment_details/"

    @method_decorator(group_required("Resource Person"))
    def get(self, request, *args, **kwargs):
        return render(self.request, self.template_name, {'form': self.form_class()})

    @method_decorator(group_required("Resource Person"))
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def form_valid(self, form, **kwargs):
      from django.utils import timezone
      self.object = form.save(commit=False)
      self.object.entry_user = self.request.user
      self.object.verification_status = 1
      self.object.approved_by = self.request.user
      self.object.approved_on = timezone.now()
      self.object.save()
      

      u_key = uuid.uuid1()
      hex_key = u_key.hex


      Subscription_time = int(self.object.subscription)
      expiry_date = self.object.expiry_date or (self.object.payment_date + timedelta(days=Subscription_time))

      ac_key = AcademicKey()      
      ac_key.ac_pay_status = self.object
      ac_key.academic = self.object.academic
      ac_key.u_key = u_key
      ac_key.hex_key = hex_key
      ac_key.expiry_date = expiry_date
      ac_key.save()

      # Send confirmation email (with attached receipt PDF) to organisers (status 1 or 3) of that academic center
      organiser_emails = list(
          Organiser.objects.filter(academic=self.object.academic, status__in=[1, 3])
          .exclude(user__email='')
          .values_list('user__email', flat=True)
      )
      recipients = set(organiser_emails)
      if self.object.email:
          recipients.add(self.object.email)
      recipients = [e for e in recipients if e]
      if recipients:
          send_email('Academic Payment Added By Manager', to=recipients, instance=self.object)

      messages.success(self.request, "Payment Details for academic is added successfully.")
      return HttpResponseRedirect(self.success_url)


class OrganiserAcademicKeyCreateView(CreateView):
    form_class = OrganiserAcademicPaymentStatusForm
    model = AcademicPaymentStatus
    template_name = "organiser_academic_payment_details_form.html"
    success_url = "/software-training/organiser_academic_payment_details/"

    @method_decorator(group_required("Organiser"))
    def get(self, request, *args, **kwargs):
        academic_id = getattr(self.request.user.organiser, 'academic_id', None)
        initial_data = {}
        if academic_id:
            try:
                ac = AcademicCenter.objects.get(id=academic_id)
                initial_data = {
                    'academic': academic_id,
                    'state': ac.state_id,
                    'college_type': ac.institution_type.name,
                }
                latest_payment = AcademicPaymentStatus.objects.filter(academic_id=academic_id).latest('entry_date')
                initial_data['name_of_the_payer'] = latest_payment.name_of_the_payer
                initial_data['salutation'] = getattr(latest_payment, 'salutation', 'Principal') or 'Principal'
                initial_data['email'] = latest_payment.email
                initial_data['phone'] = latest_payment.phone
                initial_data['pan_number'] = latest_payment.pan_number
                initial_data['gst_number'] = latest_payment.gst_number
                initial_data['payment_status'] = "Renewal"
            except AcademicPaymentStatus.DoesNotExist:
                initial_data['salutation'] = "Principal"
                initial_data['payment_status'] = "New"
            except AcademicCenter.DoesNotExist:
                pass
        form = self.form_class(initial=initial_data)
        return render(self.request, self.template_name, {'form': form})

    @method_decorator(group_required("Organiser"))
    def post(self, request, *args, **kwargs):
        return super(OrganiserAcademicKeyCreateView, self).post(request, *args, **kwargs)

    def form_valid(self, form, **kwargs):
        self.object = form.save(commit=False)
        self.object.entry_user = self.request.user
        self.object.verification_status = 0 # Pending
        
        # Ensure academic is correctly set for organiser if not bound in POST
        if hasattr(self.request.user, 'organiser') and self.request.user.organiser.academic:
            self.object.academic = self.request.user.organiser.academic
            self.object.state = self.request.user.organiser.academic.state

        self.object.save()
        
        u_key = uuid.uuid1()
        hex_key = u_key.hex

        Subscription_time = int(self.object.subscription)
        expiry_date = self.object.expiry_date or (self.object.payment_date + timedelta(days=Subscription_time))

        ac_key = AcademicKey()      
        ac_key.ac_pay_status = self.object
        ac_key.academic = self.object.academic
        ac_key.u_key = u_key
        ac_key.hex_key = hex_key
        ac_key.expiry_date = expiry_date
        ac_key.save()

        messages.success(self.request, "Payment Details for academic is added successfully.")
        return HttpResponseRedirect(self.success_url)


class FetchAcademicDetailsView(View):
  @method_decorator(group_required("Resource Person"))      # like the form that asks for them
  def get(self, request):
    academic_id = request.GET.get('academic_id')
    if academic_id:
      try:
      # Retrieve the latest entry for the given academic center
        ac = AcademicCenter.objects.get(id=academic_id)
        data = {
          'college_type': ac.institution_type.name,
        }
        latest_payment = AcademicPaymentStatus.objects.filter(academic_id=academic_id).latest('entry_date')
        data['success'] = True
        data['name_of_the_payer'] = latest_payment.name_of_the_payer
        data['salutation'] = getattr(latest_payment, 'salutation', 'Principal') or 'Principal'
        data['email'] = latest_payment.email
        data['phone'] = latest_payment.phone
        data['pan_number'] = latest_payment.pan_number
        data['gst_number'] = latest_payment.gst_number
        data['payment_status'] = "Renewal"
      except Exception as e:
        data['success'] = False
        data['salutation'] = "Principal"
        data['payment_status'] = "New"
    else:
      data['success'] = False
      data['salutation'] = "Principal"
      data['payment_status'] = "New"
    return JsonResponse(data)

def may_map_moodle(user):
  """The groups that see the link (setting MOODLE_ADMIN_ROLES) and administrators."""
  return user.is_superuser or is_administrator(user) or user.groups.filter(id__in=getattr(settings, 'MOODLE_ADMIN_ROLES', [])).exists()

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class MoodleMappingView(View):
  template_name = 'moodle_mapping.html'

  def dispatch(self, *args, **kwargs):
    if not may_map_moodle(self.request.user):
      raise PermissionDenied()
    return super().dispatch(*args, **kwargs)

  def get_moodle_courses(self):
    with connections['moodle'].cursor() as cursor:
      cursor.execute("SELECT id, fullname FROM mdl_course ORDER BY fullname")
      return cursor.fetchall()

  def get(self, request, *args, **kwargs):
    courses = self.get_moodle_courses()
    form = MoodleMappingForm(moodle_courses=[(c[0], "{} [ID: {}]".format(c[1], c[0])) for c in courses])
    return render(request, self.template_name, {'form': form})

  def post(self, request, *args, **kwargs):
    courses = self.get_moodle_courses()
    mdl_course_id = request.POST.get('moodle_course')
    quizzes = []
    if mdl_course_id:
      with connections['moodle'].cursor() as cursor:
        cursor.execute("SELECT id, name FROM mdl_quiz WHERE course = %s", [mdl_course_id])
        quizzes = [(str(q[0]), "{} [ID: {}]".format(q[1], q[0])) for q in cursor.fetchall()]

    form = MoodleMappingForm(
      request.POST,
      moodle_courses=[(c[0], "{} [ID: {}]".format(c[1], c[0])) for c in courses],
      moodle_quizzes=quizzes
    )
    if form.is_valid():
      foss = form.cleaned_data.get('foss')
      new_foss_name = form.cleaned_data.get('new_foss')
      lab_course = form.cleaned_data.get('lab_course')
      new_lab_course_name = form.cleaned_data.get('new_lab_course')
      language = form.cleaned_data['language']
      level = form.cleaned_data['level']
      mdl_course_id = form.cleaned_data['moodle_course']
      mdl_quiz_id = form.cleaned_data['moodle_quiz']
      test = form.cleaned_data.get('test', True)
      category = form.cleaned_data.get('category', 1)

      # Handle New FOSS
      if not foss and new_foss_name:
        foss, created = FossCategory.objects.get_or_create(
          foss=new_foss_name,
          defaults={
            'description': 'Auto-created via Moodle Mapping Form',
            'status': True,
            'user': request.user
          }
        )

      # Handle new course
      if not lab_course and new_lab_course_name:
        lab_course, created = LabCourse.objects.get_or_create(name=new_lab_course_name)

      if not foss:
        messages.error(request, "Please select an existing FOSS or provide a new FOSS name.")
        return render(request, self.template_name, {'form': form})

      # FossAvailableForWorkshop
      FossAvailableForWorkshop.objects.get_or_create(foss=foss, language=language, defaults={'status': True})

      # CourseMap
      CourseMap.objects.update_or_create(
        foss=foss, 
        category=category, 
        defaults={'course': lab_course, 'test': test}
      )

      # FossMdlCourses
      mapping, created = FossMdlCourses.objects.update_or_create(
        foss=foss,
        language=language,
        level=level,
        defaults={'mdlcourse_id': mdl_course_id, 'mdlquiz_id': mdl_quiz_id}
      )

      messages.success(request, "Moodle Mapping saved successfully!")
      return HttpResponseRedirect('/software-training/')
    
    return render(request, self.template_name, {'form': form})

@method_decorator(login_required(login_url="/accounts/login/"), name="dispatch")
class GetMoodleQuizzesView(View):
  def dispatch(self, *args, **kwargs):
    if not may_map_moodle(self.request.user):
      raise PermissionDenied()
    return super().dispatch(*args, **kwargs)

  def get(self, request, *args, **kwargs):
    course_id = request.GET.get('course_id')
    quizzes = []
    if course_id:
      with connections['moodle'].cursor() as cursor:
        cursor.execute("SELECT id, name FROM mdl_quiz WHERE course = %s", [course_id])
        quizzes = cursor.fetchall()
    
    data = [{'id': q[0], 'name': "{} [ID: {}]".format(q[1], q[0])} for q in quizzes]
    return JsonResponse(data, safe=False)


# --- Academic Center Payment Verification Workflow ---


class OrganiserPaymentHistoryView(ListView):
    model = AcademicPaymentStatus
    template_name = 'organiser_payment_history.html'
    context_object_name = 'collection'
    paginate_by = 50

    @method_decorator(group_required("Organiser"))
    def dispatch(self, *args, **kwargs):
        return super(OrganiserPaymentHistoryView, self).dispatch(*args, **kwargs)

    def get_queryset(self):
        academic_id = getattr(self.request.user.organiser, 'academic_id', None)
        if not academic_id:
            return AcademicPaymentStatus.objects.none()
        return AcademicPaymentStatus.objects.filter(
            academic_id=academic_id
        ).select_related('academic', 'state').order_by('-entry_date')


class PaymentVerificationDashboardView(ListView):
    model = AcademicPaymentStatus
    template_name = 'payment_verification_dashboard.html'
    context_object_name = 'collection'
    paginate_by = 50
    raw_get_data = None

    @method_decorator(group_required("Payment Verification Staff"))
    def dispatch(self, *args, **kwargs):
        return super(PaymentVerificationDashboardView, self).dispatch(*args, **kwargs)

    def get_queryset(self):
        qs = AcademicPaymentStatus.objects.select_related('academic', 'state').order_by('-entry_date')
        user = self.request.user
        self.filter = PaymentVerificationFilter(self.request.GET, queryset=qs, user=user)
        self.header = {
            1: SortableHeader('#', False),
            2: SortableHeader('state', True, 'State'),
            3: SortableHeader('academic__academic_code', True, 'Academic Code'),
            4: SortableHeader('academic__institution_name', True, 'Institution'),
            5: SortableHeader('name_of_the_payer', True, 'Payer Name'),
            6: SortableHeader('amount', True, 'Amount'),
            7: SortableHeader('payment_date', True, 'Payment Date'),
            8: SortableHeader('verification_status', True, 'Status'),
            9: SortableHeader('actions', False, 'Actions'),
        }
        self.raw_get_data = self.request.GET.get('o', None)
        self.queryset = get_sorted_list(self.request, self.filter.qs, self.header, self.raw_get_data)
        return self.queryset

    def get_context_data(self, **kwargs):
        context = super(PaymentVerificationDashboardView, self).get_context_data(**kwargs)
        context['form'] = self.filter.form
        context['header'] = self.header
        context['ordering'] = get_field_index(self.raw_get_data)
        
        # Paginate results 
        page = self.request.GET.get('page')
        context['collection'] = get_page(self.filter.qs, page)
        return context


class PaymentVerificationDetailView(DetailView):
    model = AcademicPaymentStatus
    template_name = 'payment_verification_detail.html'
    context_object_name = 'record'

    @method_decorator(group_required("Payment Verification Staff"))
    def dispatch(self, *args, **kwargs):
        return super(PaymentVerificationDetailView, self).dispatch(*args, **kwargs)

    def get_object(self, queryset=None):
        return super(
            PaymentVerificationDetailView, self
        ).get_object(queryset)

    def get_context_data(self, **kwargs):
        context = super(PaymentVerificationDetailView, self).get_context_data(**kwargs)
        if self.object and self.object.academic:
            context['organisers'] = Organiser.objects.filter(
                academic=self.object.academic,
                status__in=[1, 3]
            ).select_related('user').order_by('user__first_name', 'user__last_name')
        else:
            context['organisers'] = Organiser.objects.none()
        return context


@group_required("Payment Verification Staff")
def AcademicPaymentApproveView(request, pk):
    payment = get_object_or_404(AcademicPaymentStatus, pk=pk)

    if payment.verification_status != 1:
        payment.verification_status = 1
        payment.approved_by = request.user
        payment.approved_on = timezone.now()
        payment.save()
        
        # AcademicKey generation
        if not payment.academickey_set.exists():
            add_Academic_key(payment, payment.subscription)
        else:
            
            key = payment.academickey_set.first()
            if key:
                users = get_users_from_acad(key.academic_id)
                update_subscription(users, key.expiry_date)
        
        # Send approval email
        send_email('Academic Payment Approved', to=[payment.email], instance=payment)
        messages.success(request, 'Payment details approved successfully.')
    else:
        messages.warning(request, 'Payment is already approved.')
        
    return HttpResponseRedirect('/software-training/payment-verification/')


@group_required("Payment Verification Staff")
def AcademicPaymentRejectView(request, pk):
    payment = get_object_or_404(AcademicPaymentStatus, pk=pk)

    payment.verification_status = 2
    payment.approved_by = request.user
    payment.approved_on = timezone.now()
    
    remarks = request.POST.get('remarks')
    if remarks:
        payment.remarks = remarks
    payment.save()
    
    # Send rejection email
    send_email('Academic Payment Rejected', to=[payment.email], instance=payment)
    messages.success(request, 'Payment details rejected successfully.')
    
    return HttpResponseRedirect('/software-training/payment-verification/')


class DownloadReceiptView(View):
    @method_decorator(login_required)
    def get(self, request, pk, *args, **kwargs):
        payment = get_object_or_404(AcademicPaymentStatus, pk=pk)
        
        # access control for download
        is_staff = request.user.groups.filter(name='Payment Verification Staff').exists() or request.user.is_superuser
        is_owner = hasattr(request.user, 'organiser') and request.user.organiser.academic_id == payment.academic_id
        
        if not (is_staff or is_owner):
            raise PermissionDenied("You do not have permission to download this receipt.")
            
        if payment.verification_status not in (1, None):
            raise PermissionDenied("Receipt is not verified/approved yet.")
            
        try:
            pdf_buffer = generate_payment_receipt_pdf(payment)
            response = HttpResponse(pdf_buffer.read(), content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename=receipt_{payment.id}.pdf'
            return response
        except Exception as e:
            return HttpResponse("Error generating receipt PDF.", status=500)


class DownloadLOAView(View):
    @method_decorator(login_required)
    def get(self, request, pk, *args, **kwargs):
        payment = get_object_or_404(AcademicPaymentStatus, pk=pk)
        
        # access control for download
        is_staff = request.user.groups.filter(name='Payment Verification Staff').exists() or request.user.is_superuser
        is_owner = hasattr(request.user, 'organiser') and request.user.organiser.academic_id == payment.academic_id
        
        if not (is_staff or is_owner):
            raise PermissionDenied("You do not have permission to download this Letter of Association.")
            
        if payment.verification_status not in (1, None):
            raise PermissionDenied("Letter of Association is not verified/approved yet.")
            
        try:
            pdf_buffer = generate_letter_of_association_pdf(payment)
            response = HttpResponse(pdf_buffer.read(), content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename=letter_of_association_{payment.id}.pdf'
            return response
        except Exception as e:
            return HttpResponse("Error generating Letter of Association PDF.", status=500)


class DownloadLOCView(View):
    @method_decorator(login_required)
    def get(self, request, pk, *args, **kwargs):
        payment = get_object_or_404(AcademicPaymentStatus, pk=pk)
        
        # access control for download
        is_staff = request.user.groups.filter(name='Payment Verification Staff').exists() or request.user.is_superuser
        is_owner = hasattr(request.user, 'organiser') and request.user.organiser.academic_id == payment.academic_id
        
        if not (is_staff or is_owner):
            raise PermissionDenied("You do not have permission to download this Certificate of Training.")
            
        if payment.verification_status not in (1, None):
            raise PermissionDenied("Payment is not verified/approved yet.")

        report_type = request.GET.get('report_type')
        academic_year = request.GET.get('academic_year')

        sub_days = int(payment.subscription) if payment.subscription and str(payment.subscription).isdigit() else 365
        is_half_yearly = (str(report_type).lower() in ('half_yearly', 'half-yearly')) if report_type else (sub_days <= 182)

        # Check completion requirement (staff/superuser can preview/download anytime)
        if not is_staff:
            if is_half_yearly:
                if not payment.is_half_yearly_available:
                    from dateutil.relativedelta import relativedelta
                    start_dt = getattr(payment, 'effective_start_date', None) or payment.payment_date
                    half_date = (start_dt + relativedelta(months=6)) if start_dt else payment.expiry_date
                    raise PermissionDenied(f"Half-Yearly Training Report will be available after completion of 6 months on {half_date.strftime('%d %B, %Y')}.")
            else:
                if not payment.is_loc_available:
                    raise PermissionDenied(f"Certificate of Training (Annual Report) will be available after completion of 1 year on {payment.expiry_date.strftime('%d %B, %Y')}.")
            
        try:
            pdf_buffer = generate_letter_of_completion_pdf(payment, academic_year=academic_year, report_type=report_type)
            response = HttpResponse(pdf_buffer.read(), content_type='application/pdf')
            suffix = "_half_yearly" if is_half_yearly else ""
            response['Content-Disposition'] = f'attachment; filename=certificate_of_training{suffix}_{payment.id}.pdf'
            return response
        except Exception as e:
            return HttpResponse("Error generating Certificate of Training PDF.", status=500)


class DownloadAppreciationLetterView(View):
    @method_decorator(login_required)
    def get(self, request, pk, *args, **kwargs):
        payment = get_object_or_404(AcademicPaymentStatus, pk=pk)
        
        # access control for download
        is_staff = request.user.groups.filter(name='Payment Verification Staff').exists() or request.user.is_superuser
        is_owner = hasattr(request.user, 'organiser') and request.user.organiser.academic_id == payment.academic_id
        
        if not (is_staff or is_owner):
            raise PermissionDenied("You do not have permission to download this Letter of Appreciation.")
            
        if payment.verification_status not in (1, None):
            raise PermissionDenied("Payment is not verified/approved yet.")

        # Check 1-year completion requirement (staff/superuser can preview/download anytime)
        if not is_staff and not payment.is_loc_available:
            raise PermissionDenied(f"Letter of Appreciation will be available after completion of 1 year on {payment.expiry_date.strftime('%d %B, %Y')}.")
            
        organiser = None
        if is_owner:
            organiser = request.user.organiser
        elif request.GET.get('organiser_id', '').isdigit():
            try:
                organiser = Organiser.objects.get(pk=int(request.GET['organiser_id']), academic=payment.academic)
            except Organiser.DoesNotExist:
                pass

        try:
            pdf_buffer = generate_letter_of_appreciation_pdf(payment, organiser=organiser)
            response = HttpResponse(pdf_buffer.read(), content_type='application/pdf')
            filename_suffix = f"_{organiser.id}" if organiser else ""
            response['Content-Disposition'] = f'attachment; filename=letter_of_appreciation_{payment.id}{filename_suffix}.pdf'
            return response
        except Exception as e:
            return HttpResponse("Error generating Letter of Appreciation PDF.", status=500)




