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

def test_razorpay_actual_received_amount(client):
    # Register student
    student = User.create_user("stud_rzp", "rzp@tutor.com", "pass123", "student", "Rzp Stud", "123")

    # Login student
    client.post("/auth/login", data={
        "email": "rzp@tutor.com",
        "password": "pass123"
    })

    # Post to payment-callback simulating a standard points purchase
    # Under test mode, fetch_payment_details will return standard 2.36% fees
    # Amount = 1000, points = 100
    # Expected fee_paise = 1000 * 100 * 0.0236 = 2360 paise = 23.60 Rs
    # Expected received = 1000 - 23.60 = 976.40
    resp = client.post("/payment/payment-callback", data={
        "razorpay_payment_id": "pay_mock_9999",
        "razorpay_order_id": "order_mock_9999",
        "razorpay_signature": "mock_sig_12345",
        "amount": "1000",
        "points": "100"
    }, follow_redirects=True)

    assert resp.status_code == 200

    # Verify that the student's wallet got updated
    db = get_db()
    usr = db.users.find_one({"_id": ObjectId(student.id)})
    assert usr["wallet"]["points"] == 100

    # Verify the transaction record
    tx = db.transactions.find_one({"razorpay_order_id": "order_mock_9999"})
    assert tx is not None
    assert tx["amount"] == 1000
    # Expected rzp received: 1000 - 2.36% = 976.4
    assert tx["razorpay_received"] == 976.4

def test_admin_full_refund_without_bonus(client):
    # Create student, teacher and booking
    student = User.create_user("stud_ref", "ref@tutor.com", "pass123", "student", "Ref Stud", "123")
    student.update_wallet(100)

    teacher = User.create_user("teach_ref", "teach_ref@tutor.com", "pass123", "teacher", "Teach Ref", "123")
    teacher_model = Teacher.get_by_user_id(teacher.id)

    cls = ClassModel.create_class(
        teacher_id=teacher_model.id,
        date="2026-09-10",
        time="10:00",
        class_type="1-on-1",
        board="CBSE"
    )

    booking = Booking.create_booking(cls.id, student.id, teacher_model.id, 10)

    # Verify starting wallet
    assert student.wallet["points"] == 100
    student.update_wallet(-10) # deduct points for booking
    assert student.wallet["points"] == 90

    # Initialize / login admin
    client.post("/auth/login", data={
        "email": "admin@tutorhub.com",
        "password": "AdminPass123!"
    })

    # Perform admin refund post
    resp = client.post("/admin/refund", data={
        "booking_id": str(booking.id)
    }, follow_redirects=True)

    assert resp.status_code == 200
    assert b"Booking cancelled and points successfully refunded" in resp.data

    # Verify student wallet has exactly 100 points restored (full refund, no bonus)
    db = get_db()
    usr = db.users.find_one({"_id": ObjectId(student.id)})
    assert usr["wallet"]["points"] == 100
