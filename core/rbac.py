from models.user import UserRole

PERMISSIONS: dict[str, dict[str, list[str]]] = {
    UserRole.marketing_executive: {
        "read":  ["leads", "customers", "quotations"],
        "write": ["leads", "customers", "follow_up_tasks"],
    },
    UserRole.sales_engineer: {
        "read":  ["leads", "customers", "quotations", "bod_boq", "vendor_quotes", "shop_drawings"],
        "write": ["leads", "customers", "quotations", "bod_boq", "vendor_quotes"],
    },
    UserRole.finance_officer: {
        "read":  ["invoices", "payments", "agreements"],
        "write": ["invoices", "payments", "proforma"],
    },
    UserRole.project_manager: {
        "read":  ["projects", "purchase_orders", "schedule", "inventory", "shop_drawings",
                  "procurement", "handover"],
        "write": ["projects", "purchase_orders", "schedule", "inventory", "shop_drawings",
                  "procurement", "handover"],
    },
    UserRole.site_manager: {
        "read":  ["material_receipts", "daily_progress", "delivery_notes"],
        "write": ["material_receipts", "daily_progress"],
    },
    UserRole.service_engineer: {
        "read":  ["service_calls"],
        "write": ["service_reports"],
    },
    UserRole.service_coordinator: {
        "read":  ["service_calls", "amc", "feedback"],
        "write": ["service_calls", "amc", "feedback"],
    },
    UserRole.management: {
        "read":  ["*"],
        "write": [],
    },
    UserRole.system_admin: {
        "read":  ["*"],
        "write": ["*"],
    },
}


def can_read(role: UserRole, module: str) -> bool:
    perms = PERMISSIONS.get(role, {"read": [], "write": []})
    return "*" in perms["read"] or module in perms["read"]


def can_write(role: UserRole, module: str) -> bool:
    perms = PERMISSIONS.get(role, {"read": [], "write": []})
    return "*" in perms["write"] or module in perms["write"]
