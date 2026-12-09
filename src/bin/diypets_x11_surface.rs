//! X11 ARGB renderer. Native Wayland toplevels cannot position desktop pets.
//! Use an X11/XWayland session only when a compositing manager is present.
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{num::NonZeroU32, ops::{Deref, DerefMut}, rc::Rc};
use winit::window::Window;
use x11rb::{
    connection::Connection,
    protocol::{randr::ConnectionExt as RandrExt, xproto::{AtomEnum, ConnectionExt, CreateGCAux, ImageFormat, ImageOrder}},
    rust_connection::RustConnection,
};

fn compositor_present(conn: &RustConnection, screen: usize) -> Result<bool, ()> {
    let selection = format!("_NET_WM_CM_S{screen}");
    let atom = conn.intern_atom(false, selection.as_bytes()).map_err(|_| ())?
        .reply().map_err(|_| ())?.atom;
    let owner = conn.get_selection_owner(atom).map_err(|_| ())?
        .reply().map_err(|_| ())?.owner;
    Ok(owner != 0)
}

thread_local! {
    static COMPOSITOR_CONNECTION: std::cell::RefCell<Option<(RustConnection, u32)>> =
        const { std::cell::RefCell::new(None) };
}

/// Poll the EWMH compositor selection on a persistent connection. If it
/// breaks, reconnect on the next poll instead of reusing a failed connection.
pub fn compositor_available() -> bool {
    COMPOSITOR_CONNECTION.with(|slot| {
        let mut slot = slot.borrow_mut();
        if slot.is_none() {
            let Ok((conn, screen)) = x11rb::connect(None) else { return false; };
            let name = format!("_NET_WM_CM_S{screen}");
            let Ok(cookie) = conn.intern_atom(false, name.as_bytes()) else { return false; };
            let Ok(reply) = cookie.reply() else { return false; };
            *slot = Some((conn, reply.atom));
        }
        let result = slot.as_ref().and_then(|(conn, atom)| {
            conn.get_selection_owner(*atom).ok()?.reply().ok().map(|r| r.owner != 0)
        });
        if result.is_none() {
            *slot = None;
        }
        result.unwrap_or(false)
    })
}

pub fn check_session() -> Result<(), &'static str> {
    let (conn, screen) = x11rb::connect(None)
        .map_err(|_| "No usable X11/XWayland display. Native Wayland desktop positioning is not supported.")?;
    if !compositor_present(&conn, screen).unwrap_or(false) {
        return Err("No X11 compositing manager detected; refusing to draw opaque pet rectangles. Use a composited X11 session.");
    }
    Ok(())
}

type DesktopRect = (f32, f32, f32, f32);
thread_local! {
    static LIVE_MONITORS: std::cell::RefCell<Option<(std::time::Instant, Vec<DesktopRect>)>> =
        const { std::cell::RefCell::new(None) };
}

fn query_active_crtcs() -> Option<Vec<DesktopRect>> {
    let (conn, screen) = x11rb::connect(None).ok()?;
    let root = conn.setup().roots[screen].root;
    let resources = conn.randr_get_screen_resources_current(root).ok()?.reply().ok()?;
    let mut rects = Vec::new();
    for crtc in resources.crtcs {
        let info = conn.randr_get_crtc_info(crtc, resources.config_timestamp).ok()?.reply().ok()?;
        if info.mode != 0 && info.width > 0 && info.height > 0 {
            let (x,y) = (info.x as f32, info.y as f32);
            let rect = (x,y,x + info.width as f32,y + info.height as f32);
            if !rects.contains(&rect) {
                rects.push(rect);
            }
        }
    }
    Some(rects)
}

/// Read active RandR CRTCs directly rather than relying on potentially stale
/// winit monitor enumeration during hotplug. Bound polling to five times/sec.
pub fn live_monitor_rects() -> Vec<DesktopRect> {
    LIVE_MONITORS.with(|slot| {
        let mut cache = slot.borrow_mut();
        if cache.as_ref().is_none_or(|(at,_)| at.elapsed() >= std::time::Duration::from_millis(200)) {
            *cache = Some((std::time::Instant::now(), query_active_crtcs().unwrap_or_default()));
        }
        cache.as_ref().map(|(_,rects)| rects.clone()).unwrap_or_default()
    })
}
thread_local! {
    static WORK_AREA: std::cell::RefCell<Option<(std::time::Instant, Option<DesktopRect>)>> =
        const { std::cell::RefCell::new(None) };
}

fn query_work_area() -> Option<DesktopRect> {
    let (conn, screen) = x11rb::connect(None).ok()?;
    let root = conn.setup().roots[screen].root;
    let atom = |name: &[u8]| conn.intern_atom(true, name).ok()?.reply().ok().map(|r| r.atom);
    let current = conn.get_property(false, root, atom(b"_NET_CURRENT_DESKTOP")?, AtomEnum::CARDINAL, 0, 1)
        .ok()?.reply().ok()?.value32()?.next()?;
    let offset = current.checked_mul(4)?;
    let reply = conn.get_property(false, root, atom(b"_NET_WORKAREA")?, AtomEnum::CARDINAL, offset, 4)
        .ok()?.reply().ok()?;
    let values: Vec<_> = reply.value32()?.collect();
    if values.len() != 4 || values[2] == 0 || values[3] == 0 { return None; }
    let left = values[0] as i32 as f32;
    let top = values[1] as i32 as f32;
    Some((left, top, left + values[2] as f32, top + values[3] as f32))
}

/// EWMH advertises one work area per virtual desktop, not per monitor.
/// Intersect it with the real monitor and fall back if the WM has no useful hint.
pub fn intersect_work_area(rect: DesktopRect) -> DesktopRect {
    let area = WORK_AREA.with(|cache| {
        let mut cache = cache.borrow_mut();
        if cache.as_ref().is_none_or(|(at, _)| at.elapsed() >= std::time::Duration::from_secs(1)) {
            *cache = Some((std::time::Instant::now(), query_work_area()));
        }
        cache.as_ref().and_then(|(_, area)| *area)
    });
    if let Some((l, t, r, b)) = area {
        let clipped = (rect.0.max(l), rect.1.max(t), rect.2.min(r), rect.3.min(b));
        if clipped.0 < clipped.2 && clipped.1 < clipped.3 { return clipped; }
    }
    rect
}

fn encode_pixels(pixels: &[u32], little_endian: bool) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(pixels.len() * 4);
    for &p in pixels {
        bytes.extend_from_slice(&if little_endian { p.to_le_bytes() } else { p.to_be_bytes() });
    }
    bytes
}

pub struct X11Surface {
    // Own the window for at least as long as the X graphics context.
    _window: Rc<Window>,
    conn: RustConnection,
    xid: u32,
    gc: u32,
    little_endian: bool,
    pixels: Vec<u32>,
    width: u32,
    height: u32,
}
impl X11Surface {
    pub fn new(window: Rc<Window>) -> Result<Self, ()> {
        let handle = window.window_handle().map_err(|_| ())?;
        let xid = match handle.as_raw() {
            RawWindowHandle::Xlib(h) => u32::try_from(h.window).map_err(|_| ())?,
            RawWindowHandle::Xcb(h) => h.window.get(),
            _ => return Err(()),
        };
        let (conn, _) = x11rb::connect(None).map_err(|_| ())?;
        let geometry = conn.get_geometry(xid).map_err(|_| ())?.reply().map_err(|_| ())?;
        let attributes = conn.get_window_attributes(xid).map_err(|_| ())?.reply().map_err(|_| ())?;
        let screen = conn.setup().roots.iter().position(|s| s.root == geometry.root).ok_or(())?;
        // Winit must have selected a depth-32 visual with ordinary ARGB masks.
        // Refuse depth-24 XRGB rather than displaying opaque black corners.
        if geometry.depth != 32
            || !conn.setup().pixmap_formats.iter().any(|f| f.depth == 32 && f.bits_per_pixel == 32 && f.scanline_pad == 32)
            || !conn.setup().roots[screen].allowed_depths.iter().any(|d| d.depth == 32 &&
                d.visuals.iter().any(|v| v.visual_id == attributes.visual &&
                    v.red_mask == 0x00ff0000 && v.green_mask == 0x0000ff00 && v.blue_mask == 0x000000ff))
            || !compositor_present(&conn, screen)?
        {
            return Err(());
        }
        let little_endian = conn.setup().image_byte_order == ImageOrder::LSB_FIRST;
        let gc = conn.generate_id().map_err(|_| ())?;
        conn.create_gc(gc, xid, &CreateGCAux::new()).map_err(|_| ())?.check().map_err(|_| ())?;
        Ok(Self { _window: window, conn, xid, gc, little_endian, pixels: Vec::new(), width: 0, height: 0 })
    }

    pub fn resize(&mut self, width: NonZeroU32, height: NonZeroU32) -> Result<(), ()> {
        let len = (width.get() as usize).checked_mul(height.get() as usize).ok_or(())?;
        if len != self.pixels.len() {
            if len > self.pixels.len() {
                self.pixels.try_reserve(len - self.pixels.len()).map_err(|_| ())?;
            }
            self.pixels.resize(len, 0);
        }
        self.width = width.get();
        self.height = height.get();
        Ok(())
    }

    pub fn buffer_mut(&mut self) -> Result<X11Buffer<'_>, ()> {
        if self.width == 0 || self.height == 0 { return Err(()); }
        Ok(X11Buffer(self))
    }
}

impl Drop for X11Surface {
    fn drop(&mut self) {
        let _ = self.conn.free_gc(self.gc);
        let _ = self.conn.flush();
    }
}

pub struct X11Buffer<'a>(&'a mut X11Surface);
impl Deref for X11Buffer<'_> {
    type Target = [u32];
    fn deref(&self) -> &[u32] { &self.0.pixels }
}
impl DerefMut for X11Buffer<'_> {
    fn deref_mut(&mut self) -> &mut [u32] { &mut self.0.pixels }
}
impl X11Buffer<'_> {
    pub fn present(self) -> Result<(), ()> {
        let s = self.0;
        let width = u16::try_from(s.width).map_err(|_| ())?;
        let height = i16::try_from(s.height).map_err(|_| ())?;
        let stride = usize::from(width) * 4;
        if stride == 0 || stride > 60_000 { return Err(()); }
        // Keep requests below the core X11 request-size limit; avoid relying
        // on BigRequests support or truncating large/HiDPI frames.
        let rows = (60_000 / stride).max(1);
        let bytes = encode_pixels(&s.pixels, s.little_endian);
        for (i, chunk) in bytes.chunks(stride * rows).enumerate() {
            let y = i16::try_from(i * rows).map_err(|_| ())?;
            let count = u16::try_from(chunk.len() / stride).map_err(|_| ())?;
            if i32::from(y) + i32::from(count) > i32::from(height) { return Err(()); }
            s.conn.put_image(ImageFormat::Z_PIXMAP, s.xid, s.gc, width, count, 0, y, 0, 32, chunk)
                .map_err(|_| ())?.check().map_err(|_| ())?;
        }
        s.conn.flush().map_err(|_| ())?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::encode_pixels;
    #[test]
    fn preserves_argb_in_both_x_server_byte_orders() {
        assert_eq!(encode_pixels(&[0, 0x80402010], true), [0,0,0,0, 16,32,64,128]);
        assert_eq!(encode_pixels(&[0, 0x80402010], false), [0,0,0,0, 128,64,32,16]);
    }
}
