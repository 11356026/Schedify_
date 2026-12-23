"""Shared course catalog; selection is always scoped to the authenticated student."""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .models import Enrollment, Meeting, Offering, Semester
from .services import current_semester, conflict

signed_in = login_required(login_url="schedify:login")


def catalog_url(semester):
    return reverse("courses:catalog") + (f"?semester={semester.pk}" if semester else "")


def teacher_names(offering):
    # Do not expose account identifiers in the shared directory.
    return "、".join(t.get_full_name() for t in offering.teachers.all() if t.get_full_name())


@signed_in
@require_GET
def catalog_list(request):
    semester = current_semester(request.GET.get("semester"))
    terms = Semester.objects.all()
    q = request.GET.get("q", "").strip()[:120]
    category = request.GET.get("category", "")
    day = request.GET.get("day", "")
    state = request.GET.get("state", "")
    if state not in ("", "selected", "available"):
        state = ""
    base = (Offering.objects.filter(semester=semester)
            .select_related("course__category")
            .prefetch_related("teachers", Prefetch("meetings", queryset=Meeting.objects.select_related("room")))
            .annotate(enrolled_count=Count("enrollments", distinct=True))) if semester else Offering.objects.none()
    selected_ids = set(Enrollment.objects.filter(student=request.user, offering__semester=semester)
                       .values_list("offering_id", flat=True))
    # Archive unverified seed records without deleting any student enrollment.
    archived = Q(course__code__istartswith="DEMO-") | Q(course__code__iexact="DEMO")
    all_offerings = list(base.filter(~archived | Q(pk__in=selected_ids)))
    published_count = sum(not o.course.archived_example for o in all_offerings)
    selected = [o for o in all_offerings if o.pk in selected_ids]
    categories = sorted({(o.course.category_id, o.course.category.name) for o in all_offerings}, key=lambda x: x[1])
    selected_course_ids = {o.course_id for o in selected}
    rows = []
    for o in all_offerings:
        meetings = list(o.meetings.all())
        teacher = teacher_names(o)
        if q and q.casefold() not in " ".join([o.course.name, o.course.display_code, o.course.code, o.section, teacher,
                                                  *(m.room.display_name for m in meetings)]).casefold():
            continue
        if category and str(o.course.category_id) != category:
            continue
        if day and not any(str(m.day) == day for m in meetings):
            continue
        chosen = o.pk in selected_ids
        if state == "selected" and not chosen:
            continue
        remaining = max(0, o.capacity - o.enrolled_count)
        clash = None
        if chosen:
            reason = ""
        elif o.course_id in selected_course_ids:
            reason = "已選同一課程其他班別"
        elif not meetings:
            reason = "尚未排定時段"
        elif remaining == 0:
            reason = "名額已滿"
        else:
            for m in meetings:
                clash = conflict(request.user, semester, m.day, m.start, m.end)
                if clash:
                    break
            reason = f"與「{clash}」衝堂" if clash else ""
        if state == "available" and (chosen or reason):
            continue
        rows.append(dict(o=o, meetings=meetings, teacher=teacher, chosen=chosen, remaining=remaining,
                         reason=reason, archived=o.course.archived_example))
    return render(request, "courses/catalog.html", dict(
        semester=semester, terms=terms, rows=rows, categories=categories, category=category,
        q=q, day=day, state=state, days=[(str(i), d) for i, d in enumerate(("週一","週二","週三","週四","週五"))],
        selected_count=len(selected), selected_credits=sum((o.course.credits for o in selected), Decimal(0)),
        offering_count=published_count))


@signed_in
@require_POST
@transaction.atomic
def change_enrollment(request, pk):
    # All enrollment mutations and personal-course saves lock the student's row first.
    get_user_model().objects.select_for_update().get(pk=request.user.pk)
    # Serialize capacity checks across different students. Do not join nullable rows in FOR UPDATE.
    offering = get_object_or_404(Offering.objects.select_for_update(), pk=pk)
    semester = offering.semester
    back = catalog_url(semester)
    action = request.POST.get("action")
    existing = Enrollment.objects.filter(student=request.user, offering=offering)
    if action == "drop":
        if existing.exists():
            existing.delete()
            messages.success(request, f"已退選「{offering.course.name}」。")
        else:
            messages.info(request, "你尚未選擇這門課程。")
        return redirect(back)
    if action != "add":
        messages.error(request, "無效的選課操作。")
        return redirect(back)
    # Duplicate add requests are safe; the database also enforces unique student/offering.
    if existing.exists():
        messages.info(request, "你已選擇這門課程。")
        return redirect(back)
    if offering.course.archived_example:
        messages.error(request, "此開課紀錄已停止提供加選。")
        return redirect(back)
    if Enrollment.objects.filter(student=request.user, offering__semester=semester,
                                 offering__course_id=offering.course_id).exists():
        messages.error(request, "你已選擇同一門課的其他班別，請先退選。")
        return redirect(back)
    meetings = list(offering.meetings.all())
    if not meetings:
        messages.error(request, "尚未安排上課時段，暫時不能加選。")
        return redirect(back)
    if offering.enrollments.count() >= offering.capacity:
        messages.error(request, "這門課程名額已滿。")
        return redirect(back)
    for m in meetings:
        clash = conflict(request.user, semester, m.day, m.start, m.end)
        if clash:
            messages.error(request, f"與「{clash}」上課時間重疊，無法加選。")
            return redirect(back)
    Enrollment.objects.create(student=request.user, offering=offering)
    messages.success(request, f"已加選「{offering.course.name}」，並同步加入你的課表。")
    return redirect(back)
