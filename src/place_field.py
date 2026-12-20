"""Address-style crag, city, and ZIP field.

The field keeps the visitor's last place in localStorage under `cwc-location`.
Cookies are read-only in Streamlit, so the browser store is what survives a
new session. Python sends suggestions; the field sends the typed text back.
"""

from __future__ import annotations

import streamlit as st

from src.suggestions import lookup_hits, suggestions_for

STORAGE_KEY = "cwc-location"

_HTML = """
<div class="place">
  <label for="q"></label>
  <div class="row">
    <input id="q" type="text" autocomplete="off" autocapitalize="off" spellcheck="false"
      role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="list" />
    <button id="go" type="button"></button>
  </div>
  <ul id="list" role="listbox" hidden></ul>
</div>
"""

_CSS = """
:host { display: block; }
.place { display: flex; flex-direction: column; gap: 0.35rem; }
label {
  font-size: 0.875rem;
  font-weight: 500;
  color: var(--st-text-color);
}
.row { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: stretch; }
input {
  flex: 1 1 12rem;
  min-width: 0;
  background: var(--st-secondary-background-color);
  color: var(--st-text-color);
  border: 1px solid var(--st-widget-border-color, var(--st-border-color));
  border-radius: 12px;
  padding: 0.7rem 0.85rem;
  font: inherit;
  font-size: 1.05rem;
}
input:focus {
  outline: 2px solid var(--st-primary-color);
  outline-offset: 1px;
}
button {
  flex: 0 0 auto;
  background: var(--st-primary-color);
  color: var(--st-background-color);
  border: 1px solid var(--st-primary-color);
  border-radius: 12px;
  padding: 0.7rem 0.95rem;
  min-height: 3rem;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
button:hover { filter: brightness(1.08); }
ul {
  list-style: none;
  margin: 0;
  padding: 0.3rem;
  background: var(--st-secondary-background-color);
  border: 1px solid var(--st-border-color);
  border-radius: 12px;
}
.place:not(:focus-within) ul { display: none; }
li {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  align-items: baseline;
  padding: 0.5rem 0.65rem;
  border-radius: 8px;
  cursor: pointer;
  color: var(--st-text-color);
}
li[aria-selected="true"] {
  background: color-mix(in srgb, var(--st-primary-color) 18%, transparent);
}
.name { font-weight: 560; }
.detail {
  color: var(--st-text-color);
  opacity: 0.65;
  font-size: 0.78rem;
  white-space: nowrap;
}
"""

_JS = """
export default function (component) {
  const { data, parentElement, setStateValue, setTriggerValue } = component
  const root = parentElement.querySelector(".place")
  const input = parentElement.querySelector("#q")
  const button = parentElement.querySelector("#go")
  const list = parentElement.querySelector("#list")
  const label = parentElement.querySelector("label")
  if (!root || !input || !button || !list || !label) return

  const suggestions = Array.isArray(data.suggestions) ? data.suggestions : []
  const nextValue = data.value == null ? "" : String(data.value)
  const focused = parentElement.activeElement === input
  const storageKey = data.storageKey || "cwc-location"

  label.hidden = !data.label
  label.textContent = data.label || ""
  input.placeholder = data.placeholder || ""
  input.setAttribute("aria-label", data.label || data.placeholder || "Crag, city, or ZIP")
  button.textContent = data.buttonLabel || "Show"

  if (!focused && input.value !== nextValue) {
    input.value = nextValue
  }

  if (!data.savedSeen && root.dataset.savedSent !== "1") {
    root.dataset.savedSent = "1"
    let saved = null
    try {
      const raw = window.localStorage.getItem(storageKey)
      if (raw) saved = JSON.parse(raw)
    } catch (err) {
      saved = null
    }
    setStateValue("saved", saved)
  }

  if (data.remember && typeof data.remember === "object") {
    try {
      const nextSaved = JSON.stringify(data.remember)
      if (window.localStorage.getItem(storageKey) !== nextSaved) {
        window.localStorage.setItem(storageKey, nextSaved)
      }
    } catch (err) {
      /* Private mode can block localStorage. The session still works. */
    }
  }

  const signature = suggestions
    .map((item) => (item.kind || "") + "|" + (item.label || ""))
    .join("||")
  if (root.dataset.sig !== signature) {
    root.dataset.sig = signature
    root.dataset.hi = suggestions.length ? "0" : "-1"
  }
  let hi = Number(root.dataset.hi)
  if (!Number.isFinite(hi)) hi = -1

  function paint() {
    list.replaceChildren()
    suggestions.forEach((item, index) => {
      const row = document.createElement("li")
      row.setAttribute("role", "option")
      row.setAttribute("aria-selected", index === hi ? "true" : "false")
      const name = document.createElement("span")
      name.className = "name"
      name.textContent = item.label || ""
      const detail = document.createElement("span")
      detail.className = "detail"
      detail.textContent = item.detail || ""
      row.append(name, detail)
      row.addEventListener("mousedown", (event) => {
        event.preventDefault()
        choose(item)
      })
      list.append(row)
    })
    const open = suggestions.length > 0
    list.hidden = !open
    input.setAttribute("aria-expanded", open ? "true" : "false")
  }

  function choose(item) {
    const labelText = item && item.label ? String(item.label) : ""
    input.value = labelText
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(item))
    } catch (err) {
      /* ignore */
    }
    setStateValue("value", labelText)
    setTriggerValue("pick", item)
  }

  function submit() {
    setStateValue("value", input.value)
    setTriggerValue("submit", input.value)
  }

  function schedule() {
    window.clearTimeout(root._timer)
    root._timer = window.setTimeout(() => {
      root._timer = 0
      setStateValue("value", input.value)
    }, 270)
  }

  if (input.value === nextValue) {
    root.dataset.dirty = ""
  }
  input.oninput = () => {
    root.dataset.dirty = "1"
    schedule()
  }
  input.onkeydown = (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault()
      if (!suggestions.length) return
      hi = Math.min(suggestions.length - 1, hi + 1)
      if (hi < 0) hi = 0
      root.dataset.hi = String(hi)
      paint()
    } else if (event.key === "ArrowUp") {
      event.preventDefault()
      hi = Math.max(0, hi - 1)
      root.dataset.hi = String(hi)
      paint()
    } else if (event.key === "Enter") {
      event.preventDefault()
      if (root.dataset.dirty === "1") submit()
      else if (hi >= 0 && suggestions[hi]) choose(suggestions[hi])
      else submit()
    } else if (event.key === "Escape") {
      hi = -1
      root.dataset.hi = "-1"
      input.blur()
    }
  }
  button.onclick = (event) => {
    event.preventDefault()
    submit()
  }

  if (focused && input.value !== nextValue && !root._timer) {
    schedule()
  }
  paint()
}
"""

_PLACE_FIELD = st.components.v2.component(
    "place_field",
    html=_HTML,
    css=_CSS,
    js=_JS,
)


def _noop() -> None:
    return None


def _state(key: str) -> dict:
    state = st.session_state.get(key)
    if isinstance(state, dict):
        return state
    return {}


def place_field(
    *,
    key: str,
    areas,
    near: dict | None,
    remember: dict | None,
    placeholder: str,
    button_label: str,
    label: str = "",
    initial: str = "",
):
    """Mount the combobox. `remember` is written to the browser when it changes."""
    state = _state(key)
    if "value" in state and state.get("value") is not None:
        value = str(state.get("value"))
    else:
        value = initial
    near_label = str((near or {}).get("label") or "").strip()
    # The IP city is already located. Don't geocode that same label on the way in.
    if near_label and value.strip().casefold() == near_label.casefold():
        places, zip_hit = (), None
    else:
        places, zip_hit = lookup_hits(value)
    suggestions = [
        item.as_dict()
        for item in suggestions_for(
            value,
            areas,
            near=near,
            places=places,
            zip_hit=zip_hit,
        )
    ]
    saved_seen = bool(st.session_state.get("browser_place_applied")) or "saved" in state
    return _PLACE_FIELD(
        key=key,
        data={
            "value": value,
            "suggestions": suggestions,
            "placeholder": placeholder,
            "buttonLabel": button_label,
            "label": label,
            "savedSeen": saved_seen,
            "remember": remember,
            "storageKey": STORAGE_KEY,
        },
        width="stretch",
        height="content",
        on_value_change=_noop,
        on_saved_change=_noop,
        on_pick_change=_noop,
        on_submit_change=_noop,
    )
