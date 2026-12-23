from django.urls import reverse
from apps.courses.services import role
from apps.courses.models import Profile


def navbar_items(request):
    r=role(request.user)
    nav=[
        ("首頁","schedify:index"),
        ("個人帳號","courses:account"),
        ("選課中心","courses:catalog"),
        ("課程管理","courses:course_list"),
        ("行事曆","courses:calendar"),
        ("課表安排","courses:timetable"),
        ("報表統計","courses:reports"),
    ]
    current=request.resolver_match.view_name if request.resolver_match else ""
    sub={
        "courses:account":["profile_edit"],
        "courses:catalog":["catalog_enrollment"],
        "courses:course_list":["personal_create","personal_edit","personal_delete","offering_detail","enrollment"],
        "courses:calendar":["event_create","event_edit","event_delete","tasks","task_create","task_edit","task_delete","task_toggle"],
        "courses:timetable":["index","scheduling"],
        "courses:reports":["report_export"],
    }
    return {"navbar_items":[dict(label=label,url=reverse(name),is_active=current==name or any(current==f"courses:{s}" for s in sub.get(name,[]))) for label,name in nav],
            "schedule_role":r,"schedule_role_label":"學生" if request.user.is_authenticated else "訪客","is_manager":False,"is_teacher":False,"is_student":request.user.is_authenticated}
