from events.models import *
from training.models import *
from donate.models import *
from datetime import datetime,date
from certificate.views import _clean_certificate_certificate
from django.http import HttpResponse
import os
from string import Template
import subprocess
from django.db.models import Count
from django.conf import settings
from spoken.config import EDUPYRAMIDS_CERTIFICATE_DATE
from events.certificates import get_organization
from training.models import ILWCourseFossLevel

EVENT_AMOUNT = {
     'FDP': '500', 'Workshop': '1000'
    }

REGISTRATION_TYPE_CHOICES =(
    ('', '-----'),  (1, 'Subscribed College'),(2, 'Manual Registration')
    )

def get_course_foss_names(course):
    if not course:
        return []

    return list(
        ILWCourseFossLevel.objects
        .filter(course=course)
        .values_list('foss__foss', flat=True)
        .distinct()
    )

def is_user_paid(academic_id):
    idcase = AcademicKey.objects.filter(academic_id=academic_id).order_by('-expiry_date').first()
    return (idcase and (idcase.expiry_date >= date.today()))

def user_college(user_obj):
    college = ''
    try:
        college = user_obj.organiser.academic
    except Exception as e1:
        try:
             college = user_obj.invigilator.academic
        except Exception as e2:
             #try:
             #      studentbatch_id = user_obj.student.studentmaster_set.values('batch_id')
             #      batch = StudentBatch.objects.get(id=studentbatch_id)
             #      college = batch.academic
             #except:
             #      #user is not associated with any college
             pass
    return college

def handle_uploaded_file(request):
    return "successfull"


def is_college_paid(college_id):
    try:
        idcase = AcademicKey.objects.filter(academic_id=college_id).order_by('-expiry_date').first()
        college_paid = True if (idcase.expiry_date >= date.today()) else False
        return college_paid
    except Exception as e:
        college_paid = False
    return college_paid

def create_certificate(eventid,pname):
    response = HttpResponse(content_type='application/pdf')
    event = TrainingEvents.objects.get(id=eventid)
    try:        
        file_name = pname
        template = 'fdp_cert_template/training_certificate_template'
        download_file_name = "ST_"+event.event_name+'.pdf'
        certificate_path = os.path.dirname(os.path.realpath(__file__))+"/certificate/"
        template_file = open('{0}{1}'.format
                             (certificate_path, template), 'r')
        content = Template(template_file.read())
        template_file.close()
        foss = format_foss_list(get_course_foss_names(event.course))
        content_tex = content.safe_substitute(
            name = pname,
            event_name = event.event_name,
            college = event.host_college.institution_name,
            host_college = event.host_college.institution_name,
            foss = foss,
            event_start_date = event.event_start_date
            )
        create_tex = open('{0}{1}.tex'.format
                          (certificate_path, file_name), 'w')
        create_tex.write(content_tex)
        create_tex.close()
        out = certificate_path

        subprocess.run([
            'pdflatex',
            '-interaction=nonstopmode',        # prevents prompts
            '--output-directory',
            certificate_path,certificate_path+file_name+'.tex'],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True
            )
        pdf = open('{0}{1}.pdf'.format(certificate_path, file_name), 'rb')
        response['Content-Disposition'] = 'attachment; \
                    filename=%s' % (download_file_name)
        response.write(pdf.read())
        _clean_certificate_certificate(certificate_path, file_name)
        return response
    except Exception as e:
        print("error is ",e)


def get_transaction_details(request, purpose):
    user = User.objects.get(id=request.user.id)
    rp_states = ResourcePerson.objects.filter(status=1,user=user)
    state = State.objects.filter(id__in=rp_states.values('state')).values('name')

    get_state = ''
    allpaydetails = ''

    if purpose == 'cdcontent':
        allpaydetails = PaymentTransaction.objects.filter(paymentdetail__purpose='cdcontent', paymentdetail__state__in=state).order_by('-created').select_related('paymentdetail', 'paymentdetail__user')
        
    else:
        rp_events = TrainingEvents.objects.filter(state__name__in = state)
        allpaydetails = PaymentTransaction.objects.filter(paymentdetail__purpose__in=rp_events).exclude(paymentdetail__purpose='cdcontent').order_by('-created').select_related('paymentdetail', 'paymentdetail__user')

    selected_state = request.GET.get('state')
    academic_center = request.GET.get('college')
    selected_event = request.GET.get('events')
    status = request.GET.get('status')
    request_type = request.GET.get('request_type')
    email=request.GET.get('user_email')
    userid=request.GET.get('userid')
    fdate = request.GET.get('fdate')
    tdate = request.GET.get('tdate')

    if selected_state:
        get_state = State.objects.filter(id=selected_state).values('name')

    if academic_center in ('None','0',0):
        academic_center = False
    else:
        academic_center = request.GET.get('college')

    if selected_event in ('None','0',0):
        selected_event = False

    else:
        selected_event = request.GET.get('events')
    

    if purpose == 'cdcontent':
        if get_state:
            paymentdetails=allpaydetails.filter(paymentdetail__state=get_state)
        else:
            paymentdetails=allpaydetails.filter(paymentdetail__state__in=state)
        if request.GET.get('user_email'):
            email=request.GET.get('user_email')
            paymentdetails = paymentdetails.filter(paymentdetail__email=email).order_by('-created')
        if request.GET.get('userid'):
            userid=request.GET.get('userid')
            paymentdetails = paymentdetails.filter(paymentdetail__user_id=userid).order_by('-created')

    else:#purpose event
        # allpaydetails = PaymentTransaction.objects.filter().exclude(paymentdetail__purpose='cdcontent').order_by('-created')

        if get_state:
            academic_centers = AcademicCenter.objects.filter(state__name=get_state)

            if academic_center:
                events = TrainingEvents.objects.filter(host_college = academic_center)
                if selected_event:
                    e = TrainingEvents.objects.get(id=selected_event)
                    paymentdetails = allpaydetails.filter(paymentdetail__purpose=e.id)
                else:
                    paymentdetails = allpaydetails.filter(paymentdetail__purpose__in=events)

            else:
                events = TrainingEvents.objects.filter(host_college__in = academic_centers)
                paymentdetails = allpaydetails.filter(paymentdetail__purpose__in=events)
        else:
            academic_centers = AcademicCenter.objects.filter(state__name__in=state)
            events = TrainingEvents.objects.filter(host_college__in = academic_centers)
            
            paymentdetails = allpaydetails.filter(paymentdetail__purpose__in=events)
        if request.GET.get('user_email'):
            email=request.GET.get('user_email')
            paymentdetails = paymentdetails.filter(paymentdetail__email=email).order_by('-created')
        if request.GET.get('userid'):
            userid=request.GET.get('userid')
            paymentdetails = paymentdetails.filter(paymentdetail__user_id=userid).order_by('-created')
            


    allpaydetails = paymentdetails

    if status and status in ('S','F','X'):
        
        allpaydetails = allpaydetails.filter(status=status)

    if request_type:
        if request_type == 'R':
            allpaydetails = allpaydetails.filter(requestType='R')
        elif request_type == 'I':
            allpaydetails = allpaydetails.filter(requestType='I')

    if request.GET.get('fdate'):
        if request.GET.get('tdate'):
            allpaydetails = allpaydetails.filter(Q(created__gt=request.GET.get('fdate')) & Q(created__lt= request.GET.get('tdate')))
        else:
            allpaydetails = allpaydetails.filter(created__gt=request.GET.get('fdate'))

    return allpaydetails

def get_all_events_detail(queryset, status, event_type=None):   
    if event_type:
        queryset = queryset.filter(event_type=event_type)

    pcount = 0
    mcount = 0
    fcount = 0
    event_ids = queryset.values_list('id', flat=True)
    if status in ['ongoing', 'completed', 'expired']:
        participants = Participant.objects.filter(event_id__in=event_ids,  reg_approval_status=1).values('gender').annotate(count=Count('id'))
    elif status == 'closed':
        participants = EventAttendance.objects.filter(event_id__in=event_ids).values('participant__gender').annotate(count=Count('id'))
        
    for item in participants:
        key = 'participant__gender' if 'participant__gender' in item else 'gender'
        pcount += item['count']
        if item[key] in ['M','m','Male','male']:
            mcount += item['count']
        elif item[key] in ['F', 'f','Female','female']:
            fcount += item['count']
    return pcount, mcount, fcount


def get_ilw_certificate(event, cert_type):
    if event.is_swayam:
        return os.path.join(settings.MEDIA_ROOT, "swayam_ilw.pdf")
    if event.event_type == "INTERN":
        return os.path.join(settings.MEDIA_ROOT, "internship-certificate.pdf")
    if event.event_start_date < EDUPYRAMIDS_CERTIFICATE_DATE:
        template = "fdptr-certificate.pdf" if cert_type == "training" else "tr-certificate.pdf"
    else:
        template = "fdptr-certificate_edupyramids.pdf" if cert_type == "training" else "Blank-Certificate_edupyramids.pdf"
    return os.path.join(settings.MEDIA_ROOT, template)

def get_training_certi_text(event, user, participant=None, foss_list_str=None):
    participantname = f"{user.first_name} {user.last_name}"
    if foss_list_str is None:
        foss_list_str = format_foss_list(get_course_foss_names(event.course))
    if event.is_swayam:
        if participant is None:
            participant = Participant.objects.filter(
                user=user, event=event, reg_approval_status=1
                ).order_by('-created').first()
        training_start = event.event_start_date
        training_end = event.event_end_date
        formatted_start_date = training_start.strftime("%d-%m-%Y")
        formatted_end_date = training_end.strftime("%d-%m-%Y")
        course_name = f" {event.course.name}" if event.is_course else ""
        foss_list = foss_list_str
        college_name = participant.college.institution_name
        
        return f"""This is to certify that <b>{participantname}</b> has participated in Student Training Programme
from <b>{formatted_start_date}</b> to <b>{formatted_end_date}</b> on the course<b>{course_name}</b>, which includes the following FOSS: <b>{foss_list}</b>,
organized by <b>{college_name}</b> with course material provided by EduPyramids, SINE, IIT Bombay.<br />

This training is offered through SWAYAM Plus by EduPyramids, SINE, IIT Bombay.
"""

    training_start = event.event_start_date
    training_end = event.event_end_date
    formatted_start_date = training_start.strftime("%d-%m-%Y")
    formatted_end_date = training_end.strftime("%d-%m-%Y")
    organization = get_organization(training_start)
    participantname = f"{user.first_name} {user.last_name}"
    
    text = ""
    if event.event_type == "INTERN": # For internship
        if participant is None:
            participant = Participant.objects.filter(
                user=user, event=event, reg_approval_status=1
                ).order_by('-created').first()
        course_name_text = ""
        if event.is_course:
            label = "topic" if event.event_type == "HN" else "FOSS"
            course_name_text = f" the course <b>{event.course.name}</b> which includes the following {label}:"
        text = f"""
            This is to certify that <b>{participantname}</b> of <b>{participant.college.institution_name}</b> has successfully 
            completed an Internship Programme conducted by EduPyramids, SINE, IIT Bombay, from
            <b>{formatted_start_date} to {formatted_end_date}</b>. During this internship, the student completed
            self-paced training on{course_name_text} <b>{foss_list_str}</b>
            under the supervision of <b>{event.instructor_name}</b>.<br />

            This internship is officially approved and recognized by the receiving institution, 
            ensuring compliance with institutional norms and standards.
        """
    else: # For other events
        line1 = f"""
            This is to certify that <b>{participantname}</b> has participated in 
            <b>{event.get_event_type_display()}</b> from <b>{formatted_start_date}</b> to <b>{formatted_end_date}</b> 
        """
        line2 = f"""
            organized by <b>{event.host_college.institution_name}</b> 
            with course material provided by {organization}.
            <br /><br /> This training is offered by {organization}.
        """
        label = "topic" if event.event_type == "HN" else "FOSS"
        # Insert course name if it is a course
        if event.is_course:
            text = f"""
            {line1}
            on the course <b>{event.course.name}</b>, which includes the following {label}: 
            <b>{foss_list_str}</b>, 
            {line2}
            """
        else:
            foss = foss_list_str
            text = f"""{line1}
            on <b>{foss}</b> {line2}"""

    return text


def get_test_certi_text(event, user, teststatus, participant=None):
    participantname = f"{user.first_name} {user.last_name}"
    if event.is_swayam:
        foss_name = teststatus.fossid.foss
        credits = teststatus.fossid.credits
        score = '{:.2f}'.format(teststatus.mdlgrade)
        
        return f"""This is to certify that <b>{participantname}</b> successfully passed a <b>{foss_name}</b> test, remotely conducted
by EduPyramids, SINE, IIT Bombay, under an honour invigilation system.

Self learning through EduPyramids, SINE, IIT Bombay and passing an online test completes
the training programme.<br />

This training is offered through SWAYAM Plus by EduPyramids, SINE, IIT Bombay.<br />
Credits: <b>{credits}</b> Score: <b>{score}%</b>
"""

    training_start = event.event_start_date
    training_end = event.event_end_date
    formatted_start_date = training_start.strftime("%d-%m-%Y")
    formatted_end_date = training_end.strftime("%d-%m-%Y")
    organization = get_organization(training_start)
    
    text = ""
    if event.event_type == "HN":
        text = f"This is to certify that <b>{participantname}</b> successfully passed the course: \
        <b>{event.course.name}</b> test, remotely conducted by {organization}, under an honour invigilation system.\
        <br /> Self learning through {organization} and passing an online test completes the training programme.<br />"
    elif event.event_type == "INTERN":
        if participant is None:
            participant = Participant.objects.filter(
                user=user, event=event, reg_approval_status=1
                ).order_by('-created').first()

        text = f"""
            This is to certify that <b>{participantname}</b> of <b>{participant.college.institution_name}</b> has successfully \
            completed an Internship Programme conducted by EduPyramids, SINE, IIT Bombay, \
            from <b>{formatted_start_date} to {formatted_end_date}</b>. During this internship, the student completed \
            self-paced training on <b>{teststatus.fossid.foss}</b> under the supervision of <b>{event.instructor_name}</b> of the <b>{event.host_college.institution_name}</b>. <br/>
            This internship is officially approved and recognized by the receiving institution, \
            ensuring compliance with institutional norms and standards. <br/>
            <b>Grade</b> : {str('{:.2f}'.format(teststatus.mdlgrade))}%
            """
    else:
        credits = "<p><b>Credits:</b> "+str(teststatus.fossid.credits)+"&nbsp&nbsp&nbsp<b>Score:</b> "+str('{:.2f}'.format(teststatus.mdlgrade))+"%</p>"
        text = f"This is to certify that <b>{participantname}</b> successfully passed a \
        <b>{teststatus.fossid.foss}</b> test, remotely conducted by {organization}, under an honour invigilation system.\
        <br /> Self learning through {organization} and passing an online test completes the training programme.<br />{credits}"
    return text


def format_foss_list(foss_list):
    if not foss_list:
        return ''
    if len(foss_list) == 1:
        return foss_list[0]
    return ', '.join(foss_list[:-1]) + " and " + foss_list[-1]


def sync_and_check_test_status(teststatus):
    if not teststatus:
        return False
    if teststatus.part_status >= 2 and teststatus.mdlgrade >= 40.00:
        return True

    from ilwmoodle.models import ILWMdlUser, ILWMdlQuizAttempts, ILWMdlQuizGrades

    try:
        email = teststatus.mdlemail
        if not email:
            return False
        mdl_user = ILWMdlUser.objects.using('ilwmoodle').filter(email__iexact=email.strip()).first()
        if not mdl_user:
            return False

        attempt = ILWMdlQuizAttempts.objects.using('ilwmoodle').filter(
            id=teststatus.mdlattempt_id,
            quiz=teststatus.mdlquiz_id,
            userid=mdl_user.id
        ).first()

        if not attempt or attempt.state.lower() != 'finished':
            return False

        quiz_grade = ILWMdlQuizGrades.objects.using('ilwmoodle').filter(
            quiz=teststatus.mdlquiz_id,
            userid=mdl_user.id
        ).first()

        if quiz_grade and quiz_grade.grade >= 40.00:
            teststatus.mdlgrade = quiz_grade.grade
            teststatus.part_status = 2
            teststatus.save()
            return True
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error in sync_and_check_test_status: {str(e)}")

    return False


def bulk_sync_test_statuses(event):
    from django.db import transaction
    from django.db.models import Q
    from ilwmoodle.models import ILWMdlUser, ILWMdlQuizAttempts, ILWMdlQuizGrades

    un_synced = list(
        EventTestStatus.objects.filter(event=event).filter(
            Q(part_status__lt=2) | Q(mdlgrade__lt=40.00)
        )
    )
    if not un_synced:
        return

    try:
        emails = list({ts.mdlemail.strip() for ts in un_synced if ts.mdlemail})
        if not emails:
            return
        email_variants = list(set(emails) | {e.lower() for e in emails})
        mdl_users = ILWMdlUser.objects.using('ilwmoodle').filter(email__in=email_variants)
        email_to_userid = {u.email.strip().lower(): u.id for u in mdl_users if u.email}
        if not email_to_userid:
            return

        user_ids = list(set(email_to_userid.values()))
        attempt_ids = list({ts.mdlattempt_id for ts in un_synced if ts.mdlattempt_id})
        quiz_ids = list({ts.mdlquiz_id for ts in un_synced if ts.mdlquiz_id})
        if not attempt_ids or not quiz_ids:
            return

        finished_attempts = {
            (a.id, a.quiz, a.userid)
            for a in ILWMdlQuizAttempts.objects.using('ilwmoodle').filter(
                id__in=attempt_ids,
                quiz__in=quiz_ids,
                userid__in=user_ids,
            )
            if a.state and a.state.lower() == 'finished'
        }
        if not finished_attempts:
            return

        grades_map = {
            (g.quiz, g.userid): g.grade
            for g in ILWMdlQuizGrades.objects.using('ilwmoodle').filter(
                quiz__in=quiz_ids,
                userid__in=user_ids,
                grade__gte=40.00,
            )
        }
        if not grades_map:
            return

        to_update = []
        for ts in un_synced:
            if not ts.mdlemail:
                continue
            mdl_userid = email_to_userid.get(ts.mdlemail.strip().lower())
            if not mdl_userid:
                continue
            if (ts.mdlattempt_id, ts.mdlquiz_id, mdl_userid) not in finished_attempts:
                continue
            grade = grades_map.get((ts.mdlquiz_id, mdl_userid))
            if grade is not None and grade >= 40.00:
                ts.mdlgrade = grade
                ts.part_status = 2
                to_update.append(ts)

        if to_update:
            with transaction.atomic():
                for ts in to_update:
                    ts.save(update_fields=['mdlgrade', 'part_status'])
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error in bulk_sync_test_statuses: {str(e)}")