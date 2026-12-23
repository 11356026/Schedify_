from datetime import date, datetime, timedelta, timezone
from .models import Profile, Meeting, PersonalCourse, Semester, Enrollment


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def role(user):
    # The student edition has no administrative or teacher portal.
    return Profile.STUDENT if user.is_authenticated else "guest"


def is_manager(user): return False


def ensure_semesters():
    now = today()
    year = now.year if now.month >= 8 else now.year - 1
    # Preserve existing dates and provide previous, current and upcoming years.
    for y in range(year - 2, year + 3):
        Semester.objects.get_or_create(year=y-1911, term=1, defaults={"starts_on":date(y,8,1),"ends_on":date(y+1,1,31)})
        Semester.objects.get_or_create(year=y-1911, term=2, defaults={"starts_on":date(y+1,2,1),"ends_on":date(y+1,7,31)})


def current_semester(term=None):
    semesters = Semester.objects.all()
    if term and str(term).isdigit():
        selected = semesters.filter(pk=term).first()
        if selected: return selected
    now = today()
    active = semesters.filter(starts_on__lte=now, ends_on__gte=now).first()
    if active: return active
    return semesters.first()


def official_meetings(user, semester):
    # Keep previous selected courses, never expose another account's timetable.
    if not user.is_authenticated or not semester: return Meeting.objects.none()
    return Meeting.objects.filter(offering__semester=semester, offering__enrollments__student=user).distinct().select_related("offering__course__category", "room")


def conflict(user, semester, day, start, end, exclude_personal=None, exclude_offering=None):
    own = PersonalCourse.objects.filter(user=user, semester=semester, day=day, start__lt=end, end__gt=start)
    if exclude_personal: own = own.exclude(pk=exclude_personal)
    found = own.first()
    if found: return found.name
    school = official_meetings(user, semester).filter(day=day, start__lt=end, end__gt=start)
    if exclude_offering: school = school.exclude(offering_id=exclude_offering)
    found = school.first()
    return str(found.offering) if found else None


def enrollment_error(user, offering):
    # Kept for import compatibility; the student edition no longer offers shared enrollment.
    return "請在個人課程管理中新增課程。"
