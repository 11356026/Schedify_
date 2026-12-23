(() => {
    const $ = id => document.getElementById(id);
    const courses = JSON.parse($('course-data').textContent);
    const editor = JSON.parse($('course-editor-data').textContent);
    const dialog = $('course-dialog');
    const form = $('course-form');
    const fields = ['name', 'teacher', 'room', 'credits', 'category', 'day', 'start', 'end'];
    function openCourse(course, preserveError = false) {
        $('form-action').value = 'save';
        $('course-id').value = course.id || '';
        $('dialog-title').textContent = course.id ? '編輯課程' : '新增課程';
        $('delete-course').hidden = !course.id;
        const existingErrors = $('form-errors');
        if (existingErrors) existingErrors.hidden = !preserveError;
        $('client-error').hidden = true;
        fields.forEach(key => { $(
            'course-' + key
        ).value = course[key] ?? ''; });
        dialog.showModal();
        $('course-name').focus();
    }
    function createCourse(day = 0, hour = 9) {
        openCourse({ name: '', teacher: '', room: '', credits: 3, category: 'required', day, start: hour, end: hour + 1 });
    }
    document.querySelectorAll('[data-add-course]').forEach(btn => btn.addEventListener('click', () => createCourse()));
    document.querySelectorAll('[data-slot-day]').forEach(btn => btn.addEventListener('click', () => createCourse(+btn.dataset.slotDay, +btn.dataset.slotHour)));
    document.querySelectorAll('[data-offering-url]').forEach(btn => btn.addEventListener('click', () => { window.location.href = btn.dataset.offeringUrl; }));
    document.querySelectorAll('[data-edit-course]').forEach(btn => btn.addEventListener('click', () => {
        const course = courses.find(c => c.id === btn.dataset.editCourse);
        if (course) openCourse(course);
    }));
    document.querySelectorAll('[data-close-dialog]').forEach(btn => btn.addEventListener('click', () => dialog.close()));
    $('semester').addEventListener('change', e => e.target.form.submit());
    $('print-schedule').addEventListener('click', () => window.print());
    $('clear-form')?.addEventListener('submit', e => {
        if (!window.confirm(e.target.dataset.personal ? '確定清空本學期所有自訂課程？正式選課不受影響。' : '確定要刪除本學期所有課程？此操作無法復原。')) e.preventDefault();
    });
    $('course-start').addEventListener('change', () => {
        if (+$('course-end').value <= +$('course-start').value) $('course-end').value = +$('course-start').value + 1;
    });
    $('delete-course').addEventListener('click', () => {
        if (!window.confirm('確定要刪除這門課程？')) return;
        $('form-action').value = 'delete';
        form.submit();
    });
    form.addEventListener('submit', e => {
        const day = +$('course-day').value;
        const start = +$('course-start').value;
        const end = +$('course-end').value;
        const conflict = courses.find(c => c.id !== $('course-id').value && c.day === day && start < c.end && c.start < end);
        const error = end <= start ? '結束時間必須晚於開始時間。' : conflict ? '與「' + conflict.name + '」上課時間重疊，請調整時間。' : '';
        if (error) {
            e.preventDefault();
            $('client-error').textContent = error;
            $('client-error').hidden = false;
        }
    });
    if (editor) openCourse(editor, true);
})();
