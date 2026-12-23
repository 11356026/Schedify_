from django.urls import path
from . import views, portal, student
app_name = "courses"
urlpatterns = [
    path("",views.index_view,name="index"),
    path("export/",views.export_view,name="export"),
    path("timetable/",portal.account_timetable,name="timetable"),
    path("my-courses/",student.course_list,name="course_list"),
    path("my-courses/new/",student.personal_edit,name="personal_create"),
    path("my-courses/<int:pk>/edit/",student.personal_edit,name="personal_edit"),
    path("my-courses/<int:pk>/delete/",student.personal_delete,name="personal_delete"),
    path("catalog/",student.catalog_alias,name="catalog"),
    path("scheduling/",student.scheduling_alias,name="scheduling"),
    path("offering/<int:pk>/",student.legacy_offering,name="offering_detail"),
    path("offering/<int:pk>/enrollment/",student.legacy_drop,name="enrollment"),
    path("calendar/",portal.calendar_view,name="calendar"),
    path("calendar/event/new/",portal.event_edit,name="event_create"),
    path("calendar/event/<int:pk>/edit/",portal.event_edit,name="event_edit"),
    path("calendar/event/<int:pk>/delete/",portal.event_delete,name="event_delete"),
    path("tasks/",student.tasks,name="tasks"),
    path("tasks/new/",student.task_edit,name="task_create"),
    path("tasks/<int:pk>/edit/",student.task_edit,name="task_edit"),
    path("tasks/<int:pk>/delete/",student.task_delete,name="task_delete"),
    path("tasks/<int:pk>/toggle/",student.task_toggle,name="task_toggle"),
    path("reports/",portal.reports,name="reports"),
    path("reports/export/",portal.report_export,name="report_export"),
    path("account/",portal.account,name="account"),
    path("account/edit/",student.profile_edit,name="profile_edit"),
]
