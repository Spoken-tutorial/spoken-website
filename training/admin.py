from django.contrib import admin

# Register your models here.
from .models import ILWFossMdlCourses, Company, CompanyType, ExternalCourseMap, ExternalEventCourse

@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    pass

@admin.register(CompanyType)
class CompanyTypeAdmin(admin.ModelAdmin):
    pass

admin.site.register(ILWFossMdlCourses)
admin.site.register(ExternalCourseMap)
admin.site.register(ExternalEventCourse)
