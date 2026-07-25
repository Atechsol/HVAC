"""inventory: material_requisitions, material_deliveries, mir_reports, project_inventory, balance_returns

Revision ID: 006
Revises: 005
Create Date: 2026-05-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '006'
down_revision = '005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'material_requisitions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('po_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('requested_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('items', postgresql.JSONB(), nullable=True),
        sa.Column('status', sa.Enum('draft', 'submitted', 'fulfilled', name='mrstatus'),
                  nullable=False, server_default='draft'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['po_id'], ['purchase_orders.id']),
        sa.ForeignKeyConstraint(['requested_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_material_requisitions_project_id', 'material_requisitions', ['project_id'])

    op.create_table(
        'material_deliveries',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('po_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('mr_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delivery_note_number', sa.String(100), nullable=True),
        sa.Column('delivery_note_s3_key', sa.String(500), nullable=True),
        sa.Column('signed_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('signed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('items', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['po_id'], ['purchase_orders.id']),
        sa.ForeignKeyConstraint(['mr_id'], ['material_requisitions.id']),
        sa.ForeignKeyConstraint(['signed_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_material_deliveries_project_id', 'material_deliveries', ['project_id'])

    op.create_table(
        'mir_reports',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('delivery_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('inspected_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('client_acknowledged_by', sa.String(255), nullable=True),
        sa.Column('client_acknowledged_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('items', postgresql.JSONB(), nullable=True),
        sa.Column('status', sa.Enum(
            'pending_acknowledgement', 'acknowledged',
            name='mirstatus'
        ), nullable=False, server_default='pending_acknowledgement'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['delivery_id'], ['material_deliveries.id']),
        sa.ForeignKeyConstraint(['inspected_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'project_inventory',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('description', sa.String(500), nullable=False),
        sa.Column('unit', sa.String(50), nullable=True),
        sa.Column('qty_ordered', sa.Numeric(12, 3), nullable=False, server_default='0'),
        sa.Column('qty_received', sa.Numeric(12, 3), nullable=False, server_default='0'),
        sa.Column('qty_used', sa.Numeric(12, 3), nullable=False, server_default='0'),
        sa.Column('qty_returned', sa.Numeric(12, 3), nullable=False, server_default='0'),
        sa.Column('qty_balance', sa.Numeric(12, 3),
                  sa.Computed('qty_received - qty_used - qty_returned', persisted=True)),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_project_inventory_project_id', 'project_inventory', ['project_id'])

    op.create_table(
        'balance_returns',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('items', postgresql.JSONB(), nullable=True),
        sa.Column('returned_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('returned_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['returned_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('balance_returns')
    op.drop_index('ix_project_inventory_project_id', table_name='project_inventory')
    op.drop_table('project_inventory')
    op.drop_table('mir_reports')
    op.drop_index('ix_material_deliveries_project_id', table_name='material_deliveries')
    op.drop_table('material_deliveries')
    op.drop_index('ix_material_requisitions_project_id', table_name='material_requisitions')
    op.drop_table('material_requisitions')
    op.execute("DROP TYPE IF EXISTS mirstatus")
    op.execute("DROP TYPE IF EXISTS mrstatus")
