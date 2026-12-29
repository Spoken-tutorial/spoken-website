from django.contrib.auth.models import Group, User
from django.core.exceptions import ObjectDoesNotExist

def get_or_create_user(instance, password=None):
	user = None
	instance.email = instance.email.lower()
	instance.username = instance.email
	instance.firstname = instance.firstname.upper()
	instance.lastname = instance.lastname.upper()
	instance.save()
	flag = 0
	try:
		user = User.objects.get(email=instance.email)
	except ObjectDoesNotExist:
		user = User.objects.create_user(instance.email, instance.email, instance.firstname)
		flag = 1
	if user:
		if flag or not user.first_name:       # a name that is there stays: the registration form is open to everybody
			user.first_name = instance.firstname
			user.last_name = instance.lastname
			if flag and password:       # it was set after saving: the first name stayed the password of the new account
				user.set_password(password)
			user.save()
		try:
			student_group = Group.objects.get(name = 'Student')
			user.groups.add(student_group)
		except:
			pass
	return instance, flag, user
	
def revoke_student_permission(sender, instance, *args, **kwargs):
  try:
    group = instance.user.groups.get(name='Student')
    group.user_set.remove(instance.user)
  except:
    pass
