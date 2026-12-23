from django.core.management.base import BaseCommand
from django.db import transaction
from apps.courses.services import ensure_semesters


class Command(BaseCommand):
    help = "建立學期資料；不新增帳號、不建立或覆蓋課程。"
    @transaction.atomic
    def handle(self, *args, **options):
        ensure_semesters()
        self.stdout.write(self.style.SUCCESS("學生版學期資料已就緒，原有課程與帳號保留。"))
