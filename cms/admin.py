# Standard Library
from builtins import str
import os

# Third Party Stuff
from django.conf import settings
from django.contrib import admin
from django.template.defaultfilters import slugify
from PIL import Image

# Spoken Tutorial Stuff
from cms.forms import *
from cms.models import *


class SubNavInline(admin.TabularInline):
    model = SubNav
    extra = 0

@admin.register(Nav)
class NavAdmin(admin.ModelAdmin):
    list_display = ('nav_title', 'permalink', 'position', 'target_new', 'visible', 'created')
    inlines = [SubNavInline]

@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    form = AdminBodyForm
    list_display = ('title', 'block_location', 'position', 'visible', 'created')

@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    form = CmsPageForm
    list_display = ('title', 'permalink', 'target_new', 'visible', 'created')

@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    form = AdminBodyForm
    exclude = ('user',)
    list_display = ('user', 'title', 'body', 'event_date', 'source_link', 'created')
    def save_model(self, request, obj, form, change):
        obj.user = request.user
        obj.save()

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    exclude = ('user',)
    list_display = ('user', 'body', 'start_date', 'expiry_date', 'updated')
    def save_model(self, request, obj, form, change):
        obj.user = request.user
        obj.save()

@admin.register(NewsType)
class NewsTypeAdmin(admin.ModelAdmin):
    #exclude = ('slug',)
    list_display = ('name', 'slug',)
    def save_model(self, request, obj, form, change):
        # if not slug field will auto generate, otherwise it will use user input field
        if not obj.slug:
            obj.slug = slugify(request.POST['name'])
        obj.save()

@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    #form = AdminBodyForm
    form = NewsAdditionaFieldAdmin
    exclude = ('created_by', 'slug')
    list_display = ('title', 'weight','state','picture', 'body', 'url', 'url_title', 'created_by', 'created')
    list_filter = ('news_type','state')
    def save_model(self, request, obj, form, change):
        obj.created_by = request.user
        obj.picture = None
        obj.slug = slugify(request.POST['title'])
        obj.save()

        if 'picture' in request.FILES and request.FILES['picture']:
            obj.picture = request.FILES['picture']
        obj.save()

        size = 128, 128
        filename = str(obj.picture)
        file, ext = os.path.splitext(filename)
        if ext != '.pdf' and ext != '':
            im = Image.open(obj.picture)
            im.thumbnail(size, Image.LANCZOS)
            ext = ext[1:]
            mimeType = ext.upper()
            if mimeType == 'JPG':
                mimeType = 'JPEG'
            if mimeType == 'JPEG' and im.mode not in ('RGB', 'L', 'CMYK'):
                im = im.convert('RGB')      # a PNG that is called .jpg
            im.save(settings.MEDIA_ROOT + "news/" + str(obj.id) + "/" + str(obj.id) + "-thumb." + ext, mimeType)

@admin.register(SiteFeedback)
class SiteFeedbackAdmin(admin.ModelAdmin):
    model = SiteFeedback
    list_display = ('name', 'email', 'message', 'created')           


