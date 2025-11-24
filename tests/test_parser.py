import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.parser import parse_csv, detect_format, normalize_merchant


CHASE_CSV = """Transaction Date,Post Date,Description,Category,Type,Amount,Memo
01/05/2024,01/06/2024,WHOLEFDS MKT #10 00000000,Food & Drink,Sale,-87.43,
01/07/2024,01/08/2024,NETFLIX.COM,Bills & Utilities,Sale,-15.49,
01/10/2024,01/11/2024,Payroll Direct Deposit,Paycheck,Payment,3200.00,
01/12/2024,01/13/2024,AMZN MKTP US*AB1234XY,Shopping,Sale,-43.20,
01/14/2024,01/15/2024,CHIPOTLE 12345,Food & Drink,Sale,-12.75,
"""

MINT_CSV = """Date,Description,Original Description,Amount,Transaction Type,Category,Account Name,Labels,Notes
1/05/2024,Whole Foods,WHOLEFDS MKT #10,87.43,debit,Groceries,Checking,,
1/07/2024,Netflix,NETFLIX.COM,15.49,debit,Entertainment,Checking,,
1/10/2024,Paycheck,PAYROLL,3200.00,credit,Paycheck,Checking,,
"""

GENERIC_CSV = """date,description,amount
2024-01-05,Coffee Shop,-4.50
2024-01-07,Amazon,-29.99
2024-01-10,Direct Deposit,2500.00
"""


def test_detect_chase():
    assert detect_format(CHASE_CSV) == "chase"


def test_detect_mint():
    assert detect_format(MINT_CSV) == "mint"


def test_detect_generic():
    assert detect_format(GENERIC_CSV) == "generic"


def test_chase_parse_count():
    txns, fmt = parse_csv(CHASE_CSV)
    assert fmt == "chase"
    assert len(txns) == 5


def test_chase_amounts_sign():
    txns, _ = parse_csv(CHASE_CSV)
    # expenses are negative, income is positive
    income = [t for t in txns if t["amount"] > 0]
    expenses = [t for t in txns if t["amount"] < 0]
    assert len(income) == 1
    assert len(expenses) == 4


def test_chase_income_amount():
    txns, _ = parse_csv(CHASE_CSV)
    income = next(t for t in txns if t["amount"] > 0)
    assert income["amount"] == 3200.00


def test_mint_parse():
    txns, fmt = parse_csv(MINT_CSV)
    assert fmt == "mint"
    assert len(txns) == 3

    income = [t for t in txns if t["amount"] > 0]
    expenses = [t for t in txns if t["amount"] < 0]
    assert len(income) == 1
    assert len(expenses) == 2


def test_mint_debit_negative():
    txns, _ = parse_csv(MINT_CSV)
    netflix = next(t for t in txns if "Netflix" in t["description"] or "NETFLIX" in t["description"])
    assert netflix["amount"] < 0


def test_generic_parse():
    txns, fmt = parse_csv(GENERIC_CSV)
    assert fmt == "generic"
    assert len(txns) == 3


def test_date_format():
    txns, _ = parse_csv(CHASE_CSV)
    # all dates should be YYYY-MM-DD
    for t in txns:
        parts = t["date"].split("-")
        assert len(parts) == 3
        assert len(parts[0]) == 4


def test_bank_format_tagged():
    txns, _ = parse_csv(CHASE_CSV)
    assert all(t["bank_format"] == "chase" for t in txns)


def test_normalize_merchant():
    assert normalize_merchant("WHOLEFDS MKT #10 00000000") == normalize_merchant("WHOLEFDS MKT")
    assert normalize_merchant("AMZN MKTP US*AB1234XY") == normalize_merchant("AMZN MKTP US")


def test_zero_amount_filtered():
    csv = CHASE_CSV + "01/20/2024,01/21/2024,SOME TXN,Other,Sale,0.00,\n"
    txns, _ = parse_csv(csv)
    assert all(t["amount"] != 0 for t in txns)
