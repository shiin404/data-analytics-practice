import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest

app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=40).run()
assert not app.exception, app.exception
assert len(app.get("plotly_chart")) == 3
import json

expected = json.loads((ROOT / "summary.json").read_text(encoding="utf-8"))["revenue"]
assert app.metric[0].value == f"{expected:,.0f} ₸", app.metric[0].value
app.multiselect[0].set_value([]).run()
assert not app.exception and app.metric[0].value == "0 ₸"
assert len(app.info) > 0 and len(app.get("plotly_chart")) == 0
app.multiselect[0].set_value(["Книги"]).run()
assert not app.exception and app.metric[0].value != "0 ₸"
for section in ["Качество", "Клиенты", "SQL", "Прогноз"]:
    app.radio[0].set_value(section).run()
    assert not app.exception, (section, app.exception)
    print("PASS", section)
    if section == "Клиенты":
        app.multiselect(key="segments").set_value([]).run()
        assert not app.exception and len(app.info) > 0
    if section == "Прогноз":
        assert len(app.metric) == 4
print("PASS summary, filters, empty categories, 5 pages, empty segments")
