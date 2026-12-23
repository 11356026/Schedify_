"""Private student timetable, calendar, account and reports."""
import calendar as pycalendar
import csv
from datetime import date, timedelta
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from . import forms as pf
from .models import PersonalCourse, Semester, Event, StudyTask
from .services import current_semester, official_meetings, conflict, today
from .views import CourseForm as GuestCourseForm, SESSION_KEY, CATEGORIES, HOURS as GUEST_HOURS, DAYS as GUEST_DAYS, _number

signed_in = login_required(login_url="schedify:login")

def redirect_term(name, semester):
    return redirect(f"{reverse(name)}?semester={semester.pk}" if semester else reverse(name))


def term_for(request):
    return current_semester(request.POST.get("semester") if request.method == "POST" else request.GET.get("semester"))



def protect_delete(request, obj, back, label):
    if request.method == "POST":
        try:
            obj.delete()
            messages.success(request,"資料已刪除。")
        except ProtectedError:
            messages.error(request,"仍有相關資料使用此項目，請先移除相關紀錄。")
        return redirect(back)
    return render(request,"courses/portal_delete.html",dict(title=f"刪除{label}",obj=obj,back=back))



def timetable_items(user,semester):
    if not semester: return [],[]
    personal=list(PersonalCourse.objects.filter(user=user,semester=semester))
    meetings=list(official_meetings(user,semester).prefetch_related("offering__teachers"))
    cards=[]
    for p in personal:
        cards.append(dict(id=str(p.pk),name=p.name,teacher=p.teacher,room=p.room,day=p.day,start=p.start,end=p.end,credits=_number(p.credits),category=p.category,category_name=p.get_category_display(),official=False))
    for m in meetings:
        o=m.offering;c=o.course
        cards.append(dict(id=f"official-{m.pk}",name=c.name+" "+o.section,teacher="、".join(t.get_full_name() or t.username for t in o.teachers.all()),room=m.room.display_name,day=m.day,start=m.start,end=m.end,credits=_number(c.credits),category=c.category.style,category_name=c.category.name,official=True,offering_id=o.pk))
    cards.sort(key=lambda c:(c["day"],c["start"],c["name"]))
    for c in cards:
        c.update(day_name=GUEST_DAYS[c["day"]],start_label=f"{c['start']:02}:00",end_label=f"{c['end']:02}:00",col=c["day"]+2,row=c["start"]-GUEST_HOURS[0]+2,span=c["end"]-c["start"])
    return cards,meetings


@signed_in
@require_http_methods(["GET","POST"])
@transaction.atomic
def account_timetable(request):
    semester=term_for(request)
    errors=[];editor=None
    if not semester:
        return render(request,"courses/no_semester.html")
    personal=PersonalCourse.objects.filter(user=request.user,semester=semester)
    if request.method=="POST":
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        action=request.POST.get("action")
        course_id=request.POST.get("course_id","")
        target=personal.filter(pk=course_id).first() if course_id.isdigit() else None
        if action=="delete" and target:
            target.delete();messages.success(request,"自訂課程已刪除。")
        elif action=="clear":
            personal.delete();messages.success(request,"本學期自訂課程已清空，正式選課仍保留。")
        elif action=="import":
            imported=skipped=0
            guest=request.session.get(SESSION_KEY,{}).get(semester.code,[])
            for c in guest:
                f=GuestCourseForm(c)
                if not f.is_valid(): skipped+=1;continue
                data=f.cleaned_data
                if conflict(request.user,semester,data["day"],data["start"],data["end"]):
                    skipped+=1;continue
                PersonalCourse.objects.create(user=request.user,semester=semester,**data);imported+=1
            messages.success(request,f"已匯入 {imported} 筆訪客課程，跳過 {skipped} 筆重複或衝堂資料。")
        elif action=="save" and (not course_id or target):
            f=GuestCourseForm(request.POST)
            editor={key:request.POST.get(key,"") for key in GuestCourseForm.base_fields};editor["id"]=course_id
            if not f.is_valid():
                errors=[str(e) for flist in f.errors.values() for e in flist]
            else:
                data=f.cleaned_data
                overlap=conflict(request.user,semester,data["day"],data["start"],data["end"],exclude_personal=target.pk if target else None)
                if overlap: errors.append(f"與「{overlap}」上課時間重疊，請調整時間。")
                else:
                    if target:
                        for k,v in data.items(): setattr(target,k,v)
                        target.save()
                    else: PersonalCourse.objects.create(user=request.user,semester=semester,**data)
                    messages.success(request,"自訂課程已儲存。")
        else:
            messages.error(request,"找不到課程或操作無效。")
            return redirect_term("courses:timetable",semester)
        if not errors: return redirect_term("courses:timetable",semester)
    cards,meetings=timetable_items(request.user,semester)
    official={m.offering_id:m.offering.course.credits for m in meetings}
    total_credits=sum(official.values(),Decimal(0))+sum((p.credits for p in personal),Decimal(0))
    cells=[dict(day=d,hour=h,col=d+2,row=h-GUEST_HOURS[0]+2,
                available=not any(c["day"]==d and c["start"]<=h<c["end"] for c in cards)) for h in GUEST_HOURS for d in range(5)]
    context=dict(terms=[(str(s.pk),str(s)) for s in Semester.objects.all()],semester=str(semester.pk),days=GUEST_DAYS,
        slots=[dict(hour=h,label=f"{h:02}:00",row=h-GUEST_HOURS[0]+2) for h in GUEST_HOURS],end_slots=range(9,19),
        cells=cells,courses=cards,course_count=len(official)+personal.count(),total_credits=_number(total_credits),
        total_hours=sum(c["span"] for c in cards),categories=CATEGORIES.items(),errors=errors,editor=editor,
        account_mode=True,personal_count=personal.count(),can_import=bool(request.session.get(SESSION_KEY,{}).get(semester.code)))
    return render(request,"courses/index.html",context)


# Calendar, including recurring school schedule.
@signed_in
def calendar_view(request):
    now=today()
    raw=request.GET.get("month","")
    try: focus=date.fromisoformat(raw+"-01") if raw else now.replace(day=1)
    except ValueError: focus=now.replace(day=1)
    # Bound navigable dates to normal academic range.
    if not 2000<=focus.year<=2100: focus=now.replace(day=1)
    month_grid=pycalendar.Calendar(firstweekday=0).monthdatescalendar(focus.year,focus.month)
    first,last=month_grid[0][0],month_grid[-1][-1]
    events=Event.objects.filter(owner=request.user,date__range=(first,last))
    by_date={}
    for event in events:
        by_date.setdefault(event.date,[]).append(dict(title=event.title,id=event.pk,time=event.time,kind="event",public=event.is_public,can_edit=True))
    for task in StudyTask.objects.filter(owner=request.user,due_date__range=(first,last)):
        by_date.setdefault(task.due_date,[]).append(dict(title=task.title,id=task.pk,time=task.due_time,kind="task",task_kind=task.get_kind_display(),completed=task.completed))
    terms=Semester.objects.filter(starts_on__lte=last,ends_on__gte=first)
    for sem in terms:
        cards,_=timetable_items(request.user,sem)
        for week in month_grid:
            for d in week:
                if not sem.starts_on<=d<=sem.ends_on: continue
                for c in cards:
                    if c["day"]==d.weekday():
                        by_date.setdefault(d,[]).append(dict(title=c["name"],time=f"{c['start']:02}:00",kind="class"))
    weeks=[[dict(date=d,in_month=d.month==focus.month,is_today=d==now,items=by_date.get(d,[])) for d in week] for week in month_grid]
    prev=(focus-timedelta(days=1)).replace(day=1);nxt=(focus.replace(day=28)+timedelta(days=4)).replace(day=1)
    return render(request,"courses/calendar.html",dict(focus=focus,weeks=weeks,prev=prev.strftime("%Y-%m"),nxt=nxt.strftime("%Y-%m")))


@signed_in
@require_http_methods(["GET","POST"])
def event_edit(request,pk=None):
    obj=get_object_or_404(Event,owner=request.user,pk=pk) if pk else None
    f=pf.EventForm(request.POST or None,instance=obj,initial={"date":request.GET.get("date",today().isoformat())} if not obj else None)
    if request.method=="POST" and f.is_valid():
        e=f.save(commit=False)
        if not obj: e.owner=request.user
        e.is_public=False
        e.save();messages.success(request,"行事曆已儲存。")
        return redirect(reverse("courses:calendar")+f"?month={e.date:%Y-%m}")
    return render(request,"courses/portal_form.html",dict(form=f,title=("編輯" if obj else "新增")+"行事曆活動",back=reverse("courses:calendar"),delete_url=reverse("courses:event_delete",args=[obj.pk]) if obj else None))


@signed_in
@require_http_methods(["GET","POST"])
def event_delete(request,pk):
    obj=get_object_or_404(Event,owner=request.user,pk=pk)
    return protect_delete(request,obj,reverse("courses:calendar"),"活動")



# Statistics and CSV
def report_data(request,semester):
    if not semester: return [],[],[]
    cards,meetings=timetable_items(request.user,semester)
    official={m.offering_id:m.offering.course.credits for m in meetings}
    personal=PersonalCourse.objects.filter(user=request.user,semester=semester)
    stats=[("本學期課程",len(official)+personal.count(),"門"),
           ("修習學分",_number(sum(official.values(),Decimal(0))+sum((p.credits for p in personal),Decimal(0))),"學分"),
           ("每週上課時數",sum(c["span"] for c in cards),"小時")]
    rows=[[c["name"],c["day_name"],c["start_label"],c["end_label"],c["room"],c["credits"],"選課中心" if c["official"] else "自訂課程"] for c in cards]
    return stats,rows,[]


@signed_in
def reports(request):
    sem=term_for(request);stats,rows,room_rows=report_data(request,sem)
    headers=["課程","星期","開始","結束","教室","學分","來源"]
    task_qs=StudyTask.objects.filter(owner=request.user,due_date__range=(sem.starts_on,sem.ends_on)) if sem else StudyTask.objects.none()
    task_summary=dict(total=task_qs.count(),completed=task_qs.filter(completed=True).count(),pending=task_qs.filter(completed=False).count(),exams=task_qs.filter(kind=StudyTask.EXAM).count())
    return render(request,"courses/reports.html",dict(semester=sem,terms=Semester.objects.all(),stats=stats,rows=rows,headers=headers,room_rows=room_rows,task_summary=task_summary))


@signed_in
def report_export(request):
    sem=term_for(request);stats,rows,room_rows=report_data(request,sem)
    resp=HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"]='attachment; filename="schedify-report.csv"'
    resp.write("\ufeff");writer=csv.writer(resp)
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
    def write(row): writer.writerow([safe(v) for v in row])
    write(["學期",str(sem) if sem else ""])
    write(["指標","數值","單位"])
    for s in stats: write(s)
    write([])
    write(["課程","星期","開始","結束","教室","學分","來源"])
    for row in rows: write(row)
    if sem:
        task_qs=StudyTask.objects.filter(owner=request.user,due_date__range=(sem.starts_on,sem.ends_on))
        write([]);write(["學習事項統計","數量"])
        write(["總事項",task_qs.count()])
        write(["已完成",task_qs.filter(completed=True).count()])
        write(["待完成",task_qs.filter(completed=False).count()])
        write(["考試",task_qs.filter(kind=StudyTask.EXAM).count()])
    if room_rows:
        write([]);write(["教室","每週排課時數","時段使用率（50 小時基準）"])
        for row in room_rows: write(row)
    return resp


@signed_in
@require_http_methods(["GET","POST"])
def account(request):
    from django.contrib.auth import update_session_auth_hash
    from django.contrib.auth.forms import PasswordChangeForm
    f=PasswordChangeForm(request.user,request.POST or None)
    if request.method=="POST" and f.is_valid():
        u=f.save()
        update_session_auth_hash(request,u)
        messages.success(request,"密碼已更新。")
        return redirect("courses:account")
    p=getattr(request.user,"schedule_profile",None)
    return render(request,"courses/account.html",dict(form=f,department=p.department if p else None))
