from django.contrib import admin
from .models import Application, ApplicationAnswer, ApplicationLog

admin.site.register(Application)
admin.site.register(ApplicationAnswer)
admin.site.register(ApplicationLog)
