import pytest
import os
os.environ["USE_MONGOMOCK"] = "True"

from app import create_app
from models import get_db
from models.user import User
from models.teacher import Teacher
from models.class_model import ClassModel
from models.booking import Booking
from models.transaction import Transaction
from models.idempotency import Idempotency
from utils.validators import validate_class_timing
from bson import ObjectId

@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    with app.test_client() as client:
        yield client

@pytest.fixture(autouse=True)
def clean_db():
    # Fetch mongomock and drop collections before each test run
    db = get_db()
    db.users.drop()
    db.teachers.drop()
    db.classes.drop()
    db.bookings.drop()
    db.transactions.drop()
    db.idempotency.drop()
    db.referrals.drop()
    db.otps.drop()

def test_user_registration_and_login(client):
    # Register student
    resp = client.post("/auth/register", data={
        "username": "stud1",
        "email": "stud1@tutor.com",
        "password": "password123",
        "role": "student",
        "name": "Student One",
        "phone": "9876543210",
        "board": "CBSE"
    }, follow_redirects=True)
    assert b"Registration successful" in resp.data

    # Login student
    login_resp = client.post("/auth/login", data={
        "email": "stud1@tutor.com",
        "password": "password123"
    }, follow_redirects=True)
    assert b"student" in login_resp.data or b"Dashboard" in login_resp.data

def test_class_timing_validator():
    # Correct timing: Any valid time format is allowed
    assert validate_class_timing("05:00") is True
    assert validate_class_timing("09:30") is True
    assert validate_class_timing("12:00") is True
    assert validate_class_timing("04:59") is True
    assert validate_class_timing("12:01") is True
    assert validate_class_timing("13:00") is True
    assert validate_class_timing("invalid") is False

def test_wallet_and_booking_deductions_and_refunds():
    # Create student and teacher
    student = User.create_user("student_wallet", "sw@test.com", "pass123", "student", "SW Stud", "123", "CBSE")
    teacher = User.create_user("teacher_wallet", "tw@test.com", "pass123", "teacher", "TW Teach", "123")

    # Verify starting balances
    assert student.wallet["points"] == 0

    # Credit 100 points
    student.update_wallet(100)
    assert student.wallet["points"] == 100

    # Fetch registered teacher model
    teacher_model = Teacher.get_by_user_id(teacher.id)
    assert teacher_model is not None

    # Create math class (9:00 AM)
    cls = ClassModel.create_class(
        teacher_id=teacher_model.id,
        date="2026-08-10",
        time="09:00",
        class_type="1-on-1",
        board="CBSE"
    )
    assert cls.points_required == 10

    # Re-evaluate student's wallet balance logic
    student.update_wallet(-cls.points_required)
    assert student.wallet["points"] == 90

    # Log Booking points deduction
    Transaction.create_transaction(
        user_id=student.id,
        type_str="class_booking",
        points=-cls.points_required
    )

    # Increment student count
    cls.increment_student_count("Ref query", "Ref photo url")
    assert cls.current_students == 1

    # Create booking record
    booking = Booking.create_booking(cls.id, student.id, teacher_model.id, cls.points_required)
    assert booking.status == "confirmed"

    # Cancel & refund booking logic simulation (Admin actions)
    # Return 10 points to student wallet
    student.update_wallet(booking.points_used)
    assert student.wallet["points"] == 100

    # Mark booking as cancelled
    booking.cancel_booking()
    assert booking.status == "cancelled"

    # Log transaction record
    Transaction.create_transaction(
        user_id=student.id,
        type_str="refund",
        points=booking.points_used
    )

    # Assert correct wallet restoration
    assert student.wallet["points"] == 100

def test_admin_registration_restriction_and_auto_generation(client):
    # 1. Direct registration as admin is prohibited
    admin_resp = client.post("/auth/register", data={
        "username": "unauthorizedadmin",
        "email": "unauth@tutor.com",
        "password": "passwordadmin",
        "role": "admin",
        "name": "Hacker Admin",
        "phone": "9998887776"
    }, follow_redirects=True)
    assert b"Direct administrator registration is prohibited." in admin_resp.data

    # 2. Hardcoded admin is auto-initialized on login/register view visit
    client.get("/auth/login")
    db = get_db()
    admin_in_db = db.users.find_one({"role": "admin"})
    assert admin_in_db is not None
    assert admin_in_db["email"] == "admin@tutorhub.com"
    assert admin_in_db["username"] == "admin"

    # Verify admin is also registered as a teacher
    admin_teacher = db.teachers.find_one({"user_id": admin_in_db["_id"]})
    assert admin_teacher is not None
    assert admin_teacher["qualification"] == "Master Administrator & Scholar"

    # 3. Can successfully log in as hardcoded admin
    login_resp = client.post("/auth/login", data={
        "email": "admin@tutorhub.com",
        "password": "AdminPass123!"
    }, follow_redirects=True)
    assert b"Admin Panel" in login_resp.data

def test_referral_live_sync_and_dashboard(client):
    # Register NGO
    ngo_user = User.create_user("ngo2", "ngo2@test.com", "pass123", "ngo_partner", "NGO Two", "222")

    # Submit a student referral via DB
    db = get_db()
    db.referrals.insert_one({
        "ngo_id": ObjectId(ngo_user.id),
        "name": "Referred Stud",
        "email": "referred@stud.com",
        "phone": "1234567890",
        "status": "pending"
    })

    # Login as NGO and access Dashboard to verify status is pending
    client.post("/auth/login", data={
        "email": "ngo2@test.com",
        "password": "pass123"
    })
    dash_resp = client.get("/ngo/dashboard")
    assert b"Referred Stud" in dash_resp.data
    assert b"Invitation Pending" in dash_resp.data or b"pending" in dash_resp.data

    # Register the student on TutorHub
    client.get("/auth/logout") # Log out NGO
    student_reg = client.post("/auth/register", data={
        "username": "refstud",
        "email": "referred@stud.com",
        "password": "passwordstudent",
        "role": "student",
        "name": "Referred Stud",
        "phone": "1234567890",
        "board": "ICSE"
    }, follow_redirects=True)
    assert b"Registration successful" in student_reg.data

    # Login as NGO again and check Conversion Sync
    client.post("/auth/login", data={
        "email": "ngo2@test.com",
        "password": "pass123"
    })
    dash_resp_after = client.get("/ngo/dashboard")
    assert b"Registered Student" in dash_resp_after.data or b"enrolled" in dash_resp_after.data

def test_idempotency_safeguard_state():
    user_id = ObjectId()
    # First invocation should save state and return processed: False
    state1 = Idempotency.check_and_set("req_123", user_id, "book_class")
    assert state1 is not None
    assert state1.get("processed") is False

    # Second invocation should return processed: True to protect against duplicate submits
    state2 = Idempotency.check_and_set("req_123", user_id, "book_class")
    assert state2 is not None
    assert state2.get("processed") is True

def test_forgot_and_reset_password_flow(client):
    # 1. Create a user
    User.create_user("student_reset", "reset@test.com", "originalpass", "student", "Reset Student", "123")

    # 2. Forgot password request
    forgot_resp = client.post("/auth/forgot-password", data={
        "email": "reset@test.com"
    }, follow_redirects=True)
    assert b"A secure 6-digit One-Time Password (OTP)" in forgot_resp.data

    # Fetch OTP from db
    db = get_db()
    otp_record = db.otps.find_one({"email": "reset@test.com"})
    assert otp_record is not None
    otp_code = otp_record["otp"]

    # 3. Reset password using valid OTP
    reset_resp = client.post("/auth/reset-password", data={
        "email": "reset@test.com",
        "otp": otp_code,
        "password": "newpassword123",
        "confirm_password": "newpassword123"
    }, follow_redirects=True)
    assert b"Your password has been successfully reset." in reset_resp.data

    # 4. Confirm we can login with the new password
    login_resp = client.post("/auth/login", data={
        "email": "reset@test.com",
        "password": "newpassword123"
    }, follow_redirects=True)
    assert b"student" in login_resp.data or b"Dashboard" in login_resp.data

def test_change_password_on_profile_page(client):
    # Create user
    User.create_user("student_change", "change@test.com", "currentpass", "student", "Change Student", "123")

    # Log in
    client.post("/auth/login", data={
        "email": "change@test.com",
        "password": "currentpass"
    })

    # Submit change password POST
    change_resp = client.post("/auth/change-password", data={
        "old_password": "currentpass",
        "new_password": "newsecurepass",
        "confirm_password": "newsecurepass"
    }, follow_redirects=True)
    assert b"Your password has been successfully updated." in change_resp.data

    # Log out
    client.get("/auth/logout")

    # Attempt to login with old password (should fail)
    failed_login = client.post("/auth/login", data={
        "email": "change@test.com",
        "password": "currentpass"
    }, follow_redirects=True)
    assert b"Invalid email/username or password." in failed_login.data

    # Login with new password (should succeed)
    success_login = client.post("/auth/login", data={
        "email": "change@test.com",
        "password": "newsecurepass"
    }, follow_redirects=True)
    assert b"student" in success_login.data

def test_teacher_qualification_and_is_test(client):
    # Register teacher with qualification
    resp = client.post("/auth/register", data={
        "username": "teacher_qual",
        "email": "tq@test.com",
        "password": "password123",
        "role": "teacher",
        "name": "Qualified Teacher",
        "phone": "9998887776",
        "qualification": "B.Ed Mathematics"
    }, follow_redirects=True)
    assert b"Registration successful" in resp.data

    # Log in as student and verify test bookings are seeded
    client.post("/auth/register", data={
        "username": "stud_test",
        "email": "st@test.com",
        "password": "password123",
        "role": "student",
        "name": "Student Test",
        "phone": "123"
    })
    client.post("/auth/login", data={
        "email": "st@test.com",
        "password": "password123"
    })

    dash_resp = client.get("/student/dashboard")
    assert b"Master Administrator & Scholar" in dash_resp.data or b"Tutor" in dash_resp.data

def test_user_disabling_and_restricted_landing_page(client):
    # Register a student
    User.create_user("disabled_user", "disabled@test.com", "password123", "student", "Disabled Stud", "123")

    # Login as student
    client.post("/auth/login", data={
        "email": "disabled@test.com",
        "password": "password123"
    })

    # Active user can view dashboard
    dash_resp = client.get("/student/dashboard")
    assert dash_resp.status_code == 200
    assert b"Access Restricted" not in dash_resp.data

    # Log out
    client.get("/auth/logout")

    # Manually disable user in DB
    db = get_db()
    db.users.update_one({"email": "disabled@test.com"}, {"$set": {"is_disabled": True}})

    # Login successfully
    login_resp = client.post("/auth/login", data={
        "email": "disabled@test.com",
        "password": "password123"
    }, follow_redirects=True)

    # Successfully logged in, but automatically blocked and redirected to Restricted screen!
    assert login_resp.status_code == 403
    assert b"Access Restricted" in login_resp.data
    assert b"contact admin" in login_resp.data or b"+91-9842" in login_resp.data

def test_new_admin_features(client):
    # Log in as hardcoded admin
    client.post("/auth/login", data={
        "email": "admin@tutorhub.com",
        "password": "AdminPass123!"
    })

    db = get_db()

    # Create a test teacher and student
    teacher_user = User.create_user("teacher_test_feat", "teacher_test_feat@test.com", "pass123", "teacher", "Feat Teacher", "123")
    student_user = User.create_user("student_test_feat", "student_test_feat@test.com", "pass123", "student", "Feat Student", "123")
    student_user.update_wallet(100)

    # 1. Test FULL TEACHER MANAGEMENT
    # List teachers
    t_list_resp = client.get("/admin/teachers")
    assert t_list_resp.status_code == 200
    assert b"Feat Teacher" in t_list_resp.data

    # Edit teacher
    teacher_model = Teacher.get_by_user_id(teacher_user.id)
    assert teacher_model is not None
    edit_resp = client.post(f"/admin/teachers/{teacher_model.id}/edit", data={
        "qualification": "Master of feats",
        "bio": "Feat-oriented bio description",
        "hourly_rate": "25"
    }, follow_redirects=True)
    assert edit_resp.status_code == 200
    assert b"Teacher details updated successfully" in edit_resp.data

    # View teacher profile
    t_profile_resp = client.get(f"/admin/teachers/{teacher_model.id}")
    assert t_profile_resp.status_code == 200
    assert b"Master of feats" in t_profile_resp.data

    # Toggle teacher user account is_disabled status
    toggle_resp = client.post(f"/admin/teachers/{teacher_model.id}/toggle", follow_redirects=True)
    assert toggle_resp.status_code == 200
    updated_teacher_user = User.get_by_id(teacher_user.id)
    assert updated_teacher_user.is_disabled is True

    # Restore teacher
    client.post(f"/admin/teachers/{teacher_model.id}/toggle")

    # 2. Test CLASS MANAGEMENT
    # Create class
    cls = ClassModel.create_class(
        teacher_id=teacher_model.id,
        date="2026-09-20",
        time="10:00",
        class_type="1-on-1",
        board="CBSE",
        points_required=20
    )

    # List classes with filters
    classes_resp = client.get("/admin/classes?status=available")
    assert classes_resp.status_code == 200
    assert b"2026-09-20" in classes_resp.data

    # View class details
    cls_detail_resp = client.get(f"/admin/classes/{cls.id}")
    assert cls_detail_resp.status_code == 200
    assert b"10:00" in cls_detail_resp.data

    # 3. Test REVENUE ANALYTICS
    analytics_resp = client.get("/admin/analytics")
    assert analytics_resp.status_code == 200
    assert b"Revenue Analytics" in analytics_resp.data

    # 4. Test ANNOUNCEMENTS
    # Send announcement
    ann_resp = client.post("/admin/announcements/send", data={
        "target_role": "all",
        "title": "Feat Title Announcement",
        "message": "Feat Message Description"
    }, follow_redirects=True)
    assert ann_resp.status_code == 200
    assert b"Feat Title Announcement" in ann_resp.data

    # View announcements
    view_ann_resp = client.get("/admin/announcements")
    assert view_ann_resp.status_code == 200
    assert b"Feat Title Announcement" in view_ann_resp.data

    # 5. Test SYSTEM SETTINGS
    # Update system settings
    settings_resp = client.post("/admin/settings", data={
        "site_name": "TutorFeatHub",
        "site_logo": "✨",
        "site_tagline": "Feature dynamic tagline!",
        "points_per_rupee": "1",
        "one_on_one_cost": "15",
        "group_cost": "8",
        "enable_test_bookings": "true",
        "enable_ngo_portal": "true",
        "enable_direct_razorpay": "false"
    }, follow_redirects=True)
    assert settings_resp.status_code == 200
    assert b"System settings updated successfully" in settings_resp.data

    # Check updated Config class values live
    from config import Config
    assert Config.SITE_NAME == "TutorFeatHub"
    assert Config.SITE_LOGO == "✨"
    assert Config.SITE_TAGLINE == "Feature dynamic tagline!"
    assert Config.ONE_ON_ONE_COST == 15
    assert Config.GROUP_COST == 8

def test_multi_currency_and_language_support(client):
    student = User.create_user("stud_reg", "stud_reg@tutor.com", "password123", "student", "Student Regional", "123", "CBSE")

    client.post("/auth/login", data={
        "email": "stud_reg@tutor.com",
        "password": "password123"
    })

    # 1. Access Regional Settings GET
    resp = client.get("/settings/regional")
    assert resp.status_code == 200

    # 2. Update preferences POST
    pref_resp = client.post("/settings/regional", data={
        "country": "United States",
        "currency": "USD",
        "language": "es"
    }, follow_redirects=True)
    assert pref_resp.status_code == 200
    # Since translation is active, the message may be translated to Spanish (e.g. "Configuración regional...")
    assert b"Regional settings" in pref_resp.data or b"Configuraci" in pref_resp.data or b"exito" in pref_resp.data or b"success" in pref_resp.data

    # Check user document updated
    db = get_db()
    user_doc = db.users.find_one({"_id": ObjectId(student.id)})
    assert user_doc["country"] == "United States"
    assert user_doc["currency"] == "USD"
    assert user_doc["language"] == "es"

def test_translation_disabled():
    from config import Config
    from services.language import translate_text

    # Temporarily set to False
    original_val = Config.ENABLE_TRANSLATION
    Config.ENABLE_TRANSLATION = False
    try:
        assert translate_text("Hello", "es") == "Hello"
    finally:
        Config.ENABLE_TRANSLATION = original_val

def test_group_classes_creation_joining_and_booking():
    # 1. Create student and teacher profiles
    student_a = User.create_user("student_a", "student_a@test.com", "pass123", "student", "Student A", "111")
    student_b = User.create_user("student_b", "student_b@test.com", "pass123", "student", "Student B", "222")
    teacher_user = User.create_user("group_teacher", "group_teacher@test.com", "pass123", "teacher", "Group Teacher", "333")

    # Fetch teacher profile
    teacher = Teacher.get_by_user_id(teacher_user.id)
    assert teacher is not None

    # Load starting points
    student_a.update_wallet(50)
    student_b.update_wallet(50)

    # 2. Create Group Class
    from models.group import GroupModel
    from services.group import join_group_logic, schedule_group_logic, accept_group_logic, reject_group_logic

    from config import Config
    group = GroupModel.create_group(
        doubt="Help with quadratic integration",
        created_by=student_a.id,
        max_students=2,
        subject="Math",
        board="CBSE"
    )

    assert group.status == "open"
    assert group.price_per_student == round(Config.GROUP_COST / 2, 1)
    assert len(group.students) == 1
    assert group.students[0] == student_a.id

    # 3. Student B Joins Group
    success, msg = join_group_logic(group.id, student_b.id)
    assert success is True

    # Reload group
    group = GroupModel.get_by_id(group.id)
    assert group.status == "full"
    assert len(group.students) == 2

    # 4. Schedule the class
    success, msg = schedule_group_logic(
        group_id=group.id,
        creator_id=student_a.id,
        date="2026-11-20",
        time="10:00",
        teacher_id=teacher.id
    )
    assert success is True

    # Reload group
    group = GroupModel.get_by_id(group.id)
    assert group.status == "scheduled"
    assert group.scheduled_date == "2026-11-20"
    assert group.scheduled_time == "10:00"

    # 5. Teacher accepts the group request
    success, msg = accept_group_logic(group.id, teacher_user.id)
    assert success is True

    # Check updated wallet balances
    reloaded_a = User.get_by_id(student_a.id)
    reloaded_b = User.get_by_id(student_b.id)
    assert reloaded_a.wallet["points"] == 50 - group.price_per_student
    assert reloaded_b.wallet["points"] == 50 - group.price_per_student

    # Check group is marked completed
    group = GroupModel.get_by_id(group.id)
    assert group.status == "completed"
    assert group.teacher_confirmed is True
    assert group.booked_class_id is not None

    # Verify ClassModel exists and bookings are confirmed
    db = get_db()
    cls_doc = db.classes.find_one({"_id": ObjectId(group.booked_class_id)})
    assert cls_doc is not None
    assert cls_doc["status"] == "booked"
    assert cls_doc["current_students"] == 2

    # Verify student bookings are confirmed
    bookings = list(db.bookings.find({"class_id": ObjectId(group.booked_class_id)}))
    assert len(bookings) == 2
    assert any(str(b["student_id"]) == student_a.id for b in bookings)
    assert any(str(b["student_id"]) == student_b.id for b in bookings)
