
# Standard Library
from builtins import str
import csv
import datetime as dt

# Third Party Stuff
from django.conf import settings
from django.db.models import ForeignKey
from django.apps import apps
from django.http import HttpResponse
from django.shortcuts import render
from django.template.defaultfilters import slugify
from spoken.config import SPOKEN_BASE_URL
# Spoken Tutorial Stuff
from creation.views import *
from events.views import *
from training.views import *


def get_fk_model(model, fieldname):
    '''returns None if not foreignkey, otherswise the relevant model'''
    field_object, model, direct, m2m = model._meta.get_field_by_name(fieldname)
    print((field_object, model, direct, m2m))
    if not m2m and direct and isinstance(field_object, ForeignKey):
        return field_object.rel.to
    return None


def get_m2m_model_value(obj, field):
    return ", ".join([s.__str__() for s in getattr(obj, field).all()])


def get_all_field_names(obj):
    fields = []
    for field in obj._meta.fields:
        fields.append(field.name)
    return fields.sort()


def get_all_field_names(model):
    fields = []
    model_fields = model._meta.fields
    for field in model_fields:
        fields.append(field.name)
    return fields


def export(qs, fields=None):
    model = qs.model
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename=%s.csv' % slugify(model.__name__)
    writer = csv.writer(response, delimiter=';')
    # Write headers to CSV file
    human_readable_headers = []
    if fields:
        headers = fields
        for field in headers:
            human_readable_headers.append(field.replace('_', ' ').title())
    else:
        headers = []
        for field in model._meta.fields:
            headers.append(field.name)
            human_readable_headers.append(field.name.replace('_', ' ').title())
    writer.writerow(human_readable_headers)
    # Write data to CSV file
    for obj in qs:
        row = []
        for field in headers:
            if field in headers:
                val = None
                field_object, model, direct, m2m = obj._meta.get_field_by_name(field)
                if m2m:
                    val = get_m2m_model_value(obj, field)
                elif not m2m and direct and isinstance(field_object, ForeignKey):
                    val = getattr(obj, field)
                else:
                    val = getattr(obj, field)
                if callable(val):
                    val = val()
                row.append(val)
        writer.writerow(row)
    # Return CSV file to browser as download
    return response


def export_csv(request, model_name="None", app_label="None", queryset=None, fields=None, list_display=True):
    """
    Put the following line in your urls.py BEFORE your admin include
    (r'^admin/(?P<app_label>[\d\w]+)/(?P<model_name>[\d\w]+)/csv/', 'util.csv_view.admin_list_export'),
    """
    # if not request.user.is_staff:
    #    return HttpResponseForbidden()
    if not queryset:
        model = apps.get_model(app_label, model_name)
        queryset = model.objects.all()
        filters = dict()
        for key, value in list(request.GET.items()):
            if key not in ('ot', 'o') and value:
                if '_0' in key:
                    key = key.split('_0')
                    filters[key[0] + '__gte'] = str(value)
                elif '_1' in key:
                    key = key.split('_1')
                    filters[key[0] + '__lte'] = str(value)
                else:
                    filters[str(key)] = str(value)

        if len(filters):
            queryset = queryset.filter(**filters)
    if not fields:
        if list_display and len(queryset.model._meta.fields) > 1:
            fields = get_all_field_names(model)
        else:
            fields = None
    return export(queryset, fields)
    """
    Create your own change_list.html for your admin view and put something like this in it:
    {% block object-tools %}
    <ul class="object-tools">
        <li><a href="csv/{%if request.GET%}?{{request.GET.urlencode}}{%endif%}" class="addlink">Export to CSV</a></li>
    {% if has_add_permission %}
        <li><a href="add/{% if is_popup %}?_popup=1{% endif %}" class="addlink">{% blocktrans with cl.opts.verbose_name|escape as name %}Add {{ name }}{% endblocktrans %}</a></li>
    {% endif %}
    </ul>
    {% endblock %}
    """


def report_filter(request, model_name="None", app_label="None", queryset=None, fields=None, list_display=True):
    model = apps.get_model(app_label, model_name)
    fields = get_all_field_names(model)
    if request.POST:
        fields = None
        fields = request.POST.getlist('column_name')
        return export_csv(request, model_name=model_name, app_label=app_label, queryset=queryset, fields=fields, list_display=True)
    context = {'fields': fields}
    context.update(csrf(request))
    return render(request, 'reports/templates/index.html', context)


# export statistics training data as csv
def events_training_csv(request):
    collectionSet = None
    state = None

    collection = TrainingRequest.objects.filter(
        participants__gt=0,
        sem_start_date__lte=dt.datetime.now()
    ).order_by('-sem_start_date')

    # find state id
    if 'training_planner__academic__state' in request.GET and request.GET['training_planner__academic__state']:
        state = State.objects.get(id=request.GET['training_planner__academic__state'])

    collection = TrainingRequestFilter(request.GET, queryset=collection, state=state)

    # Create the HttpResponse object with the appropriate CSV header.
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="training-statistics-data.csv"'

    writer = csv.writer(response)

    # header
    writer.writerow(['State', 'City', 'Institution', 'Institution Type', 'FOSS', 'Department', 'Type', 'Organiser', 'Date', 'Participants'])

    # records
    for record in collection.qs:
        writer.writerow([
            record.training_planner.academic.state,
            record.training_planner.academic.city,
            record.training_planner.academic.institution_name,
            record.training_planner.academic.institution_type.name,
            record.course.foss.foss,
            record.department,
            record.course.category_name(),
            record.training_planner.organiser.user.first_name,
            record.sem_start_date,
            record.participants
        ])

    return response

# export statistics test data as csv
def events_test_csv(request):
    collectionSet = None
    state = None

    collectionSet = Test.objects.filter(status=4, participant_count__gt=0).order_by('-tdate')

    # find state id
    if 'training_planner__academic__state' in request.GET and request.GET['training_planner__academic__state']:
        state = State.objects.get(id=request.GET['training_planner__academic__state'])

    collection = TestFilter(request.GET, queryset=collectionSet, state=state)

    # Create the HttpResponse object with the appropriate CSV header.
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="test-statistics-data.csv"'

    writer = csv.writer(response)

    # header
    writer.writerow(['State', 'City', 'Institution', 'FOSS', 'Organiser','Department', 'Date', 'Participants'])

    def to_text(value):
        if value is None:
            return ''
        if isinstance(value, bytes):
            return value.decode('utf-8', errors='ignore')
        return str(value)
    
    def get_department(record):
        training = getattr(record, 'training', None)
        if training and getattr(training, 'department', None):
            return training.department.name
        return ''
    
    # records
    for record in collection.qs:
        writer.writerow([
            to_text(record.academic.state.name),
            to_text(record.academic.city.name),
            to_text(record.academic.institution_name),
            to_text(record.foss.foss),
            to_text(record.organiser.user.first_name),
            to_text(get_department(record)),
            to_text(record.tdate),
            to_text(record.participant_count)
        ])

    return response

def api_search_engine(request):
    # Create the HttpResponse object with the appropriate CSV header.
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="api_search_engine.csv"'

    writer = csv.writer(response)
    writer.writerow([
            'repository',
            'repoType',
            'institution',
            'resourceTitle',
            'resourceThumbnail',
            'keywords',
            'author',
            'subjectArea',
            'gradeLevel',
            'contentType',
            'creditType',
            'accessibility',
            'language',
            'runtime',
            'publishedOn',
            'ageCheck',
            'primaryUser',
            'educationStandard',
            'userActivity',
            'url',
            'customData'
        ])

    trs = TutorialResource.objects.filter(Q(status=1) | Q(
        status=2),tutorial_detail__foss__show_on_homepage=1).order_by(
    'language','tutorial_detail__foss__foss','tutorial_detail')
    success_log_file_head = open('reports/api_search_engine.log',"w")
    accessibility = "Visual, auditory, textual, audio-description, caption, verbatim-captions, long-description, transcript "
    primaryUser = "student, teacher"
    educationStandard = "oer, cbse, nios, ugc, aicte, icse, others, etc."
    content_type = "activity, assignment, mooc, lesson, module"
    subjectArea = "Applied Science"
    runtime = ""
    for tr in trs:
        keywords = [x.strip() for x in tr.common_content.keyword.split(',')]
        keyword = ','.join(map(str, keywords))
        foss_id = int(tr.tutorial_detail.foss.id)
        if foss_id in (98,104):
            subjectArea = "Mathematics"
        if foss_id == 101: 
            subjectArea = "GeoSpatial science"
        if foss_id == 70:
            subjectArea = "Library Science"
        if foss_id in (80,45,88,73,42,52,93,79):
            subjectArea = "Science"
        if foss_id == 128 :
            subjectArea = "Others"
        if foss_id in (95 ,1 ,84, 72, 54, 58, 13, 14, 66, 71, 15, 16, 17, 18, 19, 20, 63, 97, 86):
            subjectArea = "All"

        #if foss_id in (10,25,89,29):
        #     runtime = "8 weeks"
        # if foss_id == 39:
        #     runtime = "6 weeks"
        # if foss_id in (3,38,85):
        #     runtime = "5 weeks"
        # if foss_id in (105 ,98 ,48 ,1 ,64, 43, 78 ,54, 70, 21, 97, 24, 55, 50, 86):
        #     runtime = "4 weeks"
        # if foss_id in (15,101):
        #     runtime = "3 weeks"
        # if foss_id in (44,45, 94, 128, 103, 58, 14, 66 ,71, 16 ,17 ,18 ,20 ,63 ,102 ,107, 22, 92):
        #     runtime = "2 weeks"
        # if foss_id in (95 ,84, 72, 46, 19, 120):
        #     runtime = "1 week"
        try:
            hr,mins,secs = TutorialDuration.objects.get(
            tutorial_id=tr.tutorial_detail.id).duration.split(":")
            runtime = mins+" mins "+secs+" secs"
        except :
            try:
                duration, filesize = video_duration_with_filesize(tr)
                hr,mins,secs = str(duration).split(":")
                runtime = mins+" mins "+secs+" secs"
            except :
                runtime = ""
        
        videourl = "https://spoken-tutorial.org/watch/" + tr.tutorial_detail.foss.foss + \
            "/" + tr.tutorial_detail.tutorial + "/" + tr.language.name
       
        writer.writerow(['', '', '',tr.tutorial_detail.foss.foss+' - '+tr.tutorial_detail.tutorial, '',
         keyword.strip(), 'Prof.Kannan M Moudgalya',
         subjectArea, 'UG Degree', content_type,
         '', accessibility, tr.language.name, runtime, '', '',
         primaryUser, educationStandard, 'A', videourl, ''
         ])
       
        success_log_file_head.write(str(tr.video)+','+str(1)+'\n')
    return response


def elibrary(request):
    # Create the HttpResponse object with the appropriate CSV header.
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="E-library-data.csv"'

    writer = csv.writer(response)
    writer.writerow(['FileNamewithExtension', 'dc.contributor.author', 'dc.contributor.illustrator', 'dc.creator', 'dc.contributor.editor', 'dc.date.created', 'dc.date.copyright', 'dc.date.accessioned', 'dc.date.available', 'dc.identifier.uri', 'dc.identifier.isbn', 'dc.identifier.issn', 'dc.identifier.citation', 'dc.description.abstract', 'dc.description.tableofcontents', 'dc.format.extent', 'dc.format.mimetype', 'dc.language.iso', 'dc.relation.ispartof', 'dc.relation.ispartofseries', 'dc.relation.haspart', 'dc.source',
                     'dc.subject', 'dc.subject.ddc', 'dc.subject.lcc', 'dc.title', 'dc.title.alternative', 'dc.publisher', 'dc.type', 'dcterms.educationLevel', 'dc.subject.pedagogicobjective', 'dc.coverage.board', 'dc.format.typicallearningtime', 'dc.format.difficultylevel', 'dc.type.typeoflearningmaterial', 'dc.creator.researcher', 'dc.subject.authorkeyword', 'dc.contributor.advisor', 'dc.publisher.place', 'dc.publisher.institution', 'dc.date.awarded', 'dc.type.degree', 'dc.publisher.department', 'dc.rights.uri', 'dc.rights.rightsholder'])
    trs = TutorialResource.objects.filter(Q(status=1) | Q(
        status=2)).all().order_by('tutorial_detail__foss__foss')
    education_level = '"Class-XI;Class-XII;Under Graduate;Post Graduate"'
    edu_board = '"CBSE;ICSE;State Board;University"'
    # domain_reviewer = "Nancy Varkey"
    domain_reviewer = " "
    success_log_file_head = open('reports/elibrary.log',"w")

    for tr in trs:
        tr.outline = [x for x in tr.outline if x in string.printable]
        keywords = [x for x in tr.common_content.keyword if x in string.printable]
        #tr.common_content.keyword = '"' + keywords.replace(',', ';') + '"'
        user_name = find_tutorial_user(tr)
        domain_reviewer = get_domain_reviewer_name(tr)
        publish_date = formated_publish_date(tr)
        duration, filesize = video_duration_with_filesize(tr)
        vdurwithsize = '"' + str(duration) + ";" + str(filesize) + '"'
        tutorial_duration = time_plus_ten_min(tr, duration)
        tlevel = get_level(tr)
        videourl = SPOKEN_BASE_URL + "/watch/" + tr.tutorial_detail.foss.foss + \
            "/" + tr.tutorial_detail.tutorial + "/" + tr.language.name
        # writer.writerow([outline])
        # print "___________________________"

        # writer.writerow(['File Name with Extension', 'dc.contributor.author', 'dc.contributor.illustrator', 'dc.creator', 'dc.contributor.editor', 'dc.date.created', 'dc.date.copyright', 'dc.date.accessioned', 'dc.date.available', 'dc.identifier.uri', 'dc.identifier.isbn', 'dc.identifier.issn', 'dc.identifier.citation', 'dc.description.abstract', 'dc.description.tableofcontents', 'dc.format.extent', 'dc.format.mimetype', 'dc.language.iso', 'dc.relation.ispartof', 'dc.relation.ispartofseries', 'dc.relation.haspart', 'dc.source', 'dc.subject'             , 'dc.subject.ddc', 'dc.subject.lcc', 'dc.title'                 , 'dc.title.alternative', 'dc.publisher', 'dc.type', 'dcterms.educationLevel', 'dc.subject.pedagogicobjective', 'dc.coverage.board', 'dc.format.typicallearningtime', 'dc.format.difficultylevel', 'dc.type.typeoflearningmaterial', 'dc.creator.researcher', 'dc.subject.authorkeyword', 'dc.contributor.advisor', 'dc.publisher.place', 'dc.publisher.institution', 'dc.date.awarded', 'dc.type.degree', 'dc.publisher.department', 'dc.rights.uri', 'dc.rights.rightsholder'])
        writer.writerow([tr.video, user_name, domain_reviewer, 'NMEICT', '', tr.created, '', '', publish_date, videourl, '', '', '', tr.outline, '', vdurwithsize, 'video/webm', tr.language.name, '', tr.tutorial_detail.foss.foss, '', '', tr.common_content.keyword,
                        '', '', tr.tutorial_detail.tutorial, '', '', 'Video', education_level, '', edu_board, tutorial_duration, tlevel, 'Audio-Video Lecture/Tutorial', '', '', '', '', '', '', '', '', 'CC BY SA', 'NMEICT'])
        # break
       
        success_log_file_head.write(str(tr.video)+','+str(1)+'\n')
    return response


def get_domain_reviewer_name(tr):
    try:
        domainlog = DomainReviewLog.objects.get(tutorial_resource=tr, component='video')
        if domainlog.user.first_name:
            return str(domainlog.user.first_name + " " + domainlog.user.last_name)
        else:
            return user.username
    except:
        return "Nancy Varkey"


def find_tutorial_user(tr):
    if tr.tutorial_detail.foss.foss == "Python" or tr.tutorial_detail.foss.foss == "Python Old Version":
        return "FOSSEE Ptyhon Team"
    elif tr.tutorial_detail.foss.foss == "Scilab":
        return "FOSSEE Scilab Team"
    file_path = settings.MEDIA_ROOT + "Tutorial-user-name-modification-Sheet5.csv"
    if tr.video_user.username == 'pravin1389':
        with open(file_path, 'rbU') as csvfile:
            csvdata = csv.reader(csvfile, delimiter=',', quotechar='|')
            print((tr.tutorial_detail.foss.foss, ",", tr.tutorial_detail.tutorial))
            for row in csvdata:
                try:
                    if row[1] == tr.tutorial_detail.foss.foss and row[0] == tr.tutorial_detail.tutorial and not row[8] == tr.video_user.username:
                        user = User.objects.get(username=row[8])
                        if user.first_name:
                            return user.first_name + " " + user.last_name
                        else:
                            return user.username
                except Exception as e:
                    print((e, " => ", row[8]))
    if tr.video_user.first_name:
        return str(tr.video_user.first_name) + " " + str(tr.video_user.last_name)
    return str(tr.video_user.username)


def formated_publish_date(tr):
    print((tr.id))
    try:
        pt = PublishTutorialLog.objects.filter(tutorial_resource_id=tr.id).last()
        return pt.created
    except:
        return tr.updated


def video_duration_with_filesize(tr):
    video_path = settings.MEDIA_ROOT + "videos/" + \
        str(tr.tutorial_detail.foss_id) + "/" + str(tr.tutorial_detail_id) + "/" + tr.video
    video_info = get_video_info(video_path)
    return video_info['duration'], video_info['size']


def get_level(tr):
    level = {
        'Basic': 'Easy',
        'Intermediate': 'Medium',
        'Advanced': 'Difficult'
    }
    return level[tr.tutorial_detail.level.level]


def time_plus_ten_min(tr, vtime):
    try:
        delta = dt.timedelta(minutes=10)
        vtime = dt.datetime.strptime(vtime, '%H:%M:%S') + delta
        return vtime.strftime("%H:%M:%S")
    except:
        pass
    return "00:00:00"
