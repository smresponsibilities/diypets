//! Opt-in, local, read-only UI observations for native CI. No input injection.
use eframe::egui;
use serde_json::{Value, json};
use std::{cell::RefCell, collections::BTreeMap, path::PathBuf, sync::OnceLock};

fn directory() -> Option<&'static PathBuf> {
    static DIR: OnceLock<Option<PathBuf>> = OnceLock::new();
    DIR.get_or_init(|| std::env::var_os("DIYPETS_UI_TEST_DIR").map(PathBuf::from)).as_ref()
}
thread_local! {
    static WIDGETS: RefCell<BTreeMap<String, Value>> = const { RefCell::new(BTreeMap::new()) };
    static FRAME: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

fn coords(rect: egui::Rect) -> [f32; 4] {
    [rect.min.x, rect.min.y, rect.max.x, rect.max.y]
}

pub fn begin() {
    if directory().is_some() {
        WIDGETS.with(|w| w.borrow_mut().clear());
    }
}

pub fn record(id: &str, response: egui::Response) -> egui::Response {
    rect(id, response.interact_rect, response.enabled());
    if directory().is_some() {
        WIDGETS.with(|w| {
            if let Some(entry) = w.borrow_mut().get_mut(id) {
                entry["focused"] = json!(response.has_focus());
                entry["hovered"] = json!(response.hovered());
                entry["pointer_down"] = json!(response.is_pointer_button_down_on());
            }
        });
    }
    response
}

pub fn rect(id: &str, area: egui::Rect, enabled: bool) {
    if directory().is_some() && area.is_positive() && area.is_finite() {
        WIDGETS.with(|w| {
            w.borrow_mut().insert(id.to_owned(), json!({"rect": coords(area), "enabled": enabled}));
        });
    }
}

pub fn finish(ctx: &egui::Context, state: impl FnOnce() -> Value) {
    let Some(dir) = directory() else { return; };
    let (inner, monitor, focused) = ctx.input(|i| {
        let v = i.viewport();
        (v.inner_rect.map(coords), v.monitor_size.map(|s| [s.x,s.y]), v.focused)
    });
    let widgets = WIDGETS.with(|w| std::mem::take(&mut *w.borrow_mut()));
    let frame = FRAME.with(|f| { let n = f.get().wrapping_add(1); f.set(n); n });
    let value = json!({"pid": std::process::id(), "frame":frame, "inner":inner, "monitor":monitor,
                       "focused":focused, "widgets":widgets, "state":state()});
    let path = dir.join(format!("{}.json",std::process::id()));
    let tmp = path.with_extension("tmp");
    if let Ok(bytes) = serde_json::to_vec(&value)
        && std::fs::write(&tmp,bytes).is_ok()
    {
        let _ = std::fs::rename(&tmp,&path);
    }
    ctx.request_repaint_after(std::time::Duration::from_millis(100));
}

// Observe the real native picker, never supply or fabricate a selected file.
fn dialog_event(id: &str, phase: &str, selected: Option<&std::path::Path>) {
    let Some(dir) = directory() else { return; };
    let path = dir.join(format!("{}-dialog.json", std::process::id()));
    let tmp = path.with_extension("tmp");
    let value = json!({"id":id,"phase":phase,"selected":selected,
                       "frame":FRAME.with(|f| f.get())});
    if let Ok(bytes) = serde_json::to_vec(&value)
        && std::fs::write(&tmp, bytes).is_ok()
    {
        let _ = std::fs::rename(tmp,path);
    }
}

pub fn pick_file(builder: rfd::FileDialog, title: &str) -> Option<PathBuf> {
    let mut builder = builder.set_title(title);
    if let Some(dir) = directory() {
        builder = builder.set_directory(dir.join("fixtures"));
    }
    dialog_event(title,"open",None);
    let result = builder.pick_file();
    dialog_event(title,"closed",result.as_deref());
    result
}

#[allow(dead_code)] // Settings imports only; Creator also saves.
pub fn save_file(builder: rfd::FileDialog, title: &str) -> Option<PathBuf> {
    let mut builder = builder.set_title(title);
    if let Some(dir) = directory() {
        builder = builder.set_directory(dir.join("fixtures"));
    }
    dialog_event(title,"open",None);
    let result = builder.save_file();
    dialog_event(title,"closed",result.as_deref());
    result
}
