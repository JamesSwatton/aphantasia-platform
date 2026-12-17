from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.db import transaction
from django.urls import reverse
from .models import Survey, ParticipantResponse, QuestionGroup
from .utils import get_survey_result
import random
from collections import OrderedDict


def organize_questions_by_group(questions, groups, rng=None):
    """
    Organize questions into groups for display.
    Returns an OrderedDict where:
    - Keys are (sort_key, group_obj or None, position)
    - Values are lists of questions

    position keeps keys unique, so questions that share an order number
    don't overwrite each other.

    If rng (a random.Random) is given, the cards are shuffled after they're
    built, and so are the questions inside each group's card. Each card moves
    as a unit, so a group stays together and a trigger keeps its branch.

    Trigger questions (controls_next_n_questions > 0) have their controlled
    questions attached as q.branch_questions and removed from the top-level
    list so the template can render them nested inside the trigger's card.
    q.branch_items holds the same questions for rendering: single questions
    as {'question': q}, and consecutive questions from a visible group as
    {'group': g, 'questions': [...], 'scale_runs': [...]} so they render as
    that group's matrix inside the branch.
    """
    # Groups with show_title=False are subscale-only; render their questions individually
    group_lookup = {g.id: g for g in groups}

    def visible_group(q):
        group = group_lookup.get(q.group_id) if q.group_id else None
        return group if group and group.show_title else None

    # Attach branch_questions to each trigger and collect IDs to suppress.
    # A trigger inside a visible group's matrix can't act as a gate.
    branch_question_ids = set()
    sorted_questions = sorted(questions, key=lambda q: q.order)

    for q in sorted_questions:
        q.branch_questions = []
        q.branch_items = []
        if q.controls_next_n_questions > 0 and not visible_group(q):
            for candidate in sorted_questions:
                if (candidate.order > q.order and
                        candidate.order <= q.order + q.controls_next_n_questions):
                    q.branch_questions.append(candidate)
                    branch_question_ids.add(candidate.id)
                    group = visible_group(candidate)
                    if group and q.branch_items and q.branch_items[-1].get('group') == group:
                        q.branch_items[-1]['questions'].append(candidate)
                    elif group:
                        q.branch_items.append({'group': group, 'questions': [candidate]})
                    else:
                        q.branch_items.append({'question': candidate})
            for item in q.branch_items:
                if 'group' in item:
                    item['scale_runs'] = split_into_scale_runs(item['questions'])

    # Separate grouped and ungrouped questions, excluding branch children
    grouped_questions = {}  # {group_id: [questions]}
    ungrouped_questions = []

    for q in questions:
        if q.id in branch_question_ids:
            continue  # rendered inside the trigger card, not as a top-level card
        if visible_group(q):
            if q.group_id not in grouped_questions:
                grouped_questions[q.group_id] = []
            grouped_questions[q.group_id].append(q)
        else:
            ungrouped_questions.append(q)

    # Build ordered structure by interleaving groups and ungrouped questions
    items_to_sort = []

    for group in groups:
        if group.id in grouped_questions:
            group_min_order = min(q.order for q in grouped_questions[group.id])
            items_to_sort.append((group_min_order, group, grouped_questions[group.id]))

    for q in ungrouped_questions:
        items_to_sort.append((q.order - 0.5, None, [q]))

    items_to_sort.sort(key=lambda x: x[0])

    if rng:
        for sort_key, group_obj, qs in items_to_sort:
            if group_obj:
                rng.shuffle(qs)
        rng.shuffle(items_to_sort)

    result = OrderedDict()
    for position, (sort_key, group_obj, qs) in enumerate(items_to_sort):
        result[(sort_key, group_obj, position)] = qs
        if group_obj:
            group_obj.scale_runs = split_into_scale_runs(qs)

    return result


def survey_rng(survey, user):
    """
    The random.Random that shuffles a randomised survey for this participant,
    or None if the survey isn't randomised. Seeded by participant and survey,
    so a participant sees the same order every time they open a survey but a
    different order on each survey.
    """
    if not survey.randomize_questions:
        return None
    return random.Random(f"{user.id}-{survey.id}")


def display_positions(grouped_questions):
    """
    Map each question's ID to where it appears on the page, counting every
    question top to bottom from 1: a group's rows in card order, and a
    trigger followed by its branch questions. Saved with each response so
    the order a participant saw is recorded.
    """
    positions = {}
    for card in grouped_questions.values():
        for q in card:
            for contained in [q] + q.branch_questions:
                positions[contained.id] = len(positions) + 1
    return positions


def attach_guidelines(grouped_questions, guidelines):
    """
    Attach each guideline to the card it appears above, as guidelines_before
    on the card's first question, and return the ones that belong above the
    first card and after the last, as (guidelines_start, guidelines_end).

    A guideline sits above the card containing the question whose order is
    its before_question, so one aimed at a grouped or branch question appears
    above that group's or trigger's card. If no question has that order, the
    next question after it is used. On a randomised survey the guideline
    moves with its card. One with no before_question stays at the top, even
    on a randomised survey.
    """
    cards = list(grouped_questions.values())
    for card in cards:
        card[0].guidelines_before = []

    card_for_order = {}
    for card in cards:
        for q in card:
            for contained in [q] + q.branch_questions:
                card_for_order.setdefault(contained.order, card)

    guidelines_start = []
    guidelines_end = []
    for guideline in guidelines:
        if guideline.before_question is None:
            guidelines_start.append(guideline)
            continue
        later_orders = [order for order in card_for_order if order >= guideline.before_question]
        if later_orders:
            card_for_order[min(later_orders)][0].guidelines_before.append(guideline)
        else:
            guidelines_end.append(guideline)
    return guidelines_start, guidelines_end

def split_into_scale_runs(questions):
    """
    Split a group's questions into consecutive runs that share the same
    scale options, so the template can render each run as its own matrix
    table with the right header. A group on a single scale stays one run.
    Non-Likert questions can't sit in a matrix, so each becomes its own run
    as {'question': q} and renders as a standalone question.
    """
    runs = []
    for q in questions:
        if q.question_type != 'likert':
            runs.append({'question': q})
            continue
        options = getattr(q, 'scale_options', None)
        if runs and runs[-1].get('scale_options') == options:
            runs[-1]['questions'].append(q)
        else:
            runs.append({'scale_options': options, 'questions': [q]})
    return runs


@login_required
def survey_preview(request, pk):
    """
    Preview view for researchers to see how the survey will be rendered.
    Researchers can submit the survey and data is saved with is_test=True (similar to task preview).
    """
    survey = get_object_or_404(Survey, pk=pk)

    # Check if user is researcher or staff
    if not (request.user.is_researcher or request.user.is_staff):
        return HttpResponseForbidden("Only researchers can preview surveys.")

    # Get all questions and groups for this survey
    questions = list(survey.questions.all())
    groups = list(survey.question_groups.all())

    # Attach per-question scale options or multiple choice options for template rendering
    for question in questions:
        if question.question_type == 'likert':
            question.scale_options = question.get_scale_options()
        elif question.question_type in ['multiple_choice_single', 'multiple_choice_multi']:
            question.multiple_choice_options = question.get_multiple_choice_options()
        elif question.question_type == 'dropdown_year_month':
            question.year_options = question.get_year_options()
            question.month_options = question.get_month_options()
        elif question.question_type == 'dropdown_country':
            question.country_options = question.get_country_options()

    # Organize questions by group
    grouped_questions = organize_questions_by_group(questions, groups, survey_rng(survey, request.user))
    guidelines_start, guidelines_end = attach_guidelines(grouped_questions, survey.guidelines.all())
    positions = display_positions(grouped_questions)

    test_responses = None
    test_result = None

    if request.method == 'POST':
        # Process preview submission - save to database with is_test=True
        errors = []
        responses = {}  # Store as {question: answer_value}
        other_texts = {}  # {question: text typed for its "Other" option}
        display_responses = []  # For showing the summary table

        # Build a map of which questions are disabled based on trigger logic
        disabled_questions = set()
        for trigger_q in questions:
            if trigger_q.controls_next_n_questions > 0 and trigger_q.trigger_value:
                # Get the trigger question's answer
                trigger_field_name = f'question_{trigger_q.id}'
                trigger_answer = request.POST.get(trigger_field_name, '').strip()

                # If trigger answer doesn't match trigger_value, disable controlled questions
                if trigger_answer != trigger_q.trigger_value:
                    # Find the N questions that follow this trigger in order
                    for potential_controlled in questions:
                        if potential_controlled.order > trigger_q.order and \
                           potential_controlled.order <= trigger_q.order + trigger_q.controls_next_n_questions:
                            disabled_questions.add(potential_controlled.id)

        for index, q in enumerate(questions, start=1):
            field_name = f'question_{q.id}'

            # Store disabled (hidden branch) questions as "NULL" so they aren't scored
            if q.id in disabled_questions:
                responses[q] = "NULL"
                display_responses.append({
                    'question_id': q.get_question_identifier(),
                    'display_position': positions.get(q.id),
                    'question_text': q.text,
                    'question_type': q.question_type,
                    'answer_value': "NULL",
                    'answer_label': '-',
                    'stored_value': "NULL",
                    'reverse_coded': False,
                    'is_auto_filled': True
                })
                continue

            if q.question_type == 'likert':
                answer = request.POST.get(field_name, '').strip()

                if q.required and not answer:
                    errors.append(f"Question {index} is required.")
                elif answer:
                    try:
                        answer_int = int(answer)
                        if answer_int < q.effective_min() or answer_int > q.effective_max():
                            errors.append(
                                f"Question {index}: Answer must be between "
                                f"{q.effective_min()} and {q.effective_max()}."
                            )
                        else:
                            responses[q] = answer_int
                            # Build display data
                            # Apply reverse coding first (if applicable), then scale factor
                            stored_value = q.apply_reverse_coding(answer_int) if q.reverse_coded else answer_int
                            stored_value = q.apply_scale_factor(stored_value)
                            if q.likert_scale:
                                answer_label = q.likert_scale.get_label_for_value(answer_int)
                            else:
                                answer_label = survey.get_label_for_value(answer_int)
                            display_responses.append({
                                'question_id': q.get_question_identifier(),
                                'display_position': positions.get(q.id),
                                'question_text': q.text,
                                'question_type': 'likert',
                                'answer_value': answer_int,
                                'answer_label': answer_label,
                                'stored_value': stored_value,
                                'reverse_coded': q.reverse_coded,
                                'scale_factor': q.scale_factor,
                                'is_auto_filled': False
                            })
                    except ValueError:
                        errors.append(f"Question {index}: Invalid answer format.")
                else:
                    # Optional question left blank - record as NULL
                    if not q.required:
                        responses[q] = "NULL"
                        display_responses.append({
                            'question_id': q.get_question_identifier(),
                            'display_position': positions.get(q.id),
                            'question_text': q.text,
                            'question_type': 'likert',
                            'answer_value': "NULL",
                            'answer_label': '-',
                            'stored_value': "NULL",
                            'reverse_coded': False,
                            'is_auto_filled': False
                        })

            elif q.question_type in ['multiple_choice_single', 'multiple_choice_multi']:
                selected_values = request.POST.getlist(field_name)
                # Filter out any disabled options that might have been submitted
                enabled_keys = q.get_enabled_option_keys()
                filtered_values = [v for v in selected_values if str(v) in enabled_keys]

                is_valid, error_msg = q.validate_multiple_choice_answer(filtered_values)
                other_text = request.POST.get(f'{field_name}_other', '').strip() if q.other_option in filtered_values else ''
                if not is_valid:
                    errors.append(f"Question {index}: {error_msg}")
                elif q.other_option in filtered_values and not other_text:
                    errors.append(f"Question {index}: Please describe your \"Other\" answer.")
                elif filtered_values:
                    import json
                    responses[q] = json.dumps(filtered_values)
                    other_texts[q] = other_text
                    # Build display data - extract labels properly
                    labels = []
                    for v in filtered_values:
                        option_value = q.options.get(str(v), str(v))
                        # If it's a list (disabled option), take first element; otherwise use as-is
                        label = option_value[0] if isinstance(option_value, list) else option_value
                        if v == q.other_option:
                            label = f"{label.strip()}: {other_text}"
                        labels.append(label)

                    display_responses.append({
                        'question_id': q.get_question_identifier(),
                        'display_position': positions.get(q.id),
                        'question_text': q.text,
                        'question_type': q.question_type,
                        'answer_value': filtered_values,
                        'answer_label': ', '.join(labels),
                        'stored_value': filtered_values,
                        'reverse_coded': False,
                        'is_auto_filled': False
                    })
                else:
                    # Optional question left blank - record as NULL
                    if not q.required:
                        responses[q] = "NULL"
                        display_responses.append({
                            'question_id': q.get_question_identifier(),
                            'display_position': positions.get(q.id),
                            'question_text': q.text,
                            'question_type': q.question_type,
                            'answer_value': "NULL",
                            'answer_label': '-',
                            'stored_value': "NULL",
                            'reverse_coded': False,
                            'is_auto_filled': False
                        })

            elif q.question_type == 'free_text':
                answer = request.POST.get(field_name, '').strip()
                if q.required and not answer:
                    errors.append(f"Question {index} is required.")
                elif answer:
                    responses[q] = answer
                    # Build display data
                    display_responses.append({
                        'question_id': q.get_question_identifier(),
                        'display_position': positions.get(q.id),
                        'question_text': q.text,
                        'question_type': 'free_text',
                        'answer_value': answer[:50] + '...' if len(answer) > 50 else answer,
                        'answer_label': '-',
                        'stored_value': answer[:50] + '...' if len(answer) > 50 else answer,
                        'reverse_coded': False,
                        'is_auto_filled': False
                    })
                else:
                    # Optional question left blank - record as NULL
                    if not q.required:
                        responses[q] = "NULL"
                        display_responses.append({
                            'question_id': q.get_question_identifier(),
                            'display_position': positions.get(q.id),
                            'question_text': q.text,
                            'question_type': 'free_text',
                            'answer_value': "NULL",
                            'answer_label': '-',
                            'stored_value': "NULL",
                            'reverse_coded': False,
                            'is_auto_filled': False
                        })

            elif q.question_type in ['dropdown_year_month', 'dropdown_country']:
                if q.question_type == 'dropdown_year_month':
                    month_val = request.POST.get(f'{field_name}_month', '').strip()
                    year_val = request.POST.get(f'{field_name}_year', '').strip()
                    answer = f"{year_val}-{month_val}" if year_val and month_val else ''
                    month_names = {str(i): name for i, name in q.get_month_options()}
                    answer_label = f"{month_names.get(month_val, month_val)} {year_val}" if answer else ''
                else:  # dropdown_country
                    answer = request.POST.get(field_name, '').strip()
                    answer_label = answer

                if q.required and not answer:
                    errors.append(f"Question {index} is required.")
                elif answer:
                    responses[q] = answer
                    display_responses.append({
                        'question_id': q.get_question_identifier(),
                        'display_position': positions.get(q.id),
                        'question_text': q.text,
                        'question_type': q.question_type,
                        'answer_value': answer,
                        'answer_label': answer_label,
                        'stored_value': answer,
                        'reverse_coded': False,
                        'is_auto_filled': False
                    })
                else:
                    if not q.required:
                        responses[q] = "NULL"
                        display_responses.append({
                            'question_id': q.get_question_identifier(),
                            'display_position': positions.get(q.id),
                            'question_text': q.text,
                            'question_type': q.question_type,
                            'answer_value': "NULL",
                            'answer_label': '-',
                            'stored_value': "NULL",
                            'reverse_coded': False,
                            'is_auto_filled': False
                        })

        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            # Save responses to database with is_test=True
            with transaction.atomic():
                for question, answer_value in responses.items():
                    if question.question_type == 'likert' and answer_value != "NULL":
                        # Apply reverse coding first (if applicable), then scale factor
                        stored_value = question.apply_reverse_coding(answer_value) if question.reverse_coded else answer_value
                        stored_value = question.apply_scale_factor(stored_value)
                        ParticipantResponse.objects.update_or_create(
                            survey=survey,
                            question=question,
                            participant=request.user,
                            defaults={'answer': str(stored_value), 'raw_answer': str(answer_value), 'is_test': True, 'display_position': positions.get(question.id)}
                        )
                    else:
                        # For multiple choice, free text, and NULL values, store as-is
                        ParticipantResponse.objects.update_or_create(
                            survey=survey,
                            question=question,
                            participant=request.user,
                            defaults={'answer': answer_value, 'raw_answer': answer_value, 'other_text': other_texts.get(question, ''), 'is_test': True, 'display_position': positions.get(question.id)}
                        )

            messages.success(
                request,
                f"Test data saved for '{survey.title}'. See below for the full response summary."
            )
            test_responses = display_responses
            test_result = get_survey_result(survey, request.user, is_test=True)

    context = {
        'survey': survey,
        'questions': questions,
        'grouped_questions': grouped_questions,
        'guidelines_start': guidelines_start,
        'guidelines_end': guidelines_end,
        'is_preview': True,
        'test_responses': test_responses,
        'test_result': test_result,
    }

    return render(request, 'surveys/survey_detail.html', context)


def attach_submitted_answers(questions, post, errors):
    """
    Attach what was submitted for each question, and its error if any, so a
    rejected survey re-renders with the participant's answers filled back in.
    submitted_values holds the posted value(s) as strings (one for most types,
    several for select-all-that-apply).
    """
    for q in questions:
        field_name = f'question_{q.id}'
        q.submitted_values = post.getlist(field_name)
        q.submitted_other = post.get(f'{field_name}_other', '')
        q.submitted_month = post.get(f'{field_name}_month', '')
        q.submitted_year = post.get(f'{field_name}_year', '')
        q.error = errors.get(q.id, '')


@login_required
def survey_take(request, pk):
    """
    View for participants to take a survey and submit their responses.
    Researchers are redirected to test mode.
    """
    survey = get_object_or_404(Survey, pk=pk, is_feedback=False)

    # Redirect researchers to preview
    if request.user.is_researcher or request.user.is_staff:
        messages.info(
            request,
            "As a researcher, please use Preview & Test from the Survey Management page to test surveys."
        )
        return redirect('surveys:survey_preview', pk=pk)

    # Check if survey is active
    if not survey.is_active:
        messages.error(request, "This survey is not currently active.")
        return redirect('core:home')

    # Redirect if already completed
    if ParticipantResponse.objects.filter(survey=survey, participant=request.user, is_test=False).exists():
        return redirect('dashboard:participant_dashboard')

    # Enforce demographic gateway — block access to non-demographic surveys until it's done
    if not survey.is_demographic:
        gate = Survey.objects.filter(is_active=True, is_demographic=True).first()
        if gate and not ParticipantResponse.objects.filter(survey=gate, participant=request.user).exists():
            messages.warning(request, f"Please complete '{gate.title}' first.")
            return redirect('dashboard:participant_dashboard')

    # Get all questions and groups for this survey
    questions = list(survey.questions.all())
    groups = list(survey.question_groups.all())

    # Attach per-question scale options or multiple choice options for template rendering
    for question in questions:
        if question.question_type == 'likert':
            question.scale_options = question.get_scale_options()
        elif question.question_type in ['multiple_choice_single', 'multiple_choice_multi']:
            question.multiple_choice_options = question.get_multiple_choice_options()
        elif question.question_type == 'dropdown_year_month':
            question.year_options = question.get_year_options()
            question.month_options = question.get_month_options()
        elif question.question_type == 'dropdown_country':
            question.country_options = question.get_country_options()

    # Organize questions by group
    grouped_questions = organize_questions_by_group(questions, groups, survey_rng(survey, request.user))
    guidelines_start, guidelines_end = attach_guidelines(grouped_questions, survey.guidelines.all())
    positions = display_positions(grouped_questions)

    if request.method == 'POST':
        # Validate that all required questions are answered
        errors = {}  # {question id: message}, shown on the question itself
        responses = {}  # Store as {question: answer_value}
        other_texts = {}  # {question: text typed for its "Other" option}

        # Build a map of which questions are disabled based on trigger logic
        disabled_questions = set()
        for trigger_q in questions:
            if trigger_q.controls_next_n_questions > 0 and trigger_q.trigger_value:
                # Get the trigger question's answer
                trigger_field_name = f'question_{trigger_q.id}'
                trigger_answer = request.POST.get(trigger_field_name, '').strip()

                # If trigger answer doesn't match trigger_value, disable controlled questions
                if trigger_answer != trigger_q.trigger_value:
                    # Find the N questions that follow this trigger in order
                    for potential_controlled in questions:
                        if potential_controlled.order > trigger_q.order and \
                           potential_controlled.order <= trigger_q.order + trigger_q.controls_next_n_questions:
                            disabled_questions.add(potential_controlled.id)

        for q in questions:
            field_name = f'question_{q.id}'

            # Store disabled (hidden branch) questions as "NULL" so they aren't scored
            if q.id in disabled_questions:
                responses[q] = "NULL"
                continue

            if q.question_type == 'likert':
                answer = request.POST.get(field_name, '').strip()

                if q.required and not answer:
                    errors[q.id] = "This question is required."
                elif answer:
                    # Validate that answer is within this question's scale range
                    try:
                        answer_int = int(answer)
                        if answer_int < q.effective_min() or answer_int > q.effective_max():
                            errors[q.id] = (
                                f"Answer must be between "
                                f"{q.effective_min()} and {q.effective_max()}."
                            )
                        else:
                            responses[q] = answer_int
                    except ValueError:
                        errors[q.id] = "Invalid answer format."
                else:
                    # Optional question left blank - record as NULL
                    if not q.required:
                        responses[q] = "NULL"

            elif q.question_type in ['multiple_choice_single', 'multiple_choice_multi']:
                # Get all selected values (checkboxes return a list)
                selected_values = request.POST.getlist(field_name)
                # Filter out any disabled options that might have been submitted
                enabled_keys = q.get_enabled_option_keys()
                filtered_values = [v for v in selected_values if str(v) in enabled_keys]

                # Validate using the model method
                is_valid, error_msg = q.validate_multiple_choice_answer(filtered_values)
                other_text = request.POST.get(f'{field_name}_other', '').strip() if q.other_option in filtered_values else ''
                if not is_valid:
                    errors[q.id] = error_msg
                elif q.other_option in filtered_values and not other_text:
                    errors[q.id] = 'Please describe your "Other" answer.'
                elif filtered_values:
                    # Store as JSON array
                    import json
                    responses[q] = json.dumps(filtered_values)
                    other_texts[q] = other_text
                else:
                    # Optional question left blank - record as NULL
                    if not q.required:
                        responses[q] = "NULL"

            elif q.question_type == 'free_text':
                answer = request.POST.get(field_name, '').strip()

                if q.required and not answer:
                    errors[q.id] = "This question is required."
                elif answer:
                    responses[q] = answer
                else:
                    # Optional question left blank - record as NULL
                    if not q.required:
                        responses[q] = "NULL"

            elif q.question_type in ['dropdown_year_month', 'dropdown_country']:
                if q.question_type == 'dropdown_year_month':
                    month_val = request.POST.get(f'{field_name}_month', '').strip()
                    year_val = request.POST.get(f'{field_name}_year', '').strip()
                    answer = f"{year_val}-{month_val}" if year_val and month_val else ''
                else:
                    answer = request.POST.get(field_name, '').strip()

                if q.required and not answer:
                    errors[q.id] = "This question is required."
                elif answer:
                    responses[q] = answer
                else:
                    if not q.required:
                        responses[q] = "NULL"

        if errors:
            # Re-render with the participant's answers kept and each problem
            # shown on its question, rather than a blank survey. (Flash
            # messages aren't displayed on this page.)
            attach_submitted_answers(questions, request.POST, errors)
        else:
            # Save responses to database (participant data only - is_test defaults to False)
            with transaction.atomic():
                for question, answer_value in responses.items():
                    if question.question_type == 'likert' and answer_value != "NULL":
                        # Apply reverse coding first (if applicable), then scale factor
                        stored_value = question.apply_reverse_coding(answer_value) if question.reverse_coded else answer_value
                        stored_value = question.apply_scale_factor(stored_value)
                        ParticipantResponse.objects.update_or_create(
                            survey=survey,
                            question=question,
                            participant=request.user,
                            defaults={'answer': str(stored_value), 'raw_answer': str(answer_value), 'display_position': positions.get(question.id)}
                        )
                    else:
                        # For multiple choice, free text, and NULL values, store as-is
                        ParticipantResponse.objects.update_or_create(
                            survey=survey,
                            question=question,
                            participant=request.user,
                            defaults={'answer': answer_value, 'raw_answer': answer_value, 'other_text': other_texts.get(question, ''), 'display_position': positions.get(question.id)}
                        )

            context = {
                'survey': survey,
                'questions': questions,
                'grouped_questions': grouped_questions,
                'guidelines_start': guidelines_start,
                'guidelines_end': guidelines_end,
                'is_preview': False,
                'submitted': True,
                # The actual result, not survey.has_viewable_result: a survey
                # with a result range still has none if every scored question
                # was skipped (e.g. left in a closed branch).
                'has_result': get_survey_result(survey, request.user) is not None,
            }
            return render(request, 'surveys/survey_detail.html', context)

    context = {
        'survey': survey,
        'questions': questions,
        'grouped_questions': grouped_questions,
        'guidelines_start': guidelines_start,
        'guidelines_end': guidelines_end,
        'is_preview': False,
    }

    return render(request, 'surveys/survey_detail.html', context)


@login_required
def survey_list(request):
    """
    List all surveys for researchers only.
    Participants should use the participant dashboard instead.
    """
    # Check if user is researcher or staff
    if not (request.user.is_researcher or request.user.is_staff):
        messages.error(request, "Only researchers can access the survey management page.")
        return redirect('dashboard:participant_dashboard')

    # Start with all surveys
    surveys = Survey.objects.all()

    # Apply domain filter if provided
    domain_id = request.GET.get('domain')
    if domain_id == 'none':
        # Filter for surveys with no domain
        surveys = surveys.filter(domain__isnull=True)
    elif domain_id and domain_id != 'all':
        # Filter for specific domain
        surveys = surveys.filter(domain_id=domain_id)

    # Get all domains for the filter dropdown
    from core.models import Domain
    domains = Domain.objects.all()

    context = {
        'surveys': surveys,
        'domains': domains,
        'selected_domain': domain_id,
        'is_researcher': True,
    }

    return render(request, 'surveys/survey_list.html', context)
