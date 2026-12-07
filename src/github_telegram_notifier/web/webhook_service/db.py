from ...config import settings
from ...database import create_db_engine, create_session_maker

engine = create_db_engine(settings.webhook_pg_url)
session_maker = create_session_maker(engine)
