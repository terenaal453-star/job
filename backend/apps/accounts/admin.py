from django.contrib import admin
from .models import User, UserPreference

admin.site.register(User)
admin.site.register(UserPreference)
