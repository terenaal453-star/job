from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import User, UserPreference


@receiver(post_save, sender=User)
def create_user_defaults(sender, instance, created, **kwargs):
    if created:
        UserPreference.objects.get_or_create(user=instance)
        from apps.candidates.models import CandidateProfile

        CandidateProfile.objects.get_or_create(user=instance)
