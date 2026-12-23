import os

from agent3d.cli import web_warning


def test_warns_about_a_missing_or_old_interface(tmp_path):
    (tmp_path / "src").mkdir()
    code = tmp_path / "src" / "main.tsx"
    code.write_text("x")
    assert "no está compilada" in web_warning(tmp_path)
    (tmp_path / "dist").mkdir()
    page = tmp_path / "dist" / "index.html"
    page.write_text("x")
    os.utime(code, (1000, 1000))
    assert web_warning(tmp_path) is None
    os.utime(page, (500, 500))
    assert "más antigua" in web_warning(tmp_path)
