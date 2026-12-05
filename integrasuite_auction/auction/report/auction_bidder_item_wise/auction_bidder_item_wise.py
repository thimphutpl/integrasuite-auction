# Copyright (c) 2026, ttpl and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, cint, formatdate, getdate


def execute(filters=None):
    filters = frappe._dict(filters or {})

    if filters.from_date and filters.to_date:
        if getdate(filters.from_date) > getdate(filters.to_date):
            frappe.throw(_("From Date cannot be after To Date"))

    columns = get_columns(filters)
    data = get_data(filters)

    report_summary = get_summary(data)
    message = (_("Some invoices have no active bidder receivable Payment Ledger Entry; financial values are blank for those invoices.")
               if any(row.receivable is None for row in data) else None)

    if cint(filters.summary):
        data = get_bidder_summary(data)

    data = group_by_bidder(data)

    return columns, data, message, None, report_summary


def get_columns(filters):
    columns = [
        {
            "label": _("Date / Bidder"),
            "fieldname": "bidder_name",
            "fieldtype": "Data",
            "width": 220,
        }
    ]

    if not cint(filters.summary):
        columns.extend([
            {
                "label": _("Lot Card No."),
                "fieldname": "lot_card_number",
                "fieldtype": "Data",
                "width": 130,
            },
            {
                "label": _("Bill No."),
                "fieldname": "invoice",
                "fieldtype": "Link",
                "options": "Auction Invoice",
                "width": 150,
            },
        ])

    columns.extend([
        {
            "label": _("Item"),
            "fieldname": "item_name",
            "fieldtype": "Data",
            "width": 140,
        },
        {
            "label": _("Qty (Bag)"),
            "fieldname": "qty_bag",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("Qty (Packet)"),
            "fieldname": "qty_packet",
            "fieldtype": "Float",
            "width": 110,
        },
        {
            "label": _("Qty (Kg)"),
            "fieldname": "qty_kg",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("Currency"),
            "fieldname": "currency",
            "fieldtype": "Link",
            "options": "Currency",
            "width": 90,
        },
    ])

    for label, fieldname, width in [
        ("Amount", "amount", 130),
        ("Service Charge", "service_charge", 140),
        ("Labor Charge", "labor_charge", 130),
        ("Receivable from Buyer", "receivable", 170),
        ("Received / Settled", "received", 170),
        ("Balance Amount", "balance", 150),
    ]:
        columns.append({
            "label": _(label),
            "fieldname": fieldname,
            "fieldtype": "Currency",
            "options": "currency",
            "width": width,
        })

    return columns


def get_data(filters):
    conditions = ["ai.docstatus = 1"]
    values = {}

    filter_fields = {
        "from_date": "ai.posting_date >= %(from_date)s",
        "to_date": "ai.posting_date <= %(to_date)s",
        "company": "ai.company = %(company)s",
        "location": "lc.location = %(location)s",
        "currency": "ai.currency = %(currency)s",
        "bidder": """(
            ai.bidder = %(bidder)s
            OR ai.bidder_name = %(bidder)s
        )""",
    }

    for field, condition in filter_fields.items():
        if filters.get(field):
            conditions.append(condition)
            values[field] = filters.get(field)

    where_clause = " AND ".join(conditions)

    item_condition = ""

    if filters.get("item_group"):
        item_condition = "WHERE item_group = %(item_group)s"
        values["item_group"] = filters.item_group

    return frappe.db.sql(
        f"""
        WITH filtered_invoices AS (
            SELECT ai.*, lc.lot_card_number, lc.location
            FROM `tabAuction Invoice` ai
            LEFT JOIN `tabLot Card` lc ON lc.name = ai.lot_card
            WHERE {where_clause}
        ),
        receivable_accounts AS (
            SELECT
                ai.name AS invoice,
                ple.account,
                SUM(ple.amount) AS receivable
            FROM filtered_invoices ai
            INNER JOIN `tabPayment Ledger Entry` ple
                ON ple.voucher_no = ai.name
                AND ple.voucher_type = 'Auction Invoice'
                AND ple.company = ai.company
                AND ple.party = ai.bidder
            WHERE ple.party_type = 'Bidder'
                AND ple.account_type = 'Receivable'
                AND ple.delinked = 0
            GROUP BY ai.name, ple.account
        ),
        settlements AS (
            SELECT
                ra.invoice,
                ra.account,
                -SUM(ple.amount) AS received
            FROM receivable_accounts ra
            INNER JOIN filtered_invoices ai ON ai.name = ra.invoice
            INNER JOIN `tabPayment Ledger Entry` ple
                ON ple.against_voucher_no = ra.invoice
                AND ple.against_voucher_type = 'Auction Invoice'
                AND ple.company = ai.company
                AND ple.party = ai.bidder
                AND ple.account = ra.account
            WHERE ple.party_type = 'Bidder'
                AND ple.account_type = 'Receivable'
                AND ple.delinked = 0
                AND NOT (
                    ple.voucher_type = 'Auction Invoice'
                    AND ple.voucher_no = ra.invoice
                )
            GROUP BY ra.invoice, ra.account
        ),
        invoice_financials AS (
            SELECT
                ra.invoice,
                SUM(ra.receivable) AS receivable,
                SUM(COALESCE(s.received, 0)) AS received
            FROM receivable_accounts ra
            LEFT JOIN settlements s
                ON s.invoice = ra.invoice AND s.account = ra.account
            GROUP BY ra.invoice
        ),
        invoice_items AS (
            SELECT
                ai.name AS invoice,
                ai.posting_date,
                ai.bidder,
                ai.bidder_name,
                ai.currency,
                ai.lot_card,

                COALESCE(
                    NULLIF(ai.lot_card_number, ''),
                    ai.lot_card
                ) AS lot_card_number,

                ai.location,

                aii.idx,
                aii.item_code,
                aii.item_name,
                aii.item_group,

                CASE
                    WHEN aii.uom = 'Bag'
                    THEN aii.qty ELSE 0
                END AS qty_bag,

                CASE
                    WHEN aii.uom = 'Packet'
                    THEN aii.qty ELSE 0
                END AS qty_packet,

                CASE
                    WHEN aii.uom = 'Kg'
                    THEN aii.qty

                    WHEN aii.stock_uom = 'Kg'
                    THEN aii.stock_qty

                    WHEN aii.weight_uom = 'Kg'
                         AND aii.total_weight != 0
                    THEN aii.total_weight

                    ELSE NULL
                END AS qty_kg,

                aii.amount,

                ai.commission_amount,
                ai.unloading_charges,
                f.receivable,
                f.received,

                SUM(aii.amount) OVER (
                    PARTITION BY ai.name
                ) AS invoice_item_total,

                COUNT(*) OVER (
                    PARTITION BY ai.name
                ) AS item_count

            FROM filtered_invoices ai

            INNER JOIN `tabAuction Invoice Item` aii
                ON aii.parent = ai.name
                AND aii.parenttype = 'Auction Invoice'
                AND aii.parentfield = 'items'

            LEFT JOIN invoice_financials f
                ON f.invoice = ai.name
        ),

        allocated_items AS (
            SELECT
                *,

                CASE
                    WHEN invoice_item_total != 0
                    THEN CAST(amount AS DECIMAL(38,18)) / invoice_item_total
                    ELSE CAST(1 AS DECIMAL(38,18)) / item_count
                END AS allocation_ratio

            FROM invoice_items
        )

        SELECT
            posting_date,
            bidder,
            bidder_name,
            invoice,
            lot_card,
            lot_card_number,
            location,
            item_code,
            item_name,
            item_group,
            currency,
            qty_bag,
            qty_packet,
            qty_kg,
            amount,

            commission_amount * allocation_ratio
                AS service_charge,

            unloading_charges * allocation_ratio
                AS labor_charge,

            receivable * allocation_ratio
                AS receivable,

            received * allocation_ratio AS received,
            (receivable - received) * allocation_ratio AS balance

        FROM allocated_items

        {item_condition}

        ORDER BY
            posting_date,
            bidder,
            currency,
            bidder_name,
            invoice,
            idx
        """,
        values,
        as_dict=True,
    )


def group_by_bidder(data):
    result = []
    current_group = None

    for row in data:
        group = (
            row.posting_date,
            row.bidder,
            row.currency,
        )

        if group != current_group:
            result.append({
                "bidder_name": (
                    f"{formatdate(row.posting_date)} - "
                    f"{row.bidder_name or row.bidder or ''}"
                    f" ({row.currency or ''})"
                ),
                "is_group": 1,
                "indent": 0,
            })

            current_group = group

        row.bidder_name = ""
        row.indent = 1

        result.append(row)

    return result


def get_bidder_summary(data):
    grouped = {}

    numeric_fields = (
        "qty_bag",
        "qty_packet",
        "amount",
        "service_charge",
        "labor_charge",
    )

    nullable_fields = ("qty_kg", "receivable", "received", "balance")

    for row in data:
        key = (
            row.posting_date,
            row.bidder,
            row.item_code,
            row.currency,
        )

        if key not in grouped:
            grouped[key] = frappe._dict({
                "posting_date": row.posting_date,
                "bidder": row.bidder,
                "bidder_name": row.bidder_name,
                "item_code": row.item_code,
                "item_name": row.item_name,
                "currency": row.currency,
            })

            for field in numeric_fields + nullable_fields:
                grouped[key][field] = 0

        entry = grouped[key]

        for field in numeric_fields:
            entry[field] += flt(row.get(field))

        for field in nullable_fields:
            if row.get(field) is None or entry[field] is None:
                entry[field] = None
            else:
                entry[field] += flt(row.get(field))

    return sorted(
        grouped.values(),
        key=lambda row: (
            row.posting_date,
            row.bidder or "",
            row.currency or "",
            row.bidder_name or "",
            row.item_name or "",
        ),
    )


def get_summary(data):
    if not data:
        return []

    currencies = {row.currency for row in data}

    summary = [
        {
            "value": len({row.invoice for row in data}),
            "label": _("Total Invoices"),
            "datatype": "Int",
            "indicator": "Blue",
        },
        {
            "value": len({row.bidder for row in data if row.bidder}),
            "label": _("Total Bidders"),
            "datatype": "Int",
            "indicator": "Blue",
        },
    ]

    if len(currencies) != 1 or None in currencies or "" in currencies:
        return summary

    currency = next(iter(currencies))

    for label, field, indicator in [
        ("Total Amount", "amount", "Blue"),
        ("Total Service Charge", "service_charge", "Green"),
        ("Total Labor Charge", "labor_charge", "Blue"),
        ("Total Receivable", "receivable", "Orange"),
        ("Total Received / Settled", "received", "Green"),
        ("Total Outstanding", "balance", "Red"),
    ]:
        if any(row.get(field) is None for row in data):
            continue

        summary.append({
            "value": sum(flt(row.get(field)) for row in data),
            "label": _(label),
            "datatype": "Currency",
            "currency": currency,
            "indicator": indicator,
        })

    return summary