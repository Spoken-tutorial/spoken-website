
# Standard Library
from builtins import str
import os

# Third Party Stuff
from django.conf import settings
from django.contrib import admin

# Spoken Tutorial Stuff
from creation.forms import *
from creation.models import *


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    exclude = ('user',)
    list_display = ('name', 'created', 'updated', 'user')

    def save_model(self, request, obj, form, change):
        obj.user = request.user
        obj.save()


@admin.register(FossSuperCategory)
class FossSuperCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'created', 'updated')


@admin.register(FossCategory)
class FossCategoryAdmin(admin.ModelAdmin):
    exclude = ('user',)
    list_display = ('foss', 'id', 'status', 'download', 'created', 'updated', 'user')
    list_editable = ('download',)
    filter_horizontal = ['category']

    def save_model(self, request, obj, form, change):
        obj.user = request.user
        obj.save()

    @admin.action(
        description="Mark selected FOSS as completed"
    )
    def mark_foss_completed(self, request, queryset):
        rows_updated = queryset.update(status=1)
        if rows_updated == 1:
            message_bit = "1 FOSS category was"
        else:
            message_bit = "%s FOSS categories were" % rows_updated
        self.message_user(
            request, "%s successfully marked as completed." % message_bit)

    @admin.action(
        description="Mark selected FOSS categories as pending"
    )
    def mark_foss_pending(self, request, queryset):
        rows_updated = queryset.update(status=0)
        if rows_updated == 1:
            message_bit = "1 FOSS category was"
        else:
            message_bit = "%s FOSS categories were" % rows_updated
        self.message_user(
            request, "%s successfully marked as pending." % message_bit)

    actions = [mark_foss_completed, mark_foss_pending]

    class Media:
        js = ('admin/js/jquery.init.js', 'admin/js/update_tutorials.js',)

class BrochurePageInline(admin.TabularInline):
    model = BrochurePage


@admin.register(BrochureDocument)
class BrochureDocumentAdmin(admin.ModelAdmin):
    inlines = [BrochurePageInline, ]


@admin.register(TutorialDetail)
class TutorialDetailAdmin(admin.ModelAdmin):
    form = AvailableFossForm
    exclude = ('user',)
    list_display = ('foss', 'tutorial', 'level', 'order', 'updated', 'user')
    list_filter = ('updated', 'level', 'foss')

    def save_model(self, request, obj, form, change):
        obj.user = request.user
        obj.tutorial = obj.tutorial.strip()
        obj.save()
        try:
            foss_dir = settings.MEDIA_ROOT + '/videos/' + \
                str(obj.foss_id) + '/' + str(obj.id) + '/resources'
            os.makedirs(foss_dir)
        except:
            print("Tutorial directories already exists...")


@admin.register(ContributorRole)
class ContributorRoleAdmin(admin.ModelAdmin):
    form = ContributorRoleForm
    list_display = ('user','foss_category','tutorial_detail', 'language',
                    'status', 'created', 'updated',)
    list_filter = ('updated', 'language', 'foss_category')

    @admin.action(
        description="Mark selected contributor roles as disabled"
    )
    def mark_contributor_disabled(self, request, queryset):
        rows_updated = queryset.update(status=0)
        if rows_updated == 1:
            message_bit = "1 contributor role was"
        else:
            message_bit = "%s contributor roles were"
        self.message_user(request, "%s successfully disabled." % message_bit)

    @admin.action(
        description="Mark selected contributor roles as active"
    )
    def mark_contributor_active(self, request, queryset):
        rows_updated = queryset.update(status=1)
        if rows_updated == 1:
            message_bit = "1 contributor role was"
        else:
            message_bit = "%s contributor roles were"
        self.message_user(request, "%s successfully activated." % message_bit)
    actions = ['mark_contributor_active', 'mark_contributor_disabled']

    class Media:
        js = ('admin/js/jquery.init.js', 'admin/js/ajax-contributor.js',)


@admin.register(DomainReviewerRole)
class DomainReviewerRoleAdmin(admin.ModelAdmin):
    form = DomainReviewerRoleForm
    list_display = ('user', 'foss_category', 'language',
                    'status', 'created', 'updated')
    list_filter = ('updated', 'language', 'foss_category')

    @admin.action(
        description="Mark selected domain reviewer roles as disabled"
    )
    def mark_domain_reviewer_disabled(self, request, queryset):
        rows_updated = queryset.update(status=0)
        if rows_updated == 1:
            message_bit = "1 domain reviewer role was"
        else:
            message_bit = "%s domain reviewer roles were"
        self.message_user(request, "%s successfully disabled." % message_bit)

    @admin.action(
        description="Mark selected domain reviewer roles as active"
    )
    def mark_domain_reviewer_active(self, request, queryset):
        rows_updated = queryset.update(status=1)
        if rows_updated == 1:
            message_bit = "1 domain reviewer role was"
        else:
            message_bit = "%s domain reviewer roles were"
        self.message_user(request, "%s successfully activated." % message_bit)
    actions = ['mark_domain_reviewer_active', 'mark_domain_reviewer_disabled']

    class Media:

        js = ('admin/js/jquery.init.js', 'admin/js/domain_reviewer_languages.js', )


@admin.register(QualityReviewerRole)
class QualityReviewerRoleAdmin(admin.ModelAdmin):
    form = QualityReviewerRoleForm
    list_display = ('user', 'foss_category', 'language',
                    'status', 'created', 'updated')
    list_filter = ('updated', 'language', 'foss_category')

    @admin.action(
        description="Mark selected quality reviewer roles as disabled"
    )
    def mark_quality_reviewer_disabled(self, request, queryset):
        rows_updated = queryset.update(status=0)
        if rows_updated == 1:
            message_bit = "1 quality reviewer role was"
        else:
            message_bit = "%s quality reviewer roles were"
        self.message_user(request, "%s successfully disabled." % message_bit)

    @admin.action(
        description="Mark selected quality reviewer roles as active"
    )
    def mark_quality_reviewer_active(self, request, queryset):
        rows_updated = queryset.update(status=1)
        if rows_updated == 1:
            message_bit = "1 quality reviewer role was"
        else:
            message_bit = "%s quality reviewer roles were"
        self.message_user(request, "%s successfully activated." % message_bit)
    actions = ['mark_quality_reviewer_active',
               'mark_quality_reviewer_disabled']

    class Media:

            js = ('admin/js/jquery.init.js', 'admin/js/quality_reviewer_languages.js', )

@admin.register(FossAvailableForTest)
class FossAvailableForTestAdmin(admin.ModelAdmin):
    form = FossAvailableForTestForm
    fields = ['foss', 'language', 'status']
    list_display = ('foss', 'language', 'status', 'created')
    list_filter = ('language',)


@admin.register(FossAvailableForWorkshop)
class FossAvailableForWorkshopAdmin(admin.ModelAdmin):
    fields = ['foss', 'language', 'status']
    list_display = ('foss', 'language', 'status', 'created')
    list_filter = ('language',)


@admin.register(LanguageManager)
class LanguagManagerAdmin(admin.ModelAdmin):
    form = LanguageManagerForm
    fields = ['user', 'language', 'status']
    list_display = ('user', 'language', 'status')
    list_filter = ('language', )

    class Media:

        js = ('admin/js/jquery.init.js', 'admin/js/not_contributor_langs.js', )


@admin.register(BankDetail)
class BankDetailAdmin(admin.ModelAdmin):
    fields = ['user', 'account_number', 'ifsc', 'bank', 'branch']


@admin.register(Collaborate)
class CollaborateAdmin(admin.ModelAdmin):
    list_display = ('user','foss_name','language','created',)

@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ('name', 'order', 'show_on_homepage', 'is_active')

@admin.register(FosscategoryDomain)
class FosscategoryDomainAdmin(admin.ModelAdmin):
    list_display = ('domain','fosscategory', 'is_primary')
    




@admin.register(FossTransferLog)
class FossTransferLogAdmin(admin.ModelAdmin):
    list_display = ('source_foss', 'target_foss', 'user', 'created')
    list_filter = ('created', 'source_foss', 'target_foss')
    search_fields = ('source_foss__foss', 'target_foss__foss', 'user__username')
    readonly_fields = ('source_foss', 'target_foss', 'user', 'transferred_data', 'order_data', 'created')


