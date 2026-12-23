"""Weekly timetable: session-backed course management for the current demo app."""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

DAYS = ("週一", "週二", "週三", "週四", "週五")
HOURS = tuple(range(8, 18))
CATEGORIES = {
    "required": "專業必修",
    "elective": "專業選修",
    "general": "共同科目",
    "other": "其他課程",
}
SESSION_KEY = "schedify_timetables_v1"


def semester_options():
    now = datetime.now(timezone(timedelta(hours=8)))
    year = now.year - 1911 - (now.month < 8)
    current = f"{year}-{1 if now.month >= 8 or now.month == 1 else 2}"
    options = [
        (f"{y}-{s}", f"{y} 學年度{'上' if s == 1 else '下'}學期")
        for y in range(year + 2, year - 3, -1) for s in (1, 2)
    ]
    return current, options


def sample_courses():
    # A single two-hour course counts once toward credits.
    samples = [
        ("程式設計", 0, 9, 11, 3, "required", "資訊教室"),
        ("微積分", 1, 9, 11, 3, "required", ""),
        ("資料庫", 2, 10, 11, 2, "required", ""),
        ("英文", 3, 9, 11, 2, "general", ""),
        ("體育", 4, 9, 10, 1, "general", ""),
        ("歷史", 4, 10, 11, 2, "general", ""),
        ("資料結構", 0, 13, 14, 3, "required", ""),
        ("演算法", 2, 13, 14, 3, "required", ""),
        ("網路概論", 3, 13, 14, 2, "elective", ""),
        ("專題製作", 4, 13, 14, 2, "other", ""),
    ]
    return [
        dict(id=uuid4().hex, name=n, day=d, start=s, end=e,
             credits=str(c), category=k, room=r, teacher="")
        for n, d, s, e, c, k, r in samples
    ]


class CourseForm(forms.Form):
    name = forms.CharField(max_length=80, required=True)
    teacher = forms.CharField(max_length=60, required=False)
    room = forms.CharField(max_length=60, required=False)
    day = forms.TypedChoiceField(choices=list(enumerate(DAYS)), coerce=int)
    start = forms.TypedChoiceField(choices=[(h, f"{h:02}:00") for h in HOURS], coerce=int)
    end = forms.TypedChoiceField(choices=[(h, f"{h:02}:00") for h in range(9, 19)], coerce=int)
    credits = forms.DecimalField(min_value=0, max_value=10, max_digits=3, decimal_places=1)
    category = forms.ChoiceField(choices=CATEGORIES.items())

    def clean(self):
        data = super().clean()
        if "start" in data and "end" in data and data["end"] <= data["start"]:
            raise forms.ValidationError("下課時間必須晚於上課時間。")
        if "credits" in data and data["credits"] % Decimal("0.5") != 0:
            self.add_error("credits", "學分請以 0.5 為單位。")
        return data


def _selected(request):
    current, options = semester_options()
    value = request.POST.get("semester") if request.method == "POST" else request.GET.get("semester")
    term = value if value in dict(options) else current
    schedules = request.session.get(SESSION_KEY)
    if schedules is None:
        schedules = {current: sample_courses()}
        request.session[SESSION_KEY] = schedules
    return term, options, schedules


def _redirect(term):
    return redirect(f"{reverse('courses:index')}?semester={term}")


def _overlaps(course, existing):
    return (course["day"] == existing["day"]
            and course["start"] < existing["end"]
            and existing["start"] < course["end"])


def _number(value):
    return format(Decimal(value).normalize(), "f")


@require_http_methods(["GET", "POST"])
def index_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        from .portal import account_timetable
        return account_timetable(request)
    term, options, schedules = _selected(request)
    courses = list(schedules.get(term, []))
    errors = []
    editor = None

    if request.method == "POST":
        action = request.POST.get("action")
        course_id = request.POST.get("course_id", "")
        target = next((c for c in courses if c["id"] == course_id), None)
        if action == "delete" and target:
            courses = [c for c in courses if c["id"] != course_id]
            messages.success(request, "課程已刪除。")
        elif action == "clear":
            courses = []
            messages.success(request, "本學期課表已清空。")
        elif action == "save" and (not course_id or target):
            form = CourseForm(request.POST)
            editor = {key: request.POST.get(key, "") for key in CourseForm.base_fields}
            editor["id"] = course_id
            if form.is_valid():
                course = dict(form.cleaned_data)
                course["credits"] = _number(course["credits"])
                course["id"] = course_id or uuid4().hex
                conflict = next((c for c in courses if c["id"] != course_id and _overlaps(course, c)), None)
                if conflict:
                    errors.append(f"與「{conflict['name']}」上課時間重疊，請調整時間。")
                else:
                    courses = [c for c in courses if c["id"] != course_id] + [course]
                    messages.success(request, "課程已更新。" if course_id else "課程已新增。")
            else:
                labels = dict(name="課程名稱", teacher="授課教師", room="教室", day="星期",
                              start="上課時間", end="下課時間", credits="學分", category="課程類別")
                for field, field_errors in form.errors.items():
                    for error in field_errors:
                        errors.append(f"{labels.get(field, '時間設定')}：{error}")
        else:
            messages.error(request, "找不到課程或操作無效，請重新整理後再試。")
            return _redirect(term)
        if not errors:
            schedules[term] = courses
            request.session[SESSION_KEY] = schedules
            return _redirect(term)

    ordered = sorted(courses, key=lambda c: (c["day"], c["start"], c["name"]))
    cards = [
        dict(c, day_name=DAYS[c["day"]], category_name=CATEGORIES[c["category"]],
             start_label=f"{c['start']:02}:00", end_label=f"{c['end']:02}:00",
             col=c["day"] + 2, row=c["start"] - HOURS[0] + 2, span=c["end"] - c["start"])
        for c in ordered
    ]
    cells = [
        dict(day=d, hour=h, col=d+2, row=h-HOURS[0]+2,
             available=not any(c["day"] == d and c["start"] <= h < c["end"] for c in courses))
        for h in HOURS for d in range(len(DAYS))
    ]
    context = dict(
        terms=options, semester=term, days=DAYS,
        slots=[dict(hour=h, label=f"{h:02}:00", row=h-HOURS[0]+2) for h in HOURS],
        end_slots=range(9, 19), cells=cells, courses=cards,
        course_count=len(courses),
        total_credits=_number(sum((Decimal(c["credits"]) for c in courses), Decimal(0))),
        total_hours=sum(c["end"] - c["start"] for c in courses),
        categories=CATEGORIES.items(), errors=errors, editor=editor,
    )
    return render(request, "courses/index.html", context)


@require_http_methods(["GET"])
def export_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        from .portal import report_export
        return report_export(request)
    term, _, schedules = _selected(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="schedify-{term}.csv"'
    response.write("\ufeff")  # UTF-8 BOM for Excel
    writer = csv.writer(response)
    writer.writerow(["課程名稱", "授課教師", "教室", "星期", "開始", "結束", "學分", "類別"])

    def safe(value):
        # Prevent user-entered text from being interpreted as an Excel formula.
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    for c in sorted(schedules.get(term, []), key=lambda x: (x["day"], x["start"])):
        writer.writerow([safe(c["name"]), safe(c["teacher"]), safe(c["room"]),
                         DAYS[c["day"]], f"{c['start']:02}:00", f"{c['end']:02}:00",
                         c["credits"], CATEGORIES[c["category"]]])
    return response
