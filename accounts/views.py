from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from core.templatetags.markdown_extras import markdown_to_html
from .models import ConsentForm, ParticipantInformation, WithdrawalText, WithdrawalRecord
from surveys.utils import get_all_results, get_completed_survey_count
from surveys.models import Survey, ParticipantResponse
from core.models import Domain


@login_required
def account(request):
    user = request.user
    # Show the consent text saved on the user at sign-up, so a later edit to the
    # consent form doesn't change what they're shown as having agreed to. The
    # snapshot is matched back to its ConsentForm (when one still has identical
    # content) to recover the version. Users with no snapshot fall back to the
    # active form.
    if user.consent_text:
        consent_form = ConsentForm.objects.filter(content=user.consent_text).first()
        consent_form_html = markdown_to_html(user.consent_text)
    else:
        consent_form = ConsentForm.objects.filter(is_active=True).first()
        consent_form_html = markdown_to_html(consent_form.content) if consent_form else None

    # Likewise the participant information shown at sign-up, falling back to
    # the active text for users who signed up before it was saved.
    if user.participant_information_text:
        participant_information_html = markdown_to_html(user.participant_information_text)
    else:
        participant_information = ParticipantInformation.objects.filter(is_active=True).first()
        participant_information_html = markdown_to_html(participant_information.content) if participant_information else None

    withdrawal_text_obj = WithdrawalText.objects.filter(is_active=True).first()
    withdrawal_text_html = markdown_to_html(withdrawal_text_obj.content) if withdrawal_text_obj else None
    participant_id = user.participant_id
    results = get_all_results(user)

    # Domain filter for the Results tab. Only domains the participant has a result in are listed.
    selected_domain = request.GET.get('domain')
    domains = Domain.objects.filter(pk__in={r['survey'].domain_id for r in results})
    include_uncategorized = any(r['survey'].domain_id is None for r in results)
    selected_domain_obj = None
    if selected_domain == 'none':
        results = [r for r in results if r['survey'].domain_id is None]
    elif selected_domain and selected_domain != 'all':
        selected_domain_obj = domains.filter(pk=selected_domain).first() if selected_domain.isdigit() else None
        results = [r for r in results if str(r['survey'].domain_id) == selected_domain]

    # Feedback survey logic
    feedback_survey = None
    feedback_questions = []
    feedback_submitted = request.GET.get('feedback') == 'submitted'
    feedback_already_done = False

    active_feedback = Survey.objects.filter(is_feedback=True, is_active=True).first()
    if active_feedback:
        completed_count = get_completed_survey_count(user)

        already_responded = ParticipantResponse.objects.filter(
            participant=user,
            survey=active_feedback,
            is_test=False,
        ).exists()

        if already_responded:
            feedback_already_done = True
        elif completed_count >= active_feedback.show_after_n_surveys:
            feedback_survey = active_feedback
            feedback_questions = list(active_feedback.questions.order_by('order'))

    return render(request, 'accounts/account.html', {
        'participant_id': participant_id,
        'consent_form': consent_form,
        'consent_form_html': consent_form_html,
        'participant_information_html': participant_information_html,
        'results': results,
        'domains': domains,
        'selected_domain': selected_domain,
        'selected_domain_obj': selected_domain_obj,
        'include_uncategorized': include_uncategorized,
        'feedback_survey': feedback_survey,
        'feedback_questions': feedback_questions,
        'feedback_submitted': feedback_submitted,
        'feedback_already_done': feedback_already_done,
        'withdrawal_text_html': withdrawal_text_html,
    })


@login_required
def feedback_submit(request):
    if request.method != 'POST':
        return redirect('accounts:account')

    survey_id = request.POST.get('survey_id')
    survey = get_object_or_404(Survey, id=survey_id, is_feedback=True, is_active=True)
    user = request.user

    # Prevent double submission
    if ParticipantResponse.objects.filter(participant=user, survey=survey, is_test=False).exists():
        return redirect('accounts:account')

    skipped = request.POST.get('skip') == '1'
    questions = survey.questions.order_by('order')
    for position, question in enumerate(questions, start=1):
        if skipped:
            answer = raw_answer = 'NULL'
        else:
            raw = request.POST.get(f'question_{question.id}', '').strip()

            if question.question_type == 'likert':
                if raw:
                    try:
                        answer = int(raw)
                        raw_answer = str(answer)
                        if question.reverse_coded:
                            answer = question.apply_reverse_coding(answer)
                        answer = str(question.apply_scale_factor(answer))
                    except ValueError:
                        answer = raw_answer = 'NULL'
                else:
                    answer = raw_answer = 'NULL'
            else:
                answer = raw_answer = raw if raw else 'NULL'

        ParticipantResponse.objects.create(
            survey=survey,
            question=question,
            participant=user,
            answer=answer,
            raw_answer=raw_answer,
            is_test=False,
            display_position=position,
        )

    return redirect(reverse('accounts:account') + '?feedback=submitted')


@login_required
def exit_survey(request):
    from surveys.models import ExitSurvey
    active_exit = ExitSurvey.objects.filter(is_active=True, is_exit_survey=True).first()
    exit_questions = list(active_exit.questions.order_by('order')) if active_exit else []

    return render(request, 'accounts/exit_survey.html', {
        'exit_survey': active_exit,
        'exit_questions': exit_questions,
    })


@login_required
def exit_survey_submit(request):
    if request.method != 'POST':
        return redirect('accounts:exit_survey')

    from surveys.models import ExitSurvey
    from django.contrib.auth import logout

    user = request.user
    action = request.POST.get('action', 'skip')
    survey_id = request.POST.get('survey_id')

    if survey_id:
        try:
            survey = ExitSurvey.objects.get(id=survey_id, is_active=True, is_exit_survey=True)
            if action == 'submit':
                for position, question in enumerate(survey.questions.order_by('order'), start=1):
                    raw = request.POST.get(f'question_{question.id}', '').strip()
                    if question.question_type == 'likert':
                        if raw:
                            try:
                                answer = int(raw)
                                raw_answer = str(answer)
                                if question.reverse_coded:
                                    answer = question.apply_reverse_coding(answer)
                                answer = str(question.apply_scale_factor(answer))
                            except ValueError:
                                answer = raw_answer = 'NULL'
                        else:
                            answer = raw_answer = 'NULL'
                    else:
                        answer = raw_answer = raw if raw else 'NULL'

                    ParticipantResponse.objects.create(
                        survey=survey,
                        question=question,
                        participant=user,
                        answer=answer,
                        raw_answer=raw_answer,
                        is_test=False,
                        display_position=position,
                    )
        except ExitSurvey.DoesNotExist:
            pass

    # Build anonymised participant ID before deleting the user
    participant_id = user.participant_id

    # Snapshot exit survey responses if any were just saved
    exit_survey_title = ''
    response_snapshot = []
    if survey_id and action == 'submit':
        try:
            from surveys.models import ExitSurvey
            survey_obj = ExitSurvey.objects.get(id=survey_id)
            exit_survey_title = survey_obj.title
            for r in ParticipantResponse.objects.filter(
                participant=user, survey=survey_obj
            ).select_related('question').order_by('question__order'):
                response_snapshot.append({
                    'question': r.question.text,
                    'answer': r.answer,
                })
        except Exception:
            pass

    WithdrawalRecord.objects.create(
        participant_id=participant_id,
        exit_survey_title=exit_survey_title,
        responses=response_snapshot,
    )

    # Send withdrawal confirmation before deleting — email address unavailable after
    try:
        context = {'email': user.email, 'participant_id': participant_id}
        subject = render_to_string('account/email/withdrawal_confirmation_subject.txt', context).strip()
        message = render_to_string('account/email/withdrawal_confirmation_message.txt', context)
        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@phantasiaresearchhub.com'),
            recipient_list=[user.email],
            fail_silently=True,
        )
    except Exception:
        pass

    logout(request)
    user.delete()
    return redirect('accounts:withdrawal_complete')


def withdrawal_complete(request):
    return render(request, 'accounts/withdrawal_complete.html')


@login_required
@require_POST
def onboarding_seen(request):
    """Record that the user has closed the onboarding tour, so it no longer opens by itself."""
    if not request.user.onboarding_seen_at:
        request.user.onboarding_seen_at = timezone.now()
        request.user.save(update_fields=['onboarding_seen_at'])
    return HttpResponse(status=204)
