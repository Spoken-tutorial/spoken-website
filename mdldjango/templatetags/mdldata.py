# Third Party Stuff
import logging
from django import template
from django.contrib.auth.models import User
from django.db import connections, router
from decimal import Decimal, ROUND_HALF_UP
# Spoken Tutorial Stuff
from events.models import Test, TestAttendance, TrainingAttendance, FossMdlCourses
from mdldjango.models import *

register = template.Library()
test_sync_logger = logging.getLogger('events.viewsv2')

def get_participant_score(key):
    try:
        ta = MdlUser.objects.get(mdluser_id = key)
    except:
        return 'error'
    
    return key

def check_training_enrole(rid, mdluser_id):
    try:
        wa = TrainingAttendance.objects.get(training_id = rid, mdluser_id = mdluser_id)
        return True
    except:
        return False

def check_test_enrole(rid, mdluser_id):
    try:
        wa = TestAttendance.objects.get(test_id = rid, mdluser_id = mdluser_id)
        return True
    except:
        return False

def get_participant_mark(rid, mdluser_id):
    try:
        ta = TestAttendance.objects.get(test_id = rid, mdluser_id = mdluser_id)
        if ta.mdlquiz_id:
            mdl = MdlQuizGrades.objects.filter(quiz = ta.mdlquiz_id, userid = mdluser_id).order_by('-grade').first()
            if mdl:
                test_sync_logger.info(
                    "[get_participant_mark] test_id=%s test_foss_id=%s mdluser_id=%s ta_mdlquiz=%s grade=%s",
                    rid, ta.test.foss_id, mdluser_id, ta.mdlquiz_id, mdl.grade
                )
                return round(mdl.grade, 1)
            return None
    except TestAttendance.DoesNotExist:
        return None

def get_training_attempt_scores(training_id, mdluser_id):
    matched = []

    attendance_records = TestAttendance.objects.filter(
        test__training_id=training_id,
        mdluser_id=mdluser_id,
        status__gte=3,
    ).exclude(status__in=[5, 6]).exclude(mdlattempt_id=0).exclude(mdlattempt_id__isnull=True)
    db_alias = router.db_for_read(MdlQuizAttempts)
    with connections[db_alias].cursor() as cursor:
        for ta in attendance_records:

            if not ta.mdlattempt_id or not ta.mdlquiz_id:
                continue

            cursor.execute("""
                SELECT sumgrades, timestart, timefinish
                FROM mdl_quiz_attempts
                WHERE id = %s
                  AND quiz = %s
                  AND userid = %s
                  AND state = 'finished'
                LIMIT 1
            """, [ta.mdlattempt_id, ta.mdlquiz_id, mdluser_id])

            attempt = cursor.fetchone()

            if not attempt or attempt[0] is None:
                continue

            cursor.execute("""
                SELECT sumgrades, grade, decimalpoints
                FROM mdl_quiz
                WHERE id = %s
            """, [ta.mdlquiz_id])

            quiz = cursor.fetchone()

            if not quiz:
                continue

            quiz_sumgrades, quiz_grade, decimalpoints = quiz

            if (quiz_sumgrades is None or quiz_sumgrades <= 0
                    or quiz_grade is None or decimalpoints is None):
                continue

            score = (Decimal(str(attempt[0])) * Decimal(str(quiz_grade)) / Decimal(str(quiz_sumgrades)) )
            precision = Decimal('1').scaleb(-int(decimalpoints))
            score = score.quantize(precision,rounding=ROUND_HALF_UP)
            matched.append((attempt[1] or 0, attempt[2] or 0, ta.mdlattempt_id, ta.test_id, score))

    matched.sort(key=lambda item: (item[0], item[1], item[2]))
    return [(test_id, score) for _, _, _, test_id, score in matched[:2]]


def get_test_attempt_score(test_id, mdluser_id):
    try:
        ta = TestAttendance.objects.filter(test_id=test_id, mdluser_id=mdluser_id, status__gte=3).exclude(status__in=[5, 6]).first()
        if not ta:
            return None
    except TestAttendance.DoesNotExist:
        return None

    scores = get_training_attempt_scores(ta.test.training_id,mdluser_id)

    for completed_test_id, score in scores:
        if completed_test_id == test_id:
            return score

    return None

def get_moodle_courseid(rid, mdluser_id):
    #print "rid =>", rid
    #print "mdluser =>", mdluser_id
    #ensure the training.fossmdlmap_id.foss == training.courseMap.foss
    training = Test.objects.get(id=rid).training
    test = Test.objects.get(id=rid)
    if training.fossmdlmap is not None:
        try:
            fmap_foss = training.fossmdlmap.foss_id
            cmap_foss = training.course.foss_id
            if fmap_foss != cmap_foss:
                print(f"\033[91m NOT EQUAL : {fmap_foss}  {cmap_foss}\033[0m")
                # fossmdlmap = FossMdlCourses.objects.filter(foss_id = cmap_foss, level="Advanced", language="English")
                # check if it is C & CPP(43), Moodle (97)
                foss_id = cmap_foss
                if cmap_foss in (43, 97):
                    
                    foss_id = test.foss_id
                old_fossmdlmap_id = training.fossmdlmap_id
                fossmdlmap = FossMdlCourses.objects.filter(foss_id = foss_id).first()
                training.fossmdlmap_id = fossmdlmap.id
                training.save()
                test_sync_logger.warning(
                    "[get_moodle_courseid] mutated training_id=%s test_id=%s test_foss_id=%s "
                    "cmap_foss=%s old_fossmdlmap_id=%s (fmap_foss=%s) -> new_fossmdlmap_id=%s",
                    training.id, rid, test.foss_id, cmap_foss, old_fossmdlmap_id, fmap_foss, fossmdlmap.id
                )
        except:
            pass
    try:
        wa = TestAttendance.objects.get(test_id = rid, mdluser_id = mdluser_id)
        #print wa.mdlcourse_id
        fossmdlmap_id = wa.test.training.fossmdlmap_id
        if fossmdlmap_id is not None:
            print(f"\033[92m RETURNING \033[0m")
            return FossMdlCourses.objects.get(id=fossmdlmap_id).mdlcourse_id
        print(f"\033[93m Return from try \033[0m")
        return wa.mdlcourse_id
    except Exception as e:
        print(f"\033[91m Exception : {e} \033[0m")
        return False

def get_mdluser_details(mdluser_id):
    try:
        mdluser = MdlUser.objects.get(id=mdluser_id)
        return mdluser
    except:
        return False
    
def get_test_attempt_label(test_id, mdluser_id):
    try:
        ta = TestAttendance.objects.filter(test_id=test_id, mdluser_id=mdluser_id, status__gte=3).exclude(status__in=[5, 6]).first()
        if not ta:
            return ''
    except TestAttendance.DoesNotExist:
        return ''
    scores = get_training_attempt_scores(ta.test.training_id,mdluser_id)
    for index, (completed_test_id, score) in enumerate(scores):
        if completed_test_id == test_id:
            return '1st Attempt' if index == 0 else '2nd Attempt'

    return ''

def has_max_attempts_for_test(test_id, mdluser_id):
    ta = TestAttendance.objects.filter(test_id=test_id, mdluser_id=mdluser_id).select_related('test').first()
    if not ta or not ta.test.training_id:
        return False
    scores = get_training_attempt_scores(ta.test.training_id, mdluser_id)
    if len(scores) >= 2 and all(completed_test_id != test_id for completed_test_id, _ in scores):
        return True
    return False

register.filter('get_participant_score', get_participant_score)
register.filter('get_participant_mark', get_participant_mark)
register.filter('check_training_enrole', check_training_enrole)
register.filter('check_test_enrole', check_test_enrole)
register.filter('get_moodle_courseid', get_moodle_courseid)
register.filter('get_mdluser_details', get_mdluser_details)
register.filter('get_training_attempt_scores',get_training_attempt_scores)
register.filter('get_test_attempt_score',get_test_attempt_score)
register.filter('get_test_attempt_label',get_test_attempt_label)
register.filter('has_max_attempts_for_test', has_max_attempts_for_test)
