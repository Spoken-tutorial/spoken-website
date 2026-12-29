from django.contrib import admin

from .models import AsyncCronMail



@admin.register(AsyncCronMail)
class AsyncCronMailAdmin(admin.ModelAdmin):
    exclude = ('uploaded_by',)


