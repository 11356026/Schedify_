from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from apps.courses.forms import RegistrationForm
from apps.courses.models import StudyTask, Event, Semester
from apps.courses.services import current_semester, today, ensure_semesters
from datetime import timedelta
from apps.courses.portal import timetable_items


@require_http_methods(["GET"])
def index_view(request):
    semester=current_semester()
    current=today()
    cards,_=timetable_items(request.user,semester) if request.user.is_authenticated else ([],[])
    todays=[c for c in cards if c["day"]==current.weekday() and semester and semester.starts_on<=current<=semester.ends_on]
    pending=StudyTask.objects.filter(owner=request.user,completed=False) if request.user.is_authenticated else StudyTask.objects.none()
    upcoming=pending.filter(due_date__lte=current+timedelta(days=7))[:5]
    context=dict(cta_items=[dict(label="About",url=reverse("schedify:about")),dict(label="My Schedule" if request.user.is_authenticated else "Login",url=reverse("courses:timetable" if request.user.is_authenticated else "schedify:login"))],
                 upcoming=upcoming,overdue_count=pending.filter(due_date__lt=current).count(),semester=semester,todays=todays,
                 today=current,course_count=len(cards))
    return render(request,"schedify/index.html",context)


@require_http_methods(["GET"])
def about_view(request):
    return render(request,"schedify/about.html")


@require_http_methods(["GET"])
def demo_view(request):
    return redirect("courses:timetable")


@require_http_methods(["GET","POST"])
def register_view(request):
    if request.user.is_authenticated: return redirect("courses:timetable")
    form=RegistrationForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        with transaction.atomic():
            user=form.save()
            ensure_semesters()
        login(request,user)
        messages.success(request,"學生帳號註冊成功。")
        return redirect("courses:timetable")
    return render(request,"schedify/register.html",dict(form=form))


@require_http_methods(["GET","POST"])
def login_view(request):
    if request.user.is_authenticated: return redirect("courses:timetable")
    form=AuthenticationForm(request,data=request.POST or None)
    next_url=request.POST.get("next") or request.GET.get("next","")
    if request.method=="POST" and form.is_valid():
        ensure_semesters()
        login(request,form.get_user())
        if "remember" not in request.POST: request.session.set_expiry(0)
        if next_url and url_has_allowed_host_and_scheme(next_url,allowed_hosts={request.get_host()},require_https=request.is_secure()):
            return redirect(next_url)
        return redirect("courses:timetable")
    return render(request,"schedify/login.html",dict(form=form,next=next_url))


@require_POST
def logout_view(request):
    logout(request)
    return redirect("schedify:index")
