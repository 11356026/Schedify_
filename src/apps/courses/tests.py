from django.test import Client, TestCase
from django.urls import reverse
from datetime import timedelta
from django.contrib.auth import get_user_model
from .models import Profile, PersonalCourse, StudyTask, Event, Course, Category, Offering, Meeting, Room, Enrollment, Semester
from .services import today, ensure_semesters, current_semester


class TimetableTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ensure_semesters()
        cls.term = current_semester()
        cls.other = Semester.objects.exclude(pk=cls.term.pk).first()
        cls.user = get_user_model().objects.create_user("timetable-student")
        cls.other_user = get_user_model().objects.create_user("other-student")

    def setUp(self):
        self.url = reverse("courses:index")
        self.client.force_login(self.user)
        self.data = dict(action="save", semester=self.other.pk, name="測試課程",
                         teacher="教師", room="A101", day=1, start=8, end=10,
                         credits="2.5", category="required")

    def courses(self):
        return list(PersonalCourse.objects.filter(user=self.user, semester=self.other))

    def test_pages_and_blank_new_account(self):
        anon = Client()
        for name in ("schedify:index", "schedify:login", "schedify:register", "schedify:about"):
            r = anon.get(reverse(name))
            self.assertEqual(r.status_code, 200)
            self.assertNotContains(r, "訪客試用")
            self.assertNotContains(r, ">Try<")
        for name in ("courses:index", "courses:timetable", "courses:export", "courses:catalog"):
            r = anon.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse("schedify:login"), r.url)
        self.assertEqual(anon.get(reverse("schedify:demo"), follow=True).redirect_chain[-1][0].split("?")[0], reverse("schedify:login"))
        self.assertEqual(self.client.get(self.url).context["course_count"], 0)
        self.assertContains(self.client.get(self.url), "這學期還沒有課程")
        self.assertNotIn("schedify_timetables_v1", anon.session)

    def test_add_edit_delete_and_persistence(self):
        self.assertRedirects(self.client.post(self.url, self.data), f"{reverse('courses:timetable')}?semester={self.other.pk}")
        self.assertContains(self.client.get(self.url, {"semester": self.other.pk}), "測試課程")
        course = self.courses()[0]
        self.assertEqual(str(course.credits), "2.5")
        self.client.post(self.url, dict(self.data, course_id=course.pk, name="修改後名稱"))
        self.assertEqual(self.courses()[0].name, "修改後名稱")
        self.assertEqual(len(self.courses()), 1)
        self.client.post(self.url, {"action": "delete", "semester": self.other.pk, "course_id": course.pk})
        self.assertEqual(self.courses(), [])

    def test_overlap_and_adjacent(self):
        self.client.post(self.url, self.data)
        conflict = self.client.post(self.url, dict(self.data, name="衝堂", start=9, end=11))
        self.assertContains(conflict, "上課時間重疊")
        self.assertEqual(len(self.courses()), 1)
        self.client.post(self.url, dict(self.data, name="接續課程", start=10, end=11))
        self.assertEqual(len(self.courses()), 2)

    def test_invalid_values(self):
        response = self.client.post(self.url, dict(self.data, start=11, end=10))
        self.assertContains(response, "下課時間必須晚於上課時間")
        self.assertEqual(self.courses(), [])
        response = self.client.post(self.url, dict(self.data, credits="2.3"))
        self.assertContains(response, "0.5")
        self.assertEqual(self.courses(), [])

    def test_isolation_and_export(self):
        self.client.post(self.url, dict(self.data, name="=1+1"))
        other = Client()
        other.force_login(self.other_user)
        self.assertEqual(other.get(self.url, {"semester": self.other.pk}).context["course_count"], 0)
        response = self.client.get(reverse("courses:export"), {"semester": self.other.pk})
        self.assertIn("'=1+1", response.content.decode("utf-8-sig"))
        self.assertIn("2.5", response.content.decode("utf-8-sig"))
        self.assertNotIn("=1+1", other.get(reverse("courses:export"), {"semester": self.other.pk}).content.decode("utf-8-sig"))

    def test_clear(self):
        self.client.post(self.url, self.data)
        self.client.post(self.url, dict(self.data, semester=self.term.pk))
        self.client.post(self.url, {"action":"clear","semester":self.other.pk})
        self.assertEqual(self.courses(), [])
        self.assertTrue(PersonalCourse.objects.filter(user=self.user, semester=self.term).exists())

    def test_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.user)
        self.assertEqual(c.post(self.url, self.data).status_code, 403)

    def test_anonymous_mutations_rejected(self):
        anon = Client()
        self.assertEqual(anon.post(self.url, self.data).status_code, 302)
        self.assertEqual(PersonalCourse.objects.count(), 0)


class StudentPortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model()
        cls.a=User.objects.create_user("student-a",password="Student-Pass-23561")
        cls.b=User.objects.create_user("student-b",password="Student-Pass-23562")
        cls.old_admin=User.objects.create_superuser("old-admin",password="Admin-Pass-23563",email="admin@example.test")
        for u in (cls.a,cls.b): Profile.objects.create(user=u,role=Profile.STUDENT)
        ensure_semesters()
        cls.sem=current_semester()
        cls.date=today()
        cls.form=dict(name="A的微積分",teacher="王老師",room="A101",category="required",credits="3",day=0,start=9,end=11)

    def url(self,name,*args): return reverse("courses:"+name,args=args)
    def login_as(self,u): self.client.force_login(u)
    def add_a(self):
        return PersonalCourse.objects.create(user=self.a,semester=self.sem,**self.form)

    def test_registration_without_admin(self):
        self.assertEqual(self.client.get(reverse("schedify:register")).status_code,200)
        r=self.client.post(reverse("schedify:register"),dict(username="new_student",first_name="小美",last_name="王",email="",password1="A-Unique-Pass-7625",password2="A-Unique-Pass-7625",role="admin"))
        self.assertRedirects(r,self.url("timetable"))
        u=get_user_model().objects.get(username="new_student")
        self.assertEqual(u.schedule_profile.role,Profile.STUDENT)
        self.assertFalse(u.is_staff)
        self.assertContains(self.client.get(self.url("course_list")),"目前還沒有課程")

    def test_all_pages_and_retired_routes(self):
        for u in (self.a,self.old_admin):
            self.login_as(u)
            for name in ("course_list","timetable","calendar","tasks","reports","account","profile_edit","personal_create","task_create","event_create"):
                r=self.client.get(self.url(name))
                self.assertEqual(r.status_code,200,(name,r.status_code))
                self.assertNotContains(r,"使用者管理")
            for path in ("/courses/users/","/courses/reference/rooms/","/courses/offering/new/","/admin/"):
                self.assertEqual(self.client.get(path).status_code,404)
        self.assertContains(self.client.get(reverse("schedify:index")),"近期作業與考試")

    def test_course_crud_and_conflict(self):
        self.login_as(self.a)
        url=self.url("personal_create")+f"?semester={self.sem.pk}"
        self.assertRedirects(self.client.post(url,self.form),self.url("course_list")+f"?semester={self.sem.pk}")
        c=PersonalCourse.objects.get(user=self.a)
        self.assertContains(self.client.get(self.url("timetable")),"A的微積分")
        self.assertContains(self.client.post(url,dict(self.form,name="衝堂課")),"上課時間重疊")
        self.assertEqual(PersonalCourse.objects.filter(user=self.a).count(),1)
        self.client.post(self.url("personal_edit",c.pk),dict(self.form,name="改名後微積分"))
        c.refresh_from_db()
        self.assertEqual(c.name,"改名後微積分")
        self.client.post(self.url("personal_delete",c.pk))
        self.assertFalse(PersonalCourse.objects.filter(pk=c.pk).exists())

    def test_course_access_and_reports_isolation(self):
        c=self.add_a()
        PersonalCourse.objects.create(user=self.b,semester=self.sem,**dict(self.form,name="B的英文"))
        self.login_as(self.b)
        for name in ("course_list","timetable","calendar","reports"):
            r=self.client.get(self.url(name))
            self.assertNotContains(r,"A的微積分")
            self.assertContains(r,"B的英文")
        self.assertNotIn("A的微積分",self.client.get(self.url("report_export")).content.decode("utf-8-sig"))
        for name in ("personal_edit","personal_delete"):
            self.assertEqual(self.client.get(self.url(name,c.pk)).status_code,404)
            self.assertEqual(self.client.post(self.url(name,c.pk),self.form).status_code,404)
        r=self.client.post(self.url("timetable"),dict(self.form,action="delete",course_id=c.pk,semester=self.sem.pk))
        self.assertEqual(r.status_code,302)
        self.assertTrue(PersonalCourse.objects.filter(pk=c.pk).exists())

    def test_timetable_edit_and_report_credits(self):
        self.login_as(self.a)
        self.client.post(self.url("timetable"),dict(self.form,action="save",semester=self.sem.pk))
        r=self.client.get(self.url("timetable"))
        self.assertEqual(r.context["total_credits"],"3")
        self.assertEqual(r.context["total_hours"],2)
        self.assertEqual(r.context["course_count"],1)
        self.assertContains(self.client.get(self.url("reports")),"A的微積分")

    def test_tasks_creation_calendar_home_completion(self):
        self.login_as(self.a)
        form=dict(title="期末報告",kind="assignment",course_name="微積分",due_date=self.date.isoformat(),due_time="15:30",notes="完成第二章")
        self.assertRedirects(self.client.post(self.url("task_create"),form),self.url("tasks"))
        t=StudyTask.objects.get(owner=self.a)
        self.assertContains(self.client.get(self.url("tasks")),"期末報告")
        self.assertContains(self.client.get(self.url("calendar")),"期末報告")
        self.assertContains(self.client.get(reverse("schedify:index")),"期末報告")
        self.assertEqual(self.client.get(self.url("reports")).context["task_summary"]["total"],1)
        self.client.post(self.url("task_toggle",t.pk),{"completed":"1"})
        t.refresh_from_db()
        self.assertTrue(t.completed)
        self.assertNotContains(self.client.get(self.url("tasks")),"期末報告")
        self.assertContains(self.client.get(self.url("tasks"),{"status":"completed"}),"期末報告")
        self.client.post(self.url("task_edit",t.pk),dict(form,title="期末考",kind="exam"))
        t.refresh_from_db()
        self.assertEqual(t.title,"期末考")
        self.client.post(self.url("task_delete",t.pk))
        self.assertFalse(StudyTask.objects.filter(pk=t.pk).exists())

    def test_task_owner_tamper_and_overdue(self):
        task=StudyTask.objects.create(owner=self.a,title="A的祕密作業",kind="assignment",due_date=self.date-timedelta(days=1))
        self.login_as(self.b)
        for name in ("tasks","calendar","reports"):
            self.assertNotContains(self.client.get(self.url(name)),"A的祕密作業")
        for name in ("task_edit","task_delete","task_toggle"):
            self.assertEqual(self.client.post(self.url(name,task.pk),{"completed":"1"}).status_code,404)
        self.assertEqual(self.client.get(self.url("task_edit",task.pk)).status_code,404)
        self.login_as(self.a)
        self.assertContains(self.client.get(self.url("tasks"),{"status":"overdue"}),"A的祕密作業")
        self.assertEqual(self.client.get(self.url("tasks")).context["overdue_count"],1)

    def test_events_private_even_legacy_public(self):
        e=Event.objects.create(owner=self.a,title="A的私人活動",date=self.date,is_public=True)
        self.login_as(self.b)
        self.assertNotContains(self.client.get(self.url("calendar")),"A的私人活動")
        for name in ("event_edit","event_delete"):
            self.assertEqual(self.client.post(self.url(name,e.pk)).status_code,404)
        self.login_as(self.a)
        self.assertContains(self.client.get(self.url("calendar")),"A的私人活動")
        self.client.post(self.url("event_edit",e.pk),dict(title="A的私人活動",date=self.date.isoformat(),is_public="on"))
        e.refresh_from_db()
        self.assertFalse(e.is_public)

    def test_legacy_enrollment_retained_and_private(self):
        cat=Category.objects.create(name="共同科目",style="general")
        c=Course.objects.create(code="DEMO",name="舊課程",category=cat,credits=2)
        o=Offering.objects.create(course=c,semester=self.sem)
        Meeting.objects.create(offering=o,room=Room.objects.create(name="R1",capacity=40),day=1,start=9,end=11)
        Enrollment.objects.create(student=self.a,offering=o)
        self.login_as(self.b)
        self.assertEqual(self.client.get(self.url("offering_detail",o.pk)).status_code,404)
        self.assertEqual(self.client.post(self.url("enrollment",o.pk),{"action":"drop"}).status_code,404)
        self.login_as(self.a)
        self.assertContains(self.client.get(self.url("timetable")),"舊課程")
        self.assertContains(self.client.get(self.url("offering_detail",o.pk)),"舊課程")
        self.client.post(self.url("enrollment",o.pk),{"action":"drop"})
        self.assertFalse(Enrollment.objects.filter(student=self.a,offering=o).exists())

    def test_profile_edit_only_own(self):
        self.login_as(self.a)
        self.client.post(self.url("profile_edit"),dict(first_name="小明",last_name="王",email="a@example.test",role="admin",is_staff=True))
        self.a.refresh_from_db();self.b.refresh_from_db()
        self.assertEqual(self.a.first_name,"小明")
        self.assertEqual(self.b.first_name,"")
        self.assertFalse(self.a.is_staff)
        self.assertEqual(self.a.schedule_profile.role,Profile.STUDENT)

    def test_login_required_and_csrf(self):
        for name in ("course_list","tasks","calendar","reports","account"):
            self.assertEqual(self.client.get(self.url(name)).status_code,302)
        secure=Client(enforce_csrf_checks=True)
        secure.force_login(self.a)
        self.assertEqual(secure.post(self.url("task_create"),{"title":"x"}).status_code,403)

    def test_legacy_guest_import_disabled(self):
        self.login_as(self.a)
        session=self.client.session
        session["schedify_timetables_v1"]={self.sem.code:[dict(self.form,id="guest-1")]}
        session.save()
        self.assertNotContains(self.client.get(self.url("timetable")), "匯入訪客課表")
        self.client.post(self.url("timetable"),dict(action="import",semester=self.sem.pk))
        self.assertEqual(PersonalCourse.objects.filter(user=self.a).count(),0)


class SharedCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.core.management import call_command
        ensure_semesters()
        call_command("seed_catalog", verbosity=0)
        cls.sem = current_semester()
        User = get_user_model()
        cls.a = User.objects.create_user("catalog-a")
        cls.b = User.objects.create_user("catalog-b")
        cls.db = Offering.objects.get(semester=cls.sem, course__code="DEMO-DB101")
        cls.python = Offering.objects.get(semester=cls.sem, course__code="DEMO-PY104")
        cls.network = Offering.objects.get(semester=cls.sem, course__code="DEMO-CN103")
        # Use seeded data only inside the isolated test database, then designate
        # fixtures as imported courses to exercise active selection.
        for course in Course.objects.filter(code__startswith="DEMO-"):
            course.code=course.code.removeprefix("DEMO-")
            course.description=""
            course.save(update_fields=["code","description"])
        for room in Room.objects.filter(name__startswith="示範教室 "):
            room.name=room.display_name
            room.save(update_fields=["name"])


    def catalog(self, client=None, data=None):
        return (client or self.client).get(reverse("courses:catalog"), data or {})

    def change(self, offering, action="add", client=None):
        return (client or self.client).post(reverse("courses:catalog_enrollment", args=[offering.pk]),
                                            {"action": action}, follow=True)

    def test_catalog_filter(self):
        from django.core.management import call_command
        self.client.force_login(self.a)
        self.assertEqual(self.catalog().context["offering_count"], 8)
        self.assertContains(self.catalog(), "不會變更學校選課結果")
        self.assertNotContains(self.catalog(), "示範")
        self.assertNotContains(self.catalog(), "DEMO-")
        self.assertContains(self.catalog(data={"q":"DB101"}), "資料庫管理")
        self.assertEqual(len(self.catalog(data={"q":"DB101"}).context["rows"]), 1)
        self.assertEqual(len(self.catalog(data={"day":"0"}).context["rows"]), 3)
        self.assertEqual(Offering.objects.filter(semester=self.sem).count(), 8)
        self.assertEqual(Enrollment.objects.count(), 0)

    def test_auth_csrf_and_get_not_mutating(self):
        self.assertEqual(self.catalog().status_code, 302)
        url = reverse("courses:catalog_enrollment", args=[self.db.pk])
        self.assertEqual(self.client.post(url, {"action":"add"}).status_code, 302)
        secure = Client(enforce_csrf_checks=True)
        secure.force_login(self.a)
        self.assertEqual(secure.post(url, {"action":"add"}).status_code, 403)
        self.assertEqual(secure.get(url).status_code, 405)
        self.assertEqual(Enrollment.objects.count(), 0)

    def test_add_drop_and_isolation(self):
        self.client.force_login(self.a)
        other = Client()
        other.force_login(self.b)
        self.assertContains(self.change(self.db), "已加選")
        self.change(self.db)
        self.assertEqual(Enrollment.objects.filter(student=self.a).count(), 1)
        self.assertEqual(self.catalog().context["selected_count"], 1)
        self.assertEqual(self.catalog(other).context["selected_count"], 0)
        self.assertContains(self.client.get(reverse("courses:timetable")), "資料庫管理")
        self.assertNotContains(self.client.get(reverse("courses:timetable")), "示範")
        self.assertNotContains(self.client.get(reverse("courses:offering_detail", args=[self.db.pk])), "示範")
        self.assertContains(self.client.get(reverse("courses:offering_detail", args=[self.db.pk])), "教室 DB101")
        self.assertEqual(other.get(reverse("courses:timetable")).context["course_count"], 0)
        self.assertContains(self.client.get(reverse("courses:reports")), "資料庫管理")
        self.change(self.db, "drop", other)
        self.assertTrue(Enrollment.objects.filter(student=self.a, offering=self.db).exists())
        self.change(self.db, "drop")
        self.assertEqual(Enrollment.objects.count(), 0)
        self.assertEqual(self.client.get(reverse("courses:timetable")).context["course_count"], 0)

    def test_conflicts_with_catalog_and_personal_both_directions(self):
        self.client.force_login(self.a)
        self.change(self.db)
        self.assertContains(self.change(self.python), "上課時間重疊")
        self.assertFalse(Enrollment.objects.filter(student=self.a, offering=self.python).exists())
        data=dict(name="自訂測試", teacher="", room="", category="required", credits="1", day=0,start=9,end=10)
        r=self.client.post(reverse("courses:personal_create")+f"?semester={self.sem.pk}",data)
        self.assertContains(r,"上課時間重疊")
        PersonalCourse.objects.create(user=self.a,semester=self.sem,**dict(data,day=2))
        self.assertContains(self.change(self.network),"上課時間重疊")
        self.assertEqual(Enrollment.objects.filter(student=self.a).count(),1)

    def test_multimeeting_credit_once_and_filters(self):
        self.client.force_login(self.a)
        self.change(self.python)
        t=self.client.get(reverse("courses:timetable"))
        self.assertEqual(t.context["total_credits"],"3")
        self.assertEqual(t.context["course_count"],1)
        self.assertEqual(t.context["total_hours"],3)
        self.assertEqual(self.catalog(data={"state":"selected"}).context["selected_count"],1)
        self.assertEqual(len(self.catalog(data={"state":"selected"}).context["rows"]),1)

    def test_capacity_and_duplicate_sections(self):
        self.client.force_login(self.a)
        self.db.capacity=1
        self.db.save(update_fields=["capacity"])
        self.change(self.db)
        other=Client();other.force_login(self.b)
        self.assertContains(self.change(self.db,client=other),"名額已滿")
        self.assertEqual(self.db.enrollments.count(),1)
        alternate=Offering.objects.create(course=self.db.course,semester=self.sem,section="B")
        Meeting.objects.create(offering=alternate,room=Room.objects.create(name="alternate"),day=4,start=15,end=17)
        self.assertContains(self.change(alternate),"同一門課")
        self.assertFalse(Enrollment.objects.filter(student=self.a,offering=alternate).exists())
        self.change(self.db,"drop")
        self.change(self.db,client=other)
        self.assertTrue(Enrollment.objects.filter(student=self.b,offering=self.db).exists())

    def test_unavailable_unscheduled_and_invalid_action(self):
        self.client.force_login(self.a)
        o=Offering.objects.create(course=self.db.course,semester=self.sem,section="C")
        self.assertContains(self.change(o), "尚未安排上課時段")
        self.assertContains(self.change(self.db, "arbitrary"), "無效的選課操作")
        self.assertEqual(Enrollment.objects.count(),0)

    def test_archived_examples_hidden_and_enrollment_protected(self):
        from django.core.management import call_command
        call_command("seed_catalog", verbosity=0)
        archive = Offering.objects.get(course__code="DEMO-DB101", semester=self.sem)
        self.client.force_login(self.a)
        self.assertEqual(self.catalog().context["offering_count"], 8)
        self.assertNotIn(archive.pk, [row["o"].pk for row in self.catalog().context["rows"]])
        self.assertContains(self.change(archive), "已停止提供加選")
        self.assertFalse(Enrollment.objects.filter(offering=archive).exists())
        Enrollment.objects.create(student=self.a, offering=archive)
        self.assertContains(self.catalog(), "既有紀錄（停止加選）")
        self.assertContains(self.client.get(reverse("courses:timetable")), archive.course.name)
        other = Client(); other.force_login(self.b)
        self.assertNotIn(archive.pk, [row["o"].pk for row in self.catalog(other).context["rows"]])
        self.change(archive, "drop", other)
        self.assertTrue(Enrollment.objects.filter(student=self.a, offering=archive).exists())
        self.change(archive, "drop")
        self.assertFalse(Enrollment.objects.filter(student=self.a, offering=archive).exists())
        self.assertTrue(Offering.objects.filter(pk=archive.pk).exists())

    def test_catalog_no_offerings(self):
        self.client.force_login(self.a)
        other = Semester.objects.exclude(pk=self.sem.pk).first()
        self.assertContains(self.catalog(data={"semester":other.pk}), "尚未匯入開課清單")
