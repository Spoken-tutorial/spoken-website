
# Standard Library
import hashlib

# Third Party Stuff
from django.core.mail import EmailMultiAlternatives

from .models import MdlUser, MdlQuizGrades

# Spoken Tutorial Stuff
from events.models import *


def encript_password(password):
    password = hashlib.md5((password + 'VuilyKd*PmV?D~lO19jL(Hy4V/7T^G>p').encode('utf-8')).hexdigest()
    return password


def find_moodle_user(email):
    """The oldest Moodle account with this e-mail address or user name.

    Two searches: with "email = ... or username = ..." the database uses no index and reads the whole table
    (5 million accounts, 1 to 3 seconds for every student)."""
    found = list(MdlUser.objects.filter(email=email)) + list(MdlUser.objects.filter(mnethostid=1, username=email))
    return min(found, key=lambda user: user.id, default=None)


def get_moodle_user(academic_id, firstname, lastname, gender, email):
    username = email
    mdluser = None
    try:
        mdluser = find_moodle_user(email)
        if not mdluser.institution == academic_id:
            mdluser.institution = academic_id
        if not mdluser.firstname == firstname:
            mdluser.firstname = firstname
        if not mdluser.lastname == lastname:
            mdluser.lastname = lastname
        mdluser.username = email #ensure it matches with student's spoken tutorial email
        mdluser.email = email #ensure it matches with student's spoken tutorial email
        """password = encript_password(firstname)
        if not mdluser.password == password:
            mdluser.password = password"""
        mdluser.save()
    except Exception as e:
      try:
        mdluser = MdlUser()
        mdluser.auth = 'manual'
        mdluser.firstname = firstname
        mdluser.username = username
        mdluser.lastname = lastname
        mdluser.password = encript_password(firstname)
        mdluser.institution = academic_id
        mdluser.email = email
        mdluser.confirmed = 1
        mdluser.mnethostid = 1
        mdluser.save()
        mdluser = MdlUser.objects.get(email=email)
      except Exception as e:
        print(f"exception during mdl user creation : {e} \033[0m")
    return mdluser


def get_moodle_grade(mdluserid, mdlquizid):
    mdlusergrade = MdlQuizGrades.objects.get(userid=mdluserid, quiz=mdlquizid)
    return mdlusergrade