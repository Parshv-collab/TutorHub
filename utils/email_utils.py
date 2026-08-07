import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def send_otp_email(recipient_email, otp_code):
    """
    Sends a secure 6-digit OTP code to the recipient's email address.
    If SMTP credentials are not present in .env, falls back to printing/logging the OTP.
    """
    subject = "TutorHub One-Time Password (OTP)"
    body = f"""
    Hello,

    You have requested to reset your password on TutorHub.
    Your 6-digit One-Time Password (OTP) is:

    ===>  {otp_code}  <===

    This OTP is highly secure and will expire in exactly 10 minutes (600 seconds).
    Please do not share this code with anyone.

    If you did not request this, you can safely ignore this email.

    Regards,
    TutorHub Security Team
    """

    smtp_server = os.environ.get("SMTP_SERVER")
    smtp_port = os.environ.get("SMTP_PORT")
    smtp_username = os.environ.get("SMTP_USERNAME")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    smtp_from = os.environ.get("SMTP_FROM", "noreply@tutorhub.com")

    # Check if SMTP is fully configured in .env
    if smtp_server and smtp_port and smtp_username and smtp_password:
        try:
            port = int(smtp_port)
            msg = MIMEMultipart()
            msg["From"] = smtp_from
            msg["To"] = recipient_email
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "plain"))

            # Use SSL/TLS depending on port
            if port == 465:
                server = smtplib.SMTP_SSL(smtp_server, port)
            else:
                server = smtplib.SMTP(smtp_server, port)
                server.starttls()

            server.login(smtp_username, smtp_password)
            server.sendmail(smtp_from, recipient_email, msg.as_string())
            server.quit()
            print(f"[SMTP] Successfully sent OTP to {recipient_email}")
            return True
        except Exception as e:
            print(f"[SMTP Error] Failed to send email via SMTP: {e}. Falling back to Logging Mode.")

    # Mock Log Fallback (Very convenient for development and local testing!)
    print(f"\n==================================================")
    print(f"💌 [MOCK EMAIL FALLBACK] Sent to: {recipient_email}")
    print(f"🔑 OTP Code: {otp_code}")
    print(f"📄 Message Body:\n{body}")
    print(f"==================================================\n")

    # Save to a local file so scripts or developers can read it instantly
    with open("sent_otps.log", "a") as f:
         f.write(f"Timestamp: {time_str()} | Recipient: {recipient_email} | OTP: {otp_code}\n")

    return True

def time_str():
    import datetime
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
