

def test_password_is_masked():
    from check_db import mask

    masked = mask("postgresql+psycopg://neondb_owner:npg_Secret123@ep-x.eu.neon.tech/neondb")
    assert "npg_Secret123" not in masked
    assert "neondb_owner:***@" in masked
    assert mask("sqlite:///./mindstudy.db") == "sqlite:///./mindstudy.db"

def test_required_tables_match_documented_count():
    from check_db import REQUIRED_TABLES

    assert len(REQUIRED_TABLES) == 12
    assert "users" in REQUIRED_TABLES and "document_chunks" in REQUIRED_TABLES
