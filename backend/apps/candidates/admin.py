from django.contrib import admin
from .models import CandidateProfile, Certification, Education, Experience, Project, Skill

admin.site.register(CandidateProfile)
admin.site.register(Education)
admin.site.register(Skill)
admin.site.register(Project)
admin.site.register(Experience)
admin.site.register(Certification)
