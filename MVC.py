from __future__ import annotations
import os
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional, List

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from sqlalchemy import create_engine, Column, Integer, String, Date, ForeignKey, UniqueConstraint, and_, or_
from sqlalchemy.orm import relationship, sessionmaker, declarative_base, scoped_session

# ---------------------------
# DB Setup
# ---------------------------
DB_PATH = "sqlite:///pre_enroll_gui.db"
engine = create_engine(DB_PATH, echo=False, future=True)
SessionLocal = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False))
Base = declarative_base()

# ---------------------------
# Models
# ---------------------------
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)
    role = Column(String, nullable=False)  # 'admin' or 'student'
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True)
    student = relationship("Student", back_populates="user", uselist=False)

class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True)
    student_code = Column(String(8), unique=True, nullable=False)  # starts with '69'
    title = Column(String, nullable=False)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    birth_date = Column(Date, nullable=False)
    current_school = Column(String, nullable=False)
    email = Column(String, nullable=False)
    curriculum_code = Column(String(8), nullable=False)

    user = relationship("User", back_populates="student", uselist=False)
    registrations = relationship("RegisteredSubject", back_populates="student", cascade="all, delete-orphan")

    @property
    def age(self) -> int:
        today = date.today()
        return today.year - self.birth_date.year - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))

class Subject(Base):
    __tablename__ = "subjects"
    id = Column(Integer, primary_key=True)
    subject_code = Column(String(8), unique=True, nullable=False)
    name = Column(String, nullable=False)
    credits = Column(Integer, nullable=False)
    instructor = Column(String, nullable=False)
    prereq_code = Column(String(8), nullable=True)

    registrations = relationship("RegisteredSubject", back_populates="subject", cascade="all, delete-orphan")

class SubjectStructure(Base):
    __tablename__ = "subject_structure"
    id = Column(Integer, primary_key=True)
    curriculum_code = Column(String(8), nullable=False)
    curriculum_name = Column(String, nullable=False)
    department_name = Column(String, nullable=False)
    subject_code = Column(String(8), ForeignKey("subjects.subject_code"), nullable=False)
    term = Column(Integer, nullable=False)

    subject = relationship("Subject")
    __table_args__ = (UniqueConstraint('curriculum_code', 'subject_code', name='uix_curriculum_subject'),)

class RegisteredSubject(Base):
    __tablename__ = "registered_subjects"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    grade = Column(String, nullable=True)  # A, B+, B, C+, C, D+, D, F or None

    student = relationship("Student", back_populates="registrations")
    subject = relationship("Subject", back_populates="registrations")

    __table_args__ = (UniqueConstraint('student_id', 'subject_id', name='uix_student_subject_once'),)

# ---------------------------
# Helpers / Business logic
# ---------------------------
VALID_GRADES = {"A","B+","B","C+","C","D+","D","F"}

def student_has_grade_for_subject(db, student: Student, subject_code: str) -> bool:
    if not subject_code:
        return True
    subj = db.query(Subject).filter_by(subject_code=subject_code).first()
    if not subj:
        return False
    rs = db.query(RegisteredSubject).filter_by(student_id=student.id, subject_id=subj.id).first()
    return bool(rs and rs.grade is not None)

def available_subjects_for_student(db, student: Student) -> List[Subject]:
    if student.age < 15:
        return []
    ss = db.query(SubjectStructure).filter_by(curriculum_code=student.curriculum_code).all()
    codes = {x.subject_code for x in ss}
    registered_ids = {r.subject_id for r in student.registrations}
    out = []
    for subj in db.query(Subject).filter(Subject.subject_code.in_(codes)).all():
        if subj.id in registered_ids:
            continue
        if subj.prereq_code and not student_has_grade_for_subject(db, student, subj.prereq_code):
            continue
        out.append(subj)
    out.sort(key=lambda s: s.subject_code)
    return out

# ---------------------------
# Seed data
# ---------------------------

def seed_data():
    db = SessionLocal()
    try:
        if db.query(User).first():
            return
        # Subjects
        subjects = [
            Subject(subject_code="05501001", name="Intro to Programming", credits=3, instructor="Dr. Ada", prereq_code=None),
            Subject(subject_code="05501002", name="Discrete Mathematics", credits=3, instructor="Dr. Boole", prereq_code=None),
            Subject(subject_code="05501003", name="Calculus I", credits=3, instructor="Dr. Newton", prereq_code=None),
            Subject(subject_code="05501004", name="Data Structures", credits=3, instructor="Dr. Knuth", prereq_code="05501001"),
            Subject(subject_code="05501005", name="Computer Systems", credits=3, instructor="Dr. Turing", prereq_code="05501001"),
            Subject(subject_code="05501006", name="Linear Algebra", credits=3, instructor="Dr. Gauss", prereq_code=None),
            Subject(subject_code="90690001", name="Academic English I", credits=3, instructor="Ms. Collins", prereq_code=None),
            Subject(subject_code="90690002", name="Thai Civilization", credits=2, instructor="Aj. Suda", prereq_code="05501001"),
            Subject(subject_code="90690003", name="Ethics and Life", credits=2, instructor="Aj. Somchai", prereq_code="05501001"),
            Subject(subject_code="90690004", name="Basic Statistics", credits=3, instructor="Dr. Pearson", prereq_code="05501001"),
            Subject(subject_code="05501007", name="Programming Lab", credits=1, instructor="TA Group", prereq_code="05501001"),
        ]
        for s in subjects:
            assert len(s.subject_code) == 8
            assert s.credits > 0
            if not (s.subject_code.startswith("05501") or s.subject_code.startswith("9069")):
                raise ValueError("Invalid subject code prefix: " + s.subject_code)
        db.add_all(subjects)
        db.flush()

        # Curricula
        structs = [
            SubjectStructure(curriculum_code="10000001", curriculum_name="BSc Computer Science", department_name="Computer Science", subject_code="05501001", term=1),
            SubjectStructure(curriculum_code="10000001", curriculum_name="BSc Computer Science", department_name="Computer Science", subject_code="05501002", term=1),
            SubjectStructure(curriculum_code="10000001", curriculum_name="BSc Computer Science", department_name="Computer Science", subject_code="05501003", term=1),
            SubjectStructure(curriculum_code="10000001", curriculum_name="BSc Computer Science", department_name="Computer Science", subject_code="05501004", term=2),
            SubjectStructure(curriculum_code="10000001", curriculum_name="BSc Computer Science", department_name="Computer Science", subject_code="05501005", term=2),
            SubjectStructure(curriculum_code="10000001", curriculum_name="BSc Computer Science", department_name="Computer Science", subject_code="05501007", term=2),
            SubjectStructure(curriculum_code="10000002", curriculum_name="BEng Software Engineering", department_name="Engineering", subject_code="05501001", term=1),
            SubjectStructure(curriculum_code="10000002", curriculum_name="BEng Software Engineering", department_name="Engineering", subject_code="05501006", term=1),
            SubjectStructure(curriculum_code="10000002", curriculum_name="BEng Software Engineering", department_name="Engineering", subject_code="90690001", term=1),
            SubjectStructure(curriculum_code="10000002", curriculum_name="BEng Software Engineering", department_name="Engineering", subject_code="90690002", term=2),
            SubjectStructure(curriculum_code="10000002", curriculum_name="BEng Software Engineering", department_name="Engineering", subject_code="90690003", term=2),
            SubjectStructure(curriculum_code="10000002", curriculum_name="BEng Software Engineering", department_name="Engineering", subject_code="90690004", term=2),
        ]
        for st in structs:
            assert len(st.curriculum_code) == 8 and not st.curriculum_code.startswith("0")
            assert st.term in (1,2)
        db.add_all(structs)
        db.flush()

        # Students
        def make_student(i, school, cur_code):
            code = f"69{i:06d}"
            born = date(date.today().year - 16, (i % 12) + 1, min(28, (i % 27) + 1))
            return Student(
                student_code=code,
                title="Mr." if i % 2 else "Ms.",
                first_name=f"Student{i:02d}",
                last_name="Test",
                birth_date=born,
                current_school=school,
                email=f"student{i:02d}@example.com",
                curriculum_code=cur_code,
            )
        schools = ["Triam Udom", "Bodindecha", "Suankularb", "Satit Chula", "Assumption"]
        students = [make_student(i+1, schools[i % len(schools)], "10000001" if i < 5 else "10000002") for i in range(10)]
        db.add_all(students)
        db.flush()

        admin = User(username="admin", password="admin123", role="admin", student_id=None)
        stuuser = User(username="student01", password="pass123", role="student", student_id=students[0].id)
        stuuser2 = User(username="student02", password="pass123", role="student", student_id=students[1].id)
        stuuser6 = User(username="student06", password="pass123", role="student", student_id=students[5].id)
        db.add_all([admin, stuuser, stuuser2, stuuser6])
        db.flush()

        # Pre-registrations for first student
        s0 = students[0]
        def reg(student, code, grade: Optional[str]):
            subj = db.query(Subject).filter_by(subject_code=code).first()
            db.add(RegisteredSubject(student_id=student.id, subject_id=subj.id, grade=grade))
        reg(s0, "05501001", "B")
        reg(s0, "05501002", "B+")
        reg(s0, "05501003", None)

        db.commit()
        print("Seed data inserted (GUI).")
    finally:
        db.close()

# ---------------------------
# Controllers / GUI
# ---------------------------
class AppState:
    def __init__(self):
        self.user: Optional[User] = None

class LoginWindow(tk.Tk):
    def __init__(self, state: AppState):
        super().__init__()
        self.title("Pre-Enrollment • Login")
        self.state = state
        self.geometry("420x220")
        container = ttk.Frame(self, padding=16)
        container.pack(fill=tk.BOTH, expand=True)
        ttk.Label(container, text="Login", font=("Segoe UI", 16, "bold")).pack(pady=(0,12))
        frm = ttk.Frame(container)
        frm.pack(fill=tk.X, pady=4)
        ttk.Label(frm, text="Username").grid(row=0, column=0, sticky=tk.W, padx=4, pady=4)
        self.entry_user = ttk.Entry(frm)
        self.entry_user.grid(row=0, column=1, sticky=tk.EW, padx=4, pady=4)
        ttk.Label(frm, text="Password").grid(row=1, column=0, sticky=tk.W, padx=4, pady=4)
        self.entry_pass = ttk.Entry(frm, show="*")
        self.entry_pass.grid(row=1, column=1, sticky=tk.EW, padx=4, pady=4)
        frm.columnconfigure(1, weight=1)
        ttk.Button(container, text="Login", command=self.do_login).pack(pady=8)
        ttk.Label(container, text="Admin: admin/admin123  •  Student: student01/pass123", foreground="#555").pack()

    def do_login(self):
        username = self.entry_user.get().strip()
        password = self.entry_pass.get().strip()
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(username=username, password=password).first()
            if not user:
                messagebox.showerror("Login failed", "Invalid credentials")
                return
            self.state.user = user
        finally:
            db.close()
        self.destroy()
        if self.state.user.role == 'admin':
            AdminStudentsWindow(self.state).mainloop()
        else:
            StudentProfileWindow(self.state).mainloop()

class AdminStudentsWindow(tk.Tk):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.title("Admin • Students")
        self.geometry("900x540")

        top = ttk.Frame(self, padding=10)
        top.pack(fill=tk.X)
        ttk.Label(top, text=f"Logged in as: admin", foreground="#555").pack(side=tk.LEFT)
        ttk.Button(top, text="Logout", command=self.logout).pack(side=tk.RIGHT)

        controls = ttk.Frame(self, padding=10)
        controls.pack(fill=tk.X)
        ttk.Label(controls, text="Search").grid(row=0, column=0, sticky=tk.W)
        self.q = ttk.Entry(controls, width=24)
        self.q.grid(row=0, column=1, padx=6)
        ttk.Label(controls, text="School").grid(row=0, column=2, sticky=tk.W)
        self.school = ttk.Combobox(controls, values=self.get_schools(), state="readonly")
        self.school.grid(row=0, column=3, padx=6)
        self.school.set("")
        ttk.Label(controls, text="Sort").grid(row=0, column=4, sticky=tk.W)
        self.sort = ttk.Combobox(controls, values=["name","age"], state="readonly")
        self.sort.set("name")
        self.sort.grid(row=0, column=5, padx=6)
        ttk.Button(controls, text="Apply", command=self.refresh).grid(row=0, column=6, padx=6)
        ttk.Button(controls, text="Grade Entry (by Subject)", command=self.open_grade_subject_prompt).grid(row=0, column=7, padx=6)

        self.tree = ttk.Treeview(self, columns=("code","name","school","age","curriculum"), show="headings")
        for col, w in ("code",120), ("name",220), ("school",160), ("age",60), ("curriculum",120):
            self.tree.heading(col, text=col.capitalize())
            self.tree.column(col, width=w, stretch=True)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.tree.bind("<Double-1>", self.open_student_detail)

        self.refresh()

    def get_schools(self) -> List[str]:
        db = SessionLocal()
        try:
            schools = sorted({s.current_school for s in db.query(Student).all()})
            return [""] + schools
        finally:
            db.close()

    def refresh(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        q = self.q.get().strip().lower()
        school = self.school.get().strip()
        sort = self.sort.get()
        db = SessionLocal()
        try:
            students = db.query(Student).all()
            # filter
            if q:
                students = [s for s in students if q in s.first_name.lower() or q in s.last_name.lower() or q in s.student_code]
            if school:
                students = [s for s in students if s.current_school == school]
            # sort
            if sort == 'age':
                students.sort(key=lambda s: s.age)
            else:
                students.sort(key=lambda s: (s.first_name.lower(), s.last_name.lower()))
            for s in students:
                name = f"{s.title} {s.first_name} {s.last_name}"
                self.tree.insert('', 'end', iid=str(s.id), values=(s.student_code, name, s.current_school, s.age, s.curriculum_code))
        finally:
            db.close()

    def logout(self):
        self.destroy()
        # back to login
        LoginWindow(AppState()).mainloop()

    def open_student_detail(self, event=None):
        sel = self.tree.focus()
        if not sel:
            return
        sid = int(sel)
        StudentDetailWindow(self.state, sid)

    def open_grade_subject_prompt(self):
        code = simpledialog.askstring("Grade Entry", "Enter subject code (e.g., 05501001):", parent=self)
        if not code:
            return
        GradeEntryWindow(self.state, code)

class StudentDetailWindow(tk.Toplevel):
    def __init__(self, state: AppState, student_id: int):
        super().__init__()
        self.state = state
        self.title("Student Detail")
        self.geometry("700x480")
        db = SessionLocal()
        try:
            s = db.get(Student, student_id)
            if not s:
                messagebox.showerror("Error", "Student not found")
                self.destroy()
                return
            ttk.Label(self, text=f"{s.title} {s.first_name} {s.last_name}", font=("Segoe UI", 14, "bold")).pack(pady=8)
            ttk.Label(self, text=f"Code: {s.student_code} • Age: {s.age} • School: {s.current_school}").pack()
            ttk.Label(self, text=f"Email: {s.email} • Curriculum: {s.curriculum_code}").pack()
            ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=8)

            columns = ("code","name","credits","grade")
            tree = ttk.Treeview(self, columns=columns, show="headings")
            for col, w in ("code",120),("name",260),("credits",80),("grade",80):
                tree.heading(col, text=col.capitalize()); tree.column(col, width=w, stretch=True)
            regs = (
                db.query(RegisteredSubject)
                .filter_by(student_id=s.id)
                .join(Subject, RegisteredSubject.subject_id==Subject.id)
                .all()
            )
            for r in regs:
                tree.insert('', 'end', values=(r.subject.subject_code, r.subject.name, r.subject.credits, r.grade or '—'))
            tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        finally:
            db.close()

class StudentProfileWindow(tk.Tk):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.title("Student • Profile")
        self.geometry("820x560")
        top = ttk.Frame(self, padding=10)
        top.pack(fill=tk.X)
        ttk.Label(top, text=f"Logged in as: {self.state.user.username}").pack(side=tk.LEFT)
        ttk.Button(top, text="Logout", command=self.logout).pack(side=tk.RIGHT)
        ttk.Button(top, text="Register Subjects", command=self.open_register).pack(side=tk.RIGHT, padx=6)

        info = ttk.Frame(self, padding=10)
        info.pack(fill=tk.X)
        db = SessionLocal()
        try:
            s = db.get(Student, self.state.user.student_id)
            if not s:
                messagebox.showerror("Error", "Student not found"); self.destroy(); return
            self.student = s
            ttk.Label(info, text=f"{s.title} {s.first_name} {s.last_name}", font=("Segoe UI", 14, "bold")).grid(row=0, column=0, sticky=tk.W)
            ttk.Label(info, text=f"Code: {s.student_code} • Age: {s.age} • School: {s.current_school}").grid(row=1, column=0, sticky=tk.W)
            ttk.Label(info, text=f"Email: {s.email} • Curriculum: {s.curriculum_code}").grid(row=2, column=0, sticky=tk.W)
        finally:
            db.close()

        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=8)
        ttk.Label(self, text="Registered Subjects & Grades", font=("Segoe UI", 12, "bold")).pack(anchor=tk.W, padx=10)
        self.tree = ttk.Treeview(self, columns=("code","name","credits","grade"), show="headings")
        for col, w in ("code",120),("name",320),("credits",80),("grade",80):
            self.tree.heading(col, text=col.capitalize()); self.tree.column(col, width=w, stretch=True)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.refresh_regs()

    def refresh_regs(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        db = SessionLocal()
        try:
            regs = (
                db.query(RegisteredSubject)
                .filter_by(student_id=self.student.id)
                .join(Subject, RegisteredSubject.subject_id==Subject.id)
                .all()
            )
            for r in regs:
                self.tree.insert('', 'end', values=(r.subject.subject_code, r.subject.name, r.subject.credits, r.grade or '—'))
        finally:
            db.close()

    def logout(self):
        self.destroy()
        LoginWindow(AppState()).mainloop()

    def open_register(self):
        RegistrationWindow(self.state, on_registered=self.refresh_regs)

class RegistrationWindow(tk.Toplevel):
    def __init__(self, state: AppState, on_registered=None):
        super().__init__()
        self.state = state
        self.on_registered = on_registered
        self.title("Subject Registration")
        self.geometry("820x500")
        db = SessionLocal()
        try:
            student = db.get(Student, self.state.user.student_id)
            if not student:
                messagebox.showerror("Error", "Student not found"); self.destroy(); return
            self.student = student
            ttk.Label(self, text=f"Student: {student.first_name} {student.last_name}  •  Curriculum: {student.curriculum_code}", font=("Segoe UI", 12, "bold")).pack(anchor=tk.W, padx=10, pady=6)

            if student.age < 15:
                ttk.Label(self, text="Student must be at least 15 years old.", foreground="red").pack(padx=10, pady=6)
                return

            avail = available_subjects_for_student(db, student)

            self.tree = ttk.Treeview(self, columns=("code","name","credits","instructor","prereq","term"), show="headings")
            for col, w in ("code",120),("name",250),("credits",80),("instructor",140),("prereq",100),("term",60):
                self.tree.heading(col, text=col.capitalize()); self.tree.column(col, width=w, stretch=True)
            term_by_code = {}
            for s in avail:
                ss = db.query(SubjectStructure).filter_by(curriculum_code=student.curriculum_code, subject_code=s.subject_code).first()
                term = ss.term if ss else 1
                term_by_code[s.subject_code] = term
                self.tree.insert('', 'end', iid=s.subject_code, values=(s.subject_code, s.name, s.credits, s.instructor, s.prereq_code or '—', term))
            self.tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

            ttk.Button(self, text="Register Selected", command=self.register_selected).pack(pady=6)
        finally:
            db.close()

    def register_selected(self):
        sel = self.tree.focus()
        if not sel:
            messagebox.showinfo("Register", "Please select a subject")
            return
        code = sel
        db = SessionLocal()
        try:
            student = db.get(Student, self.student.id)
            subj = db.query(Subject).filter_by(subject_code=code).first()
            if not subj:
                messagebox.showerror("Error", "Subject not found"); return
            # already registered?
            existing = db.query(RegisteredSubject).filter_by(student_id=student.id, subject_id=subj.id).first()
            if existing:
                messagebox.showwarning("Register", "Already registered this subject"); return
            # prereq check
            if subj.prereq_code and not student_has_grade_for_subject(db, student, subj.prereq_code):
                messagebox.showerror("Register", "Prerequisite not satisfied (grade required)")
                return
            db.add(RegisteredSubject(student_id=student.id, subject_id=subj.id, grade=None))
            db.commit()
        finally:
            db.close()
        messagebox.showinfo("Register", "Registration successful. Returning to profile.")
        self.destroy()
        # back to profile refresh
        if self.on_registered:
            self.on_registered()

class GradeEntryWindow(tk.Toplevel):
    def __init__(self, state: AppState, subject_code: str):
        super().__init__()
        self.state = state
        self.title(f"Grade Entry • {subject_code}")
        self.geometry("880x520")
        db = SessionLocal()
        try:
            subj = db.query(Subject).filter_by(subject_code=subject_code).first()
            if not subj:
                messagebox.showerror("Error", "Subject not found"); self.destroy(); return
            self.subj = subj
            ttk.Label(self, text=f"{subj.subject_code} — {subj.name}", font=("Segoe UI", 14, "bold")).pack(pady=8)
            regs = db.query(RegisteredSubject).filter_by(subject_id=subj.id).join(Student, RegisteredSubject.student_id==Student.id).all()
            ttk.Label(self, text=f"Registered students: {len(regs)}").pack()

            frame = ttk.Frame(self); frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
            columns = ("student","school","current","new")
            self.tree = ttk.Treeview(frame, columns=columns, show="headings", height=16)
            for col, w in ("student",320),("school",160),("current",100),("new",120):
                self.tree.heading(col, text=col.capitalize()); self.tree.column(col, width=w, stretch=True)
            self.tree.grid(row=0, column=0, sticky="nsew")
            frame.grid_rowconfigure(0, weight=1); frame.grid_columnconfigure(0, weight=1)

            # editor frame on the right
            editor = ttk.Frame(frame)
            editor.grid(row=0, column=1, sticky="ns", padx=(10,0))
            ttk.Label(editor, text="Select a row, choose grade, then Save").pack(pady=(0,6))
            self.combo = ttk.Combobox(editor, values=sorted(VALID_GRADES), state="readonly")
            self.combo.pack(pady=4)
            ttk.Button(editor, text="Save grade to selected", command=self.save_selected).pack(pady=6)

            self.reg_map = {}
            for r in regs:
                sid = str(r.id)
                self.reg_map[sid] = r.id
                student_name = f"{r.student.first_name} {r.student.last_name} ({r.student.student_code})"
                self.tree.insert('', 'end', iid=sid, values=(student_name, r.student.current_school, r.grade or '—', ''))
        finally:
            db.close()

    def save_selected(self):
        sel = self.tree.focus()
        if not sel:
            messagebox.showinfo("Save", "Please select a student row"); return
        grade = self.combo.get().strip()
        if grade not in VALID_GRADES:
            messagebox.showerror("Save", "Please choose a valid grade"); return
        reg_id = self.reg_map.get(sel)
        db = SessionLocal()
        try:
            reg = db.get(RegisteredSubject, reg_id)
            if not reg:
                messagebox.showerror("Save", "Registration not found"); return
            reg.grade = grade
            db.commit()
        finally:
            db.close()
        messagebox.showinfo("Save", "Grade updated")
        # update tree display
        vals = list(self.tree.item(sel, 'values'))
        vals[2] = grade
        vals[3] = ''
        self.tree.item(sel, values=vals)

# ---------------------------
# Main
# ---------------------------
if __name__ == "__main__":
    Base.metadata.create_all(engine)
    seed_data()
    state = AppState()
    LoginWindow(state).mainloop()
