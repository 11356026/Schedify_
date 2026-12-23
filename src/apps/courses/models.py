from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

DAYS = [(0, "週一"), (1, "週二"), (2, "週三"), (3, "週四"), (4, "週五")]
HOURS = [(h, f"{h:02}:00") for h in range(8, 19)]
USER = settings.AUTH_USER_MODEL


class Department(models.Model):
    name = models.CharField("科系／部門", max_length=80, unique=True)
    def __str__(self): return self.name


class Profile(models.Model):
    STUDENT, TEACHER, ADMIN = "student", "teacher", "admin"
    ROLES = [(STUDENT, "學生"), (TEACHER, "教師"), (ADMIN, "管理者")]
    user = models.OneToOneField(USER, on_delete=models.CASCADE, related_name="schedule_profile")
    role = models.CharField("角色", max_length=10, choices=ROLES, default=STUDENT)
    department = models.ForeignKey(Department, verbose_name="科系／部門", null=True, blank=True, on_delete=models.SET_NULL)
    def __str__(self): return f"{self.user} ({self.get_role_display()})"


class Category(models.Model):
    name = models.CharField("課程分類", max_length=50, unique=True)
    style = models.CharField("顏色分類", max_length=12, choices=[
        ("required", "灰色"), ("elective", "灰藍"), ("general", "米色"), ("other", "灰紫")
    ], default="other")
    def __str__(self): return self.name


class Semester(models.Model):
    year = models.PositiveSmallIntegerField("民國學年度")
    term = models.PositiveSmallIntegerField("學期", choices=[(1, "上學期"), (2, "下學期")])
    starts_on = models.DateField("開始日期")
    ends_on = models.DateField("結束日期")
    class Meta:
        ordering = ["-year", "-term"]
        constraints = [models.UniqueConstraint(fields=["year", "term"], name="unique_academic_semester"),
                       models.CheckConstraint(condition=Q(ends_on__gte=F("starts_on")), name="semester_dates_ordered")]
    @property
    def code(self): return f"{self.year}-{self.term}"
    def __str__(self): return f"{self.year} 學年度{self.get_term_display()}"
    def clean(self):
        if self.starts_on and self.ends_on and self.starts_on > self.ends_on:
            raise ValidationError("結束日期不得早於開始日期。")


class Room(models.Model):
    name = models.CharField("教室／場地", max_length=80, unique=True)
    location = models.CharField("位置", max_length=100, blank=True)
    capacity = models.PositiveIntegerField("容納人數", default=40)
    def __str__(self): return self.name
    @property
    def display_name(self):
        # Preserve the original room identity and existing references.
        return self.name.replace("示範教室 ", "教室 ", 1) if self.name.startswith("示範教室 ") else self.name
    def clean(self):
        if self.capacity is not None and self.pk and self.meetings.filter(offering__capacity__gt=self.capacity).exists():
            raise ValidationError("此教室已有超過新容量的開課班別，請先調整排課。")


class Course(models.Model):
    code = models.CharField("課程代碼", max_length=24, unique=True)
    name = models.CharField("課程名稱", max_length=80)
    category = models.ForeignKey(Category, verbose_name="分類", on_delete=models.PROTECT)
    department = models.ForeignKey(Department, verbose_name="開課科系", null=True, blank=True, on_delete=models.SET_NULL)
    credits = models.DecimalField("學分", max_digits=3, decimal_places=1, default=3)
    description = models.TextField("課程說明", blank=True)
    class Meta:
        ordering = ["code"]
        constraints = [models.CheckConstraint(condition=Q(credits__gte=0, credits__lte=10), name="course_credit_bounds")]
    def __str__(self): return f"{self.code} · {self.name}"
    @property
    def archived_example(self):
        return self.code.upper() == "DEMO" or self.code.upper().startswith("DEMO-")
    @property
    def display_code(self):
        return self.code.removeprefix("DEMO-")
    @property
    def display_description(self):
        if self.code.startswith("DEMO-") and self.description == "示範課程，非學校正式開課清單。":
            return "僅供個人課表規劃，非校方正式選課。"
        return self.description
    def clean(self):
        if self.credits is not None and (self.credits < 0 or self.credits > 10 or self.credits % Decimal("0.5")):
            raise ValidationError({"credits": "學分需為 0–10，且以 0.5 為單位。"})


class Offering(models.Model):
    course = models.ForeignKey(Course, verbose_name="課程", on_delete=models.PROTECT, related_name="offerings")
    semester = models.ForeignKey(Semester, verbose_name="學期", on_delete=models.PROTECT, related_name="offerings")
    section = models.CharField("班別", max_length=24, default="A")
    teachers = models.ManyToManyField(USER, verbose_name="授課教師", blank=True, related_name="teaching_offerings")
    capacity = models.PositiveIntegerField("選課上限", default=40)
    class Meta:
        ordering = ["course__code", "section"]
        constraints = [models.UniqueConstraint(fields=["course", "semester", "section"], name="unique_course_offering"),
                       models.CheckConstraint(condition=Q(capacity__gte=1), name="offering_capacity_positive")]
    def __str__(self): return f"{self.course.name} · {self.section}班"
    def clean(self):
        if self.capacity is not None and self.capacity < 1:
            raise ValidationError({"capacity": "選課上限至少為 1 人。"})
        if self.pk and self.capacity is not None:
            if self.enrollments.count() > self.capacity:
                raise ValidationError({"capacity": "選課上限不能少於已選課人數。"})
            if self.meetings.filter(room__capacity__lt=self.capacity).exists():
                raise ValidationError({"capacity": "選課上限超出已安排教室的容量。"})
            old = Offering.objects.filter(pk=self.pk).values("semester_id", "course_id").first()
            if old and (old["semester_id"] != self.semester_id or old["course_id"] != self.course_id) and (self.meetings.exists() or self.enrollments.exists()):
                raise ValidationError("已有排課或選課紀錄，不能直接更換課程或學期。")


class Meeting(models.Model):
    offering = models.ForeignKey(Offering, verbose_name="開課班別", on_delete=models.CASCADE, related_name="meetings")
    room = models.ForeignKey(Room, verbose_name="教室", on_delete=models.PROTECT, related_name="meetings")
    day = models.PositiveSmallIntegerField("星期", choices=DAYS)
    start = models.PositiveSmallIntegerField("開始時間", choices=HOURS[:-1])
    end = models.PositiveSmallIntegerField("結束時間", choices=HOURS[1:])
    class Meta:
        ordering = ["day", "start"]
        constraints = [models.CheckConstraint(condition=Q(day__gte=0, day__lte=4, start__gte=8, end__lte=18) & Q(end__gt=F("start")), name="meeting_valid_time")]
    def __str__(self): return f"{self.offering}｜{self.get_day_display()} {self.start:02}:00–{self.end:02}:00"
    def clean(self):
        if self.day is None or self.start is None or self.end is None or not self.offering_id or not self.room_id: return
        if not (0 <= self.day <= 4 and 8 <= self.start < self.end <= 18):
            raise ValidationError("請選擇週一至週五、08:00–18:00 的有效時段。")
        if self.room.capacity < self.offering.capacity:
            raise ValidationError({"room": "教室容量小於開課選課上限。"})
        others = Meeting.objects.filter(offering__semester=self.offering.semester, day=self.day,
                                        start__lt=self.end, end__gt=self.start).exclude(pk=self.pk)
        teachers = self.offering.teachers.all()
        students = self.offering.enrollments.values_list("student_id", flat=True)
        people = list(teachers.values_list("pk", flat=True)) + list(students)
        if others.filter(room_id=self.room_id).exists():
            raise ValidationError("此教室在該時段已有課程。")
        if others.filter(offering_id=self.offering_id).exists():
            raise ValidationError("同一班別的上課時段重疊。")
        if others.filter(offering__teachers__in=teachers).exists():
            raise ValidationError("授課教師在該時段已有其他課程。")
        if others.filter(Q(offering__enrollments__student_id__in=people) | Q(offering__teachers__in=people)).exists():
            raise ValidationError("此調整將造成已選課學生或教師衝堂。")
        if PersonalCourse.objects.filter(user_id__in=people, semester=self.offering.semester, day=self.day,
                                         start__lt=self.end, end__gt=self.start).exists():
            raise ValidationError("此調整與已選課學生或教師的個人課表衝突。")


class Enrollment(models.Model):
    student = models.ForeignKey(USER, verbose_name="學生", on_delete=models.CASCADE, related_name="course_enrollments")
    offering = models.ForeignKey(Offering, verbose_name="班別", on_delete=models.CASCADE, related_name="enrollments")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "offering"], name="unique_course_enrollment")]


class PersonalCourse(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="personal_courses")
    semester = models.ForeignKey(Semester, on_delete=models.PROTECT)
    name = models.CharField("課程名稱", max_length=80)
    teacher = models.CharField("授課教師", max_length=60, blank=True)
    room = models.CharField("教室", max_length=60, blank=True)
    category = models.CharField("分類", max_length=12, choices=[("required", "專業必修"), ("elective", "專業選修"), ("general", "共同科目"), ("other", "其他課程")])
    credits = models.DecimalField("學分", max_digits=3, decimal_places=1, default=3)
    day = models.PositiveSmallIntegerField("星期", choices=DAYS)
    start = models.PositiveSmallIntegerField("開始時間", choices=HOURS[:-1])
    end = models.PositiveSmallIntegerField("結束時間", choices=HOURS[1:])
    class Meta:
        ordering = ["day", "start"]
        constraints = [models.CheckConstraint(condition=Q(day__gte=0, day__lte=4, start__gte=8, end__lte=18, credits__gte=0, credits__lte=10) & Q(end__gt=F("start")), name="personal_valid_time_credit")]


class Event(models.Model):
    owner = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="calendar_events")
    title = models.CharField("活動名稱", max_length=100)
    date = models.DateField("日期")
    time = models.TimeField("時間", null=True, blank=True)
    description = models.TextField("說明", blank=True)
    is_public = models.BooleanField("全校活動", default=False)
    class Meta: ordering = ["date", "time", "id"]
    def __str__(self): return self.title


class Announcement(models.Model):
    author = models.ForeignKey(USER, on_delete=models.SET_NULL, null=True)
    title = models.CharField("公告標題", max_length=120)
    body = models.TextField("公告內容")
    published = models.BooleanField("公開", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at"]
    def __str__(self): return self.title


class StudyTask(models.Model):
    """Private deadlines owned by a single student account."""
    ASSIGNMENT, EXAM, OTHER = "assignment", "exam", "other"
    TYPES = [(ASSIGNMENT, "作業"), (EXAM, "考試"), (OTHER, "其他")]
    owner = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="study_tasks")
    title = models.CharField("名稱", max_length=120)
    kind = models.CharField("類別", max_length=12, choices=TYPES, default=ASSIGNMENT)
    course_name = models.CharField("相關課程", max_length=80, blank=True)
    due_date = models.DateField("截止日期／考試日期")
    due_time = models.TimeField("時間（選填）", null=True, blank=True)
    notes = models.TextField("備註", blank=True, max_length=2000)
    completed = models.BooleanField("已完成", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["due_date", "due_time", "id"]
        indexes = [models.Index(fields=["owner", "completed", "due_date"], name="student_task_owner_due")]
    def __str__(self): return self.title
