"""Attrappen für streamlit und plotly: Die Aktienbereiche laufen damit ohne diese Bibliotheken (nur für Tests)."""
import types
from unittest.mock import MagicMock

class StopException(BaseException):
    pass

class _State(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)
    def __setattr__(self, k, v):
        self[k] = v
    def __delattr__(self, k):
        del self[k]

st = types.ModuleType("streamlit")
st.session_state = _State()
st.ausgabe = []

class _CM:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __getattr__(self, name): return getattr(st, name)

def _merk(*a, **k):
    st.ausgabe.append((a, k))

for n in ("markdown", "caption", "write", "info", "warning", "error", "success", "toast", "json", "dataframe",
          "plotly_chart", "subheader", "metric", "page_link", "html", "download_button"):
    setattr(st, n, _merk)

def _wert(key, standard):
    if key is not None:
        if key in st.session_state:
            return st.session_state[key]
        st.session_state[key] = standard
    return standard

st.text_input = lambda label, value="", key=None, **k: _wert(key, value)
st.number_input = lambda label, min_value=None, max_value=None, value=0.0, step=None, key=None, **k: _wert(key, value)
st.toggle = lambda label, value=False, key=None, **k: _wert(key, value)
st.checkbox = st.toggle
st.slider = lambda label, a=None, b=None, value=None, key=None, **k: _wert(key, value)
st.radio = lambda label, options, index=0, key=None, **k: _wert(key, list(options)[index])
st.selectbox = lambda label, options, index=0, key=None, **k: _wert(key, list(options)[index] if options else None)
st.segmented_control = lambda label, options, default=None, key=None, **k: _wert(key, default)
st.pills = lambda label, options, default=None, key=None, **k: _wert(key, default)
st.button = lambda *a, **k: False
st.form_submit_button = lambda *a, **k: False
st.data_editor = lambda df, **k: df
def _cols(spec, **k):
    n = spec if isinstance(spec, int) else len(spec)
    return [_CM() for _ in range(n)]
st.columns = _cols
st.tabs = lambda namen: [_CM() for _ in namen]
st.container = lambda *a, **k: _CM()
st.expander = lambda *a, **k: _CM()
st.spinner = lambda *a, **k: _CM()
st.form = lambda *a, **k: _CM()
def _stop():
    raise StopException()
st.stop = _stop
st.rerun = _stop
class _Cache:
    def __call__(self, fn=None, **k):
        if fn is None:
            return lambda f: f
        return fn
    def clear(self):
        pass
st.cache_data = _Cache()
st.column_config = MagicMock()

plotly = types.ModuleType("plotly")
go = MagicMock(name="go")
sub = types.ModuleType("plotly.subplots")
sub.make_subplots = MagicMock(name="make_subplots")
plotly.graph_objects = go
plotly.subplots = sub

MODULE = {"streamlit": st, "plotly": plotly, "plotly.graph_objects": go, "plotly.subplots": sub}
