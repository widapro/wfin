"""Auto-categorization of transactions based on description patterns."""
import re
import logging

logger = logging.getLogger(__name__)

# Category mappings: (pattern, category)
# Order matters - first match wins
CATEGORY_PATTERNS = [
    # Financial - these should match first
    (r'(payment thank you|autopay|credit card payment|citi card online|des:paymen|payment from|online payment)', 'Payment'),
    
    # Food & Dining
    (r'(restaurant|cafe|coffee|starbucks|mcdonald|burger|pizza|chipotle|subway|taco bell|wendy|dunkin|panera|chick-fil-a|popeyes|kfc|domino|uber eats|doordash|grubhub|instacart)', 'Food & Dining'),
    (r'(grocery|trader joe|whole foods|safeway|kroger|walmart supercenter|costco|aldi|publix|wegmans|h-e-b|food lion|harris teeter|piggly|giant eagle|stop.shop|shoprite)', 'Groceries'),
    
    # Needs
    (r'(brghtwhl|brightwheel|daycare|preschool|childcare|tuition|school|kindergarten)', 'Education & Childcare'),
    
    # Shopping - General
    (r'(amazon|amzn|ebay|etsy|best buy|apple\.com|google play|app store|aliexpress)', 'Shopping'),
    (r'(target|walmart|costco|dollar tree|dollar general|family dollar|five below|big lots)', 'Shopping'),
    (r'(clothing|fashion|nike|adidas|gap|h&m|zara|nordstrom|macys|forever 21|old navy)', 'Shopping'),
    (r'(beauty|sephora|ulta|olaplex|cosmetic|salon|spa|glow)', 'Beauty'),
    
    # Pets
    (r'(petsmart|petco|pet supplies|chewy|veterinar|animal hospital|pet food)', 'Pets'),
    
    # Kids & Sports
    (r'(allstar|cheer|dance|gymnastics|martial|karate|soccer|football|baseball|basketball|hockey)', 'Kids Activities'),
    (r'(saddlery|equestrian|horse|tack|stable|riding)', 'Hobbies'),
    
    # Transportation
    (r'(uber|lyft|taxi|cab|metro|transit|bart|mta|parking|garage|toll|ez ?pass)', 'Transportation'),
    (r'(gas|shell|chevron|exxon|bp|mobil|76|arco|fuel|petrol|sunoco|circle k|wawa)', 'Gas & Fuel'),
    (r'(airline|delta|united|american air|southwest|jetblue|spirit|flight|airport)', 'Travel'),
    
    # Bills & Utilities
    (r'(electric|power|utility|water|sewer|gas bill|pge|con ?ed|duke energy)', 'Utilities'),
    (r'(verizon|at&t|t-mobile|sprint|xfinity|comcast|spectrum|internet|wireless|phone)', 'Phone & Internet'),
    (r'(netflix|spotify|hulu|disney|hbo|youtube|prime video|apple music|subscription)', 'Subscriptions'),
    
    # Health & Fitness
    (r'(pharmacy|cvs|walgreens|rite aid|medicine|drug|rx)', 'Health'),
    (r'(doctor|hospital|medical|clinic|health|dental|vision|insurance|copay)', 'Healthcare'),
    (r'(gym|fitness|planet fitness|24 hour|equinox|yoga|crossfit)', 'Fitness'),
    
    # Entertainment
    (r'(movie|cinema|amc|regal|theater|theatre|concert|ticket|event)', 'Entertainment'),
    (r'\b(bar|pub|brewery|wine|liquor|beer|alcohol|spirits)\b', 'Bars & Alcohol'),
    
    # Financial (continued)
    (r'(chase|bank of america|wells fargo|citi|capital one|discover|american express|amex)', 'Banking'),
    (r'(atm|withdraw|cash)', 'ATM'),
    (r'(transfer|wire)', 'Transfer'),
    (r'(paypal|venmo|zelle|cash app)', 'P2P & Online'),
    (r'(interest|dividend|investment)', 'Investment'),
    
    # Home
    (r'(rent|mortgage|lease|apartment|property|realty|housing|hoa)', 'Rent & Mortgage'),
    (r'(home depot|lowes|ace hardware|ikea|furniture|home improvement)', 'Home'),
    
    # Income
    (r'(payroll|salary|direct deposit|employer|wage)', 'Income'),
    (r'(refund|rebate|cashback|reward)', 'Refund'),
    
    # Online Shopping (generic)
    (r'(sp |square |stripe |shopify)', 'Online Shopping'),
    
    # SimpleFIN test
    (r'simplefin', 'Testing'),
]

def infer_account_type(account_name: str, bank: str = None) -> str:
    """
    Infer account type from account name when API doesn't provide it.
    
    This is the key to production-grade categorization - using structural
    signals rather than just text patterns.
    
    Args:
        account_name: Name of the account (e.g., "Costco Anywhere Visa Card")
        bank: Normalized bank code (optional)
        
    Returns:
        'credit', 'depository', or 'unknown'
    """
    name = (account_name or "").lower()
    
    # Credit card indicators (high confidence)
    credit_keywords = [
        'credit', 'visa', 'mastercard', 'amex', 'discover', 
        'signature', 'platinum', 'rewards', 'cash back', 'cashback',
        'card', 'sapphire', 'freedom', 'double cash', 'quicksilver',
        'venture', 'citi'  # Citi accounts are usually credit cards
    ]
    if any(kw in name for kw in credit_keywords):
        # Exclude false positives like "debit card"
        if 'debit' not in name:
            return 'credit'
    
    # Depository (checking/savings) indicators
    depository_keywords = [
        'checking', 'savings', 'banking', 'deposit', 'dda',
        'money market', 'cd ', 'certificate', 'ira', '401k',
        'brokerage', 'investment'
    ]
    if any(kw in name for kw in depository_keywords):
        return 'depository'
    
    return 'unknown'


def categorize_transaction(
    description: str, 
    amount: float = 0, 
    account_type: str = None,
    account_name: str = None,
    user_rules: list = None
) -> str:
    """
    Production-grade transaction categorization with multi-layer approach.
    
    Layer 0: User Rules (highest priority - user-defined patterns)
    Layer 1: Structural Detection (account type + amount direction)
    Layer 2: Pattern Matching (regex rules)
    Layer 3: Fallback
    
    Args:
        description: Transaction description
        amount: Transaction amount (positive=income/deposit, negative=expense)
        account_type: Type of account from API ('credit', 'depository', 'unknown')
        account_name: Name of the account for type inference
        user_rules: List of UserRule objects for user-defined categorization
        
    Returns:
        Category string
    """
    if not description:
        return 'Other'
    
    desc_lower = description.lower()
    
    # === LAYER 0: User Rules (highest priority) ===
    if user_rules:
        # Determine transaction direction
        tx_direction = 'income' if amount > 0 else 'expense'
        
        for rule in user_rules:
            # Skip inactive rules (if attribute exists, default to active)
            if hasattr(rule, 'is_active') and not rule.is_active:
                continue
            
            # Check direction match
            rule_direction = getattr(rule, 'direction', 'both') or 'both'
            if rule_direction != 'both' and rule_direction != tx_direction:
                continue  # Skip rule if direction doesn't match
                
            if rule.pattern in desc_lower:
                return rule.category
    
    # === LAYER 1: Structural Detection ===
    
    # Infer account type if missing or unknown
    effective_type = account_type
    if not effective_type or effective_type == 'unknown':
        effective_type = infer_account_type(account_name)
    
    # Credit Card Logic: Positive amount = Payment or Refund
    if effective_type == 'credit':
        if amount > 0:
            # Check for Refund keywords first - these SHOULD be counted as income
            refund_keywords = [
                'refund', 'return', 'reversal', 'credit adj', 'merchandise credit',
                'fraud', 'dispute', 'chargeback', 'adjustment', 'credit memo',
                'price match', 'price adjustment', 'courtesy credit'
            ]
            if any(kw in desc_lower for kw in refund_keywords):
                return 'Refund'
            # Default: it's a credit card payment (excluded from stats)
            return 'Payment'
    
    # Depository Logic: Outgoing payment to credit card = Payment (excluded)
    # This handles the DEBIT SIDE of credit card payments
    if effective_type == 'depository':
        if amount < 0:  # Money going out
            # FIRST: Check if this is a P2P payment (should be counted, not excluded)
            p2p_services = ['zelle', 'venmo', 'paypal', 'cash app', 'cashapp']
            if any(p2p in desc_lower for p2p in p2p_services):
                # Let it fall through to Layer 2 (Pattern Matching)
                pass
            else:
                # Check if this is a payment TO a credit card
                cc_payment_indicators = [
                    # Generic patterns
                    'credit card', 'card payment', 'card pmt', 'cc payment',
                    'payment to card', 'autopay', 'online payment',
                    # Bank-specific credit card payment patterns
                    'citi card', 'chase card', 'capital one', 'discover card',
                    'amex', 'american express', 'bank of america card',
                    'wells fargo card', 'barclays', 'synchrony',
                    # Bill pay patterns
                    'billpay', 'bill pay', 'epay', 'web payment',
                    # Description format patterns (often seen in bank statements)
                    'payment thank you', 'thank you for payment',
                    # BofA specific - internal transfers use confirmation numbers
                    'confirmation#', 'conf#',
                ]
                if any(ind in desc_lower for ind in cc_payment_indicators):
                    return 'Payment'
    
    # === LAYER 2: Pattern Matching ===
    for pattern, category in CATEGORY_PATTERNS:
        if re.search(pattern, desc_lower):
            return category
    
    # === LAYER 3: Fallback ===
    return 'Other'

