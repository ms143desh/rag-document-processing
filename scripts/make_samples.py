"""Generate the sample documents in samples/ used for the demo and the evaluation set.

Usage: python -m scripts.make_samples
"""

from pathlib import Path

from scripts.simple_pdf import PdfBuilder, build_pdf

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

INVOICE_ACME = [
    [
        "ACME Corp",
        "1 Main Street, Springfield, IL 62701, USA",
        "billing@acme-corp.example",
        "",
        "INVOICE",
        "",
        "Invoice Number: INV-2026-0042",
        "Invoice Date: December 16, 2025",
        "Payment due: January 15, 2026",
        "",
        "Bill To:",
        "Contoso Ltd",
        "500 Market Avenue, Seattle, WA 98101, USA",
        "accounts@contoso.example",
        "",
        "Description                        Qty    Unit Price     Total",
        "Consulting hours                    10      USD 100.00   USD 1,000.00",
        "Cloud hosting (December)             1      USD 250.00   USD   250.00",
        "",
        "Subtotal: USD 1,250.00",
        "Sales Tax (8%): USD 100.00",
        "Total Amount Due: USD 1,350.00",
        "",
        "Payment Terms: Net 30",
        "Please pay by bank transfer to account 123-456-789 (Springfield Bank).",
    ],
    [
        "Notes",
        "Late payments incur a fee of 1.5% per month on the outstanding balance.",
        "For questions about this invoice contact billing@acme-corp.example.",
        "Thank you for your business.",
    ],
]

INVOICE_GLOBEX = [
    "Globex Logistics GmbH",
    "Hafenstrasse 12, 20457 Hamburg, Germany",
    "",
    "INVOICE",
    "Invoice No: GX-7781",
    "Date of issue: 2026-02-03",
    "Due date: 2026-03-05",
    "",
    "Customer: Contoso Ltd, 500 Market Avenue, Seattle, WA 98101, USA",
    "",
    "Item                                   Qty   Unit price    Amount",
    "Ocean freight container (40ft)          2    EUR 1,800.00  EUR 3,600.00",
    "Customs clearance                       1    EUR   400.00  EUR   400.00",
    "",
    "Net amount: EUR 4,000.00",
    "VAT 19%: EUR 760.00",
    "Total: EUR 4,760.00",
    "",
    "Terms: payment within 30 days of invoice date.",
]

SERVICE_AGREEMENT = [
    [
        "MASTER SERVICES AGREEMENT",
        "",
        "This Master Services Agreement (the Agreement) is entered into on March 1, 2026",
        "(the Effective Date) by and between:",
        "",
        "Contoso Ltd, a Washington corporation, 500 Market Avenue, Seattle, WA 98101 (the Client), and",
        "ACME Corp, an Illinois corporation, 1 Main Street, Springfield, IL 62701 (the Provider).",
        "",
        "1. SERVICES",
        "The Provider shall deliver software consulting and cloud hosting services as described",
        "in each Statement of Work. The Provider shall maintain 99.9% monthly service availability.",
        "",
        "2. TERM AND RENEWAL",
        "The Agreement has an initial term of 24 months starting on the Effective Date and ends",
        "on February 28, 2028. It renews automatically for successive 12-month periods unless",
        "either party gives written notice of non-renewal at least 60 days before the end of the term.",
        "",
        "3. FEES AND PAYMENT",
        "The Client shall pay a monthly retainer of USD 5,000. Invoices are payable within 30 days.",
        "Late payments bear interest of 1.5% per month.",
    ],
    [
        "4. TERMINATION",
        "Either party may terminate this Agreement for convenience with 90 days written notice.",
        "Either party may terminate immediately if the other party materially breaches the",
        "Agreement and fails to cure the breach within 30 days of written notice.",
        "",
        "5. CONFIDENTIALITY",
        "Each party shall keep the other party's Confidential Information strictly confidential",
        "during the term and for 3 years after termination.",
        "",
        "6. LIABILITY",
        "Each party's total liability is limited to the fees paid in the 12 months preceding the claim.",
        "",
        "7. GOVERNING LAW",
        "This Agreement is governed by the laws of the State of Washington, USA.",
        "",
        "Signed: Jane Doe, CEO, Contoso Ltd        Signed: John Smith, COO, ACME Corp",
    ],
]

REMOTE_WORK_POLICY = """# Remote Work Policy

Policy owner: People Operations team
Effective date: 2026-01-01
Next review date: 2026-12-31
Applies to: all full-time employees, contractors with more than 6 months tenure

## Eligibility
Employees may work remotely up to 3 days per week after completing their probation period of 90 days.
Fully remote arrangements require approval from both the line manager and the department head.

## Equipment
The company provides a laptop and a one-time home office allowance of USD 500.
Employees must use the company VPN when accessing internal systems.

## Working hours
Remote employees must be available during core hours, 10:00 to 15:00 local time.

## Security
Confidential documents must not be printed at home.
Lost or stolen devices must be reported to IT Security within 24 hours.
"""


def annual_report() -> bytes:
    b = PdfBuilder(
        header="Northwind Analytics | Annual Report 2025",
        footer="Confidential - for internal use | Page {page} of {pages}",
    )
    b.heading("Northwind Analytics Annual Report 2025", 1)
    b.heading("1. Letter from the CEO", 1)
    b.para(
        "Fiscal year 2025 was a record year for Northwind Analytics. We crossed one billion US dollars in annual "
        "revenue for the first time and welcomed 412 new customers to the platform. Our priorities for 2026 are "
        "profitability, AI-assisted analytics and expansion in Asia-Pacific."
    )
    b.para("I want to thank our 3,850 employees for their dedication. Maria Chen, Chief Executive Officer.")
    b.heading("2. Financial Highlights", 1)
    b.para("All figures are in USD millions unless stated otherwise. The fiscal year ends on December 31.")
    b.table(
        [
            ["Metric", "FY2024", "FY2025", "Change"],
            ["Revenue", "812.4", "1,004.9", "+23.7%"],
            ["Gross margin", "68.2%", "70.5%", "+2.3 pts"],
            ["Operating income", "95.1", "141.7", "+49.0%"],
            ["Net income", "61.0", "88.2", "+44.6%"],
            ["Free cash flow", "70.3", "118.4", "+68.4%"],
            ["Employees (year end)", "3,310", "3,850", "+16.3%"],
        ],
        [2.2, 1, 1, 1],
    )
    b.page_break()
    b.heading("3. Segment Performance", 1)
    b.para("Northwind reports three operating segments.")
    b.heading("3.1 Cloud Platform", 2)
    b.para(
        "Revenue reached USD 612.3 million, up 31% year over year, driven by enterprise migrations. The operating "
        "margin improved to 24%. Net revenue retention was 118%."
    )
    b.heading("3.2 Data Services", 2)
    b.para(
        "Revenue reached USD 248.1 million, up 14% year over year. The operating margin was 12%, reflecting "
        "continued investment in the new streaming product. Net revenue retention was 104%."
    )
    b.heading("3.3 Consulting", 2)
    b.para(
        "Revenue declined 4% to USD 144.5 million as we shifted delivery to certified partners. The operating "
        "margin was 6%."
    )
    b.heading("4. Regional Breakdown", 1)
    b.table(
        [
            ["Region", "FY2025 revenue", "Share of total", "Growth"],
            ["North America", "563.1", "56.0%", "+19%"],
            ["EMEA", "271.3", "27.0%", "+24%"],
            ["Asia-Pacific", "130.6", "13.0%", "+48%"],
            ["Latin America", "39.9", "4.0%", "+21%"],
        ],
        [2, 1.3, 1.3, 1],
    )
    b.page_break()
    b.heading("5. Risk Factors", 1)
    b.bullet("Customer concentration: our ten largest customers represent 21% of revenue.")
    b.bullet(
        "Foreign exchange: a 10% stronger US dollar would reduce reported revenue by approximately USD 28 million."
    )
    b.bullet("Talent: attrition among engineers was 11.2% in 2025, compared with 13.5% in 2024.")
    b.bullet("Regulation: new EU data residency rules take effect in the third quarter of 2026.")
    b.heading("6. Outlook for 2026", 1)
    b.para("For fiscal 2026 management expects continued growth led by the Cloud Platform segment.")
    b.table(
        [
            ["Guidance metric", "Low", "High"],
            ["Revenue (USD m)", "1,180", "1,220"],
            ["Operating margin", "15%", "16%"],
            ["Capital expenditure (USD m)", "55", "65"],
        ],
        [2.5, 1, 1],
    )
    b.para(
        "The board approved a share buyback programme of USD 150 million and a first annual dividend of USD 0.40 "
        "per share, payable on April 15, 2026."
    )
    return b.build()


def employee_handbook() -> bytes:
    b = PdfBuilder(header="Northwind Analytics Employee Handbook 2026", footer="HR-POL-001 v3.2 | Page {page}")
    b.heading("Employee Handbook 2026", 1)
    b.para(
        "This handbook applies to all Northwind employees worldwide from January 1, 2026. Local law prevails where "
        "it grants more favourable terms."
    )
    b.heading("1. Working Hours", 1)
    b.para(
        "The standard working week is 40 hours. Core collaboration hours are 10:00 to 15:00 in the employee's local "
        "time zone. Overtime must be approved in advance by the line manager."
    )
    b.heading("2. Leave", 1)
    b.heading("2.1 Annual Leave", 2)
    b.para("Annual leave entitlement depends on length of service:")
    b.table(
        [
            ["Years of service", "Days per year", "Carry-over limit"],
            ["0-2 years", "20", "5 days"],
            ["3-5 years", "23", "5 days"],
            ["6+ years", "26", "10 days"],
        ]
    )
    b.para("Carried-over days expire on March 31 of the following year.")
    b.heading("2.2 Sick Leave", 2)
    b.para(
        "Employees receive 10 paid sick days per year. A medical certificate is required for absences longer than "
        "3 consecutive days."
    )
    b.page_break()
    b.heading("2.3 Parental Leave", 2)
    b.para(
        "Primary caregivers receive 16 weeks of fully paid leave. Secondary caregivers receive 6 weeks of fully "
        "paid leave. Leave must start within 12 months of the birth or adoption."
    )
    b.heading("3. Travel and Expenses", 1)
    b.para(
        "All business travel must be booked through the corporate travel portal. Expense claims must be submitted "
        "within 30 days of the expense date."
    )
    b.table(
        [
            ["Category", "Limit", "Approval required"],
            ["Hotel (per night)", "USD 250", "Line manager"],
            ["Meals (per day)", "USD 75", "None"],
            ["Flights under 6 hours", "Economy class", "None"],
            ["Flights over 8 hours", "Business class", "Vice President"],
            ["Client entertainment", "USD 150 per person", "Director"],
        ],
        [1.6, 1.4, 1.2],
    )
    b.heading("4. IT Security", 1)
    b.bullet("Passwords must be at least 14 characters and are rotated every 90 days.")
    b.bullet("Multi-factor authentication is mandatory for all company systems.")
    b.bullet("Security incidents must be reported to security@northwind.example within 1 hour.")
    b.heading("5. Code of Conduct", 1)
    b.para(
        "Gifts from suppliers above USD 100 in value must be declared to the Compliance team. Conflicts of interest "
        "must be disclosed annually."
    )
    return b.build()


VENDORS = [
    ["Vendor", "Plan", "Monthly price", "Storage", "SLA", "Support"],
    ["Contoso Cloud", "Starter", "1,200", "1 TB", "99.5%", "Email"],
    ["Contoso Cloud", "Business", "4,800", "10 TB", "99.9%", "24/7 chat"],
    ["Contoso Cloud", "Enterprise", "14,500", "50 TB", "99.99%", "Dedicated TAM"],
    ["Fabrikam Data", "Starter", "950", "500 GB", "99.5%", "Email"],
    ["Fabrikam Data", "Business", "3,900", "5 TB", "99.9%", "Phone (business hours)"],
    ["Fabrikam Data", "Enterprise", "11,800", "40 TB", "99.95%", "24/7 phone"],
    ["Tailspin Analytics", "Standard", "2,100", "2 TB", "99.9%", "Email"],
    ["Tailspin Analytics", "Premium", "6,700", "20 TB", "99.95%", "24/7 chat"],
    ["Tailspin Analytics", "Ultimate", "18,900", "100 TB", "99.99%", "Dedicated TAM"],
    ["Litware Warehouse", "Basic", "800", "250 GB", "99.0%", "Community forum"],
    ["Litware Warehouse", "Pro", "3,200", "8 TB", "99.5%", "Email"],
    ["Litware Warehouse", "Scale", "9,600", "30 TB", "99.95%", "24/7 phone"],
    ["Adatum Lake", "Lite", "1,050", "1 TB", "99.5%", "Email"],
    ["Adatum Lake", "Plus", "5,300", "15 TB", "99.9%", "24/7 chat"],
    ["Adatum Lake", "Max", "16,200", "80 TB", "99.99%", "Dedicated TAM"],
    ["Proseware DB", "Small", "700", "200 GB", "99.0%", "Email"],
    ["Proseware DB", "Medium", "2,600", "4 TB", "99.5%", "Phone (business hours)"],
    ["Proseware DB", "Large", "7,900", "25 TB", "99.9%", "24/7 phone"],
]


def vendor_comparison() -> bytes:
    b = PdfBuilder(header="Procurement | Cloud Data Warehouse Vendor Comparison", footer="Page {page}")
    b.heading("Cloud Data Warehouse Vendor Comparison", 1)
    b.para(
        "Prepared by the Procurement team in September 2025. Prices are list prices per month in USD. Storage is "
        "the amount included in the plan."
    )
    b.table(VENDORS, [1.6, 1, 1.1, 0.9, 0.8, 1.6])
    b.heading("Recommendation", 2)
    b.para(
        "Procurement recommends Fabrikam Data Business for the analytics team pilot, offering the lowest price "
        "among plans with a 99.9% SLA and at least 5 TB of storage. Contract negotiations must be completed by "
        "November 30, 2025."
    )
    return b.build()


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    (SAMPLES / "invoice_acme.pdf").write_bytes(build_pdf(INVOICE_ACME))
    (SAMPLES / "invoice_globex.pdf").write_bytes(build_pdf(INVOICE_GLOBEX))
    (SAMPLES / "service_agreement.pdf").write_bytes(build_pdf(SERVICE_AGREEMENT))
    (SAMPLES / "remote_work_policy.md").write_text(REMOTE_WORK_POLICY, encoding="utf-8")
    (SAMPLES / "annual_report_2025.pdf").write_bytes(annual_report())
    (SAMPLES / "employee_handbook_2026.pdf").write_bytes(employee_handbook())
    (SAMPLES / "vendor_comparison_2025.pdf").write_bytes(vendor_comparison())
    print(f"Sample documents written to {SAMPLES}")


if __name__ == "__main__":
    main()
