"""Student timetable entry points and shared course form."""
from decimal import Decimal
from django import forms
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods

DAYS = ("週一", "週二", "週三", "週四", "週五")
HOURS = tuple(range(8, 18))
CATEGORIES = {
    "required": "專業必修",
    "elective": "專業選修",
    "general": "共同科目",
    "other": "其他課程",
}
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


def _number(value):
    return format(Decimal(value).normalize(), "f")


@login_required(login_url="schedify:login")
@require_http_methods(["GET", "POST"])
def index_view(request):
    from .portal import account_timetable
    return account_timetable(request)


@login_required(login_url="schedify:login")
@require_http_methods(["GET"])
def export_view(request):
    from .portal import report_export
    return report_export(request)
