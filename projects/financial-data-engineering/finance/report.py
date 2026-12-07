"""Produce a portable, aggregate-only dashboard for a finance reviewer."""

from decimal import Decimal
from html import escape


def summarize(conn):
    return conn.execute("""SELECT status, count(*) AS refs, sum(billed_paise),
        sum(bank_paise), sum(variance_paise)
        FROM reconciliation GROUP BY status ORDER BY status""").fetchall()


def dashboard(rows):
    def money(paise):
        return f"{Decimal(paise) / 100:,.2f}"
    body = []
    for status, count, billed, bank, variance in rows:
        label = escape(status.replace("_", " ").capitalize())
        body.append(f"<tr><th scope='row'>{label}</th><td>{count}</td>"
                    f"<td>{money(billed)}</td><td>{money(bank)}</td><td>{money(variance)}</td></tr>")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Receivables reconciliation</title>
<style>body{font:16px/1.6 system-ui;color:#172e36;background:#f7faf9;margin:5vw}
main{max-width:58rem;margin:auto}h1{line-height:1.15}table{border-collapse:collapse;width:100%}
th,td{padding:.75rem;border-bottom:1px solid #b2c8c5;text-align:right}th:first-child{text-align:left}
section{overflow-x:auto}thead{background:#15564d;color:white}caption{text-align:left;margin:1rem 0}</style>
<main><p>Finance operations · Synthetic demonstration</p><h1>Receivables reconciliation</h1>
<p>Positive variance means receipts exceed invoices. References with several events require review even when the amounts balance.</p>
<section><table><caption>Balances by settlement status, in INR</caption><thead><tr>
<th>Status</th><th>References</th><th>Billed</th><th>Received</th><th>Variance</th>
</tr></thead><tbody>""" + "".join(body) + "</tbody></table></section></main></html>"
