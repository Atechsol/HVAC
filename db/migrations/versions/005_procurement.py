"""procurement: quantity_takeoffs, procurement_vendor_quotes, purchase_orders

Revision ID: 005
Revises: 004
Create Date: 2026-05-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '005'
down_revision = '004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'quantity_takeoffs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('shop_drawing_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('category', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('unit', sa.String(50), nullable=True),
        sa.Column('quantity', sa.Numeric(12, 3), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['shop_drawing_id'], ['shop_drawings.id']),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_takeoffs_project_id', 'quantity_takeoffs', ['project_id'])
    op.create_index('ix_takeoffs_category', 'quantity_takeoffs', ['category'])

    op.create_table(
        'procurement_vendor_quotes',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('takeoff_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('vendor_name', sa.String(255), nullable=False),
        sa.Column('unit_price', sa.Numeric(14, 4), nullable=False),
        sa.Column('total_price', sa.Numeric(14, 2), nullable=True),
        sa.Column('lead_time_days', sa.Integer(), nullable=True),
        sa.Column('s3_key', sa.String(500), nullable=True),
        sa.Column('is_selected', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['takeoff_id'], ['quantity_takeoffs.id']),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_proc_vendor_quotes_takeoff_id', 'procurement_vendor_quotes', ['takeoff_id'])

    op.create_table(
        'purchase_orders',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('po_number', sa.String(100), nullable=False),
        sa.Column('vendor_name', sa.String(255), nullable=False),
        sa.Column('vendor_contact', sa.String(255), nullable=True),
        sa.Column('items', postgresql.JSONB(), nullable=True),
        sa.Column('total_amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('status', sa.Enum(
            'raised', 'acknowledged', 'partially_delivered', 'fully_delivered', 'cancelled',
            name='postatus'
        ), nullable=False, server_default='raised'),
        sa.Column('expected_delivery', sa.Date(), nullable=True),
        sa.Column('approved_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('raised_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id']),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('po_number'),
    )
    op.create_index('ix_purchase_orders_project_id', 'purchase_orders', ['project_id'])
    op.create_index('ix_purchase_orders_status', 'purchase_orders', ['status'])


def downgrade() -> None:
    op.drop_index('ix_purchase_orders_status', table_name='purchase_orders')
    op.drop_index('ix_purchase_orders_project_id', table_name='purchase_orders')
    op.drop_table('purchase_orders')
    op.drop_index('ix_proc_vendor_quotes_takeoff_id', table_name='procurement_vendor_quotes')
    op.drop_table('procurement_vendor_quotes')
    op.drop_index('ix_takeoffs_category', table_name='quantity_takeoffs')
    op.drop_index('ix_takeoffs_project_id', table_name='quantity_takeoffs')
    op.drop_table('quantity_takeoffs')
    op.execute("DROP TYPE IF EXISTS postatus")
