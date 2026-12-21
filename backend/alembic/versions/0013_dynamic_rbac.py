"""Add database-driven roles, permissions, and staff profiles.

Revision ID: 0013_dynamic_rbac
Revises: 0012_batch_importer_submitter
"""

from collections.abc import Sequence
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa

from alembic import op

revision: str = "0013_dynamic_rbac"
down_revision: str | None = "0012_batch_importer_submitter"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULES = {
    "dashboard": "Dashboard",
    "batch_management": "Batch Management",
    "product_management": "Product Management",
    "product_approval": "Product Approval",
    "qr_code_management": "QR Code Management",
    "printing": "Printing",
    "customer_management": "Customer Management",
    "reports": "Reports",
    "audit_logs": "Audit Logs",
    "user_management": "User Management",
    "role_management": "Role Management",
    "system_settings": "System Settings",
}
ACTIONS = {
    "view": "View",
    "create": "Create",
    "edit": "Edit",
    "delete": "Delete",
    "approve": "Approve",
    "reject": "Reject",
    "suspend": "Suspend",
    "print": "Print",
    "export": "Export",
    "manage": "Manage",
}
EXAMPLE_ROLES = {
    "Batch & Product Creator": (
        "Create and maintain product registration batches and draft products.",
        ("batch_management.view", "batch_management.create", "batch_management.edit",
         "product_management.view", "product_management.create", "product_management.edit"),
    ),
    "Product Approval Officer": (
        "Review product and batch submissions and record approval decisions.",
        ("product_approval.view", "product_approval.approve", "product_approval.reject",
         "product_approval.suspend", "product_management.view", "batch_management.view"),
    ),
    "Batch & Product Printer": (
        "View approved records and print product and batch QR labels.",
        ("batch_management.view", "product_management.view", "printing.view",
         "printing.print", "audit_logs.view"),
    ),
    "Quality Inspector / Supervisor": (
        "Inspect batches and products, review reports, and monitor audit activity.",
        ("batch_management.view", "product_management.view", "reports.view", "audit_logs.view"),
    ),
}


def upgrade() -> None:
    op.drop_constraint("ck_roles_supported_name", "roles", type_="check")
    op.alter_column("roles", "name", existing_type=sa.String(length=32), type_=sa.String(length=120))
    op.add_column("roles", sa.Column("description", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "roles", sa.Column("scope", sa.String(length=16), server_default="GOVERNMENT", nullable=False)
    )
    op.add_column(
        "roles", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)
    )
    op.add_column(
        "roles", sa.Column("is_super_admin", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column("roles", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.add_column(
        "roles",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_foreign_key(
        "fk_roles_created_by_user_id", "roles", "users", ["created_by_user_id"], ["id"], ondelete="SET NULL"
    )
    op.create_check_constraint("ck_roles_scope", "roles", "scope IN ('GOVERNMENT', 'CUSTOMER')")
    op.execute("UPDATE roles SET scope = 'CUSTOMER' WHERE name = 'CUSTOMER'")
    op.execute("UPDATE roles SET is_super_admin = true WHERE name = 'ADMIN_GOVERNMENT'")

    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=96), nullable=False),
        sa.Column("module", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )
    op.create_index("ix_permissions_module", "permissions", ["module"], unique=False)
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )
    op.create_table(
        "staff_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=180), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("phone_number", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("uq_staff_profiles_email", "staff_profiles", ["email"], unique=True)
    op.create_index("uq_staff_profiles_phone", "staff_profiles", ["phone_number"], unique=True)

    permissions = []
    permission_ids = {}
    for module, module_label in MODULES.items():
        for action, action_label in ACTIONS.items():
            key = f"{module}.{action}"
            permission_id = uuid5(NAMESPACE_URL, f"hubiye-permission:{key}")
            permission_ids[key] = permission_id
            permissions.append(
                {"id": permission_id, "key": key, "module": module, "action": action,
                 "label": f"{action_label} {module_label}"}
            )
    op.bulk_insert(
        sa.table(
            "permissions",
            sa.column("id", sa.Uuid()),
            sa.column("key", sa.String(96)),
            sa.column("module", sa.String(32)),
            sa.column("action", sa.String(20)),
            sa.column("label", sa.String(120)),
        ),
        permissions,
    )

    example_roles = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String(120)),
        sa.column("description", sa.Text()),
        sa.column("scope", sa.String(16)),
        sa.column("is_active", sa.Boolean()),
    )
    role_rows = []
    for role_name, (description, _) in EXAMPLE_ROLES.items():
        role_rows.append(
            {
                "id": uuid5(NAMESPACE_URL, f"hubiye-role:{role_name}"),
                "name": role_name,
                "description": description,
                "scope": "GOVERNMENT",
                "is_active": True,
            }
        )
    op.bulk_insert(example_roles, role_rows)

    role_permission_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid()),
        sa.column("permission_id", sa.Uuid()),
    )
    role_permission_rows = []
    for role_name, (_, role_permissions) in EXAMPLE_ROLES.items():
        role_id = uuid5(NAMESPACE_URL, f"hubiye-role:{role_name}")
        role_permission_rows.extend(
            {
                "role_id": role_id,
                "permission_id": permission_ids[key],
            }
            for key in role_permissions
        )
    op.bulk_insert(role_permission_table, role_permission_rows)


def downgrade() -> None:
    bind = op.get_bind()
    profile_count = bind.execute(sa.text("SELECT count(*) FROM staff_profiles")).scalar_one()
    example_role_assignments = bind.execute(
        sa.text(
            "SELECT count(*) FROM user_roles "
            "JOIN roles ON roles.id = user_roles.role_id "
            "WHERE roles.name IN ('Batch & Product Creator', 'Product Approval Officer', "
            "'Batch & Product Printer', 'Quality Inspector / Supervisor')"
        )
    ).scalar_one()
    custom_roles = bind.execute(
        sa.text(
            "SELECT count(*) FROM roles WHERE name NOT IN "
            "('ADMIN_GOVERNMENT', 'CUSTOMER', 'Batch & Product Creator', "
            "'Product Approval Officer', 'Batch & Product Printer', "
            "'Quality Inspector / Supervisor')"
        )
    ).scalar_one()
    if profile_count or custom_roles or example_role_assignments:
        raise RuntimeError(
            "Cannot downgrade RBAC while staff profiles, custom roles, or role assignments exist."
        )

    op.drop_index("uq_staff_profiles_phone", table_name="staff_profiles")
    op.drop_index("uq_staff_profiles_email", table_name="staff_profiles")
    op.drop_table("staff_profiles")
    op.drop_table("role_permissions")
    op.drop_index("ix_permissions_module", table_name="permissions")
    op.drop_table("permissions")
    op.execute(
        "DELETE FROM roles WHERE name IN ('Batch & Product Creator', 'Product Approval Officer', "
        "'Batch & Product Printer', 'Quality Inspector / Supervisor')"
    )
    op.drop_constraint("ck_roles_scope", "roles", type_="check")
    op.drop_constraint("fk_roles_created_by_user_id", "roles", type_="foreignkey")
    op.drop_column("roles", "updated_at")
    op.drop_column("roles", "created_by_user_id")
    op.drop_column("roles", "is_super_admin")
    op.drop_column("roles", "is_active")
    op.drop_column("roles", "scope")
    op.drop_column("roles", "description")
    op.alter_column("roles", "name", existing_type=sa.String(length=120), type_=sa.String(length=32))
    op.create_check_constraint(
        "ck_roles_supported_name", "roles", "name IN ('ADMIN_GOVERNMENT', 'CUSTOMER')"
    )
