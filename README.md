# TutorHub — Premium Teacher-Student Booking Platform

Welcome to **TutorHub**, an elegant, premium teacher-student booking platform designed with a unique, modern interpretation of Google's **Material Design 3 (MD3)** language.

---

## 🌟 Unique Design & Premium Features

- **Google MD3 Inspired Aesthetic**: Extremely clean, spacious typography (Inter/Google Sans), soft shadows, and subtle interactive elevations.
- **Mood-Based Greetings**: Greets students dynamically based on the current hour of the day (e.g. Morning ☀️, Afternoon 🌤️, Evening 🌙, Late night 🌟).
- **Gamified Level Progress**: Interactive level-up tracker showing remaining points until the next rank.
- **Class Recommendations**: Intelligent recommendation algorithm suggesting upcoming sessions based on past subject and teacher selections.
- **Micro-interactions**: Beautiful animated counters for metrics, click particles on buttons, and a stunning canvas-confetti burst upon successful booking.
- **NGO Partner Portal**: Standard registration for NGO Partners allows them to refer underrepresented students and track live conversion/enrollment rate metrics in real-time.
- **Double-Confirm Safety Guards**: Prevents accidental operations (e.g., refund actions and booking cancellations) with beautiful MD3 warning alerts.

---

## 💳 Razorpay Payment Integration

TutorHub features seamless Razorpay checkout support for points acquisition.

### How to Disable testing/mock mode:
By default, the platform runs in **Testing Mock Mode** so developers can easily run tests and test payment callback flows locally without entering bank credentials.

To disable **Testing Mode** and activate authentic Razorpay payments:
1. Log in to your [Razorpay Dashboard](https://dashboard.razorpay.com/) and copy your **Key ID** and **Key Secret**.
2. Open your local `.env` configuration file in the project root.
3. Replace the default mock values (`rzp_test_tutorhub` & `rzp_secret_tutorhub`) with your real credentials:
   ```env
   RAZORPAY_KEY_ID=rzp_live_your_actual_key_id
   RAZORPAY_KEY_SECRET=your_actual_key_secret
   ```
4. Save the `.env` file and restart your Flask server. The platform will automatically connect to Razorpay's authentic payment APIs and strictly enforce payment signature checks!

---

## 🚀 Getting Started

### 1. Installation
Install all required dependencies:
```bash
pip install -r requirements.txt
```

### 2. Run the Platform Locally
Launch the secure development server:
```bash
python app.py
```
Open [http://localhost:5000](http://localhost:5000) in your web browser to view the premium portal.

### 3. Run Automated Tests
Execute comprehensive test suites:
```bash
PYTHONPATH=. pytest
```
All unit and integration tests are strictly verified and pass cleanly.
