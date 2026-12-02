import razorpay
from config import Config

try:
    razorpay_client = razorpay.Client(auth=(Config.RAZORPAY_KEY_ID, Config.RAZORPAY_KEY_SECRET))
except Exception:
    razorpay_client = None

def create_razorpay_order(amount_in_rs):
    """
    Creates a Razorpay Order.
    amount_in_rs: Amount in Rupees (e.g., 500, 1000, 2000)
    Returns order details dictionary.
    """
    amount_in_paise = int(amount_in_rs * 100)

    # If IS_TEST is active and RAZORPAY_MODE is not live, allow generating mock order structure
    if Config.IS_TEST and getattr(Config, "RAZORPAY_MODE", "test") != "live":
        import uuid
        return {
            "id": f"order_{uuid.uuid4().hex[:12]}",
            "amount": amount_in_paise,
            "currency": "INR",
            "status": "created"
        }

    # If not testing mode, strict real Razorpay integration is forced
    if razorpay_client is None:
        raise ConnectionError("Razorpay client is not initialized.")

    try:
        data = {
            "amount": amount_in_paise,
            "currency": "INR",
            "payment_capture": 1
        }
        order = razorpay_client.order.create(data=data)
        return order
    except Exception as e:
        print(f"Razorpay Order Error: {e}")
        # Under production/live (IS_TEST = False), do NOT fall back to a mock order. Raise the exception!
        raise e

def verify_payment_signature(razorpay_payment_id, razorpay_order_id, razorpay_signature):
    """
    Verifies Razorpay payment signature with strict block validation.
    """
    # Strict validation of signature blocks - they must all be present and non-empty
    if not razorpay_payment_id or not razorpay_order_id or not razorpay_signature:
        raise ValueError("Strict Verification Error: Missing critical signature block (payment_id, order_id, or signature).")

    # If testing mode is enabled and RAZORPAY_MODE is not live, skip real verification
    if Config.IS_TEST and getattr(Config, "RAZORPAY_MODE", "test") != "live":
        return True

    if razorpay_client is None:
        raise ConnectionError("Razorpay Client is not initialized.")

    # We do NOT swallow signature exceptions - we let them bubble up for secure handling
    params_dict = {
        'razorpay_order_id': razorpay_order_id,
        'razorpay_payment_id': razorpay_payment_id,
        'razorpay_signature': razorpay_signature
    }
    razorpay_client.utility.verify_payment_signature(params_dict)
    return True

def fetch_payment_details(payment_id, amount_in_rs=None):
    """
    Fetches the payment entity details from Razorpay to get the actual amount, fee, and tax.
    If IS_TEST is active and RAZORPAY_MODE is not live, returns a mock payment structure.
    """
    if Config.IS_TEST and getattr(Config, "RAZORPAY_MODE", "test") != "live":
        # Generate mock payment details with standard fees
        amount_paise = int(amount_in_rs * 100) if amount_in_rs is not None else 50000
        # standard 2% + 18% GST (2.36% total)
        fee_paise = int(amount_paise * 0.0236)
        tax_paise = int(fee_paise * 18 / 118)
        return {
            "id": payment_id,
            "amount": amount_paise,
            "fee": fee_paise,
            "tax": tax_paise,
            "status": "captured"
        }

    if razorpay_client is None:
        raise ConnectionError("Razorpay Client is not initialized.")

    try:
        # Fetch the actual payment object from Razorpay API
        payment = razorpay_client.payment.fetch(payment_id)
        return payment
    except Exception as e:
        print(f"Error fetching Razorpay payment details: {e}")
        raise e
