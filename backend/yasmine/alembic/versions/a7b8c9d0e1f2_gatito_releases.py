# 2026-12-29, version 4.4.0-beta: ISTI, Xander
"""Read GATITO from its GitLab releases, with optional automatic refresh.

Revision ID: a7b8c9d0e1f2
Revises: f1a2b3c4d5e6
"""

import pickle

from alembic import op
from sqlalchemy.orm.session import Session

from yasmine.app.models import ConfigModel

revision = 'a7b8c9d0e1f2'
down_revision = 'f1a2b3c4d5e6'
branch_labels = None
depends_on = None

OLD_URL = 'https://gitlab.com/resif/gatito/-/archive/master/gatito-master.zip'
NEW_URL = 'https://gitlab.com/api/v4/projects/15309046/packages'
DEFAULTS = {'auto_refresh': False, 'refresh_minutes': 60}


def _replace_url(session, from_url, to_url):
    # Keep a custom address unchanged.
    row = session.query(ConfigModel).filter(
        ConfigModel.group == 'general', ConfigModel.name == 'user_library_source_url').first()
    if row is not None and pickle.loads(row.value) == from_url:
        row.value = pickle.dumps(to_url)


def upgrade():
    session = Session(bind=op.get_bind())
    _replace_url(session, OLD_URL, NEW_URL)
    for name, value in DEFAULTS.items():
        session.add(ConfigModel(group='gatito', name=name, value=pickle.dumps(value)))
    session.commit()


def downgrade():
    session = Session(bind=op.get_bind())
    _replace_url(session, NEW_URL, OLD_URL)
    session.query(ConfigModel).filter(ConfigModel.group == 'gatito').delete()
    session.commit()
