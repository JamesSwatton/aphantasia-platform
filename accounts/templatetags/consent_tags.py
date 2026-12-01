from django import template
from accounts.models import ConsentForm, ParticipantInformation

register = template.Library()


@register.simple_tag
def get_active_consent_form():
    try:
        return ConsentForm.objects.filter(is_active=True).first()
    except Exception:
        return None


@register.simple_tag
def get_active_participant_information():
    try:
        return ParticipantInformation.objects.filter(is_active=True).first()
    except Exception:
        return None
