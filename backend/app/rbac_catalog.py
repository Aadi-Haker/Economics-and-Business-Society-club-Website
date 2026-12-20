ROLE_LABELS = {
    "super_administrator": "Super Administrator",
    "administrator": "Administrator",
    "bod_member": "BOD Member",
    "executive_member": "Executive Member",
    "member": "Member",
    "editor": "Editor",
    "viewer": "Viewer",
}

PERMISSION_DESCRIPTIONS = {
    "dashboard:view": "View the administrative dashboard",
    "applications:manage": "Review and update membership applications",
    "contacts:manage": "Review and update contact messages",
    "members:manage": "Create and update committee members",
    "events:manage": "Create events and manage events",
    "gallery:manage": "Manage gallery media and categories",
    "announcements:manage": "Publish and manage announcements",
    "site_content:manage": "Manage public page content",
    "reports:generate": "Generate administrative exports",
    "accounts:manage": "Create and manage accounts",
    "roles:manage": "Create custom roles and manage their permission grants",
    "audit:read": "View administrative activity records",
    "settings:manage": "Change platform configuration",
    "members:read": "Read the member directory",
    "gallery:read": "Read gallery records",
    "site_content:read": "Read website content records",
    "events:read": "Read event information and reports",
    "events:register": "Register for public events",
    "events:delete": "Delete or unpublish events",
    "registrations:manage": "Read and manage event registrations",
    "events:approve": "Approve or reject event submissions",
    "announcements:read": "Read announcements and review submissions",
    "announcements:approve": "Approve or reject announcement submissions",
    "reports:read": "Read administrative reports",
    "reports:export": "Export permitted reports",
    "profile:manage": "Manage the current user's own profile",
    "assignments:read": "View Executive assignments for operational event tasks",
    "assignments:manage": "Assign and unassign Executive Members to events",
    "events:assigned_read": "Read events assigned to the current Executive Member",
    "registrations:assigned_read": "Read minimum registration details for assigned events",
    "registrations:assigned_manage": "Update registration status for assigned events",
    "tasks:assigned_manage": "Manage tasks for assigned events",
    "tasks:manage": "Manage tasks across operational events",
}

_super_administrator = set(PERMISSION_DESCRIPTIONS)
ROLE_PERMISSION_NAMES = {
    "super_administrator": _super_administrator,
    "administrator": _super_administrator - {
        "accounts:manage", "roles:manage", "settings:manage", "assignments:manage",
        "events:approve", "announcements:approve", "events:assigned_read",
        "registrations:assigned_read", "registrations:assigned_manage", "tasks:assigned_manage",
    },
    "bod_member": {
        "members:read", "events:read", "announcements:read", "reports:read", "reports:export",
        "events:approve", "announcements:approve",
    },
    "executive_member": {
        "events:assigned_read", "registrations:assigned_read", "registrations:assigned_manage",
        "tasks:assigned_manage", "profile:manage",
    },
    "member": {"events:register", "profile:manage"},
    "editor": {
        "events:manage", "events:read", "gallery:manage",
        "announcements:manage", "site_content:manage",
    },
    "viewer": {
        "members:read", "events:read", "announcements:read",
        "gallery:read", "site_content:read",
    },
}

# These capabilities are reserved for the immutable built-in roles. Custom
# roles can combine business modules, but cannot administer accounts/roles or
# alter global platform configuration, and cannot impersonate scoped member or
# Executive workflows that have additional role/assignment invariants.
CUSTOM_ROLE_FORBIDDEN_PERMISSIONS = {
    "accounts:manage", "roles:manage", "settings:manage", "profile:manage",
    "events:register", "events:assigned_read", "registrations:assigned_read",
    "registrations:assigned_manage", "tasks:assigned_manage", "assignments:read",
    "assignments:manage",
}
