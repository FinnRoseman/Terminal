"""Nachbildung der benötigten yfinance-Schnittstelle für Offline-Tests.

Apple-Werte für GJ 2026/2025 aus dem 10-K (gerundet), ältere Jahre näherungsweise.
Alle anderen Firmen sind fiktiv.
"""
import pandas as pd

M = 1e6
D26, D25, D24, D23 = (pd.Timestamp(x) for x in ("2026-09-30", "2025-09-30", "2024-09-30", "2023-09-30"))


def _df(daten: dict, spalten) -> pd.DataFrame:
    return pd.DataFrame({k: [v * M if v is not None else None for v in werte] for k, werte in daten.items()},
                        index=spalten).T


APPLE_INC = _df({
    "Total Revenue": [478834, 416161, 391035, 383285],
    "Operating Income": [158063, 133050, 123216, 114301],
    "Pretax Income": [159237, 132729, 123485, 113736],
    "Tax Provision": [27062, 20719, 29749, 16741],
    "Net Income Common Stockholders": [132175, 112010, 93736, 96995],
    "Diluted Average Shares": [14720.306, 15004.697, 15408.095, 15812.547],
    "Reconciled Depreciation": [13423, 11698, 11445, 11519],
}, [D26, D25, D24, D23])

APPLE_BIL = _df({
    "Total Debt": [94479, 112377, 119059, 123930],
    "Cash Cash Equivalents And Short Term Investments": [56722, 54697, 65171, 61555],
    "Investments And Advances": [80213, 77723, 91479, 100544],
    "Stockholders Equity": [112093, 73733, 56950, 62146],
    "Accounts Receivable": [43817, 39777, 33410, 29508],
    "Inventory": [14541, 5718, 7286, 6331],
    "Accounts Payable": [82252, 69860, 68960, 62611],
}, [D26, D25, D24, D23])

APPLE_CF = _df({
    "Operating Cash Flow": [145097, 111482, 118254, 110543],
    "Capital Expenditure": [-9041, -12715, -9447, -10959],
    "Depreciation And Amortization": [13423, 11698, 11445, 11519],
    "Stock Based Compensation": [13789, 12863, 11688, 10833],
    "Change In Working Capital": [-14858, -25000, 3651, -6577],
    "Net Issuance Payments Of Debt": [-18307, -8483, -5998, -9901],
    "Repurchase Of Capital Stock": [-86390, -90711, -94949, -77550],
    "Cash Dividends Paid": [-15721, -15421, -15234, -15025],
}, [D26, D25, D24, D23])

BANK_INC = _df({
    "Total Revenue": [30000, 28500, 27000],
    "Pretax Income": [7000, 6200, 5600],
    "Tax Provision": [2000, 1800, 1650],
    "Net Income Common Stockholders": [4800, 4200, 3800],
    "Net Income Including Noncontrolling Interests": [5000, 4400, 3950],
}, [D26, D25, D24])
BANK_BIL = _df({
    "Total Debt": [150000, 140000, 135000],
    "Cash Cash Equivalents And Short Term Investments": [180000, 170000, 160000],
    "Stockholders Equity": [65000, 62000, 60000],
    "Minority Interest": [2500, 2400, 2300],
}, [D26, D25, D24])
BANK_CF = _df({
    "Operating Cash Flow": [9000, -4000, 12000],
    "Capital Expenditure": [-800, -750, -700],
    "Cash Dividends Paid": [-1900, -1600, -1400],
    "Repurchase Of Capital Stock": [-1000, -800, -600],
}, [D26, D25, D24])

# Dänischer Pharmawert mit US-Listing (Kurs USD, Abschluss DKK)
PHARMA_INC = _df({
    "Total Revenue": [310000, 290000, 232000],
    "Operating Income": [125000, 128000, 89000],
    "Pretax Income": [122000, 126000, 90000],
    "Tax Provision": [25000, 26000, 18000],
    "Net Income Common Stockholders": [97000, 100000, 72000],
}, [D26, D25, D24])
PHARMA_BIL = _df({
    "Total Debt": [100000, 95000, 25000],
    "Cash Cash Equivalents And Short Term Investments": [20000, 25000, 15000],
    "Stockholders Equity": [150000, 140000, 105000],
    "Accounts Receivable": [70000, 65000, 50000],
    "Inventory": [45000, 40000, 30000],
    "Accounts Payable": [30000, 28000, 25000],
}, [D26, D25, D24])
PHARMA_CF = _df({
    "Operating Cash Flow": [110000, 120000, 90000],
    "Capital Expenditure": [-55000, -50000, -40000],
    "Depreciation And Amortization": [15000, 12000, 8000],
    "Change In Working Capital": [-8000, -6000, -4000],
    "Cash Dividends Paid": [-50000, -45000, -35000],
    "Repurchase Of Capital Stock": [-10000, -20000, -25000],
}, [D26, D25, D24])

INFOS = {
    "AAPL": {"longName": "Apple Inc.", "sector": "Technology", "industry": "Consumer Electronics", "country": "United States",
             "currency": "USD", "financialCurrency": "USD", "currentPrice": 345.15, "marketCap": 345.15 * 14532e6,
             "beta": 1.16, "forwardEps": 9.9, "trailingPE": 38.4},
    "TESTBANK.DE": {"longName": "Testbank AG", "sector": "Financial Services", "industry": "Banks - Diversified",
                    "currency": "EUR", "financialCurrency": "EUR", "currentPrice": 40.0, "marketCap": 40.0 * 1500e6,
                    "beta": 1.3, "forwardEps": 3.4},
    "PHRM": {"longName": "Pharma A/S", "sector": "Healthcare", "industry": "Drug Manufacturers - General",
             "currency": "USD", "financialCurrency": "DKK", "currentPrice": 60.0, "marketCap": 60.0 * 4400e6,
             "beta": 0.6, "forwardEps": 3.6},
}
STATEMENTS = {"AAPL": (APPLE_INC, APPLE_BIL, APPLE_CF), "TESTBANK.DE": (BANK_INC, BANK_BIL, BANK_CF),
              "PHRM": (PHARMA_INC, PHARMA_BIL, PHARMA_CF)}

PEER_INFOS = {
    "MSFT": dict(shortName="Microsoft", currency="USD", marketCap=3.9e12, enterpriseToRevenue=12.0, enterpriseToEbitda=22.0, trailingPE=33.0, forwardPE=29.0, priceToBook=9.5),
    "GOOGL": dict(shortName="Alphabet", currency="USD", marketCap=3.4e12, enterpriseToRevenue=8.5, enterpriseToEbitda=18.0, trailingPE=26.0, forwardPE=23.0, priceToBook=8.0),
    "META": dict(shortName="Meta", currency="USD", marketCap=1.9e12, enterpriseToRevenue=9.0, enterpriseToEbitda=15.0, trailingPE=25.0, forwardPE=22.0, priceToBook=8.5),
    "AMZN": dict(shortName="Amazon", currency="USD", marketCap=2.8e12, enterpriseToRevenue=3.9, enterpriseToEbitda=17.0, trailingPE=30.0, forwardPE=27.0, priceToBook=6.5),
    "005930.KS": dict(shortName="Samsung", currency="KRW", marketCap=6.0e14, enterpriseToRevenue=1.9, enterpriseToEbitda=7.0, trailingPE=14.0, forwardPE=11.0, priceToBook=1.5),
    "1810.HK": dict(shortName="Xiaomi", currency="HKD", marketCap=1.2e12, enterpriseToRevenue=2.3, enterpriseToEbitda=19.0, trailingPE=24.0, forwardPE=20.0, priceToBook=4.0),
    "JPM": dict(shortName="JPMorgan", currency="USD", marketCap=8e11, trailingPE=14.0, forwardPE=13.0, priceToBook=2.2),
    "DBK.DE": dict(shortName="Deutsche Bank", currency="EUR", marketCap=6e10, trailingPE=10.0, forwardPE=8.5, priceToBook=0.9),
    "BNP.PA": dict(shortName="BNP Paribas", currency="EUR", marketCap=9e10, trailingPE=8.0, forwardPE=7.5, priceToBook=0.8),
}

KURSE = {"^TNX": 5.08, "DKKUSD=X": 0.155}


class Ticker:
    def __init__(self, symbol):
        self.symbol = symbol.upper()

    @property
    def info(self):
        if self.symbol in INFOS:
            return dict(INFOS[self.symbol])
        if self.symbol in PEER_INFOS:
            return dict(PEER_INFOS[self.symbol])
        return {}

    @property
    def income_stmt(self):
        return STATEMENTS[self.symbol][0] if self.symbol in STATEMENTS else pd.DataFrame()

    @property
    def balance_sheet(self):
        return STATEMENTS[self.symbol][1] if self.symbol in STATEMENTS else pd.DataFrame()

    @property
    def cashflow(self):
        return STATEMENTS[self.symbol][2] if self.symbol in STATEMENTS else pd.DataFrame()

    @property
    def quarterly_balance_sheet(self):
        return pd.DataFrame()

    def get_income_stmt(self, freq="yearly", pretty=False):
        raise ValueError("trailing nicht unterstützt (Test)")

    @property
    def revenue_estimate(self):
        if self.symbol == "AAPL":
            return pd.DataFrame({"growth": [0.08, 0.07, 0.07, 0.06]}, index=["0q", "+1q", "0y", "+1y"])
        raise AttributeError

    @property
    def growth_estimates(self):
        return pd.DataFrame()

    def history(self, period="5d"):
        if self.symbol in KURSE:
            return pd.DataFrame({"Close": [KURSE[self.symbol]]})
        return pd.DataFrame()
