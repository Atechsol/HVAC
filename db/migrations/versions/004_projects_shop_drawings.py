"""projects, shop_drawings, project_team_members + fk backfill on phase-3 tables

Revision ID: 004
Revises: 003
Create Date: 2026-05-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'projects',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('lead_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('agreement_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('customer_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_name', sa.String(255), nullable=False),
        sa.Column('site_address', sa.Text(), nullable=True),
        sa.Column('project_manager_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('status', sa.Enum(
            'onboarding', 'design', 'procurement', 'execution',
            'commissioning', 'handover', 'closed',
            name='projectstatus'
        ), nullable=False, server_default='onboarding'),
        sa.Column('advance_collected', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('shop_drawings_approved', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('target_completion', sa.Date(), nullable=True),
        sa.Column('actual_completion', sa.DateTime(timezone=True), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id']),
        sa.ForeignKeyConstraint(['agreement_id'], ['project_agreements.id']),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id']),
        sa.ForeignKeyConstraint(['project_manager_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_projects_status', 'projects', ['status'])
    op.create_index('ix_projects_customer_id', 'projects', ['customer_id'])

    op.create_table(
        'project_team_members',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('role_in_project', sa.String(100), nullable=True),
        sa.Column('added_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'shop_drawings',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('s3_key', sa.String(500), nullable=True),
        sa.Column('status', sa.Enum(
            'submitted', 'under_review', 'approved', 'revision_required',
            name='shopdrawingstatus'
        ), nullable=False, server_default='submitted'),
        sa.Column('submitted_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewed_by', sa.String(255), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('review_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_shop_drawings_project_id', 'shop_drawings', ['project_id'])

    # Backfill FKs on phase-3 tables now that projects table exists
    op.create_foreign_key(
        'fk_project_agreements_project_id', 'project_agreements', 'projects',
        ['project_id'], ['id']
    )
    op.create_foreign_key(
        'fk_payment_milestones_project_id', 'payment_milestones', 'projects',
        ['project_id'], ['id']
    )
    op.create_foreign_key(
        'fk_invoices_project_id', 'invoices', 'projects',
        ['project_id'], ['id']
    )
    op.create_foreign_key(
        'fk_payments_project_id', 'payments', 'projects',
        ['project_id'], ['id']
    )


def downgrade() -> None:
    op.drop_constraint('fk_payments_project_id', 'payments', type_='foreignkey')
    op.drop_constraint('fk_invoices_project_id', 'invoices', type_='foreignkey')
    op.drop_constraint('fk_payment_milestones_project_id', 'payment_milestones', type_='foreignkey')
    op.drop_constraint('fk_project_agreements_project_id', 'project_agreements', type_='foreignkey')

    op.drop_index('ix_shop_drawings_project_id', table_name='shop_drawings')
    op.drop_table('shop_drawings')
    op.drop_table('project_team_members')
    op.drop_index('ix_projects_customer_id', table_name='projects')
    op.drop_index('ix_projects_status', table_name='projects')
    op.drop_table('projects')

    op.execute("DROP TYPE IF EXISTS shopdrawingstatus")
    op.execute("DROP TYPE IF EXISTS projectstatus")
