from fastapi.testclient import TestClient

from main import app

def test_robots_and_sitemap_are_public_and_simple():
    with TestClient(app) as client:
        robots = client.get("/robots.txt")
        assert robots.status_code == 200
        assert "text/plain" in robots.headers["content-type"]
        body = robots.text
        assert "Allow: /login" in body
        assert "Disallow: /dashboard" in body
        assert "Sitemap: http://testserver/sitemap.xml" in body

        sitemap = client.get("/sitemap.xml")
        assert sitemap.status_code == 200
        assert "xml" in sitemap.headers["content-type"]
        xml = sitemap.text
        assert "<urlset" in xml
        assert "http://testserver/login" in xml
        assert "http://testserver/register" in xml
        assert "/dashboard" not in xml

def test_connect_args_match_database_type():
    from database import connect_args_for

    assert connect_args_for("sqlite:///./mindstudy.db") == {"check_same_thread": False}
    assert connect_args_for("sqlite:////tmp/x.db") == {"check_same_thread": False}
    assert connect_args_for("postgresql+psycopg://u:p@host:5432/db") == {}
    assert connect_args_for("postgresql://u:p@host/db?sslmode=require") == {}
