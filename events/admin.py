from django.contrib import admin
from django.contrib.auth.models import User
from django.template.defaultfilters import slugify
# Register your models here.

from events.models import *
from events.forms import RpForm
from events.formsv2 import MapCourseWithFossForm

@admin.register(University)
class UniversityAdmin(admin.ModelAdmin):
    exclude = ('user',)
    list_display = ('user', 'state', 'name')
    list_filter = ('state',)
    def save_model(self, request, obj, form, change):
        obj.user_id = request.user.id
        obj.save()

@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    fields = ['name']

@admin.register(InstituteType)
class InstituteTypeAdmin(admin.ModelAdmin):
    fields = ['name']

@admin.register(InstituteCategory)
class InstituteCategoryAdmin(admin.ModelAdmin):
    fields = ['name']

@admin.register(TestCategory)
class TestCategoryAdmin(admin.ModelAdmin):
    fields = ['name']

@admin.register(State)
class StateAdmin(admin.ModelAdmin):
    fields = ['name', 'code']
    def save_model(self, request, obj, form, change):
        obj.slug = slugify(request.POST['name'])
        obj.save()

@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    fields = ['name', 'state']
    list_display = ('name', 'state', 'created')
    list_filter = ('state',)

@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ('name', 'state', 'created')
    fields = ['name', 'state']
    list_filter = ('state',)

@admin.register(FossMdlCourses)
class FossMdlCoursesAdmin(admin.ModelAdmin):
    fields = ['foss', 'mdlcourse_id', 'mdlquiz_id', 'language', 'level']
    list_display = ('foss', 'mdlcourse_id', 'mdlquiz_id', 'language', 'level')

    
@admin.register(ResourcePerson)
class RpRoleAdmin(admin.ModelAdmin):
    form = RpForm
    fields = ('user', 'state', 'status')
    list_display = ('user', 'state', 'status')
    
    def save_model(self, request, obj, form, change):
        obj.assigned_by = request.user.id
        obj.save()

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    fields = ['name']

@admin.register(PermissionType)
class PermissionTypeAdmin(admin.ModelAdmin):
    fields = ['name']



# EVENTS V2

@admin.register(CourseMap)
class CourseMapAdmin(admin.ModelAdmin):
    # Custom form to overwrite the default form field options
    form = MapCourseWithFossForm

@admin.register(PaymentVerificationUser)
class PaymentVerificationUserAdmin(admin.ModelAdmin):
    list_display = ('user', 'state', 'created_at', 'updated_at')
    list_filter = ('state',)
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'state__name')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            kwargs["queryset"] = User.objects.filter(groups__name='Payment Verification Staff')
        return super(PaymentVerificationUserAdmin, self).formfield_for_foreignkey(db_field, request, **kwargs)



@admin.register(AcademicDocument)
class AcademicDocumentAdmin(admin.ModelAdmin):
    list_display = ('reference_no', 'doc_type', 'academic', 'salutation', 'recipient_name', 'organiser', 'issued_date')
    list_filter = ('doc_type', 'issued_date')
    search_fields = ('reference_no', 'academic__institution_name', 'recipient_name', 'payment__id')
    readonly_fields = ('issued_date', 'created_at')



@admin.register(AcademicHistory)
class AcademicHistoryAdmin(admin.ModelAdmin):
    list_display = ('academic', 'who_created', 'who_edited', 'created')
    list_filter = ('created',)
    search_fields = ('academic__institution_name', 'academic__academic_code', 'who_created__username', 'who_edited__username')
    readonly_fields = ('academic', 'who_created', 'who_edited', 'what_was_edited', 'created', 'updated')


