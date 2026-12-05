// Copyright (c) 2026, ttpl and contributors
// For license information, please see license.txt
frappe.query_reports["Auction Bidder Item Wise"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_user_default("Company"),
            reqd: 1,
        },
        {
            fieldname: "location",
            label: __("Location"),
            fieldtype: "Link",
            options: "Warehouse",
            get_query: () => ({
                filters: {
                    is_group: 0,
                    company: frappe.query_report.get_filter_value(
                        "company"
                    ),
                },
            }),
        },
        {
		fieldname: "bidder",
		label: __("Bidder"),
		fieldtype: "Link",
		options: "Bidder",
	    },
        {
            fieldname: "item_group",
            label: __("Item Group"),
            fieldtype: "Link",
            options: "Item Group",
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.month_start(),
            reqd: 1,
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
            reqd: 1,
        },
        {
            fieldname: "currency",
            label: __("Currency"),
            fieldtype: "Link",
            options: "Currency",
        },
        {
            fieldname: "summary",
            label: __("Summary"),
            fieldtype: "Check",
            default: 0,
        },
    ],

    formatter(value, row, column, data, default_formatter) {
        if (!data) {
            return default_formatter(value, row, column, data);
        }

        if (data.is_group) {
            if (column.fieldname === "bidder_name") {
                return `<span style="
                    font-weight: 700;
                    color: var(--text-color);
                ">${frappe.utils.escape_html(value || "")}</span>`;
            }

            return "";
        }

        if (
            ["receivable","received", "balance", "qty_kg"].includes(
                column.fieldname
            ) &&
            data[column.fieldname] == null
        ) {
            return "";
        }

        value = default_formatter(
            value, row, column, data
        );

        if (
            column.fieldname === "balance" &&
            data.balance > 0
        ) {
            return `<span style="
                color: var(--red-500);
                font-weight: 600;
            ">${value}</span>`;
        }

        return value;
    },
};

const report = frappe.query_reports["Auction Bidder Item Wise"];

const original_onload = report.onload;

report.onload = function (report) {
    if (original_onload) {
        original_onload.call(this, report);
    }

    if (!document.getElementById("auction-summary-style")) {
        $("<style>", {
            id: "auction-summary-style",
            text: `
                .auction-summary-grid .report-summary {
    display: grid !important;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px 12px;
    height: auto !important;
    padding: 16px !important;
    overflow: visible !important;
}

.auction-summary-grid .report-summary .summary-item {
    display: flex !important;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    width: 100% !important;
    max-width: none !important;
    height: auto !important;
    min-height: 72px;
    margin: 0 !important;
    padding: 8px 4px !important;
    overflow: visible !important;
    box-sizing: border-box;
}

.auction-summary-grid .summary-item .summary-label,
.auction-summary-grid .summary-item .summary-value {
    height: auto !important;
    max-height: none !important;
    line-height: 1.5 !important;
    overflow: visible !important;
    white-space: normal !important;
    text-align: center;
}

.auction-summary-grid .summary-item .summary-label {
    margin-bottom: 6px !important;
}
            `
        }).appendTo("head");
    }

    $(report.page.wrapper).addClass("auction-summary-grid");
};