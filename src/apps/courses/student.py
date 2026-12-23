"""Student-only pages. Every private object query is scoped to request.user."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .models import PersonalCourse, StudyTask, Semester, Offering, Enrollment
from .services import current_semester, conflict, today
from .views import CourseForm, CATEGORIES
from .portal import timetable_items

signed_in = login_required(login_url="schedify:login")


class PersonalForm(CourseForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = dict(name="課程名稱", teacher="授課教師（選填）", room="教室（選填）",
                      day="星期", start="開始時間", end="結束時間", credits="學分", category="課程分類")
        for key, label in labels.items(): self.fields[key].label=label
        self.fields["credits"].widget.attrs["step"]="0.5"
        self.order_fields(["name","teacher","room","category","credits","day","start","end"])


class TaskForm(forms.ModelForm):
    class Meta:
        model=StudyTask
        fields=["title","kind","course_name","due_date","due_time","notes","completed"]
        widgets={"due_date":forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d"),
                 "due_time":forms.TimeInput(attrs={"type":"time"},format="%H:%M"),
                 "notes":forms.Textarea(attrs={"rows":4})}


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model=get_user_model()
        fields=["last_name","first_name","email"]
        labels={"last_name":"姓氏","first_name":"名字","email":"電子郵件"}


def term_url(semester):
    return reverse("courses:course_list") + (f"?semester={semester.pk}" if semester else "")


@signed_in
def course_list(request):
    sem=current_semester(request.GET.get("semester"))
    q=request.GET.get("q","").strip()
    kind=request.GET.get("category","")
    cards,meetings=timetable_items(request.user,sem)
    if q:
        qfold=q.casefold()
        cards=[c for c in cards if any(qfold in str(c[f]).casefold() for f in ("name","teacher","room"))]
    if kind in CATEGORIES: cards=[c for c in cards if c["category"]==kind]
    counts=PersonalCourse.objects.filter(user=request.user,semester=sem).count() if sem else 0
    return render(request,"courses/student_courses.html",dict(
        semester=sem,terms=Semester.objects.all(),cards=cards,q=q,category=kind,categories=CATEGORIES.items(),personal_count=counts))


@signed_in
@require_http_methods(["GET","POST"])
def personal_edit(request,pk=None):
    obj=get_object_or_404(PersonalCourse,user=request.user,pk=pk) if pk else None
    sem=obj.semester if obj else current_semester(request.GET.get("semester"))
    if not sem: return render(request,"courses/no_semester.html")
    initial={f:getattr(obj,f) for f in PersonalForm.base_fields} if obj else {"credits":3,"day":0,"start":9,"end":10,"category":"required"}
    form=PersonalForm(request.POST or None,initial=initial)
    if request.method=="POST" and form.is_valid():
        data=form.cleaned_data
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            clash=conflict(request.user,sem,data["day"],data["start"],data["end"],exclude_personal=obj.pk if obj else None)
            if clash: form.add_error(None,f"與「{clash}」上課時間重疊，請調整時間。")
            else:
                if obj:
                    for field,value in data.items(): setattr(obj,field,value)
                    obj.save()
                else: PersonalCourse.objects.create(user=request.user,semester=sem,**data)
                messages.success(request,"課程已儲存。")
                return redirect(term_url(sem))
    return render(request,"courses/portal_form.html",dict(form=form,title="編輯課程" if obj else "新增課程",
        subtitle=str(sem),back=term_url(sem),delete_url=reverse("courses:personal_delete",args=[obj.pk]) if obj else None,
        delete_label="刪除課程"))


@signed_in
@require_http_methods(["GET","POST"])
def personal_delete(request,pk):
    obj=get_object_or_404(PersonalCourse,user=request.user,pk=pk)
    back=term_url(obj.semester)
    if request.method=="POST":
        obj.delete()
        messages.success(request,"課程已刪除。")
        return redirect(back)
    return render(request,"courses/portal_delete.html",dict(title="刪除課程",obj=obj.name,back=back))


@signed_in
def tasks(request):
    current=today()
    all_tasks=StudyTask.objects.filter(owner=request.user)
    state=request.GET.get("status","pending")
    if state not in ("pending","overdue","completed","all"): state="pending"
    kind=request.GET.get("kind","")
    pending=all_tasks.filter(completed=False)
    overdue=pending.filter(due_date__lt=current)
    if state=="pending": items=pending
    elif state=="overdue": items=overdue
    elif state=="completed": items=all_tasks.filter(completed=True)
    else: items=all_tasks
    if kind in dict(StudyTask.TYPES): items=items.filter(kind=kind)
    return render(request,"courses/tasks.html",dict(items=items,status=state,kind=kind,kinds=StudyTask.TYPES,
        pending_count=pending.count(),overdue_count=overdue.count(),completed_count=all_tasks.filter(completed=True).count(),today=current))


@signed_in
@require_http_methods(["GET","POST"])
def task_edit(request,pk=None):
    obj=get_object_or_404(StudyTask,owner=request.user,pk=pk) if pk else None
    initial={"due_date":today()}
    if not obj:
        if request.GET.get("kind") in dict(StudyTask.TYPES): initial["kind"]=request.GET["kind"]
        if request.GET.get("date"): initial["due_date"]=request.GET["date"]
    form=TaskForm(request.POST or None,instance=obj,initial=initial if not obj else None)
    if request.method=="POST" and form.is_valid():
        task=form.save(commit=False)
        task.owner=request.user
        task.save()
        messages.success(request,"學習事項已儲存。")
        return redirect("courses:tasks")
    return render(request,"courses/portal_form.html",dict(form=form,title="編輯學習事項" if obj else "新增作業／考試",
        back=reverse("courses:tasks"),delete_url=reverse("courses:task_delete",args=[obj.pk]) if obj else None,
        delete_label="刪除事項"))


@signed_in
@require_POST
def task_toggle(request,pk):
    obj=get_object_or_404(StudyTask,owner=request.user,pk=pk)
    # Explicit desired state; repeated submissions are idempotent.
    value=request.POST.get("completed")
    if value not in ("0","1"): return redirect("courses:tasks")
    obj.completed=value=="1"
    obj.save(update_fields=["completed"])
    messages.success(request,"已標記完成。" if obj.completed else "已恢復待完成。")
    return redirect("courses:tasks")


@signed_in
@require_http_methods(["GET","POST"])
def task_delete(request,pk):
    obj=get_object_or_404(StudyTask,owner=request.user,pk=pk)
    if request.method=="POST":
        obj.delete();messages.success(request,"學習事項已刪除。")
        return redirect("courses:tasks")
    return render(request,"courses/portal_delete.html",dict(title="刪除學習事項",obj=obj,back=reverse("courses:tasks")))


@signed_in
@require_http_methods(["GET","POST"])
def profile_edit(request):
    form=StudentProfileForm(request.POST or None,instance=request.user)
    if request.method=="POST" and form.is_valid():
        form.save();messages.success(request,"個人資料已更新。")
        return redirect("courses:account")
    return render(request,"courses/portal_form.html",dict(form=form,title="編輯個人資料",back=reverse("courses:account")))


@signed_in
def legacy_offering(request,pk):
    o=get_object_or_404(Offering.objects.filter(enrollments__student=request.user).select_related("course__category","semester").prefetch_related("teachers","meetings__room"),pk=pk)
    return render(request,"courses/legacy_offering.html",dict(o=o))


@signed_in
@require_POST
def legacy_drop(request,pk):
    selected=get_object_or_404(Enrollment,student=request.user,offering_id=pk)
    sem=selected.offering.semester
    if request.POST.get("action")=="drop":
        selected.delete();messages.success(request,"已移除此舊版選課紀錄。")
    return redirect(term_url(sem))


@signed_in
def catalog_alias(request):
    return redirect(term_url(current_semester(request.GET.get("semester"))))


@signed_in
def scheduling_alias(request):
    return redirect("courses:timetable")
