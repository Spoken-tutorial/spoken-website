# Standard Library
from builtins import str
from builtins import range
import random
import string

from django.contrib.auth.models import User

from cms.models import Profile
from cms.forms import ChangePasswordForm

# Third Party Stuff
from django.conf import settings
from django.contrib import messages, auth
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
 
from django.core.mail import EmailMultiAlternatives
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.template import RequestContext
from hashids import Hashids
from PIL import Image

# Spoken Tutorial Stuff
from cms.forms import *
from cms.models import *
from cms.services import *
from events.models import Student
from mdldjango.models import MdlUser
from mdldjango.urls import *
from django.template.context_processors import csrf
from cms.cache_registry import unregister_cache_key,list_cache_keys
from donate.models import Payee
from spoken.config import EDUPYRAMIDS_URL, IS_EDU_URL
from django.core.cache import cache, caches

import logging

logger = logging.getLogger("mail_logs.cms")

cache = caches['default']


def dispatcher(request, permalink=''):
    if permalink == '':
        return HttpResponseRedirect('/')
    
    if permalink == 'project_documents':
        impersonating = request.session.pop('_impersonate', None)
        if impersonating is not None:
            from impersonate.signals import session_end
            request.session.modified = True
            session_end.send(
                sender=None,
                impersonator=request.impersonator,
                impersonating=impersonating,
                request=request
            )
            return HttpResponseRedirect(EDUPYRAMIDS_URL +'/accounts/login/?next=/project_documents/')
        if not request.user.groups.filter(name ='page_admin').exists():
            messages.error(request, "You are not authorized to access this page. Please login as an authorized user.")
            return HttpResponseRedirect(EDUPYRAMIDS_URL +'/accounts/login/?next=/project_documents/')

    page_content = get_object_or_404(Page, permalink=permalink, visible=True)
    col_offset = int((12 - page_content.cols) / 2)
    col_remainder = int((12 - page_content.cols) % 2)
    if col_remainder:
        col_offset = str(col_offset) + 'p5'
    context = {
        'page': page_content,
        'col_offset': col_offset,
    }
    return render(request, 'cms/templates/page.html', context)

def get_confirmation_code():
    return ''.join(random.choice(string.ascii_uppercase + string.digits + string.ascii_lowercase) for x in range(7))

def create_profile(user, phone='', code=None):
    confirmation_code = code if code else get_confirmation_code()
    profile = Profile(user=user, confirmation_code=confirmation_code, phone=phone)
    profile.save()
    return profile


def account_register(request):
    if not IS_EDU_URL:
        return HttpResponseRedirect(EDUPYRAMIDS_URL + '/accounts/register/')
    # import recaptcha validate function
    from cms.recaptcha import recaptcha_valdation, get_recaptcha_context

    # reCAPTCHA Site key
    context = get_recaptcha_context()

    if request.method == 'POST':

        # verify recaptcha
        #recaptcha_result = recaptcha_valdation(request)

        form = RegisterFormHome(request.POST)
        #if recaptcha_result and form.is_valid():
        if form.is_valid():
            username = request.POST['username'].strip()
            password = request.POST['password'].strip()
            email = request.POST['email'].strip()
            first_name = str(request.POST['first_name'].strip())
            last_name = str(request.POST['last_name'].strip())
            phone = request.POST['phone']
            user = User.objects.create_user(username, email, password)
            user.first_name = first_name
            user.last_name = last_name
            user.is_active = False
            user.save()
            create_profile(user, phone)
            send_registration_confirmation(user)
            messages.success(request,
                "Thank you for registering.\
                Please confirm your registration by clicking on the activation link which has been sent to your registered email %s.<br>\
                In case if you do not receive any activation mail kindly verify and activate your account from below link :<br>\
                <a href='%s/accounts/verify/'> %s/accounts/verify/</a>"
                % (EDUPYRAMIDS_URL, EDUPYRAMIDS_URL, email))
            return HttpResponseRedirect('/')
        context['form'] = form
        return render(request, 'cms/templates/register.html', context)
    else:
        form = RegisterFormHome()
        context['form'] = form
        context.update(csrf(request))
        return render(request, 'cms/templates/register.html', context)


def send_registration_confirmation(user):
    try:
        p = Profile.objects.get(user_id=user.pk)       # the user may not be saved yet
        code = p.confirmation_code
    except Profile.DoesNotExist:
        code = get_confirmation_code()
    # user.email = "k.sanmugam2@gmail.com"
    # Sending email when an answer is posted
    subject = 'Account Active Notification'
    message = """Dear {0},

Thank you for registering at {1}. You may activate your account by clicking on this link or copying and pasting it in your browser
{2}

Regards,
Admin
Spoken Tutorials
IIT Bombay.
    """.format(
        user.username,
        EDUPYRAMIDS_URL,
        EDUPYRAMIDS_URL + "/accounts/confirm/" + str(code) + "/" + user.username
    )

    email = EmailMultiAlternatives(
        subject, message, 'no-reply@spoken-tutorial.org',
        to = [user.email], bcc = [], cc = [],
        headers={'Reply-To': 'no-reply@spoken-tutorial.org', "Content-type":"text/html;charset=iso-8859-1"}
    )

    #email.attach_alternative(message, "text/html")
    try:
        result = email.send(fail_silently=False)
        logger.info(
            "Registration email sent | username=%s | user_id=%s | email=%s | subject=%s",
            user.username,
            user.id,
            user.email,
            subject,
        )
        return code
    except Exception as e:
        logger.error(
            "Registration email failed | username=%s | user_id=%s | email=%s | error=%s",
            user.username,
            user.id,
            user.email,
            str(e),
        )
        return None

def email_otp(user, password):
    p = Profile.objects.get(user=user)
    subject = 'Spoken Tutorial'
    message = """Hello {0},


Your OTP is

{1}

If you enter the OTP correctly, this email address will get activated on Spoken Tutorial({2}).

Please find below your login credentials for future reference:

Username: {3}
Password: {4}

Regards,
Admin
Spoken Tutorials
IIT Bombay.
    """.format(
        user.username,
        str(p.confirmation_code),
        EDUPYRAMIDS_URL,
        user.email,
        password
    )

    email = EmailMultiAlternatives(
        subject, message, 'no-reply@spoken-tutorial.org',
        to = [user.email], bcc = [], cc = [],
        headers={'Reply-To': 'no-reply@spoken-tutorial.org', "Content-type":"text/html;charset=iso-8859-1"}
    )

    #email.attach_alternative(message, "text/html")
    try:
        result = email.send(fail_silently=False)
        logger.info(
            "OTP email sent | username=%s | user_id=%s | email=%s",
            user.username,
            user.id,
            user.email,
        )
    except Exception as e:
        logger.error(
            "OTP email failed | username=%s | user_id=%s | email=%s | error=%s",
            user.username,
            user.id,
            user.email,
            str(e),
        )
        pass


def confirm(request, confirmation_code, username):
    try:
        user = User.objects.get(username=username)
        profile = Profile.objects.get(user=user)
        #if profile.confirmation_code == confirmation_code and user.date_joined > (timezone.now()-timezone.timedelta(days=1)):
        if profile.opened_by(confirmation_code):
            user.is_active = True
            user.save()
            user.backend='django.contrib.auth.backends.ModelBackend'
            login(request,user)
            messages.success(request, "Your account has been activated!. Please update your profile.")
            return HttpResponseRedirect('/')
        else:
            messages.success(request, "Something went wrong!. Please try again!")
            return HttpResponseRedirect('/')
    except Exception as e:
        messages.success(request, "Your account not activated!. Please try again!")
        return HttpResponseRedirect('/')

def account_login(request):
    if not IS_EDU_URL:
        return HttpResponseRedirect(EDUPYRAMIDS_URL + '/accounts/login/')
    user = request.user
    error_msg = ''
    if request.user.is_anonymous:
        form = LoginForm()
        context = {
            'form' : form
        }
        if request.method == 'POST':
            form = LoginForm(request.POST)
            if form.is_valid():
                username = request.POST.get('username', None)
                password = request.POST.get('password', None)
                remember = request.POST.get('remember', None)
                if username and password:
                    user = auth.authenticate(username=username, password=password)
                    if user is not None:
                        if user.is_active:
                            login(request, user)
                            if remember:
                                request.session.set_expiry(settings.KEEP_LOGGED_DURATION)
                            else:
                                request.session.set_expiry(0)
                            try:
                                p = Profile.objects.get(user_id = user.id)
                                if not user.first_name or not user.last_name or not p.state or not p.district or not p.city or not p.phone:# or not p.pincode or not p.picture:
                                    messages.success(request, "<ul><li>Please update your profile.</li><li>Please make sure you enter your First name, Last name both and with correct spelling.</li><li>It is recommended that you do upload the photo.</li></ul>")
                                    return HttpResponseRedirect('/accounts/profile/'+user.username)
                            except:
                                pass
                            if request.GET and request.GET['next']:
                                return HttpResponseRedirect(request.GET['next'])
                            return HttpResponseRedirect('/')
                        else:
                            error_msg = "Your account is disabled.<br>\
                            Kindly activate your account by clicking on the activation link which has been sent to your registered email %s.<br>\
                            In case if you do not receive any activation mail kindly verify and activate your account from below link :<br>\
                            <a href='%s/accounts/verify/'>%s/accounts/verify/</a>" % (EDUPYRAMIDS_URL, EDUPYRAMIDS_URL, user.email)
                    else:
                        error_msg = 'Invalid username / password'
                else:
                    error_msg = 'Please enter username and Password'
                context['form'] = form
                messages.error(request, error_msg)
                return render(request, 'cms/templates/login.html', context)
            else:
                context['form'] = form
        context.update(csrf(request))
        if error_msg:
            messages.error(request, error_msg)
        return render(request, 'cms/templates/login.html', context)
    return HttpResponseRedirect('/')


@login_required
def account_logout(request):
    logout(request)
    return HttpResponseRedirect('/')


@login_required
def account_profile(request, username):
    user = request.user

    profile = Profile.objects.filter(user_id=user.id).order_by('id').first()
    if not profile:
        profile = create_profile(user)

    old_file_path = settings.MEDIA_ROOT + str(profile.picture)

    new_file_path = None
    if request.method == 'POST':
        form = ProfileForm(user, request.POST, request.FILES, instance = profile)
        if form.is_valid():
            user.first_name = request.POST['first_name']
            user.last_name = request.POST['last_name']
            user.save()
            form_data = form.save(commit=False)
            form_data.user_id = user.id

            if 'picture-clear' in request.POST and request.POST['picture-clear']:
               #if not old_file == new_file:
               if os.path.isfile(old_file_path):
                   os.remove(old_file_path)

            if 'picture' in request.FILES:
               form_data.picture = request.FILES['picture']

            form_data.save()

            if 'picture' in request.FILES:
                size = 128, 128
                filename = str(request.FILES['picture'])
                ext = os.path.splitext(filename)[1]
                if ext != '.pdf' and ext != '':
                    im = Image.open(settings.MEDIA_ROOT + str(form_data.picture))
                    im.thumbnail(size, Image.LANCZOS)
                    ext = ext[1:]

                    mimeType = ext.upper()
                    if mimeType == 'JPG':
                        mimeType = 'JPEG'
                    if mimeType == 'JPEG' and im.mode not in ('RGB', 'L', 'CMYK'):
                        im = im.convert('RGB')      # a PNG that is called .jpg
                    thumbName = 'user/' + str(user.id)+ '/' + str(user.id) + '-thumb.' + ext
                    im.save(settings.MEDIA_ROOT + thumbName, mimeType)
                    form_data.thumb = thumbName
                    form_data.save()
            messages.success(request, "Your profile has been updated!")
            return HttpResponseRedirect("/accounts/view-profile/" + user.username)

        context = {'form':form}
        return render(request, 'cms/templates/profile.html', context)
    else:
        context = {}
        context.update(csrf(request))
        context['form'] = ProfileForm(user, instance = profile)
        return render(request, 'cms/templates/profile.html', context)

@login_required
def account_view_profile(request, username):
    if username != request.user.username:
        raise PermissionDenied('You are not allowed to view this page!')

    user = User.objects.get(username = username)
    profile = Profile.objects.filter(user=user).first()
    if not profile:
        profile = create_profile(user)

    context = {
        'profile' : profile,
        'media_url' : settings.MEDIA_URL,
    }
    if request.user.is_authenticated:
        payee_list = Payee.objects.prefetch_related('cdfosslanguages_set__foss','cdfosslanguages_set__lang').filter(user=request.user)
        context['payee_list'] = payee_list
        
    return render(request, 'cms/templates/view-profile.html', context)

def password_reset(request):
    context = {}
    form = PasswordResetForm()
    if request.method == "POST":
        form = PasswordResetForm(request.POST)
        if form.is_valid():
            password_string = ''.join(random.choice(string.ascii_uppercase + string.digits) for _ in range(8))
            user = User.objects.filter(email=request.POST['email']).first()
            user.set_password(password_string)
            user.save()

            # change if any mdl user pass too
            from mdldjango.views import changeMdlUserPass
            changeMdlUserPass(request.POST['email'], password_string)

            print(('Username => ', user.username))
            print(('New password => ', password_string))

            if not user.profile_set.first():
                profile = create_profile(user,None)

            changePassUrl = EDUPYRAMIDS_URL + "/accounts/change-password/"
            if request.GET and request.GET['next']:
                changePassUrl = changePassUrl + "?auto=%s&username=%s&next=%s" % (user.profile_set.first().confirmation_code, user.username, request.GET['next'])

            #Send email
            subject  = "Spoken Tutorial password reset"
            to = [user.email]
            message = '''Hi {0},

Your account password at 'Spoken Tutorials' has been reset
and you have been issued with a new temporary password.

Your current login information is now:
   username: {1}
   password: {2}

With respect to change your password kindly follow the steps written below :

Step 1. Visit below link to change the password. Provide temporary password given above in the place of Old Password field.
    {3}

Step 2.Use this changed password for spoken forum login and in moodle login also.

In most mail programs, this should appear as a blue link
which you can just click on.  If that doesn't work,
then cut and paste the address into the address
line at the top of your web browser window.

Best Wishes,
Admin
Spoken Tutorials
IIT Bombay.
'''.format(user.username, user.username, password_string,changePassUrl)

            # send email
            email = EmailMultiAlternatives(
                subject, message, 'no-reply@spoken-tutorial.org',
                to = to, bcc = [], cc = [],
                headers={'Reply-To': 'no-reply@spoken-tutorial.org', "Content-type":"text/html;charset=iso-8859-1"}
            )
            try:
                result = email.send(fail_silently=False)
                logger.info(
                    "Password reset email sent | user=%s | user_id=%s | email=%s | ip=%s | path=%s",
                    getattr(user, "username", None),
                    getattr(user, "id", None),
                    getattr(user, "email", None),
                    request.META.get("REMOTE_ADDR"),
                    request.path,
                )    
                # redirect to next url if there or redirect to login page
                # use for forum password rest form
                redirectNext = request.GET.get('next', False)
                if redirectNext:
                    return HttpResponseRedirect(redirectNext)
                messages.success(request, "New password sent to your email "+user.email)
                return HttpResponseRedirect(EDUPYRAMIDS_URL +'/accounts/change-password/')
            except Exception as e:
                logger.error(
                    "Password reset email failed | user=%s | user_id=%s | email=%s | ip=%s | path=%s | error=%s",
                    getattr(user, "username", None),
                    getattr(user, "id", None),
                    getattr(user, "email", None),
                    request.META.get("REMOTE_ADDR"),
                    request.path,
                    str(e),
                )
                messages.error(request, "Failed to send password reset email. Please try again.")


    context = {
        'form': form
    }
    context.update(csrf(request))
    return render(request, 'cms/templates/password_reset.html', context)


def change_password(request):
    pcode = request.GET.get('auto')
    username = request.GET.get('username')
    nextUrl = request.GET.get('next')

    profile = None

    if pcode and username:
        user = User.objects.get(username=username).first()
        if user:
            profile = Profile.objects.filter(user=user,confirmation_code=pcode).first()

            if profile:
                user.backend = 'django.contrib.auth.backends.ModelBackend'
                login(request, user)

    if request.user.is_anonymous:
        return HttpResponseRedirect(EDUPYRAMIDS_URL +'/accounts/login/?next=/accounts/change-password/')

    if not profile:
        profile = (Profile.objects.filter(user=request.user).order_by('id').first())

    if not profile:
        messages.error(request, "Profile not found.")
        return HttpResponseRedirect(EDUPYRAMIDS_URL +'/accounts/login/')

    form = ChangePasswordForm()

    if request.method == "POST":
        form = ChangePasswordForm(request.POST)
        if form.is_valid():
            profile = Profile.objects.get(user_id=form.cleaned_data['userid'],confirmation_code=form.cleaned_data['code'])

            user = profile.user
            user.set_password(form.cleaned_data['new_password'])
            user.save()
            # change if any mdl user pass too            
            from mdldjango.views import changeMdlUserPass
            changeMdlUserPass(user.email, form.cleaned_data['new_password'])

            if nextUrl:
                return HttpResponseRedirect(nextUrl.split("?", 1)[0])

            messages.success(request,"Your account password has been updated successfully!")
            return HttpResponseRedirect("/accounts/view-profile/" + user.username)
    if profile is None:
        profile = request.user.profile_set.first()
    context = {
        'form': form,
        'profile': profile,
        'nextUrl': nextUrl,
    }
    context.update(csrf(request))

    return render(request,'cms/templates/change_password.html',context)



def confirm_student(request, token):
    mdluserid = Hashids(salt=settings.SPOKEN_HASH_SALT).decode(token)[0]
    try:
        mdluser = MdlUser.objects.filter(pk=mdluserid).first()
        user = User.objects.get(email=mdluser.email)
        student = Student.objects.get(user_id = user.id)
        if mdluser:
            user.is_active = True
            user.save()

            student.verified = True
            student.error = False
            student.save()

            messages.success(request, "Your account has been activated!. Please login to continue.")
            return HttpResponseRedirect(EDUPYRAMIDS_URL + '/participant/login/')

        else:
            print('can not match record')
            messages.error(request, "Your account not activated!. Please try again!")
            return HttpResponseRedirect('/')
    except ObjectDoesNotExist:
        messages.error(request, "Your account not activated!. Please try again!")
        return HttpResponseRedirect('/')


def verify_email(request):
  context = {}
  if request.method == 'POST':
    form = VerifyForm(request.POST)
    if form.is_valid():
      email = form.cleaned_data['email']
      #send verification mail as per the criteria check
      status, msg = send_verify_email(request,email)
      if status:
        messages.success(request, msg, extra_tags='success')
      else:
        messages.error(request, msg, extra_tags='error')
    else:
      messages.error(request, 'Invalid Email ID', extra_tags='error')
  return render(request, "cms/templates/verify_email.html", context)


@login_required
def manage_cache(request):

    if not request.user.groups.filter(name__in=['Technical-Team', 'Administrator']).exists():
        raise PermissionDenied('You are not allowed to view this page!')

    context = {}
    status_template = 'cms/templates/manage_cache.html'
    
    if request.method == 'POST':
        key = request.POST.get('cache_key', None)
        deletion_type = request.POST.get('type', None)

        if deletion_type is not None:
            if deletion_type == 'single_key' and key is not None: # handle single key deletion
                val = cache.get(key)
                if val is not None:
                    cache.delete(key)
                    messages.success(request, f"key with name - '{key}' is deleted successfully")
                else:
                    messages.warning(request, f"There is no key with name : {key}")
            elif deletion_type == 'all_keys': # handle all memcache clear
                try:
                    cache.clear()
                    messages.success(request, f"memcache cleared successfully")
                except Exception as e:
                    messages.error(request, f"An error occurred while clearing cache: {e}")
                    
            elif deletion_type == 'homepage':
                try:
                    all_keys = list_cache_keys()
                    homepage_keys = [
                        key for key in all_keys
                        if key.startswith((
                            'tutorial_search_foss:',
                            'tutorial_search_lang:',
                        ))
                    ]

                    if homepage_keys:
                        for key in homepage_keys:
                            cache.delete(key)
                            unregister_cache_key(key)
                        messages.success(
                            request,
                            "Homepage cache cleared successfully.<br>"
                            "Deleted keys:<br>"
                            + "<br>".join(homepage_keys)
                        )

                    else:
                        messages.warning(
                            request,
                            "Homepage cache keys were not found or already expired."
                        )

                except Exception as e:
                    messages.error(
                        request,
                        "An error occurred while clearing homepage cache: {}".format(e)
                    )
        
    return render(request, status_template, context=context) # return to payment page site