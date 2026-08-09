import os
import requests
import datetime
from models import get_db

COUNTRY_DATA = {
    "India": {"currency": "INR", "flag": "🇮🇳", "symbol": "₹"},
    "United States": {"currency": "USD", "flag": "🇺🇸", "symbol": "$"},
    "United Kingdom": {"currency": "GBP", "flag": "🇬🇧", "symbol": "£"},
    "Canada": {"currency": "CAD", "flag": "🇨🇦", "symbol": "CA$"},
    "Australia": {"currency": "AUD", "flag": "🇦🇺", "symbol": "A$"},
    "Japan": {"currency": "JPY", "flag": "🇯🇵", "symbol": "¥"},
    "Germany": {"currency": "EUR", "flag": "🇩🇪", "symbol": "€"},
    "France": {"currency": "EUR", "flag": "🇫🇷", "symbol": "€"},
    "Spain": {"currency": "EUR", "flag": "🇪🇸", "symbol": "€"},
    "Italy": {"currency": "EUR", "flag": "🇮🇹", "symbol": "€"},
    "China": {"currency": "CNY", "flag": "🇨🇳", "symbol": "¥"},
    "Brazil": {"currency": "BRL", "flag": "🇧🇷", "symbol": "R$"},
    "Mexico": {"currency": "MXN", "flag": "🇲🇽", "symbol": "$"},
    "South Africa": {"currency": "ZAR", "flag": "🇿🇦", "symbol": "R"},
    "Russia": {"currency": "RUB", "flag": "🇷🇺", "symbol": "₽"},
    "Singapore": {"currency": "SGD", "flag": "🇸🇬", "symbol": "S$"},
    "New Zealand": {"currency": "NZD", "flag": "🇳🇿", "symbol": "NZ$"},
    "Switzerland": {"currency": "CHF", "flag": "🇨🇭", "symbol": "CHF"},
    "Sweden": {"currency": "SEK", "flag": "🇸🇪", "symbol": "kr"},
    "Norway": {"currency": "NOK", "flag": "🇳🇴", "symbol": "kr"},
    "Denmark": {"currency": "DKK", "flag": "🇩🇰", "symbol": "kr"},
    "Hong Kong": {"currency": "HKD", "flag": "🇭🇰", "symbol": "HK$"},
    "South Korea": {"currency": "KRW", "flag": "🇰🇷", "symbol": "₩"},
    "Turkey": {"currency": "TRY", "flag": "🇹🇷", "symbol": "₺"},
    "Saudi Arabia": {"currency": "SAR", "flag": "🇸🇦", "symbol": "SR"},
    "United Arab Emirates": {"currency": "AED", "flag": "🇦🇪", "symbol": "AED"},
    "Malaysia": {"currency": "MYR", "flag": "🇲🇾", "symbol": "RM"},
    "Indonesia": {"currency": "IDR", "flag": "🇮🇩", "symbol": "Rp"},
    "Thailand": {"currency": "THB", "flag": "🇹🇭", "symbol": "฿"},
    "Philippines": {"currency": "PHP", "flag": "🇵🇭", "symbol": "₱"},
    "Vietnam": {"currency": "VND", "flag": "🇻🇳", "symbol": "₫"},
}

# Supported currencies map
CURRENCY_DATA = {
    "INR": {"symbol": "₹", "name": "Indian Rupee", "flag": "🇮🇳"},
    "USD": {"symbol": "$", "name": "US Dollar", "flag": "🇺🇸"},
    "GBP": {"symbol": "£", "name": "British Pound", "flag": "🇬🇧"},
    "EUR": {"symbol": "€", "name": "Euro", "flag": "🇪🇺"},
    "CAD": {"symbol": "CA$", "name": "Canadian Dollar", "flag": "🇨🇦"},
    "AUD": {"symbol": "A$", "name": "Australian Dollar", "flag": "🇦🇺"},
    "JPY": {"symbol": "¥", "name": "Japanese Yen", "flag": "🇯🇵"},
    "CNY": {"symbol": "¥", "name": "Chinese Yuan", "flag": "🇨🇳"},
    "BRL": {"symbol": "R$", "name": "Brazilian Real", "flag": "🇧🇷"},
    "MXN": {"symbol": "$", "name": "Mexican Peso", "flag": "🇲🇽"},
    "ZAR": {"symbol": "R", "name": "South African Rand", "flag": "🇿🇦"},
    "RUB": {"symbol": "₽", "name": "Russian Ruble", "flag": "🇷🇺"},
    "SGD": {"symbol": "S$", "name": "Singapore Dollar", "flag": "🇸🇬"},
    "NZD": {"symbol": "NZ$", "name": "New Zealand Dollar", "flag": "🇳🇿"},
    "CHF": {"symbol": "CHF", "name": "Swiss Franc", "flag": "🇨🇭"},
    "SEK": {"symbol": "kr", "name": "Swedish Krona", "flag": "🇸🇪"},
    "NOK": {"symbol": "kr", "name": "Norwegian Krone", "flag": "🇳🇴"},
    "DKK": {"symbol": "kr", "name": "Danish Krone", "flag": "🇩🇰"},
    "HKD": {"symbol": "HK$", "name": "Hong Kong Dollar", "flag": "🇭🇰"},
    "KRW": {"symbol": "₩", "name": "South Korean Won", "flag": "🇰🇷"},
    "TRY": {"symbol": "₺", "name": "Turkish Lira", "flag": "🇹🇷"},
    "SAR": {"symbol": "SR", "name": "Saudi Riyal", "flag": "🇸🇦"},
    "AED": {"symbol": "AED", "name": "UAE Dirham", "flag": "🇦🇪"},
    "MYR": {"symbol": "RM", "name": "Malaysian Ringgit", "flag": "🇲🇾"},
    "IDR": {"symbol": "Rp", "name": "Indonesian Rupiah", "flag": "🇮🇩"},
    "THB": {"symbol": "฿", "name": "Thai Baht", "flag": "🇹🇭"},
    "PHP": {"symbol": "₱", "name": "Philippine Peso", "flag": "🇵🇭"},
    "VND": {"symbol": "₫", "name": "Vietnamese Dong", "flag": "🇻🇳"},
}

MOCK_RATES = {
    "INR": 1.0,
    "USD": 0.012,
    "GBP": 0.0095,
    "EUR": 0.011,
    "CAD": 0.016,
    "AUD": 0.018,
    "JPY": 1.8,
    "CNY": 0.086,
    "BRL": 0.060,
    "MXN": 0.20,
    "ZAR": 0.22,
    "RUB": 1.10,
    "SGD": 0.016,
    "NZD": 0.020,
    "CHF": 0.011,
    "SEK": 0.13,
    "NOK": 0.13,
    "DKK": 0.083,
    "HKD": 0.094,
    "KRW": 16.0,
    "TRY": 0.38,
    "SAR": 0.045,
    "AED": 0.044,
    "MYR": 0.056,
    "IDR": 188.0,
    "THB": 0.42,
    "PHP": 0.67,
    "VND": 295.0,
}

def detect_country_currency_by_ip(ip):
    """Detect country and currency from IP address."""
    if not ip or ip in ["127.0.0.1", "localhost", "::1"] or ip.startswith("192.168.") or ip.startswith("10."):
        # Fallback for local IPs
        return "India", "INR"

    try:
        response = requests.get(f"http://ip-api.com/json/{ip}", timeout=3)
        if response.status_code == 200:
            data = response.json()
            if data.get("status") == "success":
                country = data.get("country", "India")
                # Find matching country data
                country_info = COUNTRY_DATA.get(country)
                if country_info:
                    return country, country_info["currency"]
                # Fallback matching by currency logic or default
                return country, "USD"
    except Exception:
        pass
    return "India", "INR"

def get_rates():
    """Fetch exchange rates with base INR and cache for 1 hour."""
    db = get_db()
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    # Check cache
    cached = None
    try:
        cached = db.exchange_rates.find_one({"_id": "INR_rates"})
    except Exception:
        pass

    if cached:
        updated_at = cached.get("updated_at")
        if updated_at and (now - updated_at).total_seconds() < 3600:
            return cached.get("rates", MOCK_RATES)

    # Fetch fresh rates
    rates = None
    api_key = os.environ.get("EXCHANGE_RATE_API_KEY")
    urls = []
    if api_key:
        urls.append(f"https://v6.exchangerate-api.com/v6/{api_key}/latest/INR")
    urls.append("https://api.exchangerate-api.com/v4/latest/INR")
    urls.append("https://api.frankfurter.app/latest?from=INR")

    for url in urls:
        try:
            res = requests.get(url, timeout=5)
            if res.status_code == 200:
                data = res.json()
                if "rates" in data:
                    rates = data["rates"]
                elif "conversion_rates" in data:
                    rates = data["conversion_rates"]
                if rates:
                    break
        except Exception:
            continue

    if not rates:
        # Fallback to cached or mock
        if cached:
            return cached.get("rates", MOCK_RATES)
        return MOCK_RATES

    # Ensure base INR is present
    rates["INR"] = 1.0

    # Cache fresh rates
    try:
        db.exchange_rates.update_one(
            {"_id": "INR_rates"},
            {"$set": {"rates": rates, "updated_at": now}},
            upsert=True
        )
    except Exception:
        pass

    return rates

def convert_amount(amount_in_inr, target_currency):
    """Convert amount in INR to target currency."""
    if not target_currency or target_currency == "INR":
        return amount_in_inr
    rates = get_rates()
    rate = rates.get(target_currency)
    if rate is None:
        # Fallback lookup in mock rates
        rate = MOCK_RATES.get(target_currency, 1.0)
    return amount_in_inr * rate

def format_currency(amount_in_inr, target_currency):
    """Format converted amount with symbol and code."""
    converted = convert_amount(amount_in_inr, target_currency)
    currency_info = CURRENCY_DATA.get(target_currency, {"symbol": "₹", "name": "Indian Rupee"})
    symbol = currency_info.get("symbol", "₹")
    return f"{symbol}{converted:.2f} {target_currency}"
