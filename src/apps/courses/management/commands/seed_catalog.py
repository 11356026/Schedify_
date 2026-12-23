"""Idempotent demonstration offerings; no accounts or enrollment records are seeded."""
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.courses.models import Category, Course, Offering, Room, Meeting
from apps.courses.services import ensure_semesters, current_semester

DEMO = [
    ("DB101", "資料庫管理", "專業必修", "required", 3, [(0,9,12)]),
    ("SA102", "系統分析與設計", "專業必修", "required", 3, [(1,13,16)]),
    ("CN103", "計算機網路", "專業必修", "required", 3, [(2,9,12)]),
    ("EC201", "電子商務", "專業選修", "elective", 2, [(3,13,15)]),
    ("BI202", "商業智慧", "專業選修", "elective", 2, [(4,10,12)]),
    ("EN301", "英文溝通", "共同科目", "general", 2, [(0,13,15)]),
    ("PY104", "Python 程式設計", "專業選修", "elective", 3, [(0,10,12),(3,9,10)]),
    ("ST105", "統計學", "專業必修", "required", 3, [(2,13,16)]),
]


class Command(BaseCommand):
    help = "為目前學期建立示範開課清單；不新增帳號、不覆蓋現有課程或選課。"

    @transaction.atomic
    def handle(self, *args, **options):
        ensure_semesters()
        semester = current_semester()
        if semester is None:
            return
        created_count = 0
        for suffix, name, category, style, credits, meetings in DEMO:
            cat, _ = Category.objects.get_or_create(name=category, defaults={"style": style})
            course, _ = Course.objects.get_or_create(code=f"DEMO-{suffix}", defaults=dict(
                name=name, category=cat, credits=credits, description="示範課程，非學校正式開課清單。"))
            o, created = Offering.objects.get_or_create(course=course, semester=semester, section="A",
                                                          defaults={"capacity":40})
            if not created:
                continue
            room, _ = Room.objects.get_or_create(name=f"示範教室 {suffix}", defaults={"capacity":40})
            for day, start, end in meetings:
                m = Meeting(offering=o, room=room, day=day, start=start, end=end)
                m.full_clean()
                m.save()
            created_count += 1
        self.stdout.write(self.style.SUCCESS(f"{semester}：新增 {created_count} 組示範開課，原資料保留。"))
